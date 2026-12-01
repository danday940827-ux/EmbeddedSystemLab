import queue
import socket
import time
import tkinter as tk
import unittest
from live_plot import App, Receiver
from tcp_server import parse_message


class DonKaTests(unittest.TestCase):
    def test_typed_protocol(self):
        self.assertEqual(parse_message(b'EVENT,1,1200,DON'), ('don', (1, 1200)))
        self.assertEqual(parse_message(b'EVENT,2,2000,KA'), ('ka', (2, 2000)))
        self.assertEqual(parse_message(b'CLASSIFIER,TAIKO_GYRO_V1'), ('classifier_info', 'TAIKO_GYRO_V1'))
        self.assertEqual(parse_message(b'CLASSIFIER,TAIKO_OR_V2'), ('classifier_info', 'TAIKO_OR_V2'))
        self.assertEqual(parse_message(b'COUNTS,3000,5,6,7'), ('gesture_counts', (3000, 5, 6, 7)))
        for bad in (b'EVENT,1,2,UNKNOWN', b'EVENT,-1,2,DON', b'COUNTS,1,2,-3,4',
                    b'COUNTS,1,2,3', b'CLASSIFIER,UNKNOWN'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_message(bad)

    def test_gui_counts_retries_markers_and_legacy_separation(self):
        root = tk.Tk()
        root.withdraw()
        app = App(root)
        try:
            app.events.put(('classifier_info', 'TAIKO_GYRO_V1'))
            app.events.put(('don', (1, 1000)))
            app.events.put(('don', (1, 1000)))  # reconnect retry
            app.events.put(('ka', (2, 2000)))
            app.events.put(('swing', (3, 2100)))
            app.events.put(('motion', (4, 2200)))
            app.events.put(('board_status', (3000, 'DEBUG', 11, 1, 2, 3)))
            app.events.put(('gesture_counts', (3000, 5, 6, 7)))
            app.tick()
            self.assertEqual((app.don_count, app.ka_count, app.legacy_count), (1, 1, 1))
            self.assertEqual(app.motion_count, 3)
            self.assertEqual(len(app.motion_markers), 3)
            self.assertIn('DON 5', app.board_text.get())
            self.assertIn('KA 6', app.board_text.get())
            self.assertIn('未確定候選 7', app.board_text.get())
            self.assertIn('已啟用', app.detector_text.get())
            app.events.put(('classifier_info', 'TAIKO_OR_V2'))
            app.tick()
            self.assertIn('OR', app.detector_text.get())
            app.clear()
            self.assertEqual((app.don_count, app.ka_count), (1, 1))
            app.events.put(('don', (1, 1000)))
            app.events.put(('don', (5, 4000)))
            app.tick()
            self.assertEqual(app.don_count, 2)
        finally:
            app.close()

    def test_tcp_split_and_coalesced_typed_events(self):
        events = queue.Queue()
        worker = Receiver('127.0.0.1', 0, events)
        worker.start()
        def wait(kind):
            while True:
                actual, value = events.get(timeout=3)
                if actual == kind:
                    return value
        try:
            port = int(wait('listening').rsplit(':', 1)[1])
            with socket.create_connection(('127.0.0.1', port)) as conn:
                wait('connected')
                conn.sendall(b'CLASSIFIER,TAIKO_')
                conn.sendall(b'GYRO_V1\nEVENT,1,1000,DON\nEVENT,2,2000,KA\nCOUNTS,3000,1,1,2\n')
                self.assertEqual(wait('classifier_info'), 'TAIKO_GYRO_V1')
                self.assertEqual(wait('don'), (1, 1000))
                self.assertEqual(wait('ka'), (2, 2000))
                self.assertEqual(wait('gesture_counts'), (3000, 1, 1, 2))
        finally:
            worker.stop_event.set()
            worker.join(2)
            self.assertFalse(worker.is_alive())
