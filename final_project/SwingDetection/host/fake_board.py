"""Fake STM32 board: a TCP client that speaks the firmware's protocol, for testing the game without hardware.

It follows firmware main.c: on connect it sends INFO and CLASSIFIER, then loops answering CMD lines,
sending queued events, and a STATUS / COUNTS / DIRECTION / DIAG heartbeat right away and every 2 s.
Its clock starts at a random large value and can drift. swing() schedules an EVENT whose peak_ms is the
board clock at the swing and which is sent latency_ms + jitter later.
"""
import argparse
import heapq
import itertools
import random
import select
import socket
import threading
import time

HEARTBEAT_S = 2.0
COMMAND_ANSWERS = {
    'GET_MODE': lambda board, args: f'MODE,{board.mode}',
    'SET_MODE': lambda board, args: board._set_mode(*args),
    'GET_DIRECTION': lambda board, args: 'DIRECTION,{},{}'.format(*board.directions),
    'SET_DIRECTION': lambda board, args: board._set_directions(*args),
}


class FakeBoard(threading.Thread):
    def __init__(self, host='127.0.0.1', port=8002, *, latency_ms=212.0, jitter_ms=60.0, net_ms=0.0, drift_ppm=0.0,
                 seed=0, directions=(0, 0), classifier='TAIKO_DIRECTION_V4', reconnect_s=0.05):
        super().__init__(daemon=True)
        self.address = (host, port)
        self.latency_ms, self.jitter_ms, self.net_ms = latency_ms, jitter_ms, net_ms
        self.rate = 1 + drift_ppm * 1e-6
        self.event_rng = random.Random(seed)  # its own stream, so event jitter never depends on thread timing
        self.net_rng = random.Random(seed + 1)
        self.boot_s = time.perf_counter()
        self.boot_ms = random.Random(seed + 2).randrange(10**5, 10**8)  # up 100 s to a day: far from the host clock
        self.directions = tuple(directions)
        self.classifier = classifier
        self.reconnect_s = reconnect_s
        self.mode = 'DEBUG'  # firmware default after reset
        self.commands: list[str] = []  # every CMD line received, without the CMD,id, prefix
        self.event_lines: list[str] = []  # every EVENT line sent, resends included
        self.connections = 0
        self.counts = {'DON': 0, 'KA': 0}
        self.stop_event = threading.Event()
        self._lock = threading.Lock()
        self._outbox: list[tuple[float, int, str, bool]] = []  # heap of (send at host s, order, line, drop after)
        self._order = itertools.count()
        self._event_id = 0
        self._unsent: list[str] = []  # an event whose send the board was unsure about

    def board_ms(self, host_s: float) -> int:
        return int(self.boot_ms + (host_s - self.boot_s) * 1000 * self.rate)

    def swing(self, kind: str, at_host_s: float, resend: bool = False) -> tuple[int, int]:
        """Schedule a DON or KA swing peaking at host time at_host_s (time.perf_counter seconds).
        resend: after sending it, drop the connection as if unsure the send worked, then send it again
        on the next connection, as the firmware does."""
        delay_s = (self.latency_ms + self.event_rng.uniform(-self.jitter_ms, self.jitter_ms)) / 1000
        with self._lock:
            self._event_id += 1
            peak_ms = self.board_ms(at_host_s)
            self.counts[kind] += 1
            self._push(at_host_s + delay_s, f'EVENT,{self._event_id},{peak_ms},{kind}', resend)
        return self._event_id, peak_ms

    def stop(self):
        self.stop_event.set()
        self.join(timeout=2)

    def run(self):
        while not self.stop_event.is_set():
            try:
                conn = socket.create_connection(self.address, timeout=1)
            except OSError:
                self.stop_event.wait(0.2)
                continue
            with conn:
                self.connections += 1
                try:
                    self._serve(conn)
                except OSError:
                    pass
            self.stop_event.wait(self.reconnect_s)

    def _serve(self, conn):
        conn.sendall(f'INFO,IMU6_V1,52,8,1000\nCLASSIFIER,{self.classifier}\n'.encode())
        with self._lock:
            for line in self._unsent:
                self._send(conn, line)
            self._unsent.clear()
        next_heartbeat = time.perf_counter()
        buffer = b''
        while not self.stop_event.is_set():
            now = time.perf_counter()
            if now >= next_heartbeat:
                self._heartbeat(now)
                next_heartbeat += HEARTBEAT_S / self.rate  # every 2 s of board time, like the firmware's HAL_GetTick loop
            with self._lock:
                while self._outbox and self._outbox[0][0] <= now:
                    _, _, line, drop = heapq.heappop(self._outbox)
                    self._send(conn, line)
                    if drop:
                        self._unsent.append(line)
                        return
                due = min(self._outbox[0][0] if self._outbox else next_heartbeat, next_heartbeat, now + 0.005)
            if select.select([conn], [], [], max(0.0, due - time.perf_counter()))[0]:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                buffer += chunk
                *lines, buffer = buffer.split(b'\n')
                for line in lines:
                    self._send(conn, self._answer(line.decode('ascii', 'replace').strip()))

    def _heartbeat(self, now):
        board = self.board_ms(now)
        lines = (f'STATUS,{board},{self.mode},{sum(self.counts.values())},0,0,0',
                 f'COUNTS,{board},{self.counts["DON"]},{self.counts["KA"]},0',
                 'DIRECTION,{},{}'.format(*self.directions),
                 f'DIAG,{board},0,0,0,0,0')
        with self._lock:
            sent_s = now + self.net_rng.uniform(0, self.net_ms) / 1000
            for line in lines:
                self._push(sent_s, line)

    def _answer(self, line: str) -> str:
        fields = line.split(',')
        ident = fields[1] if len(fields) > 2 and fields[0] == 'CMD' and fields[1].isdecimal() else '0'
        if ident == '0' or fields[2] not in COMMAND_ANSWERS:
            return f'ERR,{ident},BAD_COMMAND'
        self.commands.append(','.join(fields[2:]))
        try:
            return f'ACK,{ident},' + COMMAND_ANSWERS[fields[2]](self, fields[3:])
        except (TypeError, ValueError):
            return f'ERR,{ident},BAD_COMMAND'

    def _set_mode(self, mode):
        if mode not in ('DEBUG', 'EVENT_ONLY'):
            raise ValueError(mode)
        self.mode = mode
        return f'MODE,{mode}'

    def _set_directions(self, down, left):
        signs = (int(down), int(left))
        if any(v not in (-1, 0, 1) for v in signs):
            raise ValueError(signs)
        self.directions = signs
        return 'DIRECTION,{},{}'.format(*signs)

    def _push(self, at_s, line, drop=False):
        heapq.heappush(self._outbox, (at_s, next(self._order), line, drop))

    def _send(self, conn, line):
        if line.startswith('EVENT,'):
            self.event_lines.append(line)
        conn.sendall(line.encode('ascii') + b'\n')


