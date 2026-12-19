"""Wire compatibility and rejection tests; no BLE adapter needed."""
import struct
import unittest
from ble_probe import decode_packet
from serial_capture import decode_boot_line
from analyze_resets import summarize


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

    def test_boot_keeps_all_flags_without_choosing_a_false_single_cause(self):
        row=decode_packet(self.packet(4,0,a=0x1c000600,b=0xffeff8aa,c=2,d=0x102))
        self.assertEqual(row['type'],'boot')
        self.assertEqual(row['reset_flags'],['PIN','BOR','SFT'])
        self.assertEqual(row['ble_initializations'],2)
        self.assertEqual(row['firmware_version'],0x102)
        self.assertEqual(row['flash_optr'],0xffeff8aa)
        with self.assertRaises(ValueError): decode_packet(self.packet(4,1))

    def test_boot_uart_decodes_exact_csr_and_board_hand(self):
        row=decode_boot_line('BOOT_RESET,1,1,csr=0x04000600,optr=0xFFEFF8AA,PIN=1,BOR=0')
        self.assertEqual(row['hand'],'left')
        self.assertEqual(row['reset_flags'],['PIN'])
        self.assertIsNone(decode_boot_line('BLE RECOVERY host lease expired'))
        with self.assertRaises(ValueError): decode_boot_line('BOOT_RESET,1,3,csr=0,optr=0')

    def test_watchdog_software_and_brownout_flags_remain_distinct(self):
        for csr,expected in ((0x20000000,['IWDG']),(0x40000000,['WWDG']),
                             (0x10000000,['SFT']),(0x08000000,['BOR']),(0x600,[])):
            row=decode_packet(self.packet(4,0,a=csr))
            self.assertEqual(row['reset_flags'],expected)

    def test_summary_separates_planned_boots_and_repeated_ble_reports(self):
        boot=decode_packet(self.packet(4,0,a=0x04000600))
        serial=[{'kind':'boot','hand':'right','utc':'2026-12-19T06:00:01Z','wall_time':'14:00:01','boot':boot},
                {'kind':'uart','hand':'right','line':'BOOT_RESET_CLEARED,csr=0x00000600'},
                {'kind':'boot','hand':'right','utc':'2026-12-19T06:01:00Z','wall_time':'14:01:00','boot':boot}]
        performance=[{'kind':'ble_boot','device_id':'ble-right','generation':str(gen),
                      'wall_time':'14:01:01','decoded_payload':boot} for gen in (1,2)]
        actions=[{'action':'planned_flash_start','hand':'right','time':'2026-12-19T06:00:00Z'}]
        result=summarize(serial,performance,actions)
        self.assertEqual(result['uart_boot_count'],2)
        self.assertEqual(result['uart_boots'][0]['planned_action'],'planned_flash_start')
        self.assertFalse(result['uart_boots'][0]['previous_clear_observed'])
        self.assertTrue(result['uart_boots'][1]['previous_clear_observed'])
        self.assertIsNone(result['uart_boots'][1]['planned_action'])
        self.assertEqual(result['tick_restarts'],[])


if __name__ == '__main__':
    unittest.main()
