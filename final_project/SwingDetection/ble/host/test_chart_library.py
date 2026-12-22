from pathlib import Path
import tempfile
import unittest

from chart_library import CHARTS, load_chart


class LibraryTests(unittest.TestCase):
    def test_editable_library_has_four_playable_charts(self):
        expected = {'demo.tja':40, 'ninja2.tja':46, 'ninja2_hard.tja':105, 'ninja2_max.tja':140}
        self.assertTrue(set(expected).issubset({p.name for p in CHARTS.glob('*.tja')}))
        for name, count in expected.items():
            chart, warnings = load_chart(CHARTS / name)
            self.assertEqual(len(chart.notes), count)
            self.assertFalse(warnings)

    def check_text(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'custom.tja'
            path.write_text(text, encoding='utf-8')
            return load_chart(path)

    def test_missing_explicit_audio_is_an_error_instead_of_metronome_fallback(self):
        with self.assertRaisesRegex(ValueError, 'WAVE file not found'):
            self.check_text('TITLE:Missing audio\nBPM:120\nWAVE:missing.ogg\n#START\n1000,\n#END')

    def test_nonfinite_timing_and_empty_chart_are_rejected(self):
        for header, notes in [('BPM:inf', '1000'), ('BPM:120\nOFFSET:nan', '1000'), ('BPM:120', '0000')]:
            with self.subTest(header=header, notes=notes), self.assertRaises(ValueError):
                self.check_text(f'TITLE:Test\n{header}\n#START\n{notes},\n#END')

    def test_dense_spacing_is_reported_without_changing_the_chart(self):
        chart, warnings = self.check_text('TITLE:Dense\nBPM:240\n#START\n1111111111111111,\n#END')
        self.assertEqual(len(chart.notes), 16)
        self.assertTrue(warnings)

    def test_template_can_be_loaded_with_metronome(self):
        chart, warnings = load_chart(CHARTS.parent / 'chart_templates/practice.tja')
        self.assertIsNone(chart.wave)
        self.assertFalse(warnings)
