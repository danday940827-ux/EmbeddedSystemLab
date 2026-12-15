"""Transport contract tests independent of Tk and matplotlib."""
import queue
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from board_events import Align, BoardEvent, Kind
from board_transport import Receiver
from taiko_board import BoardLink


class TransportTests(unittest.TestCase):
    def test_board_link_import_never_loads_gui_dependencies(self):
        code = """
import importlib.abc, sys
class NoGUI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('live_plot', 'tkinter', 'matplotlib'):
            raise AssertionError('Unexpected GUI import: '+fullname)
sys.meta_path.insert(0, NoGUI())
import board_transport, taiko_board, taiko_game
"""
        subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).parent, check=True, capture_output=True)

    def test_timestamp_is_taken_before_recorder_and_queue_processing(self):
        events = queue.Queue()
        observed = []

        class Recorder:
            def ingest(self, kind, value):
                observed.append((kind, value))

        receiver = Receiver('127.0.0.1', 0, events, Recorder(), device_id='stick-left', hand='left')
        with patch('board_transport.host_ms', return_value=1234.5):
            receiver.emit('don', (7, 900))
        event = events.get_nowait()
        self.assertIsInstance(event, BoardEvent)
        self.assertEqual((event.received_ms, event.device_id, event.hand), (1234.5, 'stick-left', 'left'))
        self.assertEqual(observed, [('don', (7, 900))])
        self.assertEqual(tuple(event), ('don', (7, 900)))

    def test_socket_events_keep_identity_and_change_generation_on_reconnect(self):
        events = queue.Queue()
        receiver = Receiver('127.0.0.1', 0, events, device_id='stick-right', hand='right')
        receiver.start()

        def wait(kind):
            while True:
                event = events.get(timeout=3)
                self.assertIsInstance(event, BoardEvent)
                if event.kind == kind:
                    return event

        try:
            port = int(wait('listening').payload.rsplit(':', 1)[1])
            with socket.create_connection(('127.0.0.1', port)) as conn:
                first = wait('connected')
                conn.sendall(b'EVENT_SYNC,1,2,7,900,D')
                conn.sendall(b'ON\nEVENT_SYNC,1,2,8,950,KA\n')
                don, ka = wait('don'), wait('ka')
                self.assertEqual((tuple(don.payload), tuple(ka.payload)), ((7, 900), (8, 950)))
                self.assertEqual(don.payload.epoch, 2)
                self.assertLessEqual(don.received_ms, ka.received_ms)
                self.assertEqual((don.device_id, don.hand, don.generation), ('stick-right', 'right', first.generation))
            wait('disconnected')
            with socket.create_connection(('127.0.0.1', port)):
                second = wait('connected')
                self.assertEqual(second.device_id, first.device_id)
                self.assertGreater(second.generation, first.generation)
        finally:
            receiver.stop_event.set()
            receiver.join(3)
            self.assertFalse(receiver.is_alive())

    def test_device_hits_keep_receipt_time_and_do_not_collide(self):
        with tempfile.TemporaryDirectory() as folder:
            links = [BoardLink(0, Path(folder)/'none.json', device_id=device, hand=hand)
                     for device, hand in [('left-stick', 'left'), ('right-stick', 'right')]]
            hits = []
            for link in links:
                link.events.put(BoardEvent('don', (7, 900), 1234.5, link.device_id, link.hand, 1))
                with patch('taiko_board.host_ms', return_value=9999):
                    hit, = link.poll()
                self.assertEqual(hit.host_ms[Align.RECEIVE], 1234.5)
                self.assertEqual(hit.kind, Kind.DON)
                self.assertEqual((hit.device_id, hit.hand, hit.generation), (link.device_id, link.hand, 1))
                hits.append(hit)
                # Resending on a new connection is still the same strike.
                link.events.put(BoardEvent('don', (7, 900), 1300, link.device_id, link.hand, 2))
                self.assertEqual(link.poll(), [])
            self.assertNotEqual(hits[0].dedup_key, hits[1].dedup_key)
            self.assertEqual((hits[0].hand, hits[1].hand), ('left', 'right'))

    def test_game_log_preserves_source_and_original_timing_columns(self):
        import csv
        import taiko_game as game
        from board_events import BoardHit
        with tempfile.TemporaryDirectory() as folder:
            log = game.BoardLog(Path(folder), game.read_chart(game.CHARTS/'demo.tja'))
            hit = BoardHit(Kind.DON, 7, 900, {Align.RECEIVE: 1234.5, Align.BOARD_CLOCK: None}, 'left-stick', 'left', 3)
            try:
                log.write(hit, {Align.RECEIVE: 2010, Align.BOARD_CLOCK: None}, Align.RECEIVE, None)
                with log.path.open(newline='', encoding='utf-8') as file:
                    row, = list(csv.DictReader(file))
                self.assertEqual((row['device_id'], row['hand'], row['generation']), ('left-stick', 'left', '3'))
                self.assertEqual((row['recv_host_ms'], row['song_ms_receive']), ('1234.5', '2010.0'))
                self.assertEqual(row['song_ms_board_clock'], '')
            finally:
                log.close()


if __name__ == '__main__':
    unittest.main()
