import socket
import tempfile
import time
import unittest
from pathlib import Path
from board_events import BoardEvent, Align, Kind
from taiko_board import DualBoardLink

class DualBoardTests(unittest.TestCase):
    def test_independent_ids_disconnect_and_clock(self):
        link=DualBoardLink(0,0,host='127.0.0.1')
        for board in link.links:
            board.events.put(BoardEvent('connected','test',100,board.device_id,board.hand,1))
            board.events.put(BoardEvent('don',(1,500),200,board.device_id,board.hand,1))
        hits=link.poll()
        self.assertEqual({h.hand for h in hits},{'left','right'})
        self.assertEqual(len(hits),2)
        for board in link.links:
            board.events.put(BoardEvent('don',(1,500),300,board.device_id,board.hand,2))
        self.assertEqual(link.poll(),[])
        link.left.events.put(BoardEvent('disconnected',None,400,'left','left',1))
        link.right.events.put(BoardEvent('ka',(2,600),410,'right','right',1))
        self.assertEqual([h.hand for h in link.poll()],['right'])
        self.assertTrue(link.connected)
        self.assertFalse(link.left.connected)
        self.assertIsNot(link.left.sync,link.right.sync)

    def test_two_real_tcp_clients(self):
        link=DualBoardLink(0,0,host='127.0.0.1');link.start()
        clients=[]
        try:
            deadline=time.monotonic()+3
            while not all(b.address for b in link.links):
                link.poll()
                if time.monotonic()>deadline:self.fail('listeners not ready')
                time.sleep(.01)
            for board in link.links:
                port=int(board.address.rsplit(':',1)[1]);s=socket.create_connection(('127.0.0.1',port));clients.append(s)
                s.sendall(b'INFO,IMU6_V1,104,8,1000\nCLASSIFIER,TAIKO_PEAK_V1\nEVENT,1,500,DON\n')
            hits=[]
            while len(hits)<2 and time.monotonic()<deadline:
                hits+=link.poll();time.sleep(.01)
            self.assertEqual({h.hand for h in hits},{'left','right'})
            for s in clients:
                s.settimeout(1);self.assertIn(b'SET_MODE,EVENT_ONLY',s.recv(512))
        finally:
            for s in clients:s.close()
            link.stop()

    def test_ports_must_differ(self):
        with self.assertRaises(ValueError):DualBoardLink(8002,8002)



class DualGameTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch, Mock
        patcher=patch('taiko_game.hit_sounds',return_value={Kind.DON:Mock(),Kind.KA:Mock()})
        patcher.start();self.addCleanup(patcher.stop)

    def test_calibration_is_separate_and_persisted(self):
        from taiko_game import Config, save_config, load_config
        original=Config()
        left=original.calibrated({Align.RECEIVE:321,Align.BOARD_CLOCK:-20},hand='left')
        self.assertEqual(left.board_offset_ms,original.board_offset_ms)
        self.assertEqual(left.offsets_for('left')[Align.RECEIVE],321)
        right=left.calibrated({Align.RECEIVE:245})
        self.assertEqual(right.left_board_offset_ms,left.left_board_offset_ms)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json';save_config(path,right)
            self.assertEqual(load_config(path),right)
        self.assertEqual(right.uncalibrated().left_board_offset_ms,original.left_board_offset_ms)

    def test_alternating_hands_and_simultaneous_single_note(self):
        from taiko_game import PlaySession, Config
        from taiko_core import parse_tja, Hit, board_song_ms
        from board_events import BoardHit
        chart=parse_tja('TITLE:test\nBPM:120\n#START\n1200,\n#END\n',Path('.'))
        session=PlaySession(chart);config=Config(board_offset_ms=dict.fromkeys(Align,0),left_board_offset_ms=dict.fromkeys(Align,100))
        for note,hand in zip(chart.notes,('right','left')):
            delay=100 if hand=='left' else 0
            b=BoardHit(note.kind,1,500,{Align.RECEIVE:note.t_ms+delay,Align.BOARD_CLOCK:None},hand,hand)
            times=board_song_ms(b,0,config.offsets_for(hand))
            session.hit(Hit(times[Align.RECEIVE],b.kind,'board'),note.t_ms)
        self.assertEqual(session.judge.combo,2)
        late=PlaySession(parse_tja('TITLE:test\nBPM:120\n#START\n11,\n#END\n',Path('.')))
        late.hit(Hit(1000,Kind.DON,'board'),1070);late.hit(Hit(760,Kind.DON,'board'),1500)
        self.assertEqual(late.vanished,late.judge.hit_notes)
        one=PlaySession(parse_tja('TITLE:test\nBPM:120\n#START\n1000,\n#END\n',Path('.')))
        one.hit(Hit(0,Kind.DON,'board'),0);one.hit(Hit(0,Kind.DON,'board'),0)
        self.assertEqual(one.judge.combo,1)

if __name__=="__main__":unittest.main()
