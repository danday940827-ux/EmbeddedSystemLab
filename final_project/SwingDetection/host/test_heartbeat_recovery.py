import queue
import socket
import time
import unittest
from board_transport import Receiver


class HeartbeatTests(unittest.TestCase):
    def setUp(self):
        self.q=queue.Queue()
        self.receiver=Receiver('127.0.0.1',0,self.q,heartbeat_timeout_ms=350)
        self.receiver.start()
        self.port=int(self.wait('listening').payload.rsplit(':',1)[1])

    def tearDown(self):
        self.receiver.stop_event.set();self.receiver.join(2)
        self.assertFalse(self.receiver.is_alive())

    def wait(self,kind):
        end=time.monotonic()+2
        while time.monotonic()<end:
            event=self.q.get(timeout=2)
            if event.kind==kind:return event
        self.fail(kind)

    def test_warning_recovers_without_disconnect(self):
        with socket.create_connection(('127.0.0.1',self.port)) as conn:
            self.wait('connected')
            self.wait('heartbeat_delayed')
            self.assertTrue(self.receiver.active)
            conn.sendall(b'STATUS,100,EVENT_ONLY,0,0,0,0\n')
            self.wait('heartbeat_recovered')
            self.wait('board_status')
            self.assertTrue(self.receiver.active)

    def test_silent_peer_times_out_and_reconnects(self):
        with socket.create_connection(('127.0.0.1',self.port)) as conn:
            first=self.wait('connected')
            self.wait('heartbeat_timeout');self.wait('disconnected')
            conn.settimeout(1);self.assertEqual(conn.recv(1),b'')
        with socket.create_connection(('127.0.0.1',self.port)):
            second=self.wait('connected');self.assertGreater(second.generation,first.generation)

    def test_status_renews_lease_and_sends_readonly_reply(self):
        with socket.create_connection(('127.0.0.1',self.port)) as conn:
            self.wait('connected');conn.settimeout(1)
            for _ in range(4):
                conn.sendall(b'STATUS,100,EVENT_ONLY,0,0,0,0\n')
                self.wait('board_status')
                self.assertIn(b'GET_MODE',conn.recv(256))
                time.sleep(.12)
            self.assertTrue(self.receiver.active)

    def test_invalid_traffic_cannot_keep_dead_heartbeat_alive(self):
        with socket.create_connection(('127.0.0.1',self.port)) as conn:
            self.wait('connected')
            conn.sendall(b'garbage\nEVENT,1,100,DON\n')
            self.wait('heartbeat_timeout');self.wait('disconnected')

if __name__=='__main__':unittest.main()
