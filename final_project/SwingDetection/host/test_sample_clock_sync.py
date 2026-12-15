import tempfile
import unittest
from pathlib import Path

from board_events import Align, PeakEvent
from taiko_board import BoardLink
from tcp_server import parse_message
from taiko_core import Chart, Note, Kind, Hit, Grade, Judge


class SampleClockTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.link = BoardLink(0, Path(self.folder.name)/'none.json')

    def feed(self, packet, received):
        kind, value = parse_message(packet.encode())
        self.link.events.put((kind, (received, value)))

    def warm(self):
        self.link.events.put(('connected', (50000, 'test')))
        # Sensor's nominal clock is 4% faster than HAL; network heartbeats take 3 ms.
        for tick in range(1000, 15001, 2000):
            self.feed(f'STATUS,{tick},EVENT_ONLY,0,0,0,0', 50003+tick)
            self.feed(f'SAMPLE_CLOCK,1,1,{tick},{100000+round(tick*1.04)}', 50003+tick)
        self.link.poll()

    def test_corrected_batch_can_be_judged_with_bounded_late_grace(self):
        import taiko_game as game
        self.warm()
        config = game.Config(align=Align.BOARD_CLOCK)
        instance = game.Game([], config, self.link, config_path=Path(self.folder.name)/'local.json')
        self.assertEqual(instance.grace_ms, 2000)
        chart = Chart('batch',120,0,None,tuple(Note(t,Kind.DON) for t in (15500,16000,16500)),20000,())
        judge = Judge(chart)
        # Nearly 1.3 s transport stall: notes must remain open before the batch arrives.
        self.assertEqual(judge.expire(66800-50003, instance.grace_ms), [])
        for ident, tick in enumerate((15500,16000,16500),1):
            self.feed(f'EVENT_SYNC,1,1,{ident},{100000+round(tick*1.04)},DON',66800)
        for hit in self.link.poll():
            judge.hit(Hit(hit.host_ms[Align.BOARD_CLOCK]-50003,hit.kind,'board'))
        self.assertEqual(judge.grades,[Grade.GOOD]*3)
        instance.config = game.Config(align=Align.RECEIVE)
        self.assertEqual(instance.grace_ms, 400)

    def test_two_clock_mapping_restores_batched_hits_and_spacing(self):
        self.warm()
        for ident, tick in enumerate((15500, 16000, 16500), 1):
            self.feed(f'EVENT_SYNC,1,1,{ident},{100000+round(tick*1.04)},DON', 68000)
        hits = self.link.poll()
        self.assertEqual(len(hits), 3)
        for hit, tick in zip(hits, (15500,16000,16500)):
            self.assertAlmostEqual(hit.host_ms[Align.BOARD_CLOCK], 50003+tick, delta=1)
            self.assertEqual(hit.host_ms[Align.RECEIVE], 68000)
            self.assertEqual(hit.sample_epoch, 1)
        self.assertAlmostEqual(hits[1].host_ms[Align.BOARD_CLOCK]-hits[0].host_ms[Align.BOARD_CLOCK], 500, delta=1)
        self.assertEqual(self.link.warning, '')

    def test_startup_and_fifo_epoch_change_fall_back_until_ready(self):
        self.feed('EVENT_SYNC,1,1,1,101000,DON', 52000)
        self.assertIsNone(self.link.poll()[0].host_ms[Align.BOARD_CLOCK])
        self.warm()
        self.feed('EVENT_SYNC,1,2,2,116000,KA', 67000)
        self.assertIsNone(self.link.poll()[0].host_ms[Align.BOARD_CLOCK])
        self.feed('SAMPLE_CLOCK,1,2,16000,116000', 67000)
        self.feed('EVENT_SYNC,1,2,3,116000,KA', 67000)
        self.assertIsNone(self.link.poll()[0].host_ms[Align.BOARD_CLOCK])
        # An old-epoch retry is not remapped with the new epoch's clock.
        self.feed('EVENT_SYNC,1,1,4,115000,DON', 67000)
        self.assertIsNone(self.link.poll()[0].host_ms[Align.BOARD_CLOCK])

    def test_protocol_keeps_gui_unpacking_and_validates_packets(self):
        kind, value = parse_message(b'EVENT_SYNC,1,9,42,1000,KA')
        self.assertEqual((kind, tuple(value), value.epoch), ('ka',(42,1000),9))
        self.assertIsInstance(value, PeakEvent)
        for invalid in (b'SAMPLE_CLOCK,2,1,2,3', b'SAMPLE_CLOCK,1,-1,2,3',
                        b'EVENT_SYNC,1,1,2,3,OTHER', b'EVENT_SYNC,1,1,2,3',
                        b'EVENT_SYNC,1,1,2,4294967296,DON'):
            with self.subTest(packet=invalid), self.assertRaises(ValueError):
                parse_message(invalid)


if __name__ == '__main__':
    unittest.main()
