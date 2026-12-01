import unittest
from pathlib import Path
from taiko_core import Chart, Grade, Hit, Judge, Kind, Note, chart_warnings, parse_tja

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


if __name__ == '__main__':
    unittest.main()
