import json
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock
from direction_profile import load_profile, save_profile
from live_plot import App
from recording import Recorder
from sensor_config import DEFAULT_CONFIG
from tcp_server import parse_message


class RangeProfileTests(unittest.TestCase):
    def test_config_and_diagnostic_protocol(self):
        self.assertEqual(parse_message(b'INFO,IMU6_V1,104,8,1000'), ('sensor_info', DEFAULT_CONFIG))
        self.assertEqual(parse_message(b'INFO,IMU6_V1,52,4,1000')[1][2], 4)
        self.assertEqual(parse_message(b'DIAG,5000,2,1,1,4900,3'), ('diagnostics', (5000,2,1,1,4900,3)))
        for bad in (b'DIAG,1,2,3', b'DIAG,1,2,3,4,5,4', b'INFO,IMU6_V1,52,16,1000'):
            with self.assertRaises(ValueError): parse_message(bad)

    def test_range_aware_quality_and_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            for range_g, clipped in ((8, False), (4, True)):
                rec=Recorder(folder)
                rec.ingest('sensor_info', ('IMU6_V1',52,range_g,1000))
                rec.ingest('mode_ack',(1,'DEBUG'))
                rec.ingest('imu',(0,0,0,0,1000,0,0,0))
                rec.begin('DON')
                rec.ingest('imu',(1,20,0,0,5500,0,0,0))
                rec.finish('user_cancelled')
                self.assertEqual('accel_clipping' in rec.meta['flags'],clipped)
                self.assertEqual(rec.meta['sensor']['accel_range_g'],range_g)

    def test_profile_roundtrip_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'direction_settings.json'
            self.assertIsNone(load_profile(path))
            save_profile(path,(-1,1))
            self.assertEqual(load_profile(path),(-1,1))
            data=json.loads(path.read_text())
            data['signs']=[True,1]
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError): load_profile(path)

    def test_gui_restores_only_after_query_and_matching_ack(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'direction_settings.json'
            save_profile(path,(-1,1))
            root=tk.Tk(); root.withdraw(); app=App(root,direction_profile_path=path)
            app.worker=Mock(); app.worker.is_alive.return_value=True
            app.worker.send_command.side_effect=[10,11]
            app.connected=True; app.connected_at=time.monotonic(); app.current_mode='DEBUG'
            try:
                app.events.put(('sensor_info',DEFAULT_CONFIG))
                app.events.put(('classifier_info','TAIKO_DIRECTION_V4')); app.tick()
                self.assertEqual(app.pending_direction[0],10)
                app.events.put(('direction_ack',(10,0,0))); app.tick()
                self.assertEqual(app.pending_direction[0],11)
                self.assertEqual(app.directions,(0,0))
                app.worker.send_command.assert_called_with('SET_DIRECTION',(-1,1))
                app.events.put(('direction_ack',(9,-1,1))); app.tick()
                self.assertEqual(app.directions,(0,0))
                app.events.put(('direction_ack',(11,-1,1)))
                app.events.put(('diagnostics',(5000,3,0,1,4900,1))); app.tick()
                self.assertEqual(app.directions,(-1,1))
                self.assertIn('還原',app.direction_text.get())
                self.assertIn('4.900',app.diagnostics_text.get())
                self.assertEqual(tuple(app.ax.get_ylim()),(-8800,8800))
                self.assertEqual(load_profile(path),(-1,1))
            finally:
                app.worker=None; app.close()

    def test_live_board_settings_override_saved_file_without_reapply(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'direction_settings.json'
            save_profile(path,(-1,1))
            root=tk.Tk(); root.withdraw(); app=App(root,direction_profile_path=path)
            app.worker=Mock(); app.worker.is_alive.return_value=True; app.worker.send_command.return_value=7
            app.connected=True; app.connected_at=time.monotonic(); app.current_mode='DEBUG'
            try:
                app.events.put(('classifier_info','TAIKO_DIRECTION_V3')); app.tick()
                app.events.put(('direction_ack',(7,1,-1))); app.tick()
                self.assertEqual(load_profile(path),(1,-1))
                self.assertEqual(app.worker.send_command.call_count,1)  # query only
            finally:
                app.worker=None; app.close()
