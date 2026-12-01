import os

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'

import io
import unittest
import wave
from array import array
from pathlib import Path

import pygame
import taiko_game as game
import taiko_sound
from taiko_core import Grade, Hit

FRAME_MS = 1000 / 60
SHOTS = os.environ.get('TAIKO_SCREENSHOT_DIR')


def setUpModule():
    game.init_audio()
    pygame.init()


def tearDownModule():
    pygame.quit()


def save(surface, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pygame.image.save(surface, str(Path(SHOTS) / name))


class PlayTests(unittest.TestCase):
    def setUp(self):
        self.chart = game.read_chart(game.CHARTS / 'demo.tja')
        self.surface = pygame.Surface(game.SIZE)

    def play(self, hit_notes, shot_note=None):
        session = game.PlaySession(self.chart, game.Config())
        queue = list(enumerate(self.chart.notes)) if hit_notes else []
        shot_frame = None
        for frame in range(10 * 60 * 60):
            now = -game.LEAD_IN_MS + frame * FRAME_MS
            hits = []
            while queue and queue[0][1].t_ms <= now:
                index, note = queue.pop(0)
                hits.append(Hit(note.t_ms, note.kind, 'key'))
                if index == shot_note:
                    shot_frame = frame + 4
            session.update(now, hits)
            if frame % 6 == 0 or frame == shot_frame:
                session.draw(self.surface, now)
            if frame == shot_frame:
                save(self.surface, 'play.png')
            if session.finished:
                return session
        self.fail('play never finished')

    def test_perfect_play_is_all_good(self):
        select = game.SelectScene(game.load_entries(game.CHARTS), game.Config())
        select.frame(self.surface)
        save(self.surface, 'select.png')

        notes = len(self.chart.notes)
        judge = self.play(hit_notes=True, shot_note=notes // 2).judge
        self.assertEqual(judge.grades, [Grade.GOOD] * notes)
        self.assertEqual((judge.score, judge.max_combo), (300 * notes, notes))

        game.ResultScene(select, self.chart, judge).frame(self.surface)
        save(self.surface, 'result.png')

    def test_no_hits_misses_every_note(self):
        judge = self.play(hit_notes=False).judge
        self.assertEqual(judge.grades, [Grade.BAD] * len(self.chart.notes))
        self.assertEqual((judge.score, judge.combo, judge.max_combo), (0, 0, 0))


class SoundTests(unittest.TestCase):
    def test_hit_sounds_match_mixer_format(self):
        self.assertAlmostEqual(pygame.mixer.Sound(buffer=taiko_sound.don_pcm()).get_length(), 0.12, places=3)
        self.assertAlmostEqual(pygame.mixer.Sound(buffer=taiko_sound.ka_pcm()).get_length(), 0.06, places=3)

    def test_metronome_loads_and_clicks_on_the_chart_beats(self):
        wav = taiko_sound.metronome_wav(120, 2250, 6000)
        pygame.mixer.music.load(io.BytesIO(wav), 'wav')
        self.assertAlmostEqual(pygame.mixer.Sound(file=io.BytesIO(wav)).get_length(), 6.0, places=3)

        with wave.open(io.BytesIO(wav)) as w:
            samples = array('h', w.readframes(w.getnframes()))

        def loudness(ms):
            start = round(ms * taiko_sound.RATE / 1000)
            return max(abs(s) for s in samples[start:start + 400])

        beats = [250 + 500 * k for k in range(12)]
        self.assertTrue(all(loudness(t) > 0 for t in beats))
        self.assertTrue(all(loudness(t + 250) == 0 for t in beats[:-1]))
        self.assertEqual(loudness(0), 0)
        accents = {t for t in beats if loudness(t) > loudness(1750)}
        self.assertEqual(accents, {250, 2250, 4250})


if __name__ == '__main__':
    unittest.main()
