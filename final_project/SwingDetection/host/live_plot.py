"""Desktop TCP receiver and rolling acceleration plot for Lab2."""
from collections import deque
from pathlib import Path
from recording import Recorder
from recording_panel import RecordingPanel
import queue
import select
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from tcp_server import parse_message


class Samples:
    """Keep bounded history; board timestamps define the horizontal axis."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.rows = deque(maxlen=2000)
        self.previous = None
        self.elapsed = 0.0
        self.count = 0
        self.gaps = 0

    def clear_history(self):
        self.rows.clear()
        self.count = 0
        self.gaps = 0

    def add(self, row):
        seq, ms, x, y, z = row
        if self.previous is not None:
            old_seq, old_ms = self.previous
            delta = (ms - old_ms) & 0xFFFFFFFF
            if ms < old_ms or (seq == 0 and old_seq != 0xFFFFFFFF):
                self.clear()  # Board restarted: begin a new time axis.
            else:
                self.elapsed = ms / 1000.0
                if seq != ((old_seq + 1) & 0xFFFFFFFF):
                    self.gaps += 1
                    self.rows.append((self.elapsed, float('nan'), float('nan'), float('nan')))
                elif delta > 1000:
                    self.rows.append((self.elapsed, float('nan'), float('nan'), float('nan')))
        self.elapsed = ms / 1000.0
        self.previous = (seq, ms)
        self.count += 1
        self.rows.append((self.elapsed, x, y, z))
        while self.rows and self.rows[0][0] < self.elapsed - 20:
            self.rows.popleft()


class Receiver(threading.Thread):
    def __init__(self, host, port, events, recorder=None):
        super().__init__(daemon=True)
        self.host, self.port, self.events = host, port, events
        self.recorder = recorder
        self.stop_event = threading.Event()
        self.commands = queue.Queue(maxsize=16)
        self.command_lock = threading.Lock()
        self.generation = 0
        self.active = False
        self.command_id = 0

    def send_command(self, verb, mode=None):
        if verb not in ('GET_MODE', 'SET_MODE') or (verb == 'SET_MODE' and mode not in ('DEBUG', 'EVENT_ONLY')):
            raise ValueError('Invalid mode command')
        with self.command_lock:
            if not self.active or self.stop_event.is_set():
                return None
            self.command_id = self.command_id % 0xFFFFFFFF + 1
            suffix = f',{mode}' if verb == 'SET_MODE' else ''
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
        if self.recorder:
            self.recorder.ingest(kind, value)
        while not self.stop_event.is_set():
            try:
                self.events.put((kind, value), timeout=0.1)
                return
            except queue.Full:
                pass

    def run(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
                # Keep Windows' exclusive binding behavior; no SO_REUSEADDR.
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
                        try:
                            while not self.stop_event.is_set():
                                if self.recorder:
                                    self.recorder.watchdog()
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


class App:
    def __init__(self, root):
        self.root = root
        root.title('SwingDetection | 六軸監看與 DON / KA 資料收集')
        root.geometry('1150x900')
        root.minsize(900, 720)
        self.events = queue.Queue(maxsize=2000)
        self.worker = None
        self.samples = Samples()
        self.gyro_rows = deque(maxlen=2000)
        self.recorder = Recorder(Path(__file__).resolve().parent / 'recordings')
        self.collection_panel = None
        self.last_rx = None
        self.connected = False
        self.invalid = 0
        self.dirty = True
        self.motion_count = 0
        self.don_count = self.ka_count = self.legacy_count = 0
        self.board_counts = None
        self.board_drops = (0, 0, 0)
        self.motion_seen = deque(maxlen=256)
        self.motion_markers = deque(maxlen=256)
        self.marker_artists = []
        self.current_mode = None
        self.pending_mode = None
        self.board_ms = 0
        self.board_total = 0
        outer = ttk.Frame(root, padding=16)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='揮動偵測與三軸加速度', font=('Microsoft JhengHei', 20, 'bold')).pack(anchor='w')
        ttk.Label(outer, text='Wi-Fi / TCP  ·  LSM6DSL  ·  最近 20 秒  ·  單位 mg').pack(anchor='w', pady=(2, 12))
        controls = ttk.Frame(outer)
        controls.pack(fill='x')
        self.host = tk.StringVar(value='0.0.0.0')
        self.port = tk.StringVar(value='8002')
        ttk.Label(controls, text='監聽位址').pack(side='left')
        self.host_entry = ttk.Entry(controls, textvariable=self.host, width=16)
        self.host_entry.pack(side='left', padx=(6, 12))
        ttk.Label(controls, text='Port').pack(side='left')
        self.port_entry = ttk.Entry(controls, textvariable=self.port, width=7)
        self.port_entry.pack(side='left', padx=6)
        self.start_button = ttk.Button(controls, text='開始接收', command=self.start)
        self.start_button.pack(side='left', padx=6)
        self.stop_button = ttk.Button(controls, text='停止接收', command=self.stop, state='disabled')
        self.stop_button.pack(side='left')
        ttk.Button(controls, text='資料收集 DON／KA', command=self.open_collection).pack(side='left', padx=8)
        ttk.Button(controls, text='清除曲線', command=self.clear).pack(side='right')
        self.status = tk.StringVar(value='尚未開始。請先關閉舊的文字接收程式，再按「開始接收」。')
        ttk.Label(outer, textvariable=self.status, wraplength=1000).pack(anchor='w', pady=10)
        mode_controls = ttk.Frame(outer)
        mode_controls.pack(fill='x', pady=(0, 8))
        self.mode_choice = tk.StringVar(value='調校模式（曲線＋事件）')
        self.mode_select = ttk.Combobox(mode_controls, textvariable=self.mode_choice,
            values=('調校模式（曲線＋事件）', '事件模式（僅事件＋狀態）'), state='readonly', width=28)
        self.mode_select.pack(side='left')
        self.mode_button = ttk.Button(mode_controls, text='套用模式', command=self.apply_mode, state='disabled')
        self.mode_button.pack(side='left', padx=6)
        self.query_button = ttk.Button(mode_controls, text='查詢模式', command=self.query_mode, state='disabled')
        self.query_button.pack(side='left')
        self.mode_text = tk.StringVar(value='板端模式：尚未確認')
        ttk.Label(mode_controls, textvariable=self.mode_text).pack(side='left', padx=10)
        self.board_text = tk.StringVar(value='等待板端狀態')
        ttk.Label(outer, textvariable=self.board_text, wraplength=1050).pack(anchor='w')
        self.detector_text = tk.StringVar(value='等待確認咚／咖辨識韌體')
        ttk.Label(outer, textvariable=self.detector_text).pack(anchor='w')
        self.values = []
        cards = ttk.Frame(outer)
        cards.pack(fill='x')
        for axis, color in zip('XYZ', ('#2563eb', '#d97706', '#15803d')):
            box = ttk.LabelFrame(cards, text=f'{axis} 軸', padding=10)
            box.pack(side='left', fill='x', expand=True, padx=4)
            value = tk.StringVar(value='— mg')
            self.values.append(value)
            ttk.Label(box, textvariable=value, foreground=color, font=('Consolas', 22, 'bold')).pack()
        self.fig = Figure(figsize=(10, 4.4), dpi=100, layout='constrained')
        self.ax = self.fig.add_subplot(211)
        self.gyro_ax = self.fig.add_subplot(212, sharex=self.ax)
        self.gyro_ax.set_xlabel('Board uptime (s)')
        self.gyro_ax.set_ylabel('Angular rate (dps)')
        self.gyro_ax.set_ylim(-1200, 1200)
        self.gyro_ax.grid(alpha=0.25)
        self.gyro_lines = [self.gyro_ax.plot([], [], label='G'+axis, color=color, linewidth=1.4)[0]
                          for axis, color in zip('XYZ', ('#2563eb', '#d97706', '#15803d'))]
        self.gyro_ax.legend(loc='upper right', ncol=3)
        self.ax.set_xlabel('Board uptime (s)')
        self.ax.set_ylabel('Acceleration (mg)')
        self.ax.set_ylim(-4400, 4400)
        self.ax.set_xlim(0, 20)
        self.ax.grid(alpha=0.25)
        self.lines = [self.ax.plot([], [], label=axis, color=color, linewidth=1.6)[0]
                      for axis, color in zip('XYZ', ('#2563eb', '#d97706', '#15803d'))]
        self.ax.legend(loc='upper right', ncol=3)
        self.canvas = FigureCanvasTkAgg(self.fig, master=outer)
        self.canvas.get_tk_widget().pack(fill='both', expand=True, pady=10)
        self.motion_text = tk.StringVar(value='本次接收：DON 0 次 | KA 0 次 | 舊版 SWING 0 次')
        ttk.Label(outer, textvariable=self.motion_text, foreground='#9a3412',
                  font=('Microsoft JhengHei', 12, 'bold'), wraplength=1000).pack(anchor='w')
        self.motion_log = tk.Listbox(outer, height=3, font=('Consolas', 10))
        self.motion_log.pack(fill='x', pady=4)
        self.details = tk.StringVar(value='等待量測資料')
        ttk.Label(outer, textvariable=self.details).pack(anchor='w')
        ttk.Label(outer, text='0.0.0.0 代表監聽本機所有 IPv4 介面；板子的 RemoteIP 仍須指向電腦的 Wi-Fi IPv4。', wraplength=1000).pack(anchor='w', pady=(6, 0))
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.timer = root.after(100, self.tick)

    def render_board_counts(self):
        data_drop, event_drop, gaps = self.board_drops
        if self.board_counts is None:
            detail = f'板端動作累計 {self.board_total}'
        else:
            don, ka, unknown = self.board_counts
            detail = f'板端 DON {don} | KA {ka} | 未確定候選 {unknown}'
        self.board_text.set(f'{detail} | DATA 丟棄 {data_drop} | EVENT 丟棄 {event_drop} | 取樣中斷 {gaps}')

    def open_collection(self):
        if self.collection_panel is None:
            self.collection_panel = RecordingPanel(self)
        else:
            self.collection_panel.window.lift()

    def update_mode_buttons(self):
        collecting = self.collection_panel is not None and self.collection_panel.busy
        state = 'normal' if self.connected and self.pending_mode is None and not collecting else 'disabled'
        self.mode_button.config(state=state)
        self.query_button.config(state=state)

    def request_mode(self, mode=None):
        if self.collection_panel is not None and self.collection_panel.busy:
            return
        if not self.connected or not self.worker or self.pending_mode is not None:
            return
        command_id = self.worker.send_command('GET_MODE' if mode is None else 'SET_MODE', mode)
        if command_id is None:
            self.mode_text.set('指令未送出；請確認連線後重試')
            return
        self.pending_mode = (command_id, mode, time.monotonic())
        self.mode_text.set('等待板端確認…')
        self.update_mode_buttons()

    def apply_mode(self):
        self.request_mode('EVENT_ONLY' if self.mode_choice.get().startswith('事件') else 'DEBUG')

    def query_mode(self):
        self.request_mode()

    def confirm_mode(self, mode):
        previous = self.current_mode
        if previous != mode:
            self.samples.previous = None  # Intentional mode gaps are not dropped DATA.
            if mode == 'DEBUG':
                self.samples.clear_history()
                self.gyro_rows.clear()
            for label in self.values:
                label.set('— mg')
            self.dirty = True
        self.current_mode = mode
        label = '事件模式：暫停傳送三軸資料' if mode == 'EVENT_ONLY' else '調校模式：三軸曲線＋事件'
        self.mode_text.set(f'板端已確認 · {label}')
        self.mode_choice.set('事件模式（僅事件＋狀態）' if mode == 'EVENT_ONLY' else '調校模式（曲線＋事件）')
        self.update_mode_buttons()

    def clear(self):
        self.samples.clear_history()
        self.gyro_rows.clear()
        self.motion_markers.clear()
        self.last_rx = None
        self.invalid = 0
        for value in self.values:
            value.set('— mg')
        self.details.set('等待新的量測資料')
        self.dirty = True

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        try:
            port = int(self.port.get())
            if not 1 <= port <= 65535:
                raise ValueError
            socket.inet_pton(socket.AF_INET, self.host.get().strip())
        except (ValueError, OSError):
            self.status.set('請輸入有效的 IPv4 位址與 1–65535 的 Port。')
            return
        self.clear()
        self.motion_count = 0
        self.don_count = self.ka_count = self.legacy_count = 0
        self.board_counts = None
        self.board_drops = (0, 0, 0)
        self.motion_seen.clear()
        self.motion_log.delete(0, 'end')
        self.motion_text.set('本次接收：DON 0 次 | KA 0 次 | 舊版 SWING 0 次')
        self.connected = False
        self.events = queue.Queue(maxsize=2000)
        self.worker = Receiver(self.host.get().strip(), port, self.events, self.recorder)
        self.start_button.config(state='disabled')
        self.stop_button.config(state='normal')
        self.host_entry.config(state='disabled')
        self.port_entry.config(state='disabled')
        self.status.set('正在啟動接收…')
        self.worker.start()

    def stop(self):
        if self.worker:
            self.worker.stop_event.set()
        self.connected = False
        self.pending_mode = None
        self.update_mode_buttons()
        self.status.set('正在停止接收…')
        self.stop_button.config(state='disabled')

    def tick(self):
        for _ in range(1000):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind in ('sample', 'imu', 'sensor_info', 'swing', 'don', 'ka', 'classifier_info', 'gesture_counts', 'board_status', 'mode_ack', 'command_error'):
                self.last_rx = time.monotonic()
            if kind in ('sample', 'imu'):
                if self.samples.previous and value[1] < self.samples.previous[1]:
                    self.motion_markers.clear()
                    self.motion_seen.clear()
                    self.gyro_rows.clear()
                self.samples.add(value[:5])
                if kind == 'imu':
                    self.gyro_rows.append((value[1]/1000, *(v/1000 for v in value[5:])))
                    while self.gyro_rows and self.gyro_rows[0][0] < value[1]/1000 - 20:
                        self.gyro_rows.popleft()
                self.last_rx = time.monotonic()
                for label, number in zip(self.values, value[2:5]):
                    label.set(f'{number:+d} mg')
                self.status.set('接收中 · 三軸曲線使用板端時間')
                self.details.set(f'本段筆數 {self.samples.count}  |  序號 {value[0]}  |  板端 {value[1] / 1000:.3f} 秒  |  序號不連續 {self.samples.gaps} 次  |  格式錯誤 {self.invalid} 筆')
                self.dirty = True
            elif kind == 'sensor_info':
                self.board_text.set('六軸 IMU 已就緒 · 52 Hz · 加速度 ±4 g · 陀螺儀 ±1000 dps')
            elif kind in ('swing', 'don', 'ka'):
                # Same event may be retried after an uncertain TCP send.
                key = (kind, *value)
                if key not in self.motion_seen:
                    self.motion_seen.append(key)
                    self.motion_count += 1
                    if kind == 'don':
                        self.don_count += 1
                    elif kind == 'ka':
                        self.ka_count += 1
                    else:
                        self.legacy_count += 1
                    event_id, ms = value
                    self.motion_markers.append((event_id, ms / 1000.0, kind))
                    self.dirty = True
                    self.motion_text.set(f'本次接收：DON {self.don_count} 次 | KA {self.ka_count} 次 | 舊版 SWING {self.legacy_count} 次 · 最新 {kind.upper()} #{event_id}')
                    self.motion_log.insert(0, f'{time.strftime("%H:%M:%S")} received | {kind.upper()} #{event_id} | peak board time {ms / 1000:.3f} s')
                    if self.motion_log.size() > 100:
                        self.motion_log.delete(100, 'end')
            elif kind == 'classifier_info':
                self.detector_text.set('板端咚／咖辨識已啟用 · 右手固定握法：板面朝上、USB 向左')
            elif kind == 'gesture_counts':
                self.board_counts = value[1:]
                self.render_board_counts()
            elif kind == 'mode_ack':
                command_id, mode = value
                if self.pending_mode and command_id == self.pending_mode[0]:
                    self.pending_mode = None
                    self.confirm_mode(mode)
            elif kind == 'command_error':
                if self.pending_mode and value[0] == self.pending_mode[0]:
                    self.pending_mode = None
                    self.mode_text.set('板端拒絕指令；可查詢模式後重試')
                    self.update_mode_buttons()
            elif kind == 'board_status':
                ms, mode, total, data_drop, event_drop, gaps = value
                if ms < self.board_ms:
                    self.motion_seen.clear()
                    self.motion_markers.clear()
                self.board_ms, self.board_total = ms, total
                if self.pending_mode is None and self.current_mode != mode:
                    self.confirm_mode(mode)
                self.board_drops = (data_drop, event_drop, gaps)
                self.render_board_counts()
                if mode == 'EVENT_ONLY':
                    self.status.set('接收中 · 事件模式，板端持續偵測；三軸顯示暫停')
                    self.details.set(f'板端 {ms / 1000:.3f} 秒 · 最近三軸曲線保留，非即時讀值')
                self.board_ms = ms
                self.dirty = True
            elif kind == 'connected':
                self.clear()
                self.connected = True
                self.connected_at = time.monotonic()
                self.current_mode = None
                self.board_counts = None
                self.detector_text.set('等待確認咚／咖辨識韌體；若只顯示舊版 SWING，請重新燒錄')
                self.pending_mode = None
                self.mode_text.set('板端模式：尚未確認')
                self.update_mode_buttons()
                self.query_mode()
                self.status.set(f'板子已連線：{value}，等待資料…')
            elif kind == 'listening':
                self.status.set(f'等待板子連線 · {value}')
            elif kind == 'disconnected':
                self.connected = False
                self.pending_mode = None
                self.current_mode = None
                self.mode_text.set('板端模式：已斷線，等待重連查詢')
                self.detector_text.set('板端已斷線，等待確認咚／咖辨識韌體')
                self.update_mode_buttons()
                self.status.set('板子已斷線，等待重新連線；曲線保留最後讀值。')
            elif kind == 'invalid':
                self.invalid += 1
            elif kind == 'error':
                self.status.set(f'無法接收：{value}。請確認舊接收程式已關閉、位址與 Port 正確。')
            elif kind == 'notice':
                self.status.set(f'連線訊息：{value}')
        if self.pending_mode and time.monotonic() - self.pending_mode[2] > 5:
            self.pending_mode = None
            self.mode_text.set('確認逾時：結果未知，請查詢模式；舊韌體需重新燒錄')
            self.update_mode_buttons()
        if self.connected and time.monotonic() - (self.last_rx or self.connected_at) > 6:
            self.status.set('超過 6 秒未收到資料或心跳；可能是板子暫停或網路中斷。畫面保留最後讀值。')
        if self.worker and not self.worker.is_alive():
            if self.worker.stop_event.is_set():
                self.status.set('已停止接收。板子可能會重試連線。')
            self.worker = None
            self.connected = False
            self.pending_mode = None
            self.update_mode_buttons()
            self.start_button.config(state='normal')
            self.stop_button.config(state='disabled')
            self.host_entry.config(state='normal')
            self.port_entry.config(state='normal')
        if self.dirty:
            rows = list(self.samples.rows)
            for i, line in enumerate(self.lines):
                line.set_data([r[0] for r in rows], [r[i + 1] for r in rows])
            gyro = list(self.gyro_rows)
            for i, line in enumerate(self.gyro_lines):
                line.set_data([r[0] for r in gyro], [r[i+1] for r in gyro])
            for artist in self.marker_artists:
                artist.remove()
            self.marker_artists.clear()
            end = max(20, self.samples.elapsed, self.board_ms / 1000.0,
                      max((t for _, t, _ in self.motion_markers), default=0))
            for event_id, event_time, event_kind in self.motion_markers:
                if end - 20 <= event_time <= end:
                    color = {'don': '#dc2626', 'ka': '#2563eb', 'swing': '#9a3412'}[event_kind]
                    self.marker_artists.append(self.ax.axvline(
                        event_time, color=color, linestyle='--', alpha=0.7, linewidth=1))
                    self.marker_artists.append(self.ax.text(
                        event_time, 0.98, f' {event_kind.upper()} #{event_id}', transform=self.ax.get_xaxis_transform(),
                        va='top', fontsize=8, color=color))
            self.ax.set_xlim(end - 20, end)
            self.canvas.draw_idle()
            self.dirty = False
        self.timer = self.root.after(100, self.tick)

    def close(self):
        if self.collection_panel:
            self.collection_panel.close()
            if self.collection_panel is not None:
                return
        if self.worker:
            self.worker.stop_event.set()
            self.worker.join(timeout=1)
        self.root.after_cancel(self.timer)
        self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    App(window)
    window.mainloop()
