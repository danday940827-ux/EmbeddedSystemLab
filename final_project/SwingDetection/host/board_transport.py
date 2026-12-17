"""Shared single-board TCP transport; no GUI or game imports.

Command validation, queue sizes, receive polling, wire parsing, reconnect behavior
and recording order match v1.0. Each queued BoardEvent is stamped before recorder
work or queue waiting. Multi-client routing is intentionally a later step.
"""
import os
import queue
import select
import socket
import threading

from board_events import BoardEvent, host_ms
from tcp_server import parse_message


class Receiver(threading.Thread):
    def __init__(self, host, port, events, recorder=None, *, device_id='single', hand='right', heartbeat_timeout_ms=5000, heartbeat_warning_ms=3000):
        if not isinstance(device_id, str) or not device_id:
            raise ValueError('device_id must be a nonempty stable identity')
        if hand not in ('left', 'right', 'unknown'):
            raise ValueError('hand must be left, right or unknown')
        super().__init__(daemon=True)
        if heartbeat_timeout_ms <= 0:
            raise ValueError("heartbeat timeout must be positive")
        self.heartbeat_timeout_ms = heartbeat_timeout_ms
        self.heartbeat_warning_ms = min(heartbeat_warning_ms, heartbeat_timeout_ms * 0.6)
        self.device_id, self.hand = device_id, hand
        self.host, self.port, self.events = host, port, events
        self.recorder = recorder
        self.stop_event = threading.Event()
        self.commands = queue.Queue(maxsize=16)
        self.command_lock = threading.Lock()
        self.generation = 0
        self.active = False
        self.command_id = 0

    def send_command(self, verb, mode=None):
        if verb not in ('GET_MODE', 'SET_MODE', 'GET_DIRECTION', 'SET_DIRECTION') or (verb == 'SET_MODE' and mode not in ('DEBUG', 'EVENT_ONLY')) or (verb == 'SET_DIRECTION' and (not isinstance(mode, tuple) or len(mode)!=2 or any(type(v) is not int or v not in (-1,0,1) for v in mode))):
            raise ValueError('Invalid mode command')
        with self.command_lock:
            if not self.active or self.stop_event.is_set():
                return None
            self.command_id = self.command_id % 0xFFFFFFFF + 1
            suffix = f',{mode}' if verb == 'SET_MODE' else ''
            if verb == 'SET_DIRECTION':
                suffix = f',{mode[0]},{mode[1]}'
            data = f'CMD,{self.command_id},{verb}{suffix}\n'.encode('ascii')
            try:
                self.commands.put_nowait((self.generation, data))
            except queue.Full:
                return None
            return self.command_id

    def flush_commands(self, conn):
        for _ in range(16):
            try:
                generation, data = self.commands.get_nowait()
            except queue.Empty:
                return
            if generation == self.generation:
                conn.sendall(data)

    def emit(self, kind, value=None):
        event = BoardEvent(kind, value, host_ms(), self.device_id, self.hand, self.generation)
        if self.recorder:
            self.recorder.ingest(kind, value)
        while not self.stop_event.is_set():
            try:
                self.events.put(event, timeout=0.1)
                return
            except queue.Full:
                pass

    def run(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
                # macOS and Linux hold a closed connection's port for a while, so reopening the game right away would
                # fail. Windows does not, and there SO_REUSEADDR would let two programs share the port.
                if os.name != 'nt':
                    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server.bind((self.host, self.port))
                server.listen(1)
                server.settimeout(0.25)
                self.emit('listening', f'{self.host}:{server.getsockname()[1]}')
                while not self.stop_event.is_set():
                    try:
                        conn, addr = server.accept()
                    except socket.timeout:
                        continue
                    with self.command_lock:
                        self.generation += 1
                        self.active = True
                    self.emit('connected', f'{addr[0]}:{addr[1]}')
                    with conn:
                        conn.settimeout(0.25)
                        buffer = bytearray()
                        last_heartbeat_ms = host_ms()
                        heartbeat_delayed = False
                        try:
                            while not self.stop_event.is_set():
                                if self.recorder:
                                    self.recorder.watchdog()
                                age_ms = host_ms()-last_heartbeat_ms
                                if not heartbeat_delayed and age_ms >= self.heartbeat_warning_ms:
                                    heartbeat_delayed = True
                                    self.emit("heartbeat_delayed", {"age_ms": round(age_ms)})
                                if age_ms >= self.heartbeat_timeout_ms:
                                    self.emit('heartbeat_timeout', {'timeout_ms': self.heartbeat_timeout_ms})
                                    try:
                                        conn.shutdown(socket.SHUT_RDWR)
                                    except OSError:
                                        pass
                                    break
                                self.flush_commands(conn)
                                if not select.select([conn], [], [], 0.05)[0]:
                                    continue
                                try:
                                    chunk = conn.recv(4096)
                                except socket.timeout:
                                    continue
                                if not chunk:
                                    if buffer:
                                        self.emit('invalid')
                                    break
                                buffer.extend(chunk)
                                while b'\n' in buffer:
                                    line, _, rest = buffer.partition(b'\n')
                                    buffer = bytearray(rest)
                                    try:
                                        if len(line) > 256:
                                            raise ValueError('Line too long')
                                        kind, row = parse_message(line)
                                    except (ValueError, UnicodeError):
                                        self.emit('invalid')
                                    else:
                                        if kind == 'board_status':
                                            last_heartbeat_ms = host_ms()
                                            if heartbeat_delayed:
                                                self.emit("heartbeat_recovered")
                                                heartbeat_delayed = False
                                            # Existing read-only command doubles as a board-side host lease.
                                            self.send_command('GET_MODE')
                                        self.emit(kind, row)
                                if len(buffer) > 256:
                                    raise ValueError('Unterminated line too long')
                        except (OSError, ValueError) as exc:
                            self.emit('notice', str(exc))
                    with self.command_lock:
                        self.active = False
                    self.emit('disconnected')
        except OSError as exc:
            self.emit('error', str(exc))
        finally:
            with self.command_lock:
                self.active = False
            self.emit('finished')
