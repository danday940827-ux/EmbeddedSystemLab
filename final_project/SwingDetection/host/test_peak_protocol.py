import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tcp_server import parse_message
from recording import Recorder
from analyze_diagnostics import analyze_diagnostics, reason


class PeakProtocolTests(unittest.TestCase):
    def test_single_hit_label_mismatch_cannot_be_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            rec=Recorder(folder)
            rec.ingest('sensor_info',('IMU6_V1',104,8,1000))
            rec.ingest('mode_ack',(1,'DEBUG'))
            rec.ingest('imu',(0,900,0,0,1000,0,0,0))
            with self.assertRaisesRegex(ValueError,'單擊標籤'):
                rec.begin('KA',expected_sequence=['DON'])
            self.assertEqual(rec.number,0)

    def test_gui_single_label_updates_sequence_but_preserves_double(self):
        import tkinter as tk
        from live_plot import App
        root=tk.Tk();root.withdraw();app=App(root)
        try:
            app.open_collection();panel=app.collection_panel
            panel.sequence.set('DON');panel.label.set('KA');panel.select_label()
            self.assertEqual(panel.sequence.get(),'KA')
            panel.sequence.set('DON KA');panel.label.set('OTHER');panel.select_label()
            self.assertEqual(panel.sequence.get(),'DON KA')
        finally:
            app.close()

    def test_configuration_and_reasons(self):
        kind,config=parse_message(b'PEAK_CONFIG,1,104,90000,40000,400,3,2,80,55')
        self.assertEqual(kind,'trace_config')
        self.assertEqual(config['detector'],'TAIKO_PEAK_V1')
        _,relaxed=parse_message(b'PEAK_CONFIG,1,104,90000,40000,400,1,1,80,55')
        self.assertEqual((relaxed['ratio_num'],relaxed['ratio_den']),(1,1))
        for code,name in ((1,'accepted'),(2,'opposite_lobe_stronger'),(3,'peak_lockout'),(4,'peak_timeout')):
            kind,data=parse_message(f'PEAK_TRACE,1250,1190,1200,1,{code},300000,100000'.encode())
            self.assertEqual(kind,'candidate_trace')
            self.assertEqual(reason(data),name)
            self.assertEqual(data['kind'],1 if code==1 else 3)
        self.assertEqual(parse_message(b'CLASSIFIER,TAIKO_PEAK_V1'),('classifier_info','TAIKO_PEAK_V1'))
        for bad in (b'PEAK_TRACE,1,2,3,0,1,90000,0',b'PEAK_TRACE,1,2,3,1,5,90000,0',
                    b'PEAK_CONFIG,1,104,70000,40000,400,3,2,80,55',
                    b'PEAK_CONFIG,1,104,90000,40000,400,1,0,80,55',
                    b'PEAK_CONFIG,1,104,90000,40000,400,2,1,80,55'):
            with self.assertRaises(ValueError):parse_message(bad)

    def test_recording_saves_new_settings_and_decisions(self):
        with tempfile.TemporaryDirectory() as folder:
            rec=Recorder(folder)
            for packet in (b'INFO,IMU6_V1,104,8,1000',b'CLASSIFIER,TAIKO_PEAK_V1',
                           b'PEAK_CONFIG,1,104,90000,40000,400,1,1,80,55',b'ACK,1,MODE,DEBUG'):
                rec.ingest(*parse_message(packet))
            rec.ingest('imu',(0,900,0,0,1000,0,0,0));rec.begin('DON')
            start=rec.armed_at
            for i in range(313):
                ms=1000+i*1000//104
                with patch('recording.time.monotonic',return_value=start+i/104):
                    if i==100:
                        rec.ingest(*parse_message(f'PEAK_TRACE,{ms},{ms-30},{ms-20},1,1,300000,100000'.encode()))
                    rec.ingest('imu',(i+1,ms,0,0,1000,0,0,0))
            meta=json.loads(next(rec.folder.glob('trial_*.json')).read_text(encoding='utf-8'))
            self.assertTrue(meta['quality_ok'])
            self.assertEqual(meta['classifier'],'TAIKO_PEAK_V1')
            self.assertEqual((meta['trace_config']['ratio_num'],meta['trace_config']['ratio_den']),(1,1))
            self.assertEqual(meta['candidate_traces'][0]['peak_mdps'],300000)
            self.assertTrue(analyze_diagnostics(rec.folder)[0]['exact_sequence_match'])


if __name__=='__main__':
    unittest.main()
