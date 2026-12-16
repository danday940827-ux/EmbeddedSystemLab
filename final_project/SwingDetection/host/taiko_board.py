"""The game's board link: the team's TCP Receiver plus clock sync, dedup, event mode and direction restore."""
import queue
from collections import deque
from pathlib import Path

from direction_profile import load_profile
from board_transport import Receiver
from board_events import BoardEvent, host_ms
from taiko_core import Align, BoardHit, ClockSync, Kind

DIRECTION_PROFILE = Path(__file__).resolve().parent / 'direction_settings.json'
DIRECTION_CLASSIFIERS = ('TAIKO_DIRECTION_V3', 'TAIKO_DIRECTION_V4')
REPLY_TIMEOUT_MS = 5000
# A peak cannot physically occur after its event was received. Allow small sync noise.
MAX_FUTURE_PEAK_MS = 100


class BoardLink:
    """One board connection for the game's whole life. poll() once per frame."""

    def __init__(self, port: int, profile_path: Path = DIRECTION_PROFILE, host: str = '0.0.0.0', *, device_id: str = 'single', hand: str = 'right'):
        self.transport_diagnostics = deque(maxlen=2048)
        self.port = port
        self.events = queue.Queue()
        self.receiver = Receiver(host, port, self.events, device_id=device_id, hand=hand)
        self.device_id, self.hand = device_id, hand
        self.sync = ClockSync()
        # Independent affine bridge: nominal FIFO sample ms -> MCU HAL ms -> host ms.
        self.sample_sync = ClockSync(skew_span_ms=1000, pair_min_ms=200)
        self.sample_epoch = None
        self.seen: set[tuple[str, Kind, int, int, int | None]] = set()
        self.last_board_ms: int | None = None
        self.address: str | None = None  # 'host:port' while listening
        self.error: str | None = None    # why listening failed
        self.heartbeat_delayed = False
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
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if isinstance(event, BoardEvent):
                if event.device_id != self.device_id:
                    raise ValueError('One BoardLink owns one device; use separate links for separate devices')
                kind, value, stamp = event.kind, event.payload, event.received_ms
                generation = event.generation
            else:
                # Legacy stamped queue injection retained for existing tests/callers.
                kind, (stamp, value) = event
                generation = 0
            hit = self._handle(kind, value, stamp, generation)
            if hit is not None:
                hits.append(hit)
        if self.pending_direction and host_ms() - self.pending_direction[2] > REPLY_TIMEOUT_MS:
            self._direction_failed(f'板子 {REPLY_TIMEOUT_MS // 1000} 秒沒回應')
        return hits

    @property
    def sample_clock_ready(self):
        return self.sample_epoch is not None and len(self.sample_sync) >= 2 and self.sample_sync.span_ms >= 1000 and len(self.sync) > 0

    @property
    def warning(self) -> str:
        """What went wrong with the board's direction calibration, for the status line. The board's mode is
        shown there on its own."""
        if self.heartbeat_delayed:
            return "連線延遲：超過 3 秒未收到心跳"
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

    def _handle(self, kind, value, stamp, generation=0) -> BoardHit | None:
        if kind in ('event_timing', 'net_diag', 'connected', 'disconnected', 'error', 'heartbeat_timeout', 'heartbeat_delayed', 'heartbeat_recovered', 'recovery_stage'):
            self.transport_diagnostics.append((kind, stamp, generation, value))
        match kind:
            case 'listening':
                self.address = value
            case 'error':
                self.error = value
                print(f'board link: cannot listen on port {self.port}: {value}')
            case 'connected':
                # Keep self.seen and self.sync: the board clock runs on across a reconnect. Both reset only
                # when board time goes backward, which means the board rebooted.
                self.heartbeat_delayed = False
                self.connected = True
                self.timing_error = ''
                self.last_peak_lead_ms = None
                self.mode = self.classifier = self.directions = self.pending_direction = None
                self.restore_attempted = False
                self.restore_error = ''
                self.receiver.send_command('SET_MODE', 'EVENT_ONLY')
            case 'heartbeat_delayed':
                self.heartbeat_delayed = True
            case 'heartbeat_recovered':
                self.heartbeat_delayed = False
            case 'heartbeat_timeout':
                self.heartbeat_delayed = False
                self.timing_error = '心跳逾時，等待板子重新連線'
            case 'disconnected':
                self.connected = False
                self.mode = self.pending_direction = None
            case 'board_status' | 'gesture_counts' | 'diagnostics':  # first field: board time at send
                board_ms = value[0]
                if self.last_board_ms is not None and board_ms < self.last_board_ms:
                    self.seen.clear()  # board rebooted: event ids start over
                    self.sample_sync.reset()
                    self.sample_epoch = None
                self.last_board_ms = board_ms
                self.sync.add(stamp, board_ms)
                if kind == 'board_status':
                    self.mode = value[1]
            case 'sample_clock':
                epoch, tick_ms, sample_ms = value
                if epoch != self.sample_epoch:
                    self.sample_sync.reset()
                    self.sample_epoch = epoch
                self.sample_sync.add(tick_ms, sample_ms)
                if self.sample_clock_ready and self.timing_error.startswith('取樣時鐘同步中'):
                    self.timing_error = ''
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
                epoch = getattr(value, 'epoch', None)
                key = (self.device_id, Kind[kind.upper()], event_id, peak_ms, epoch)
                if key in self.seen:
                    return None
                self.seen.add(key)
                if epoch is None:
                    mapped = self.sync.to_host(peak_ms)  # legacy firmware compatibility
                elif epoch == self.sample_epoch and self.sample_clock_ready:
                    mapped = self.sync.to_host(self.sample_sync.to_host(peak_ms))
                else:
                    mapped = None
                self.last_peak_lead_ms = None if mapped is None else mapped - stamp
                if mapped is not None and mapped > stamp + MAX_FUTURE_PEAK_MS:
                    self.timing_error = f'板子時間超前接收 {mapped-stamp:.0f} ms，暫用收到時間；請重新校正'
                    mapped = None
                elif epoch is not None and mapped is None:
                    self.timing_error = '取樣時鐘同步中／事件時鐘代次不符，暫用收到時間'
                else:
                    self.timing_error = ''
                return BoardHit(Kind[kind.upper()], event_id, peak_ms,
                                {Align.RECEIVE: stamp, Align.BOARD_CLOCK: mapped}, self.device_id, self.hand, generation, epoch)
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

class DualBoardLink:
    """Two independent board links sharing the host monotonic time base."""
    def __init__(self, right_port=8002, left_port=8003, *, host='0.0.0.0'):
        if right_port == left_port and right_port != 0:
            raise ValueError('Left and right ports must differ')
        self.right = BoardLink(right_port, host=host, device_id='right', hand='right')
        self.left = BoardLink(left_port, profile_path=Path(__file__).resolve().parent / 'direction_settings_left.json',
                              host=host, device_id='left', hand='left')
        self.links = (self.right, self.left)

    def start(self):
        for link in self.links:
            link.start()

    def stop(self):
        for link in self.links:
            link.stop()

    def poll(self):
        hits = [hit for link in self.links for hit in link.poll()]
        return sorted(hits, key=lambda hit: hit.host_ms[Align.RECEIVE])

    @property
    def connected(self):
        return any(link.connected for link in self.links)

    @property
    def sample_clock_ready(self):
        return any(link.connected and link.sample_clock_ready for link in self.links)

    @property
    def warning(self):
        return ' / '.join(f'{name}：{link.warning}' for name, link in zip(('右手', '左手'), self.links) if link.warning)
