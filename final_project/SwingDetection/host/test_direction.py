import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch
from direction_calibration import DirectionCalibration, estimate_sign
from or_reference import replay
from tcp_server import parse_message
from live_plot import App, Receiver
import queue
import tempfile
from pathlib import Path


def trial(axis, sign, gyro=True):
    rows=[]
    for i,value in enumerate([0]*50+[sign*1500]*4+[-sign*1500]*4+[0]*99):
        a=[0,0,1000]; a[axis]+=value
        g=[2520,-3955,-875]
        if gyro and value: g[1 if axis==2 else 2]+=180000
        rows.append(dict(seq=i,board_ms=1000+i*1000//52,relative_ms=i*1000//52,
                         ax_mg=a[0],ay_mg=a[1],az_mg=a[2],gx_mdps=g[0],gy_mdps=g[1],gz_mdps=g[2]))
    return {'rows':rows}


class DirectionTests(unittest.TestCase):
    def test_gate_both_or_paths_and_uncalibrated(self):
        for axis,label in ((2,'DON'),(1,'KA')):
            for gyro in (False,True):
                with self.subTest(axis=axis,gyro=gyro):
                    events,_=replay(trial(axis,-1,gyro),directions=(-1,-1))
                    self.assertEqual([e['label'] for e in events],[label])
                    self.assertEqual(replay(trial(axis,1,gyro),directions=(-1,-1))[0],[])
                    self.assertEqual(replay(trial(axis,-1,gyro),directions=(0,0))[0],[])

    def test_initial_lobe_not_braking_peak(self):
        t=trial(2,-1,False)
        for r in t['rows'][54:58]: r['az_mg']=3500  # larger opposite braking pulse
        events,_=replay(t,directions=(-1,-1))
        self.assertEqual([e['label'] for e in events],['DON'])
        self.assertEqual(events[0]['early_sign'][2],-1)

    def test_calibration_sign_and_quality_checks(self):
        self.assertEqual(estimate_sign(trial(2,-1)['rows'],'DON'),-1)
        self.assertEqual(estimate_sign(trial(1,1)['rows'],'KA'),1)
        c=DirectionCalibration()
        c.start('DON'); c.deadline=time.monotonic()-1; c.tick()
        start=c.started
        for r in trial(2,-1)['rows']:
            with patch('direction_calibration.time.monotonic',return_value=start+r['relative_ms']/1000):
                c.ingest((r['seq'],r['board_ms'],*(r[k] for k in ('ax_mg','ay_mg','az_mg','gx_mdps','gy_mdps','gz_mdps'))))
        self.assertEqual(c.result,('DON',-1))
        self.assertEqual(c.phase,'pending')
        c.cancel(); self.assertFalse(c.busy)
        c.start('KA'); c.deadline=time.monotonic()-1; c.tick()
        c.ingest((1,1000,0,0,1000,0,0,0)); c.ingest((3,1040,0,0,1000,0,0,0))
        self.assertFalse(c.busy)
        self.assertIn('不連續',c.message)

    def test_wire_validation(self):
        self.assertEqual(parse_message(b'CLASSIFIER,TAIKO_DIRECTION_V3'),('classifier_info','TAIKO_DIRECTION_V3'))
        self.assertEqual(parse_message(b'ACK,7,DIRECTION,-1,1'),('direction_ack',(7,-1,1)))
        self.assertEqual(parse_message(b'DIRECTION,0,-1'),('direction_status',(0,-1)))
        for bad in (b'DIRECTION,2,1',b'ACK,1,DIRECTION,-1,2',b'DIRECTION,-1,1,2'):
            with self.assertRaises(ValueError): parse_message(bad)

    def test_direction_command_encoding(self):
        worker=Receiver('127.0.0.1',0,queue.Queue())
        worker.active=True
        self.assertEqual(worker.send_command('SET_DIRECTION',(-1,1)),1)
        self.assertEqual(worker.commands.get_nowait()[1],b'CMD,1,SET_DIRECTION,-1,1\n')
        self.assertEqual(worker.send_command('GET_DIRECTION'),2)
        self.assertEqual(worker.commands.get_nowait()[1],b'CMD,2,GET_DIRECTION\n')
        for value in ((2,1),(True,1),('-1',1)):
            with self.assertRaises(ValueError): worker.send_command('SET_DIRECTION',value)

    def test_gui_ack_and_disconnect(self):
        temp=tempfile.TemporaryDirectory()
        root=tk.Tk(); root.withdraw(); app=App(root,direction_profile_path=Path(temp.name)/'direction_settings.json')
        app.worker=Mock(); app.worker.is_alive.return_value=True
        app.worker.send_command.return_value=7
        app.connected=True; app.connected_at=time.monotonic(); app.current_mode='DEBUG'
        try:
            app.events.put(('classifier_info','TAIKO_DIRECTION_V3')); app.tick()
            self.assertIsNotNone(app.pending_direction)
            app.events.put(('direction_ack',(6,-1,1))); app.tick()
            self.assertFalse(app.direction_known)
            app.events.put(('direction_ack',(7,-1,1))); app.tick()
            self.assertTrue(app.direction_known)
            self.assertEqual(app.directions,(-1,1))
            self.assertEqual(str(app.down_button['state']),'normal')
            app.events.put(('disconnected',None)); app.tick()
            self.assertFalse(app.direction_known)
            self.assertEqual(str(app.down_button['state']),'disabled')
        finally:
            app.worker=None; app.close(); temp.cleanup()
