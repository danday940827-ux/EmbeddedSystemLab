import os

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'

import taiko_testenv  # noqa: F401  (before the game imports live_plot)

import io
import json
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

import pygame
import taiko_game as game
import taiko_sound
from taiko_board import BoardLink
from taiko_core import KEY, Align, Grade, Hit

FRAME_MS = 1000 / 60
SHOTS = os.environ.get('TAIKO_SCREENSHOT_DIR')


def setUpModule():
    # One pygame session per process, never quit: the game caches fonts and sounds for its whole life.
    game.init_audio()
    pygame.init()


def save(surface, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pygame.image.save(surface, str(Path(SHOTS) / name))


def make_game(directory: Path, config=None, entries=None) -> game.Game:
    link = BoardLink(0, profile_path=directory / 'direction_settings.json', host='127.0.0.1')
    return game.Game(game.load_entries(game.CHARTS) if entries is None else entries, config or game.Config(), link,
                     config_path=directory / 'taiko_local.json', log_dir=directory / 'taiko_logs')


class TempDirTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.surface = pygame.Surface(game.SIZE)


class PlayTests(TempDirTest):
    def setUp(self):
        super().setUp()
        self.chart = game.read_chart(game.CHARTS / 'demo.tja')

    def play(self, hit_notes, shot_note=None):
        session = game.PlaySession(self.chart)
        queue = list(enumerate(self.chart.notes)) if hit_notes else []
        shot_frame = None
        for frame in range(10 * 60 * 60):
            now = -game.LEAD_IN_MS + frame * FRAME_MS
            while queue and queue[0][1].t_ms <= now:
                index, note = queue.pop(0)
                session.hit(Hit(note.t_ms, note.kind, 'key'), now)
                if index == shot_note:
                    shot_frame = frame + 4
            session.update(now)
            if frame % 6 == 0 or frame == shot_frame:
                session.draw(self.surface, now)
            if frame == shot_frame:
                save(self.surface, 'play.png')
            if session.finished:
                return session
        self.fail('play never finished')

    def test_perfect_play_is_all_good(self):
        g = make_game(self.dir)
        game.step(g, game.SelectScene(g), self.surface)
        save(self.surface, 'select.png')

        notes = len(self.chart.notes)
        judge = self.play(hit_notes=True, shot_note=notes // 2).judge
        self.assertEqual(judge.grades, [Grade.GOOD] * notes)
        self.assertEqual((judge.score, judge.max_combo), (300 * notes, notes))

        game.step(g, game.ResultScene(g, self.chart, judge), self.surface)
        save(self.surface, 'result.png')

    def test_no_hits_misses_every_note(self):
        judge = self.play(hit_notes=False).judge
        self.assertEqual(judge.grades, [Grade.BAD] * len(self.chart.notes))
        self.assertEqual((judge.score, judge.combo, judge.max_combo), (0, 0, 0))


class ConfigTests(TempDirTest):
    def test_defaults(self):
        config = game.load_config(self.dir / 'missing.json')
        self.assertEqual(config, game.Config())
        self.assertEqual((config.audio_offset_ms, config.key_offset_ms, config.align, config.board_grace_ms, config.port),
                         (0, 0, Align.BOARD_CLOCK, 400, 8002))
        self.assertEqual(config.board_offset_ms, {Align.RECEIVE: 230, Align.BOARD_CLOCK: 0})

    def test_phase_one_file_keeps_working(self):
        path = self.dir / 'taiko_local.json'
        path.write_text('{"audio_offset_ms": 35}', encoding='utf-8')
        self.assertEqual(game.load_config(path), game.Config(audio_offset_ms=35))

    def test_save_is_atomic_and_round_trips(self):
        path = self.dir / 'taiko_local.json'
        config = game.Config(12, -8, {Align.RECEIVE: 251.5, Align.BOARD_CLOCK: 9}, Align.RECEIVE, 300, 8010)
        game.save_config(path, config)
        self.assertEqual(game.load_config(path), config)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {
            'audio_offset_ms': 12, 'key_offset_ms': -8, 'board_offset_ms': {'RECEIVE': 251.5, 'BOARD_CLOCK': 9},
            'align': 'RECEIVE', 'board_grace_ms': 300, 'port': 8010})
        self.assertEqual([p.name for p in self.dir.iterdir()], ['taiko_local.json'])

    def test_bad_values_fall_back_one_key_at_a_time(self):
        path = self.dir / 'taiko_local.json'
        path.write_text(json.dumps({'align': 'SIDEWAYS', 'port': 70000, 'key_offset_ms': 12,
                                    'board_offset_ms': {'RECEIVE': 250}, 'board_grace_ms': 'long'}), encoding='utf-8')
        self.assertEqual(game.load_config(path),
                         game.Config(key_offset_ms=12, board_offset_ms={Align.RECEIVE: 250, Align.BOARD_CLOCK: 0}))
        path.write_text('{"audio_offset', encoding='utf-8')
        self.assertEqual(game.load_config(path), game.Config())

    def test_tab_toggles_and_saves_the_alignment(self):
        g = make_game(self.dir)
        select = game.SelectScene(g)
        self.assertIs(select.on_key(pygame.K_TAB), select)
        self.assertEqual(g.config.align, Align.RECEIVE)
        self.assertEqual(game.load_config(g.config_path).align, Align.RECEIVE)
        select.on_key(pygame.K_TAB)
        self.assertEqual(game.load_config(g.config_path).align, Align.BOARD_CLOCK)
        self.assertIsInstance(select.on_key(pygame.K_c), game.CalibrationScene)


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class CalibrationSceneTests(TempDirTest):
    HOST_MINUS_BOARD = -3_000_000  # the simulated board clock runs 3000 s ahead of the host clock

    def test_board_and_keys_calibrate_their_own_offsets(self):
        start = game.Config(key_offset_ms=7)
        g = make_game(self.dir, config=start, entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        link = g.link
        link.events.put(('connected', (clock() * 1000, '127.0.0.1:5000')))
        sent = clock() * 1000  # a STATUS that took 3 ms to arrive
        link.events.put(('board_status', (sent + 3, (sent - self.HOST_MINUS_BOARD, 'EVENT_ONLY', 0, 0, 0, 0))))
        frames = iter(range(10**6))

        def next_frame():
            clock.t = 1000 + next(frames) / 120  # exact at whole seconds, unlike adding 1/120 repeatedly

        while not scene.clock.playing:
            scene = game.step(g, scene, self.surface)
            next_frame()
        origin = scene.clock.origin_ms
        self.assertEqual(origin, 1_002_000)

        swing_error = [-8, 4, -2, 6, 0, -4, 2, 8]
        receive_jitter = [30, -40, 10, 55, -20, 0, 45, -50]
        actions = []  # (host ms, action)
        for i, beat in enumerate(scene.cal.beats_ms):
            peak = origin + beat + swing_error[i]
            event = ('don' if i % 2 else 'ka', (i + 1, peak - self.HOST_MINUS_BOARD))
            actions.append((peak + 240 + receive_jitter[i], event))
            if i < 5:
                actions.append((origin + beat + 18 + 2 * (i % 3), pygame.K_f))
        actions.sort(key=lambda a: a[0])

        shot_mid = False
        while not scene.done:
            frame_ms = clock() * 1000
            while actions and actions[0][0] <= frame_ms:
                at, action = actions.pop(0)
                if isinstance(action, tuple):
                    link.events.put((action[0], (at, action[1])))
                else:
                    clock.t = at / 1000
                    self.assertIs(scene.on_key(action), scene)
                    clock.t = frame_ms / 1000
            scene = game.step(g, scene, self.surface)
            if not shot_mid and frame_ms - origin > scene.cal.beats_ms[5]:
                save(self.surface, 'calibration_mid.png')
                shot_mid = True
            next_frame()
        self.assertFalse(actions)
        save(self.surface, 'calibration_result.png')

        # Raw offsets per hit, as the scene shows them.
        self.assertEqual([round(v, 6) for v in scene.cal.hits(KEY)], [18, 20, 22, 18, 20])
        self.assertEqual([round(v, 6) for v in scene.cal.hits(Align.BOARD_CLOCK)], [3 + e for e in swing_error])
        self.assertEqual([round(v, 6) for v in scene.cal.hits(Align.RECEIVE)],
                         [240 + j + e for j, e in zip(receive_jitter, swing_error)])

        self.assertIsInstance(scene.on_key(pygame.K_RETURN), game.SelectScene)
        saved = game.load_config(g.config_path)
        self.assertEqual(saved.key_offset_ms, 7)  # 5 key hits: below 6, kept
        self.assertEqual(saved.board_offset_ms, {Align.RECEIVE: 242, Align.BOARD_CLOCK: 4})
        self.assertEqual(g.config, saved)

    def test_escape_cancels_without_saving(self):
        g = make_game(self.dir, entries=[])
        scene = game.CalibrationScene(g, FakeClock())
        self.assertIsInstance(scene.on_key(pygame.K_ESCAPE), game.SelectScene)
        self.assertFalse(g.config_path.exists())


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
