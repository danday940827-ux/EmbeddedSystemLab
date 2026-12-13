"""Single-trial collection UI, deliberately independent of SWING detection."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from recording import LABELS, CONFIG
from sensor_config import SUPPORTED_CONFIGS


class RecordingPanel:
    def __init__(self, app):
        self.app = app
        self.recorder = app.recorder
        self.window = tk.Toplevel(app.root)
        self.window.title('DON / KA 六軸資料收集')
        self.window.geometry('900x830')
        self.window.minsize(800, 760)
        frame = ttk.Frame(self.window, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='揮擊／回手／連擊診斷錄製', font=('Microsoft JhengHei', 20, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='倒數 3 秒 → 錄製 3 秒：先靜止 → 提示時完成預期序列 → 收手回位。\n不需要觸發 SWING 才能保存，靜止與收手也會完整錄下。').pack(anchor='w', pady=8)
        controls = ttk.Frame(frame)
        controls.pack(fill='x')
        self.label = tk.StringVar(value='DON')
        self.split = tk.StringVar(value='train')
        ttk.Label(controls, text='動作標籤').pack(side='left')
        self.labels = ttk.Combobox(controls, textvariable=self.label, values=LABELS, state='readonly', width=10)
        self.labels.pack(side='left', padx=6)
        self.labels.bind('<<ComboboxSelected>>', self.select_label)
        ttk.Label(controls, text='資料用途').pack(side='left')
        self.splits = ttk.Combobox(controls, textvariable=self.split, values=('train', 'test'), state='readonly', width=10)
        self.splits.pack(side='left', padx=6)
        ttk.Label(frame, text='固定右手握法：填寫板面、USB 朝向；錄同一組資料時保持一致。').pack(anchor='w', pady=(10, 2))
        self.grip = tk.StringVar()
        self.grip_entry = ttk.Entry(frame, textvariable=self.grip)
        self.grip_entry.pack(fill='x')
        self.experiment = tk.StringVar(value='單擊基準')
        self.sequence = tk.StringVar(value='依動作標籤')
        self.notes = tk.StringVar()
        settings = ttk.Frame(frame)
        settings.pack(fill='x', pady=8)
        ttk.Label(settings, text='實驗組別').pack(side='left')
        self.experiments = ttk.Combobox(settings, textvariable=self.experiment, state='readonly', width=18,
            values=('單擊基準', 'A 慢回手', 'B 快回手', 'C 同類雙擊', 'D 異類雙擊', 'E 一般搬動', '靜止'))
        self.experiments.pack(side='left', padx=6)
        self.experiments.bind('<<ComboboxSelected>>', self.select_experiment)
        ttk.Label(settings, text='預期序列').pack(side='left')
        self.sequences = ttk.Combobox(settings, textvariable=self.sequence, state='readonly', width=20,
            values=('依動作標籤', 'DON', 'KA', 'DON DON', 'KA KA', 'DON KA', 'KA DON', '無擊打'))
        self.sequences.pack(side='left', padx=6)
        ttk.Label(frame, text='備註：雙擊請填慢／中／快；單擊填回手方式。預期序列不是逐擊時間標註。').pack(anchor='w')
        self.notes_entry = ttk.Entry(frame, textvariable=self.notes)
        self.notes_entry.pack(fill='x')
        self.trace_status = tk.StringVar(value='候選診斷：等待新版韌體')
        ttk.Label(frame, textvariable=self.trace_status).pack(anchor='w', pady=4)
        self.cue = tk.StringVar(value='等待六軸連線與調校模式')
        self.cue_label = ttk.Label(frame, textvariable=self.cue, font=('Microsoft JhengHei', 24, 'bold'), wraplength=780)
        self.cue_label.pack(anchor='w', pady=20)
        self.progress = ttk.Progressbar(frame, maximum=3)
        self.progress.pack(fill='x')
        buttons = ttk.Frame(frame)
        buttons.pack(fill='x', pady=12)
        self.start = ttk.Button(buttons, text='錄一筆（Space）', command=self.begin_countdown)
        self.start.pack(side='left')
        self.cancel = ttk.Button(buttons, text='取消／中止本筆', command=self.cancel_trial)
        self.cancel.pack(side='left', padx=6)
        self.exclude = ttk.Button(buttons, text='排除上一筆（保留原檔）', command=self.exclude_last)
        self.exclude.pack(side='left')
        self.retry = ttk.Button(buttons, text='重試儲存', command=self.recorder.retry_save)
        self.retry.pack(side='left', padx=6)
        self.result = tk.StringVar(value='DON／DOWN：下揮；KA／LEFT：左揮；UP／RIGHT：反向測試；OTHER：搬動；IDLE：靜止。')
        ttk.Label(frame, textvariable=self.result, wraplength=780).pack(anchor='w')
        self.counts = tk.StringVar()
        ttk.Label(frame, textvariable=self.counts, wraplength=780).pack(anchor='w', pady=8)
        self.path = tk.StringVar(value=str(self.recorder.folder))
        ttk.Label(frame, text='每筆自動儲存 CSV＋JSON，無須另按匯出：').pack(anchor='w')
        ttk.Entry(frame, textvariable=self.path, state='readonly').pack(fill='x', pady=4)
        self.analysis_button = ttk.Button(frame, text='產生分析摘要與範例圖', command=self.analyze)
        self.analysis_button.pack(anchor='w', pady=8)
        self.analysis_result = tk.StringVar()
        ttk.Label(frame, textvariable=self.analysis_result, wraplength=780).pack(anchor='w')
        ttk.Label(frame, text='格式通過不代表動作正確。次數不符預期或握法改變時，請排除後重錄；雙擊依預期序列操作。', wraplength=780).pack(anchor='w')
        self.deadline = None
        self.plan = None
        self.notice = None
        self.analysis_queue = queue.Queue()
        self.analyzing = False
        self.timer = None
        self.window.bind('<space>', self.space)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.tick()

    def select_label(self, event=None):
        # A single-hit label change must not retain a previous explicit DON/KA.
        if self.sequence.get() in ('依動作標籤', 'DON', 'KA', '無擊打'):
            self.sequence.set(self.label.get() if self.label.get() in ('DON', 'KA') else '無擊打')

    def select_experiment(self, event=None):
        presets = {'A 慢回手': ('DON', 'DON'), 'B 快回手': ('DON', 'DON'),
                   'C 同類雙擊': ('OTHER', 'DON DON'), 'D 異類雙擊': ('OTHER', 'DON KA'),
                   'E 一般搬動': ('OTHER', '無擊打'), '靜止': ('IDLE', '無擊打')}
        label, sequence = presets.get(self.experiment.get(), ('DON', '依動作標籤'))
        self.label.set(label)
        self.sequence.set(sequence)

    @property
    def busy(self):
        return self.deadline is not None or self.recorder.snapshot()['state'] == 'recording'

    def space(self, event):
        if event.widget not in (self.grip_entry, self.labels, self.splits, self.notes_entry, self.experiments, self.sequences):
            self.begin_countdown()
            return 'break'

    def begin_countdown(self):
        s = self.recorder.snapshot()
        if self.app.direction_calibration.busy:
            self.show_start_error('請先完成方向校正，再開始錄製。')
            return
        if self.busy or self.analyzing:
            return
        if not self.app.connected or self.app.pending_mode or self.app.current_mode != 'DEBUG' or s['mode'] != 'DEBUG':
            self.show_start_error('請先在主視窗切換調校模式，並等待板端確認。')
            return
        if s['info'] not in SUPPORTED_CONFIGS:
            self.show_start_error('尚未收到六軸設定：請確認新韌體與連線。')
            return
        if not s['fresh']:
            self.show_start_error('最近 1 秒未收到六軸資料，請先確認主視窗曲線持續更新，再按一次。')
            return
        if s['state'] == 'save_error':
            self.show_start_error('上一筆尚未存檔，請先重試儲存。')
            return
        if not self.grip.get().strip():
            self.show_start_error('請先填寫右手握法，例如：元件面朝掌心、USB 端朝手腕。')
            return
        self.notice = None
        sequence = ([self.label.get()] if self.label.get() in ('DON', 'KA') else []) if self.sequence.get() == '依動作標籤' else ([] if self.sequence.get() == '無擊打' else self.sequence.get().split())
        if self.label.get() in ('DON', 'KA') and sequence != [self.label.get()]:
            self.show_start_error('單擊標籤與預期序列不符，請選相同的 DON／KA，或選依動作標籤。')
            return
        if len(sequence) > 1 and self.label.get() != 'OTHER':
            self.show_start_error('雙擊請將動作標籤選為 OTHER，避免混入單擊分類資料。')
            return
        if self.experiment.get() != '單擊基準' and not s['trace_config']:
            self.show_start_error('診斷實驗需要重新燒錄支援 TRACE 的韌體，並重新連線。')
            return
        self.plan = (self.label.get(), self.split.get(), self.grip.get(), 3.0,
                     self.experiment.get(), sequence, self.notes.get())
        self.deadline = time.monotonic() + 3
        self.progress['value'] = 0
        self.cue.set(f"第 {s['number'] + 1} 筆：準備 3…")
        self.cue_label.config(foreground='#2563eb')
        self.result.set(f'下一筆 {self.plan[4]}：預期 {self.plan[5] or "無擊打"}，倒數後依序完成。')
        self.start.config(state='disabled')
        self.app.update_mode_buttons()

    def show_start_error(self, message):
        # A completed recorder remains in "saved" while a new start is rejected.
        # Keep the rejection visible instead of repainting the old success at 10 Hz.
        self.notice = str(message)
        self.cue.set('尚未開始下一筆')
        self.cue_label.config(foreground='#b45309')
        self.result.set(self.notice)

    def cancel_trial(self):
        self.deadline = None
        self.notice = None
        self.recorder.finish('user_cancelled')
        self.cue.set('已中止；不完整資料標記為不可用')
        self.app.update_mode_buttons()

    def exclude_last(self):
        self.notice = None
        try:
            self.recorder.exclude_last()
        except ValueError as exc:
            self.result.set(str(exc))

    def analyze(self):
        if self.busy or self.analyzing or self.recorder.snapshot()['state'] == 'save_error':
            return
        self.analyzing = True
        self.result.set('正在產生分析，原始資料不會更動…')
        def work():
            try:
                from analyze_recordings import analyze_session
                self.analysis_queue.put(str(analyze_session(self.recorder.folder)))
            except Exception as exc:
                self.analysis_queue.put('分析失敗：' + str(exc))
        threading.Thread(target=work, daemon=True).start()

    def tick(self):
        self.recorder.watchdog()
        trace_config = self.recorder.snapshot()["trace_config"]
        if isinstance(trace_config, dict) and trace_config.get('detector') == 'TAIKO_PEAK_V1':
            ratio = trace_config['ratio_num'] / trace_config['ratio_den']
            profile = '歷史對照' if ratio == 1.5 else 'v1.0 基準'
            self.trace_status.set(f"峰值診斷 V1：已支援（正反峰比 {ratio:.1f} · {profile}）")
        else:
            self.trace_status.set("候選診斷：已支援（儲存開始／判斷／取消）" if trace_config else "候選診斷：未支援，請燒錄新版韌體")
        if self.deadline is not None:
            if not self.app.connected or self.app.current_mode != 'DEBUG':
                self.cancel_trial()
            else:
                remaining = self.deadline - time.monotonic()
                self.cue.set(f'準備 {max(1, int(remaining)+1)}…')
                if remaining <= 0:
                    self.deadline = None
                    try:
                        self.recorder.begin(*self.plan)
                    except (ValueError, OSError) as exc:
                        self.show_start_error(exc)
        s = self.recorder.snapshot()
        if s['state'] == 'recording':
            elapsed = s['elapsed']
            cue = '先保持準備姿勢' if elapsed < 0.8 else ('動作一次！' if elapsed < 1.8 else '收手回位，保持靜止')
            if self.plan and len(self.plan[5]) > 1 and 0.8 <= elapsed < 1.8:
                cue = '依序做：' + ' → '.join(self.plan[5])
            elif self.plan and self.plan[0] == 'IDLE':
                cue = '持續保持靜止'
            elif self.plan and self.plan[0] == 'OTHER' and 0.8 <= elapsed < 1.8:
                cue = '做一般搬動／調整手勢'
            self.cue.set(cue)
            self.cue_label.config(foreground='#15803d')
            self.progress['value'] = elapsed
        elif s['state'] == 'save_error':
            self.cue.set('儲存失敗：資料仍保留在記憶體')
            self.result.set(s['error'])
        elif s['state'] == 'saved' and self.deadline is None:
            r = s['result']
            if self.notice is not None:
                self.show_start_error(self.notice)
            else:
                self.cue.set('已排除，請重錄' if r['excluded'] else ('已存檔，可錄下一筆' if r['quality_ok'] else '已存檔：有品質警示，請重錄'))
                self.cue_label.config(foreground='#15803d' if r['quality_ok'] and not r['excluded'] else '#b45309')
                self.result.set(f"#{s['number']} {r['label']} | {s['samples']} 筆 | 警示：{', '.join(r['flags']) or '無'}")
        enabled = 'disabled' if self.busy or self.analyzing or s['state'] == 'save_error' else 'normal'
        self.start.config(state=enabled)
        self.start.config(text='錄下一筆（Space）' if s['number'] else '錄一筆（Space）')
        self.analysis_button.config(state=enabled)
        self.exclude.config(state='normal' if s['state'] == 'saved' and not self.busy and not self.analyzing else 'disabled')
        self.retry.config(state='normal' if s['state'] == 'save_error' else 'disabled')
        self.labels.config(state='disabled' if self.busy else 'readonly')
        self.splits.config(state='disabled' if self.busy else 'readonly')
        for widget in (self.experiments, self.sequences):
            widget.config(state='disabled' if self.busy else 'readonly')
        self.notes_entry.config(state='disabled' if self.busy else 'normal')
        self.grip_entry.config(state='disabled' if self.busy else 'normal')
        self.counts.set('本 session 格式通過且未排除：' + ' | '.join(f'{k} {v}' for k, v in s['counts'].items()))
        try:
            result = self.analysis_queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.analyzing = False
            if result.startswith('分析失敗：'):
                self.analysis_result.set(result)
            else:
                self.analysis_result.set('分析結果：' + result + '\n輸出波形與特徵，另有 diagnostic_summary.json（預期／實際序列）與 candidate_traces.csv（候選原因）。')
        self.app.update_mode_buttons()
        self.timer = self.window.after(100, self.tick)

    def close(self):
        self.cancel_trial()
        if self.recorder.snapshot()['state'] == 'save_error':
            self.result.set('請先排除儲存錯誤並重試；目前原始資料仍在記憶體。')
            return
        if self.timer:
            self.window.after_cancel(self.timer)
        self.app.collection_panel = None
        self.window.destroy()
