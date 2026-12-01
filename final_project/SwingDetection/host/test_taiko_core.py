import random
import unittest
from pathlib import Path
from taiko_core import (CAL_BEAT_MS, KEY, Align, BoardHit, Calibration, Chart, ClockSync, Grade, Hit, Judge, Kind, Note,
                        board_song_ms, chart_warnings, nearest_dt, parse_tja, pick)

HERE = Path(__file__).resolve().parent


def chart_of(*notes):
    return Chart('test', 120, 0.0, None, tuple(Note(t, kind) for t, kind in notes), notes[-1][0] + 2000, (0.0,))


def key(t_ms, kind=Kind.DON):
    return Hit(t_ms, kind, 'key')


class ParseTests(unittest.TestCase):
    def test_note_and_measure_times(self):
        chart = parse_tja(
            'TITLE:Test 測試\n'
            'BPM:120\n'
            'OFFSET:-1.5\n'
            'WAVE:\n'
            '// header comment\n'
            '#START\n'
            '1020,  // measure 1\n'
            ',\n'
            '10\n'
            '20,\n'
            '2,\n'
            '#END\n', HERE)
        self.assertEqual(chart.title, 'Test 測試')
        self.assertEqual(chart.bpm, 120)
        self.assertEqual(chart.first_measure_ms, 1500)
        self.assertIsNone(chart.wave)
        self.assertEqual(chart.notes, (
            Note(1500, Kind.DON), Note(2500, Kind.KA),
            Note(5500, Kind.DON), Note(6500, Kind.KA),
            Note(7500, Kind.KA),
        ))
        self.assertEqual(chart.measure_ms, (1500, 3500, 5500, 7500))
        self.assertEqual(chart.end_ms, 11500)

    def test_wave_is_relative_to_chart_directory(self):
        chart = parse_tja('BPM:150\nWAVE:song.ogg\n#START\n1,\n#END\n', Path('/charts'))
        self.assertEqual(chart.wave, Path('/charts/song.ogg'))
        self.assertEqual(chart.notes, (Note(0, Kind.DON),))

    def test_rejects_unsupported_lines_naming_the_line(self):
        cases = {
            'COURSE:Oni\nBPM:120\n#START\n1,\n#END\n': 'line 1',
            'BPM:fast\n#START\n1,\n#END\n': 'line 1',
            'BPM:120\n#START\n#BPMCHANGE 140\n1,\n#END\n': 'line 3',
            'BPM:120\n#START\n1,\n1030,\n#END\n': 'line 4',
            'BPM:120\n#START\n1,\n10\n#END\n': 'line 5',
            'BPM:120\n#START\n1,\n#END\n1,\n': 'line 5',
        }
        for text, line in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, line):
                parse_tja(text, HERE)
        for text in ('BPM:120\n#START\n1,\n', 'BPM:120\n', '#START\n1,\n#END\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_tja(text, HERE)

    def test_chart_warnings_flags_gaps_the_board_cannot_hit(self):
        chart = parse_tja('BPM:120\n#START\n11000000,\n1010,\n#END\n', HERE)
        warnings = chart_warnings(chart)
        self.assertEqual(len(warnings), 1)
        self.assertIn('250 ms', warnings[0])
        self.assertEqual(chart_warnings(parse_tja('BPM:120\n#START\n1111,\n2222,\n#END\n', HERE)), [])

    def test_demo_chart_fits_the_board(self):
        chart = parse_tja((HERE / 'charts' / 'demo.tja').read_text(encoding='utf-8-sig'), HERE / 'charts')
        self.assertEqual(chart_warnings(chart), [])
        self.assertEqual({note.kind for note in chart.notes}, {Kind.DON, Kind.KA})
        self.assertEqual(len(chart.measure_ms), 16)


class JudgeTests(unittest.TestCase):
    def test_grade_boundaries(self):
        cases = [
            (0, Grade.GOOD), (100, Grade.GOOD), (-100, Grade.GOOD),
            (100.5, Grade.OK), (-100.5, Grade.OK), (200, Grade.OK), (-200, Grade.OK),
            (200.5, Grade.BAD), (-200.5, Grade.BAD), (250, Grade.BAD), (-250, Grade.BAD),
            (250.5, None), (-250.5, None),
        ]
        for dt, grade in cases:
            with self.subTest(dt=dt):
                judge = Judge(chart_of((1000, Kind.DON)))
                result = judge.hit(key(1000 + dt))
                if grade is None:
                    self.assertIsNone(result)
                    self.assertEqual(judge.grades, [None])
                else:
                    self.assertEqual(result, (0, grade, dt))
                    self.assertEqual(judge.grades, [grade])

    def test_wrong_kind_is_ignored_then_missed(self):
        judge = Judge(chart_of((1000, Kind.DON)))
        self.assertIsNone(judge.hit(key(1000, Kind.KA)))
        self.assertEqual(judge.expire(1250), [])
        self.assertEqual(judge.grades, [None])
        self.assertEqual(judge.expire(1251), [0])
        self.assertEqual(judge.grades, [Grade.BAD])
        self.assertEqual(judge.expire(2000), [])
        self.assertIsNone(judge.hit(key(1000)))
        self.assertEqual(judge.counts[Grade.BAD], 1)

    def test_double_hit_judges_one_note_once(self):
        judge = Judge(chart_of((1000, Kind.DON)))
        self.assertEqual(judge.hit(key(1000)), (0, Grade.GOOD, 0))
        self.assertIsNone(judge.hit(key(1010)))
        self.assertEqual(judge.expire(5000), [])
        self.assertEqual((judge.grades, judge.score, judge.counts[Grade.GOOD]), ([Grade.GOOD], 300, 1))

        judge = Judge(chart_of((1000, Kind.DON), (1200, Kind.DON)))
        self.assertEqual(judge.hit(key(1100)), (0, Grade.GOOD, 100))
        self.assertEqual(judge.hit(key(1105)), (1, Grade.GOOD, -95))

    def test_combo_max_combo_and_score(self):
        judge = Judge(chart_of(*((t, Kind.DON) for t in (1000, 2000, 3000, 4000, 5000, 6000))))
        for t in (1000, 2150, 3000):
            judge.hit(key(t))
        self.assertEqual((judge.combo, judge.max_combo), (3, 3))
        self.assertEqual(judge.hit(key(4220))[1], Grade.BAD)
        self.assertEqual((judge.combo, judge.max_combo), (0, 3))
        judge.hit(key(5000))
        self.assertEqual(judge.combo, 1)
        self.assertFalse(judge.finished(6000))
        self.assertEqual(judge.expire(6251), [5])
        self.assertEqual((judge.combo, judge.max_combo), (0, 3))
        self.assertEqual(judge.score, 300 + 150 + 300 + 0 + 300 + 0)
        self.assertEqual(judge.counts, {Grade.GOOD: 3, Grade.OK: 1, Grade.BAD: 2})
        self.assertTrue(judge.finished(judge.chart.end_ms))


    def test_grace_keeps_notes_open_for_late_board_events(self):
        judge = Judge(chart_of((1000, Kind.DON), (2000, Kind.KA)))
        self.assertEqual(judge.expire(1650, grace_ms=400), [])
        self.assertEqual(judge.hit(Hit(1010, Kind.DON, 'board')), (0, Grade.GOOD, 10))
        self.assertEqual(judge.expire(2650, grace_ms=400), [])
        self.assertEqual(judge.expire(2651, grace_ms=400), [1])
        self.assertEqual(judge.grades, [Grade.GOOD, Grade.BAD])

    def test_nearest_dt_is_to_the_nearest_note_of_the_same_kind(self):
        notes = chart_of((1000, Kind.DON), (1500, Kind.KA), (2000, Kind.DON)).notes
        self.assertEqual(nearest_dt(notes, Kind.DON, 1400), 400)
        self.assertEqual(nearest_dt(notes, Kind.DON, 1600), -400)
        self.assertEqual(nearest_dt(notes, Kind.KA, 1480), -20)
        self.assertIsNone(nearest_dt(chart_of((1000, Kind.DON)).notes, Kind.KA, 1000))


class ClockSyncTests(unittest.TestCase):
    def test_to_host_follows_a_skewed_board_clock_through_jitter_and_outliers(self):
        for seed, ppm in enumerate((6000, -6000, 0)):
            with self.subTest(ppm=ppm):
                rate = 1 + ppm * 1e-6  # board ms per host ms
                rng = random.Random(seed)
                sync = ClockSync()
                worst = 0.0
                for beat in range(50):  # 100 s of heartbeats, every 2 s of board time
                    board = 7_000_000 + 2000 * beat
                    sent = 40_000 + (board - 7_000_000) / rate  # host ms when the board sent it
                    delay = rng.uniform(0, 20) + (200 if beat % 9 == 4 else 0)  # Wi-Fi jitter, now and then a stall
                    for line in range(3):  # STATUS, COUNTS and DIAG arrive together
                        sync.add(sent + delay + 0.1 * line, board)
                    if beat < 5:
                        continue  # the skew needs 10 s of samples
                    for ahead in (0, 2000):  # the newest sample, and a swing peaking just before the next heartbeat
                        worst = max(worst, abs(sync.to_host(board + ahead) - (sent + ahead / rate)))
                self.assertLess(worst, 25)

    def test_offset_is_the_least_delayed_sample_in_the_last_60_s(self):
        true_offset = 123_456.0  # host_ms - board_ms
        sync = ClockSync()
        self.assertIsNone(sync.offset())
        self.assertIsNone(sync.to_host(5000))
        sync.add(0 + true_offset + 1, 0)  # a fast sample, then 58 s of slow ones
        for k in range(1, 30):
            sync.add(2000 * k + true_offset + 50, 2000 * k)
        self.assertEqual(sync.offset(), true_offset + 1)
        sync.add(61_000 + true_offset + 50, 61_000)  # the fast sample is now over 60 s old
        self.assertEqual(sync.offset(), true_offset + 50)

    def test_board_time_going_backward_resets(self):
        sync = ClockSync()
        sync.add(10_000, 500_000)
        sync.add(12_010, 502_000)
        self.assertEqual(len(sync), 2)
        sync.add(13_000, 400)  # rebooted: the old offsets no longer apply
        self.assertEqual(len(sync), 1)
        self.assertEqual(sync.offset(), 12_600)
        sync.reset()
        self.assertIsNone(sync.offset())


class AlignmentTests(unittest.TestCase):
    def test_both_formulas_and_the_fallback(self):
        sync = ClockSync()
        sync.add(host_ms=50_000, board_ms=7_000)  # host = board + 43_000
        hit = BoardHit(Kind.DON, 1, 8_000, {Align.RECEIVE: 51_260, Align.BOARD_CLOCK: sync.to_host(8_000)})
        offsets = {Align.RECEIVE: 230, Align.BOARD_CLOCK: 4}
        origin = 49_000  # host ms of song time 0
        times = board_song_ms(hit, origin, offsets)
        self.assertEqual(times, {Align.RECEIVE: 51_260 - 49_000 - 230, Align.BOARD_CLOCK: 51_000 - 49_000 - 4})
        self.assertEqual(pick(times, Align.RECEIVE), (2030, Align.RECEIVE))
        self.assertEqual(pick(times, Align.BOARD_CLOCK), (1996, Align.BOARD_CLOCK))

        unsynced = BoardHit(Kind.DON, 1, 8_000, {Align.RECEIVE: 51_260, Align.BOARD_CLOCK: ClockSync().to_host(8_000)})
        times = board_song_ms(unsynced, origin, offsets)
        self.assertIsNone(times[Align.BOARD_CLOCK])
        self.assertEqual(pick(times, Align.BOARD_CLOCK), (2030, Align.RECEIVE))


class CalibrationTests(unittest.TestCase):
    def test_hits_land_on_their_beat_and_medians_need_six(self):
        cal = Calibration()
        beats = cal.beats_ms
        self.assertEqual(beats[0], 4 * CAL_BEAT_MS)
        self.assertEqual(len(beats), 8)
        self.assertIsNone(cal.add({KEY: 0}, 0))  # count-in
        self.assertIsNone(cal.add({KEY: beats[-1] + 400}, beats[-1] + 400))  # after the last beat
        for i, beat in enumerate(beats[:6]):
            self.assertEqual(cal.add({KEY: beat + 10 + i}, beat + 10 + i), i)
        self.assertIsNone(cal.add({KEY: beats[0]}, beats[0]))  # the beat already has a key hit
        self.assertEqual(cal.medians(), {KEY: 12.5})

        # RECEIVE arrives 330 ms late, past half a beat; the corrected time still finds the right beat.
        for i, beat in enumerate(beats[:5]):
            self.assertEqual(cal.add({Align.RECEIVE: beat + 330, Align.BOARD_CLOCK: beat + 6}, beat + 6), i)
        cal.add({Align.RECEIVE: beats[5] + 320, Align.BOARD_CLOCK: None}, beats[5] + 320 - 230)
        self.assertIsNone(cal.add({Align.RECEIVE: beats[5] + 300, Align.BOARD_CLOCK: beats[5]}, beats[5]))
        self.assertEqual(cal.hits(Align.RECEIVE), [330] * 5 + [320])
        self.assertEqual(cal.medians(), {KEY: 12.5, Align.RECEIVE: 330})


if __name__ == '__main__':
    unittest.main()