def main():
    parser = argparse.ArgumentParser(description='Fake SwingDetection board. Type d or k then Enter to swing DON or KA.')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8002)
    parser.add_argument('--latency', type=float, default=212, help='ms from swing peak to send')
    parser.add_argument('--jitter', type=float, default=60, help='+- ms, uniform')
    parser.add_argument('--net', type=float, default=0, help='0..ms extra delay on heartbeat lines')
    parser.add_argument('--drift', type=float, default=0, help='board clock drift, ppm')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--directions', default='0,0', help='signs the board starts with; 0,0 = forgotten after reboot')
    parser.add_argument('--every', type=float, default=0, help='also swing DON/KA alternately every N seconds')
    args = parser.parse_args()
    board = FakeBoard(args.host, args.port, latency_ms=args.latency, jitter_ms=args.jitter, net_ms=args.net,
                      drift_ppm=args.drift, seed=args.seed, directions=map(int, args.directions.split(',')))
    board.start()
    print(f'fake board -> {args.host}:{args.port}, board clock {board.board_ms(time.perf_counter())} ms')
    if args.every > 0:
        def metronome():
            for n in itertools.count():
                board.stop_event.wait(args.every)
                board.swing('DON' if n % 2 == 0 else 'KA', time.perf_counter())
        threading.Thread(target=metronome, daemon=True).start()
    try:
        for line in iter(input, None):
            kind = 'KA' if line.strip().lower().startswith('k') else 'DON'
            print(kind, *board.swing(kind, time.perf_counter()))
    except (EOFError, KeyboardInterrupt):
        pass
    board.stop()


if __name__ == '__main__':
    main()
