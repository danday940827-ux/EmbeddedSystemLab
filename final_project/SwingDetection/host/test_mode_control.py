import queue
import socket
import time
import tkinter as tk
import unittest
from unittest.mock import Mock
from live_plot import Receiver, App
from tcp_server import parse_message


class ProtocolTests(unittest.TestCase):
    def test_ack_status_validation(self):
        self.assertEqual(parse_message(b'ACK,1,MODE,EVENT_ONLY'), ('mode_ack', (1, 'EVENT_ONLY')))
        self.assertEqual(parse_message(b'STATUS,5000,EVENT_ONLY,12,0,0,1'),
                         ('board_status', (5000, 'EVENT_ONLY', 12, 0, 0, 1)))
        self.assertEqual(parse_message(b'ERR,3,BAD_COMMAND'), ('command_error', (3, 'BAD_COMMAND')))
        for line in (b'ACK,-1,MODE,DEBUG', b'ACK,1,MODE,OTHER', b'ACK,1,MODE,DEBUG,EXTRA',
                     b'STATUS,1,DEBUG,2,0,0', b'STATUS,1,DEBUG,-1,0,0,0',
                     b'STATUS,4294967296,DEBUG,0,0,0,0', b'ERR,1,UNKNOWN'):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_message(line)

    def test_bidirectional_reconnect_and_no_stale_commands(self):
        events = queue.Queue()
        worker = Receiver('127.0.0.1', 0, events)
        worker.start()
        def wait(kind):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                k, value = events.get(timeout=3)
                if k == kind:
                    return value
            self.fail('Missing ' + kind)
        def line(conn):
            result = b''
            while not result.endswith(b'\n'):
                result += conn.recv(1024)
            return result
        try:
            port = int(wait('listening').rsplit(':', 1)[1])
            self.assertIsNone(worker.send_command('GET_MODE'))
            with socket.create_connection(('127.0.0.1', port)) as conn:
                conn.settimeout(3)
                wait('connected')
                ident = worker.send_command('SET_MODE', 'EVENT_ONLY')
                self.assertEqual(line(conn), f'CMD,{ident},SET_MODE,EVENT_ONLY\n'.encode())
                conn.sendall(f'ACK,{ident},MODE,EVENT_'.encode())
                conn.sendall(b'ONLY\nSTATUS,2000,EVENT_ONLY,2,0,0,0\nEVENT,2,1900,SWING\n')
                self.assertEqual(wait('mode_ack'), (ident, 'EVENT_ONLY'))
                self.assertEqual(wait('board_status'), (2000, 'EVENT_ONLY', 2, 0, 0, 0))
                self.assertEqual(wait('swing'), (2, 1900))
            wait('disconnected')
            self.assertIsNone(worker.send_command('GET_MODE'))
            worker.commands.put((worker.generation, b'STALE\n'))
            with socket.create_connection(('127.0.0.1', port)) as conn:
                conn.settimeout(3)
                wait('connected')
                ident = worker.send_command('GET_MODE')
                self.assertEqual(line(conn), f'CMD,{ident},GET_MODE\n'.encode())
        finally:
            worker.stop_event.set()
            worker.join(2)
            self.assertFalse(worker.is_alive())


class ModeGuiTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = App(self.root)
        self.app.worker = Mock()
        self.app.worker.is_alive.return_value = True
        self.app.worker.send_command.return_value = 7
        self.app.connected = True
        self.app.connected_at = time.monotonic()

    def tearDown(self):
        self.app.worker = None
        self.app.close()

    def test_matching_ack_only_and_no_counter_reset(self):
        a = self.app
        a.motion_count = 5
        a.confirm_mode('DEBUG')
        a.mode_choice.set('事件模式（僅事件＋狀態）')
        a.apply_mode()
        self.assertEqual(a.current_mode, 'DEBUG')
        a.events.put(('mode_ack', (6, 'EVENT_ONLY')))
        a.tick()
        self.assertEqual(a.current_mode, 'DEBUG')
        a.events.put(('mode_ack', (7, 'EVENT_ONLY')))
        a.tick()
        self.assertEqual(a.current_mode, 'EVENT_ONLY')
        self.assertEqual(a.motion_count, 5)
        self.assertIsNone(a.pending_mode)
        a.events.put(('swing', (6, 2000)))
        a.tick()
        self.assertEqual(a.motion_count, 6)

    def test_heartbeat_timeout_rejection_and_mode_resume(self):
        a = self.app
        a.confirm_mode('EVENT_ONLY')
        a.last_rx = time.monotonic() - 20
        a.events.put(('board_status', (10000, 'EVENT_ONLY', 9, 0, 0, 0)))
        a.tick()
        self.assertLess(time.monotonic() - a.last_rx, 1)
        self.assertEqual(a.board_total, 9)
        self.assertNotIn('超過', a.status.get())
        a.request_mode('DEBUG')
        a.pending_mode = (7, 'DEBUG', time.monotonic() - 6)
        a.tick()
        self.assertIn('逾時', a.mode_text.get())
        self.assertEqual(a.current_mode, 'EVENT_ONLY')
        a.query_mode()
        a.events.put(('command_error', (7, 'BAD_COMMAND')))
        a.tick()
        self.assertIsNone(a.pending_mode)
        self.assertIn('拒絕', a.mode_text.get())
        a.query_mode()
        a.events.put(('mode_ack', (7, 'DEBUG')))
        a.tick()
        self.assertEqual(a.current_mode, 'DEBUG')
        self.assertIsNone(a.samples.previous)

    def test_heartbeat_preserves_unsent_selection(self):
        a = self.app
        a.confirm_mode('DEBUG')
        a.mode_choice.set('事件模式（僅事件＋狀態）')
        a.events.put(('board_status', (2000, 'DEBUG', 0, 0, 0, 0)))
        a.tick()
        self.assertTrue(a.mode_choice.get().startswith('事件'))
        self.assertEqual(a.current_mode, 'DEBUG')

    def test_disconnect_disables_buttons(self):
        a = self.app
        a.query_mode()
        a.events.put(('disconnected', None))
        a.tick()
        self.assertFalse(a.connected)
        self.assertIsNone(a.pending_mode)
        self.assertEqual(str(a.mode_button['state']), 'disabled')
