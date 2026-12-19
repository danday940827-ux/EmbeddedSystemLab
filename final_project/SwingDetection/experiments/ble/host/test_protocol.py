"""Wire compatibility and rejection tests; no BLE adapter needed."""
import struct
import unittest
from ble_probe import decode_packet


class ProtocolTests(unittest.TestCase):
    def packet(self, kind, flags=1, a=0xffffffff, b=123, c=2, d=456):
        return struct.pack('<BBBBIIII', 1, kind, 2, flags, a,b,c,d)

    def test_hit_preserves_wrap_boundary_and_peak_epoch(self):
        hit = decode_packet(self.packet(1,2))
        self.assertEqual((hit['hit'],hit['event_id'],hit['peak_ms'],hit['epoch']),
                         ('KA',0xffffffff,123,2))

    def test_heartbeat_counters_are_not_event_fields(self):
        row = decode_packet(self.packet(2,0,a=7,c=3,d=9))
        self.assertEqual((row['clock_ready'],row['queue_dropped'],row['send_failures']),(False,3,9))
        self.assertNotIn('event_id',row)

    def test_sync_snapshot_clock_is_distinct_from_receive_time(self):
        row = decode_packet(self.packet(3,a=4,b=150,c=7,d=140))
        self.assertEqual((row['token'],row['snapshot_tick_ms'],row['epoch'],row['sample_ms']),(4,150,7,140))

    def test_rejects_truncation_version_hand_type_flags(self):
        valid = self.packet(1)
        malformed = [valid[:-1],valid+b'\0', bytes([2])+valid[1:], valid[:2]+bytes([0])+valid[3:],
                     self.packet(9),self.packet(1,0),self.packet(2,2),self.packet(3,2)]
        for data in malformed:
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode_packet(data)


if __name__ == '__main__':
    unittest.main()
