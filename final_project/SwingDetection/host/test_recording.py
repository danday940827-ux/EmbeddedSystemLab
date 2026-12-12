import csv
import json
import queue
import socket
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch
from recording import Recorder, CONFIG
from tcp_server import parse_message
from live_plot import App, Receiver


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.rec = Recorder(self.temp.name)
        self.ready()

    def tearDown(self):
        self.temp.cleanup()

    def ready(self):
        self.rec.ingest('sensor_info', ('IMU6_V1', 52, 8, 1000))
        self.rec.ingest('mode_ack', (1, 'DEBUG'))
        self.rec.ingest('imu', (0, 900, 0, 0, 1000, 0, 0, 0))

    def fill(self):
        start = self.rec.armed_at
        for i in range(157):
            with patch('recording.time.monotonic', return_value=start+i/52):
                self.rec.ingest('imu', (i+1, 1000+i*1000//52, 100, -200, 1000, 3500, -7000, 10500))

    def test_104hz_recording_quality(self):
        self.rec.ingest('sensor_info', ('IMU6_V1', 104, 8, 1000))
        self.rec.begin('DON')
        start = self.rec.armed_at
        for i in range(313):
            with patch('recording.time.monotonic', return_value=start+i/104):
                self.rec.ingest('imu', (i+1, 1000+i*1000//104, 0, 0, 1000, 0, 0, 0))
        result = self.rec.snapshot()['result']
        self.assertTrue(result['quality_ok'], result['flags'])
        meta = json.loads(Path(result['path']).with_suffix('.json').read_text())
        self.assertAlmostEqual(meta['observed_sample_rate_hz'], 104)

    def test_csv_metadata_count_and_exclusion(self):
        self.rec.begin('DON', 'train', 'right hand grip A')
        self.fill()
        s = self.rec.snapshot()
        self.assertEqual(s['state'], 'saved')
        self.assertTrue(s['result']['quality_ok'])
        self.assertEqual(s['counts']['DON'], 1)
        path = Path(s['result']['path'])
        with path.open(newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 157)
        self.assertEqual(rows[0]['relative_ms'], '0')
        self.assertEqual(rows[-1]['relative_ms'], '3000')
        self.assertEqual(rows[0]['gy_mdps'], '-7000')
        meta = json.loads(path.with_suffix('.json').read_text())
        self.assertEqual(meta['hand'], 'right')
        self.assertAlmostEqual(meta['observed_sample_rate_hz'], 52)
        self.rec.exclude_last()
        self.assertTrue(path.exists())
        self.assertEqual(self.rec.snapshot()['counts']['DON'], 0)
        self.assertTrue(json.loads(path.with_suffix('.json').read_text())['excluded'])

    def test_gap_and_clipping_are_not_silently_accepted(self):
        self.rec.begin('KA')
        self.rec.ingest('imu', (1, 1000, 0, 0, 1000, 0, 0, 0))
        self.rec.ingest('imu', (3, 1080, 7900, 0, 1000, 1140000, 0, 0))
        self.rec.finish('user_cancelled')
        flags = self.rec.snapshot()['result']['flags']
        for flag in ('sequence_gap', 'sample_interval', 'accel_clipping', 'gyro_clipping', 'user_cancelled', 'too_few_samples'):
            self.assertIn(flag, flags)
        self.assertFalse(self.rec.snapshot()['result']['quality_ok'])

    def test_disconnect_reset_mode_switch_and_timeout(self):
        for kind, value, flag in (
                ('disconnected', None, 'connection_changed'),
                ('mode_ack', (2, 'EVENT_ONLY'), 'mode_changed')):
            self.ready()
            self.rec.begin('OTHER')
            self.rec.ingest(kind, value)
            self.assertIn(flag, self.rec.snapshot()['result']['flags'])
        self.ready()
        self.rec.begin('IDLE')
        self.rec.ingest('imu', (1, 1000, 0, 0, 1000, 0, 0, 0))
        self.rec.ingest('imu', (0, 5, 0, 0, 1000, 0, 0, 0))
        self.assertIn('clock_reset', self.rec.snapshot()['result']['flags'])
        self.ready()
        self.rec.begin('IDLE')
        self.rec.latest_rx -= 2
        self.rec.watchdog()
        self.assertIn('stream_timeout', self.rec.snapshot()['result']['flags'])

    def test_wrap_and_old_status_are_valid(self):
        self.rec.ingest('board_status', (800, 'DEBUG', 0, 0, 0, 0))
        self.rec.begin('IDLE')  # heartbeat may be older than latest IMU
        for i in range(157):
            with patch('recording.time.monotonic', return_value=self.rec.armed_at+i/52):
                self.rec.ingest('imu', (i+1, (0xFFFFFF00+i*1000//52) & 0xFFFFFFFF, 0, 0, 1000, 0, 0, 0))
        self.assertTrue(self.rec.snapshot()['result']['quality_ok'])

    def test_disk_failure_retains_rows_and_retries(self):
        self.rec.begin('DON')
        with patch('recording.Path.open', side_effect=OSError('disk unavailable')):
            self.fill()
        self.assertEqual(self.rec.snapshot()['state'], 'save_error')
        self.assertEqual(len(self.rec.rows), 157)
        with self.assertRaises(ValueError):
            self.rec.begin('KA')
        self.rec.retry_save()
        self.assertEqual(self.rec.snapshot()['state'], 'saved')

    def test_analysis_outputs_and_excluded_filter(self):
        self.rec.begin('DON')
        self.fill()
        self.ready()
        self.rec.begin('KA', 'test')
        self.fill()
        self.rec.exclude_last()
        from analyze_recordings import analyze_session
        output = analyze_session(self.rec.folder)
        summary = json.loads((output/'summary.json').read_text())
        self.assertEqual(summary['included'], 1)
        self.assertEqual(summary['excluded_or_flagged'], 1)
        self.assertTrue((output/'examples.png').stat().st_size > 1000)
        with (output/'features.csv').open(newline='') as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row['label'], 'DON')
        self.assertAlmostEqual(float(row['gx_relative_rotation_deg']), 0)

    def test_wire_format_and_legacy_recording_guard(self):
        self.assertEqual(parse_message(b'INFO,IMU6_V1,52,4,1000'), ('sensor_info', ('IMU6_V1',52,4,1000)))
        self.assertEqual(parse_message(b'IMU,1,200,1,2,1000,-3500,0,7000'),
                         ('imu', (1, 200, 1, 2, 1000, -3500, 0, 7000)))
        for bad in (b'IMU,1,2,3,4,5,6,7', b'IMU,1,2,0,0,0,9999999,0,0', b'INFO,IMU6_V1,104,4,1000'):
            with self.assertRaises(ValueError):
                parse_message(bad)
        self.rec.info = None
        with self.assertRaises(ValueError):
            self.rec.begin('DON')

    def test_receiver_records_even_without_gui_draining_queue(self):
        events = queue.Queue()
        worker = Receiver('127.0.0.1', 0, events, self.rec)
        worker.start()
        def wait(kind):
            while True:
                k, value = events.get(timeout=3)
                if k == kind:
                    return value
        try:
            port = int(wait('listening').rsplit(':', 1)[1])
            with socket.create_connection(('127.0.0.1', port)) as conn:
                wait('connected')
                conn.sendall(b'INFO,IMU6_V1,52,4,1000\nACK,1,MODE,DEBUG\nIMU,0,900,0,0,1000,0,0,0\n')
                wait('imu')
                self.rec.begin('DON')
                data = ''.join(f'IMU,{i+1},{1000+i*1000//52},0,0,1000,0,0,0\n' for i in range(157)).encode()
                conn.sendall(data[:17])
                conn.sendall(data[17:])
                deadline = time.monotonic()+3
                while self.rec.snapshot()['state'] == 'recording' and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(self.rec.snapshot()['state'], 'saved')
                self.assertIn('buffered_replay', self.rec.snapshot()['result']['flags'])
                self.assertGreater(events.qsize(), 100)
        finally:
            worker.stop_event.set()
            worker.join(2)


class CollectionGuiTests(unittest.TestCase):
    def test_repeat_trials_and_keep_failed_restart_message_visible(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            app = App(root)
            app.recorder = Recorder(folder)
            app.connected = True
            app.current_mode = 'DEBUG'
            rec = app.recorder
            rec.ingest('sensor_info', CONFIG)
            rec.ingest('mode_ack', (1, 'DEBUG'))
            rec.ingest('imu', (0, 900, 0, 0, 1000, 0, 0, 0))
            try:
                app.open_collection()
                panel = app.collection_panel
                panel.grip.set('fixed right-hand grip')
                for trial in range(1, 4):
                    panel.start.invoke()
                    self.assertTrue(panel.busy)
                    self.assertEqual(float(panel.progress['value']), 0)
                    panel.deadline = time.monotonic()-1
                    panel.tick()
                    self.assertEqual(rec.snapshot()['state'], 'recording')
                    for i in range(157):
                        with patch('recording.time.monotonic', return_value=rec.armed_at+i/52):
                            rec.ingest('imu', (trial*200+i, trial*10000+i*1000//52,
                                               0, 0, 1000, 0, 0, 0))
                    panel.tick()
                    self.assertEqual(rec.snapshot()['state'], 'saved')
                    self.assertEqual(rec.snapshot()['number'], trial)
                    self.assertEqual(str(panel.start['state']), 'normal')
                    self.assertIn('錄下一筆', panel.start['text'])
                self.assertEqual(len(list(rec.folder.glob('trial_*.csv'))), 3)

                rec.latest_rx = time.monotonic()-2
                panel.start.invoke()
                for _ in range(3):
                    panel.tick()
                self.assertIn('最近 1 秒', panel.result.get())
                self.assertIn('尚未開始', panel.cue.get())
                self.assertEqual(rec.number, 3)

                rec.latest_rx = time.monotonic()
                rec.ingest('board_status', (100000, 'DEBUG', 0, 0, 0, 0))
                panel.start.invoke()
                panel.deadline = time.monotonic()-1
                panel.tick()
                panel.tick()
                self.assertIn('追趕板端時間', panel.result.get())
                self.assertIn('尚未開始', panel.cue.get())
                self.assertEqual(rec.number, 3)
            finally:
                app.close()

    def test_panel_countdown_cancel_and_six_axis_plot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            app = App(root)
            app.recorder = Recorder(folder)
            app.connected = True
            app.connected_at = time.monotonic()
            app.confirm_mode('DEBUG')
            app.recorder.ingest('sensor_info', CONFIG)
            app.recorder.ingest('mode_ack', (1, 'DEBUG'))
            app.recorder.ingest('imu', (0, 900, 0, 0, 1000, 0, 0, 0))
            try:
                app.open_collection()
                panel = app.collection_panel
                panel.grip.set('USB toward wrist, components toward palm')
                panel.begin_countdown()
                self.assertTrue(panel.busy)
                self.assertEqual(str(app.mode_button['state']), 'disabled')
                panel.deadline = time.monotonic()-1
                panel.tick()
                self.assertEqual(app.recorder.snapshot()['state'], 'recording')
                value = (1, 1000, 100, 0, 1000, 3500, -7000, 10500)
                app.recorder.ingest('imu', value)
                app.events.put(('imu', value))
                app.tick()
                self.assertEqual(app.gyro_rows[-1][1:], (3.5, -7, 10.5))
                self.assertEqual(app.samples.count, 1)
                panel.cancel_trial()
                self.assertFalse(app.recorder.snapshot()['result']['quality_ok'])
            finally:
                app.close()
