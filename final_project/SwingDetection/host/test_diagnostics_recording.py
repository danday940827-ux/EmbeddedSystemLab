import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analyze_diagnostics import analyze_diagnostics, reason
from recording import Recorder
from tcp_server import parse_message


def trace(ms, stage, kind=0, gyro=0, accel=0, direction=0, clip=0, gap=0):
    return parse_message(f'TRACE,{ms},{stage},1200,1402,1250,{kind},{gyro},{accel},2,1,-1,{direction},{clip},{int(bool(clip))},{gap}'.encode())


class DiagnosticRecordingTests(unittest.TestCase):
    def test_trace_rejection_reasons_and_validation(self):
        self.assertEqual(reason(trace(1402, 2, 3, 1, 2)[1]), 'classifier_conflict')
        self.assertEqual(reason(trace(1402, 2, 3, 1, 1)[1]), 'direction_rejected')
        self.assertEqual(reason(trace(1402, 2, 3)[1]), 'insufficient_classification_evidence')
        self.assertEqual(reason(trace(1402, 3, clip=1)[1]), 'sensor_clipping')
        self.assertEqual(reason(trace(1402, 3, gap=1)[1]), 'sample_gap')
        for packet in (b'TRACE,1,2', b'TRACE_CONFIG,2,104,200,0',
                       b'TRACE,1,9,1,1,1,0,0,0,0,0,0,0,0,0,0'):
            with self.assertRaises(ValueError):
                parse_message(packet)

    def test_duplicate_peak_protocol_and_reason(self):
        kind, value = parse_message(b'TRACE_CONFIG,1,104,200,0,1')
        self.assertEqual((kind, value), ('trace_config', (1,104,200,0,1)))
        packet = b'TRACE,1500,2,1300,1500,1250,3,1,1,2,1,-1,1,0,0,0,1'
        kind, value = parse_message(packet)
        self.assertEqual(kind, 'candidate_trace')
        self.assertEqual(value['duplicate_peak'], 1)
        self.assertEqual(reason(value), 'duplicate_peak_rejected')
        self.assertEqual(trace(1402,2,1,1,1,1)[1]['duplicate_peak'], 0)
        with self.assertRaises(ValueError):
            parse_message(packet[:-1]+b'2')

    def test_direction_experiment_config(self):
        self.assertEqual(parse_message(b'TRACE_CONFIG,1,104,200,0,1,0'),
                         ('trace_config', (1,104,200,0,1,0)))
        self.assertEqual(parse_message(b'TRACE_CONFIG,1,104,200,0,1,1'),
                         ('trace_config', (1,104,200,0,1,1)))
        with self.assertRaises(ValueError):
            parse_message(b'TRACE_CONFIG,1,104,200,0,1,2')

    def test_live_trace_save_and_sequence_analysis(self):
        with tempfile.TemporaryDirectory() as folder:
            rec = Recorder(folder)
            rec.ingest('sensor_info', ('IMU6_V1',104,8,1000))
            rec.ingest(*parse_message(b'TRACE_CONFIG,1,104,200,0'))
            rec.ingest('direction_status', (-1,1))
            rec.ingest('mode_ack', (1,'DEBUG'))
            rec.ingest('imu', (0,900,0,0,1000,0,0,0))
            rec.begin('OTHER', grip='fixed', experiment='D', expected_sequence=['DON','KA'], notes='slow')
            start = rec.armed_at
            for i in range(313):
                ms = 1000+i*1000//104
                with patch('recording.time.monotonic', return_value=start+i/104):
                    if i == 0:  # stale diagnostic precedes first sample; must be excluded.
                        rec.ingest(*trace(999, 1))
                    if i in (50,100):
                        rec.ingest(*trace(ms, 1))
                    if i in (72,122):
                        kind = 1 if i == 72 else 2
                        rec.ingest(*trace(ms, 2, kind, kind, kind, 1))
                    rec.ingest('imu',(i+1,ms,0,0,1000,0,0,0))
            meta = json.loads(next(rec.folder.glob('trial_*.json')).read_text(encoding='utf-8'))
            self.assertTrue(meta['quality_ok'])
            self.assertEqual(len(meta['candidate_traces']),4)
            self.assertEqual(meta['direction_signs'],[-1,1])
            result = analyze_diagnostics(rec.folder)[0]
            self.assertTrue(result['exact_sequence_match'])
            self.assertEqual(result['observed'],['DON','KA'])
            self.assertTrue((rec.folder/'analysis/candidate_traces.csv').exists())
            rec.ingest('disconnected',None)
            self.assertIsNone(rec.trace_config)

    def test_experiment_presets(self):
        import tkinter as tk
        from live_plot import App
        root = tk.Tk()
        root.withdraw()
        app = App(root)
        try:
            app.open_collection()
            panel = app.collection_panel
            for group, label, sequence in (('A 慢回手', 'DON', 'DON'),
                                           ('C 同類雙擊', 'OTHER', 'DON DON'),
                                           ('D 異類雙擊', 'OTHER', 'DON KA'),
                                           ('E 一般搬動', 'OTHER', '無擊打')):
                panel.experiment.set(group)
                panel.select_experiment()
                self.assertEqual(panel.label.get(), label)
                self.assertEqual(panel.sequence.get(), sequence)
        finally:
            app.close()

    def test_cancel_before_first_sample_saves(self):
        with tempfile.TemporaryDirectory() as folder:
            rec = Recorder(folder)
            rec.ingest('sensor_info',('IMU6_V1',104,8,1000))
            rec.ingest('mode_ack',(1,'DEBUG'))
            rec.ingest('imu',(0,900,0,0,1000,0,0,0))
            rec.begin('DON')
            rec.ingest(*trace(1000,1))
            rec.finish('user_cancelled')
            self.assertEqual(rec.state,'saved')


if __name__ == '__main__':
    unittest.main()
