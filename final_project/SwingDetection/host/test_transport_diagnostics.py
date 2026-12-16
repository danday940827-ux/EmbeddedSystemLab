import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from board_events import BoardEvent
from taiko_board import BoardLink
from tcp_server import parse_message
from performance_log import PerformanceLog
from analyze_performance import summarize


class TransportDiagnosticTests(unittest.TestCase):
    def test_protocol_rejects_bad_values_and_keeps_legacy(self):
        self.assertEqual(parse_message(b'EVENT_TIMING,1,2,3,100,150,50,1,1,20'),('event_timing',(2,3,100,150,50,1,1,20)))
        self.assertEqual(parse_message(b'NET_DIAG,1,200,20,1,30,400,500,2,4')[0],'net_diag')
        self.assertEqual(parse_message(b'EVENT,3,10,DON')[0],'don')
        for line in (b'EVENT_TIMING,2,2,3,100,150,50,1,1,20',b'NET_DIAG,1,200,20,-1,30,400,500,2,4',b'EVENT_TIMING,1,2'):
            with self.assertRaises(ValueError):parse_message(line)

    def test_diagnostics_do_not_create_hits_and_map_clock(self):
        with tempfile.TemporaryDirectory() as d:
            board=BoardLink(0,profile_path=Path(d)/'none',device_id='left',hand='left')
            board.sync.add(1100,100)
            board.events.put(BoardEvent('event_timing',(2,3,100,150,50,1,1,20),1200,'left','left',1))
            self.assertEqual(board.poll(),[])
            log=PerformanceLog(d)
            with patch('performance_log.time.perf_counter',return_value=1.25):log.drain(board)
            path=log.path;log.close()
            with path.open() as f:row=next(csv.DictReader(f))
            payload=json.loads(row['payload'])
            self.assertEqual(payload['board_queue_ms'],50)
            self.assertEqual(payload['receive_minus_estimated_send_ms'],50)
            self.assertEqual(float(row['host_queue_ms']),50)
            self.assertIn('left',summarize(path)['devices'])

    def test_recovery_stage_mapping_and_summary(self):
        kind,value=parse_message(b'RECOVERY,1,3,3,100,2200,0,2')
        with tempfile.TemporaryDirectory() as d:
            board=BoardLink(0,profile_path=Path(d)/'none',device_id='left',hand='left')
            board.events.put(BoardEvent(kind,value,1200,'left','left',2))
            self.assertEqual(board.poll(),[])
            log=PerformanceLog(d);log.drain(board);path=log.path;log.close()
            metrics=summarize(path)['devices']['left']
            self.assertEqual(metrics['recovery_ap_join_ms']['max'],2200)
            self.assertEqual(metrics['recovery_ap_join_ok']['max'],0)
        for packet in (b'RECOVERY,1,3,8,100,2200,0,2',b'RECOVERY,1,3,3,100,2200,2,2'):
            with self.assertRaises(ValueError):parse_message(packet)

    def test_sparse_frame_logging(self):
        with tempfile.TemporaryDirectory() as d:
            log=PerformanceLog(d)
            with patch('performance_log.time.perf_counter',return_value=1):log.frame()
            with patch('performance_log.time.perf_counter',return_value=1.1):log.frame()
            path=log.path;log.close()
            with path.open() as f:rows=list(csv.DictReader(f))
            self.assertEqual([r['kind'] for r in rows],['frame_summary','slow_frame'])
            self.assertEqual(json.loads(rows[-1]['payload'])['frame_interval_ms'],100)

if __name__=='__main__':unittest.main()
