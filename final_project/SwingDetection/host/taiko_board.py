"""The game's board link: the team's TCP Receiver plus clock sync, dedup, event mode and direction restore."""
import queue
import time
from pathlib import Path

from direction_profile import load_profile
from live_plot import Receiver
from taiko_core import Align, BoardHit, ClockSync, Kind

DIRECTION_PROFILE = Path(__file__).resolve().parent / 'direction_settings.json'
DIRECTION_CLASSIFIERS = ('TAIKO_DIRECTION_V3', 'TAIKO_DIRECTION_V4')
REPLY_TIMEOUT_MS = 5000
# A peak cannot physically occur after its event was received. Allow small sync noise.
MAX_FUTURE_PEAK_MS = 100


def host_ms() -> float:
    return time.perf_counter() * 1000


class StampedReceiver(Receiver):
    """Queues (kind, (host_ms, value)): the receipt time is taken on the receiver thread as each line arrives."""

    def emit(self, kind, value=None):
        super().emit(kind, (host_ms(), value))


class BoardLink:
    """One board connection for the game's whole life. poll() once per frame."""

    def __init__(self, port: int, profile_path: Path = DIRECTION_PROFILE, host: str = '0.0.0.0'):
        self.port = port
        self.events = queue.Queue()
        self.receiver = StampedReceiver(host, port, self.events)
        self.sync = ClockSync()
        self.seen: set[tuple[str, int, int]] = set()
        self.last_board_ms: int | None = None
        self.address: str | None = None  # 'host:port' while listening
        self.error: str | None = None    # why listening failed
        self.connected = False
        self.mode: str | None = None
        self.classifier: str | None = None
        self.directions: tuple[int, int] | None = None
        self.pending_direction: tuple[int, tuple[int, int] | None, float] | None = None  # (id, requested, sent at)
        self.restore_attempted = False
        self.restore_error = ''
        self.timing_error = ''
        self.last_peak_lead_ms: float | None = None
        try:
            self.saved_directions = load_profile(profile_path)
            self.profile_error = ''
        except ValueError as exc:
            self.saved_directions = None
            self.profile_error = str(exc)

    def start(self):
        self.receiver.start()

    def stop(self):
        self.receiver.stop_event.set()
        if self.receiver.is_alive():
            self.receiver.join(timeout=1)

    def poll(self) -> list[BoardHit]:
        hits = []
        while True:
            try:
                kind, (stamp, value) = self.events.get_nowait()
            except queue.Empty:
                break
            hit = self._handle(kind, value, stamp)
            if hit is not None:
                hits.append(hit)
        if self.pending_direction and host_ms() - self.pending_direction[2] > REPLY_TIMEOUT_MS:
            self._direction_failed(f'板子 {REPLY_TIMEOUT_MS // 1000} 秒沒回應')
        return hits

    @property
    def warning(self) -> str:
        """What went wrong with the board's direction calibration, for the status line. The board's mode is
        shown there on its own."""
        if self.timing_error:
            return self.timing_error
        if self.restore_error:
            return '板子沒有還原方向校正：' + self.restore_error
        if self.profile_error:
            return '遊戲無法還原方向：' + self.profile_error
        if (self.connected and self.classifier in DIRECTION_CLASSIFIERS and self.directions == (0, 0)
                and not self.pending_direction and not (self.saved_directions and any(self.saved_directions))):
            return '板子沒做方向校正，也沒有存檔可還原，請用調校 GUI 校正'
        return ''

    def _handle(self, kind, value, stamp) -> BoardHit | None:
        match kind:
            case 'listening':
                self.address = value
            case 'error':
                self.error = value
                print(f'board link: cannot listen on port {self.port}: {value}')
            case 'connected':
                # Keep self.seen and self.sync: the board clock runs on across a reconnect. Both reset only
                # when board time goes backward, which means the board rebooted.
                self.connected = True
                self.timing_error = ''
                self.last_peak_lead_ms = None
                self.mode = self.classifier = self.directions = self.pending_direction = None
                self.restore_attempted = False
                self.restore_error = ''
                self.receiver.send_command('SET_MODE', 'EVENT_ONLY')
            case 'disconnected':
                self.connected = False
                self.mode = self.pending_direction = None
            case 'board_status' | 'gesture_counts' | 'diagnostics':  # first field: board time at send
                board_ms = value[0]
                if self.last_board_ms is not None and board_ms < self.last_board_ms:
                    self.seen.clear()  # board rebooted: event ids start over
                self.last_board_ms = board_ms
                self.sync.add(stamp, board_ms)
                if kind == 'board_status':
                    self.mode = value[1]
            case 'mode_ack':
                self.mode = value[1]
            case 'classifier_info':
                self.classifier = value
                if value in DIRECTION_CLASSIFIERS and self.pending_direction is None:
                    self._send_direction('GET_DIRECTION', None)
            case 'direction_ack':
                ident, *signs = value
                if self.pending_direction and ident == self.pending_direction[0]:
                    requested = self.pending_direction[1]
                    self.pending_direction = None
                    if requested is not None and tuple(signs) != requested:
                        self.restore_error = f'板子回報 {signs[0]},{signs[1]}，跟存檔的 {requested[0]},{requested[1]} 不同'
                    self._directions_known(tuple(signs))
            case 'direction_status':
                if self.pending_direction is None:
                    self._directions_known(value)
            case 'command_error':
                if self.pending_direction and value[0] == self.pending_direction[0]:
                    self._direction_failed('板子拒絕了遊戲送的方向設定')
            case 'don' | 'ka':
                event_id, peak_ms = value
                key = (kind, event_id, peak_ms)
                if key in self.seen:
                    return None
                self.seen.add(key)
                mapped = self.sync.to_host(peak_ms)
                self.last_peak_lead_ms = None if mapped is None else mapped - stamp
                if mapped is not None and mapped > stamp + MAX_FUTURE_PEAK_MS:
                    self.timing_error = f'板子時間超前接收 {mapped-stamp:.0f} ms，暫用收到時間；請重新校正'
                    mapped = None
                else:
                    self.timing_error = ''
                return BoardHit(Kind[kind.upper()], event_id, peak_ms,
                                {Align.RECEIVE: stamp, Align.BOARD_CLOCK: mapped})
        return None

    def _directions_known(self, signs):
        """Mirrors live_plot.App.maybe_restore_direction: the board forgets its signs on reboot."""
        self.directions = signs
        if (signs == (0, 0) and self.saved_directions and any(self.saved_directions) and not self.restore_attempted
                and self.pending_direction is None and self.classifier in DIRECTION_CLASSIFIERS):
            self.restore_attempted = True
            self._send_direction('SET_DIRECTION', self.saved_directions)

    def _send_direction(self, verb, requested):
        ident = self.receiver.send_command(verb, requested)
        if ident is not None:
            self.pending_direction = (ident, requested, host_ms())
        elif requested is not None:
            self.restore_error = '連線中斷，遊戲沒送出方向設定'

    def _direction_failed(self, reason):
        if self.pending_direction[1] is not None:
            self.restore_error = reason
        self.pending_direction = None
