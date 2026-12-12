"""Thread-safe, manually labelled six-axis trials; never gate data on SWING."""
import csv
import json
import statistics
import threading
import time
import uuid
from sensor_config import DEFAULT_CONFIG, SUPPORTED_CONFIGS, accel_clip_mg
from datetime import datetime, timezone
from pathlib import Path

LABELS = ('DON', 'KA', 'OTHER', 'IDLE', 'DOWN', 'UP', 'LEFT', 'RIGHT')
FIELDS = ('seq', 'board_ms', 'relative_ms', 'ax_mg', 'ay_mg', 'az_mg',
          'gx_mdps', 'gy_mdps', 'gz_mdps', 'host_rx_monotonic_ns')
CONFIG = DEFAULT_CONFIG


class Recorder:
    def __init__(self, base_dir):
        self.base_dir = Path(base_dir)
        self.session = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_') + uuid.uuid4().hex[:8]
        self.folder = self.base_dir / self.session
        self.lock = threading.RLock()
        self.classifier = None
        self.trace_config = None
        self.direction_signs = None
        self.trace_rows = []
        self.info = None
        self.mode = None
        self.latest = None
        self.latest_rx = 0
        self.board_status = None
        self.status_rx = 0
        self.state = 'idle'
        self.number = 0
        self.rows = []
        self.meta = None
        self.last_result = None
        self.error = None
        self.results = {}

    def snapshot(self):
        with self.lock:
            return dict(state=self.state, number=self.number, samples=len(self.rows),
                        folder=str(self.folder), result=self.last_result, error=self.error,
                        fresh=time.monotonic() - self.latest_rx < 1, info=self.info, mode=self.mode,
                        trace_config=self.trace_config,
                        elapsed=self.rows[-1][2]/1000 if self.rows else 0,
                        counts={label: sum(r['label'] == label and r['quality_ok'] and not r['excluded']
                                           for r in self.results.values()) for label in LABELS})

    def begin(self, label, split='train', grip='', duration=3.0, experiment='single', expected_sequence=None, notes=''):
        with self.lock:
            if self.state in ('recording', 'save_error'):
                raise ValueError('請先完成或重試儲存上一筆')
            if label not in LABELS or split not in ('train', 'test') or not 1 <= duration <= 10:
                raise ValueError('錄製設定無效')
            if self.info not in SUPPORTED_CONFIGS or self.mode != 'DEBUG' or self.latest is None or time.monotonic() - self.latest_rx > 1:
                raise ValueError('請先確認調校模式、六軸資料與新韌體連線')
            if self.board_status:
                estimate = self.board_status[0] + int((time.monotonic() - self.status_rx)*1000)
                lag = (estimate - self.latest[1]) & 0xFFFFFFFF
                if 500 < lag < 0x80000000:
                    raise ValueError('資料仍在追趕板端時間，請等 2 秒再試')
            sequence = list(expected_sequence) if expected_sequence is not None else ([label] if label in ('DON', 'KA') else [])
            if label in ('DON', 'KA') and sequence != [label]:
                raise ValueError('單擊標籤與預期序列不符')
            if any(v not in ('DON', 'KA') for v in sequence) or len(sequence) > 8:
                raise ValueError('預期序列僅支援最多 8 次 DON／KA')
            self.folder.mkdir(parents=True, exist_ok=True)
            self.number += 1
            self.meta = dict(schema='taiko_trial_v1', session=self.session, trial=self.number,
                             label=label, split=split, hand='right', grip=grip.strip(),
                             experiment=experiment, expected_sequence=sequence, expected_hit_count=len(sequence), notes=notes.strip(),
                             trace_config=self.trace_config, classifier=self.classifier, direction_signs=self.direction_signs,
                             duration_requested_s=duration, sensor=dict(zip(
                                 ('schema', 'sample_rate_hz', 'accel_range_g', 'gyro_range_dps'), self.info)),
                             started_utc=datetime.now(timezone.utc).isoformat(),
                             boundary='First IMU received after begin; completion uses board sample time',
                             status_before=self.board_status, excluded=False)
            self.rows = []
            self.trace_rows = []
            self.previous = None
            self.flags = set()
            self.armed_at = time.monotonic()
            self.first_ms = None
            self.state = 'recording'
            self.error = None

    def ingest(self, kind, value):
        """Call before queuing GUI notifications, from the TCP receive thread."""
        with self.lock:
            if kind == 'classifier_info':
                self.classifier = value
            elif kind == 'trace_config':
                self.trace_config = value
            elif kind in ('direction_status', 'direction_ack'):
                signs = tuple(value[-2:])
                if self.state == 'recording' and self.direction_signs != signs:
                    self.finish('direction_changed')
                self.direction_signs = signs
            elif kind == 'candidate_trace' and self.state == 'recording':
                row = dict(value)
                row['host_rx_monotonic_ns'] = time.monotonic_ns()
                self.trace_rows.append(row)
            elif kind == 'sensor_info':
                if self.state == 'recording' and value != self.info:
                    self.finish('sensor_changed')
                self.info = value
            elif kind == 'mode_ack':
                self.mode = value[1]
                if self.state == 'recording' and self.mode != 'DEBUG':
                    self.finish('mode_changed')
            elif kind == 'board_status':
                self.board_status = value
                self.status_rx = time.monotonic()
                self.mode = value[1]
                if self.state == 'recording':
                    old = self.meta['status_before']
                    if self.mode != 'DEBUG':
                        self.finish('mode_changed')
                    elif old and (value[3] != old[3] or value[5] != old[5]):
                        self.flags.add('board_loss')
            elif kind in ('connected', 'disconnected', 'error'):
                if self.state == 'recording':
                    self.finish('connection_changed')
                self.info = self.mode = self.latest = self.board_status = None
                self.latest_rx = 0
                self.trace_config = self.direction_signs = self.classifier = None
            elif kind == 'invalid' and self.state == 'recording':
                self.flags.add('invalid_message')
            elif kind == 'sample' and self.state == 'recording':
                self.finish('legacy_accel_only')
            elif kind == 'imu':
                self.latest, self.latest_rx = value, time.monotonic()
                if self.state != 'recording':
                    return
                seq, ms, *axes = value
                if self.first_ms is None:
                    self.first_ms = ms
                relative = (ms - self.first_ms) & 0xFFFFFFFF
                if self.previous:
                    old_seq, old_ms = self.previous
                    delta = (ms - old_ms) & 0xFFFFFFFF
                    if delta > 10000:
                        self.finish('clock_reset')
                        return
                    if seq != (old_seq + 1) & 0xFFFFFFFF:
                        self.flags.add('sequence_gap')
                    if not 10 * 52 / self.info[1] <= delta <= 40 * 52 / self.info[1]:
                        self.flags.add('sample_interval')
                if max(map(abs, axes[:3])) >= accel_clip_mg(self.info):
                    self.flags.add('accel_clipping')
                if max(map(abs, axes[3:])) >= 1120000:
                    self.flags.add('gyro_clipping')
                self.previous = seq, ms
                self.rows.append((seq, ms, relative, *axes, time.monotonic_ns()))
                if relative >= self.meta['duration_requested_s'] * 1000:
                    self.finish()

    def finish(self, reason=None):
        with self.lock:
            if self.state != 'recording':
                return
            if reason:
                self.flags.add(reason)
            if len(self.rows) < self.meta['duration_requested_s'] * self.meta['sensor']['sample_rate_hz'] * 0.9:
                self.flags.add('too_few_samples')
            host_duration = time.monotonic() - self.armed_at
            if not reason and host_duration < self.meta['duration_requested_s'] * 0.7:
                self.flags.add('buffered_replay')
            self.meta.update(flags=sorted(self.flags), quality_ok=not self.flags,
                             host_capture_duration_s=host_duration,
                             sample_count=len(self.rows), status_after=self.board_status,
                             duration_actual_s=self.rows[-1][2] / 1000 if self.rows else 0,
                             finished_utc=datetime.now(timezone.utc).isoformat())
            if len(self.rows) > 1:
                intervals = [((b[1]-a[1]) & 0xFFFFFFFF) for a, b in zip(self.rows, self.rows[1:])]
                median = statistics.median(intervals)
                self.meta['median_board_interval_ms'] = median
                self.meta['observed_sample_rate_hz'] = (len(self.rows)-1)*1000/self.rows[-1][2] if self.rows[-1][2] else 0
            traces = []
            for item in self.trace_rows:
                relative = (item['board_ms'] - self.first_ms) & 0xFFFFFFFF if self.first_ms is not None else None
                if relative is not None and relative <= self.rows[-1][2]:
                    item = dict(item, relative_ms=relative)
                    traces.append(item)
            self.meta['candidate_traces'] = traces
            self.meta['diagnostics_available'] = self.trace_config is not None
            self._save()

    def _save(self):
        name = f'trial_{self.number:04d}_{self.meta["label"]}'
        csv_path = self.folder / (name + '.csv')
        meta_path = self.folder / (name + '.json')
        try:
            # Replacing this trial's own temporary files permits retry after disk errors.
            temp_csv = csv_path.with_suffix('.csv.tmp')
            with temp_csv.open('w', newline='', encoding='utf-8') as handle:
                writer = csv.writer(handle)
                writer.writerow(FIELDS)
                writer.writerows(self.rows)
            temp_csv.replace(csv_path)
            temp_meta = meta_path.with_suffix('.json.tmp')
            temp_meta.write_text(json.dumps(self.meta, ensure_ascii=False, indent=2), encoding='utf-8')
            temp_meta.replace(meta_path)
        except OSError as exc:
            self.state, self.error = 'save_error', str(exc)
            return
        self.state, self.error = 'saved', None
        self.last_result = dict(path=str(csv_path), label=self.meta['label'],
                                quality_ok=self.meta['quality_ok'], flags=self.meta['flags'],
                                excluded=self.meta['excluded'])
        self.results[self.number] = self.last_result

    def retry_save(self):
        with self.lock:
            if self.state == 'save_error':
                self._save()

    def exclude_last(self):
        with self.lock:
            if self.state != 'saved':
                raise ValueError('目前沒有可排除的已存檔試次')
            self.meta['excluded'] = True
            self._save()

    def watchdog(self):
        with self.lock:
            if self.state == 'recording' and (time.monotonic() - self.latest_rx > 1.5 or
                    time.monotonic() - self.armed_at > self.meta['duration_requested_s'] + 4):
                self.finish('stream_timeout')
