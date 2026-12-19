import os

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'

import taiko_testenv  # noqa: F401  (before the game imports live_plot)

import dataclasses
import io
import json
import re
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest import mock

import pygame
import taiko_game as game
import taiko_sound
from direction_profile import save_profile
from taiko_board import BoardLink, host_ms
from taiko_core import CAL_BEAT_MS, CAL_HITS, Align, BoardHit, Grade, Hit, Kind, Judge, parse_tja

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
    return game.Game(game.load_entries(game.CHARTS) if entries is None else entries, config or game.Config(align=Align.BOARD_CLOCK), link,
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
                session.draw(self.surface, now, 0)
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
        self.assertEqual((judge.score, judge.max_combo), (1_000_000, notes))

        game.step(g, game.ResultScene(g, self.chart, judge, g.log_dir / '20261202-101010.csv', fallbacks=2), self.surface)
        save(self.surface, 'result.png')

    def test_no_hits_misses_every_note(self):
        judge = self.play(hit_notes=False).judge
        self.assertEqual(judge.grades, [Grade.BAD] * len(self.chart.notes))
        self.assertEqual((judge.score, judge.combo, judge.max_combo), (0, 0, 0))


class ConfigTests(TempDirTest):
    def test_implausible_receive_offset_is_ignored_without_rewriting_file(self):
        path = self.dir / 'taiko_local.json'
        original = json.dumps({'board_offset_ms': {'RECEIVE': -2182, 'BOARD_CLOCK': 184}})
        path.write_text(original, encoding='utf-8')
        config = game.load_config(path)
        self.assertEqual(config.board_offset_ms, {Align.RECEIVE: 230, Align.BOARD_CLOCK: 184})
        self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_defaults(self):
        config = game.load_config(self.dir / 'missing.json')
        self.assertEqual(config, game.Config())
        self.assertEqual((config.visual_offset_ms, config.key_offset_ms, config.align, config.board_grace_ms, config.port),
                         (0, 0, Align.RECEIVE, 400, 8002))
        self.assertEqual(config.board_offset_ms, {Align.RECEIVE: 230, Align.BOARD_CLOCK: 0})

    def test_older_files_keep_working_without_audio_offset(self):
        path = self.dir / 'taiko_local.json'
        path.write_text('{"audio_offset_ms": 35, "key_offset_ms": 4}', encoding='utf-8')
        self.assertEqual(game.load_config(path), game.Config(key_offset_ms=4))

    def test_save_is_atomic_and_round_trips(self):
        path = self.dir / 'taiko_local.json'
        config = game.Config(12, -8, {Align.RECEIVE: 251.5, Align.BOARD_CLOCK: 9}, Align.RECEIVE, 300, 8010)
        game.save_config(path, config)
        self.assertEqual(game.load_config(path), config)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {
            'visual_offset_ms': 12, 'key_offset_ms': -8, 'board_offset_ms': {'RECEIVE': 251.5, 'BOARD_CLOCK': 9},
            'align': 'RECEIVE', 'board_grace_ms': 300, 'port': 8010, 'left_port': 8003,
            'left_board_offset_ms': {'RECEIVE': 230.0, 'BOARD_CLOCK': 0.0}})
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
        self.assertIsInstance(select.on_key(pygame.K_v), game.SyncScene)


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def note_edges(surface) -> list[int]:
    """x of the left edge of every DON note on the lane's middle row, right of the drum panel."""
    don = [surface.get_at((x, game.LANE_Y)) == game.NOTE_COLOR[Kind.DON] for x in range(game.W)]
    return [x for x in range(game.PANEL_W + 1, game.W) if don[x] and not don[x - 1]]


class TimelineTest(TempDirTest):
    """Drives a scene through simulated time: keys and board events at given host times."""
    HOST_MINUS_BOARD = -3_000_000  # the simulated board clock runs 3000 s ahead of the host clock
    ORIGIN = 1_002_000  # host ms of song time 0: FakeClock starts at 1000 s, then the 2 s lead-in

    def click(self, k):
        """Host ms of metronome click k, which is also note k of the sync chart."""
        return self.ORIGIN + k * CAL_BEAT_MS

    def sync_clocks(self, g, clock):
        """The board connects and sends a STATUS that took 3 ms to arrive: BOARD_CLOCK times land 3 ms late."""
        g.link.events.put(('connected', (clock() * 1000, '127.0.0.1:5000')))
        sent = clock() * 1000
        g.link.events.put(('board_status', (sent + 3, (sent - self.HOST_MINUS_BOARD, 'EVENT_ONLY', 0, 0, 0, 0))))

    def swing(self, kind, event_id, peak_host_ms):
        """A board event's payload for a swing that peaked at that host time."""
        return kind, (event_id, peak_host_ms - self.HOST_MINUS_BOARD)

    def run_scene(self, g, clock, scene, actions, end_ms, shots=()):
        """Step scene at 120 fps until host time end_ms. actions are (host ms, key or board event), done as their
        time passes; shots are (host ms, file name) saved on the first frame at or after that time."""
        actions, shots = sorted(actions, key=lambda a: a[0]), sorted(shots)
        frame = 0
        while (frame_ms := clock() * 1000) < end_ms:
            while actions and actions[0][0] <= frame_ms:
                at, action = actions.pop(0)
                if isinstance(action, tuple):
                    g.link.events.put((action[0], (at, action[1])))
                else:
                    clock.t = at / 1000
                    scene = scene.on_key(action)
                    clock.t = frame_ms / 1000
            scene = game.step(g, scene, self.surface)
            while shots and shots[0][0] <= frame_ms:
                save(self.surface, shots.pop(0)[1])
            frame += 1
            clock.t = 1000 + frame / 120  # exact at whole seconds, unlike adding 1/120 repeatedly
        self.assertFalse(actions)
        return scene


class ResetTests(TempDirTest):
    CALIBRATED = game.Config(-14, -8.6, {Align.RECEIVE: -875.1, Align.BOARD_CLOCK: -57.1}, Align.RECEIVE, 300, 8010)

    def select(self):
        g = make_game(self.dir, config=self.CALIBRATED, entries=[])
        game.save_config(g.config_path, g.config)
        return g, game.SelectScene(g)

    def test_r_then_enter_puts_every_calibrated_value_back_and_keeps_a_backup(self):
        g, scene = self.select()
        self.assertIs(scene.on_key(pygame.K_r), scene)
        game.step(g, scene, self.surface)
        save(self.surface, 'select_reset.png')
        self.assertIs(scene.on_key(pygame.K_c), scene)  # the question is open: C does not start calibration
        self.assertIs(scene.on_key(pygame.K_RETURN), scene)

        expected = dataclasses.replace(game.Config(), align=Align.RECEIVE, board_grace_ms=300, port=8010)
        self.assertEqual(game.load_config(g.config_path), expected)
        self.assertEqual(g.config, expected)
        self.assertEqual(game.load_config(g.config_path.with_suffix('.json.bak')), self.CALIBRATED)
        self.assertIsInstance(scene.on_key(pygame.K_c), game.CalibrationScene)  # the question is closed

    def test_r_then_escape_changes_nothing(self):
        g, scene = self.select()
        scene.on_key(pygame.K_r)
        self.assertIs(scene.on_key(pygame.K_ESCAPE), scene)  # Esc closes the question, it does not quit the game
        self.assertEqual(game.load_config(g.config_path), self.CALIBRATED)
        self.assertFalse(g.config_path.with_suffix('.json.bak').exists())
        self.assertIsNone(scene.on_key(pygame.K_ESCAPE))


class CalibrationSceneTests(TimelineTest):
    def test_future_mapped_swing_has_immediate_receipt_feedback(self):
        g = make_game(self.dir, config=game.Config(board_offset_ms={Align.RECEIVE: -2182, Align.BOARD_CLOCK: 184}), entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        clock.t += 3
        hit = BoardHit(game.Kind.DON, 1, 5000,
                            {Align.RECEIVE: clock()*1000, Align.BOARD_CLOCK: clock()*1000+2370})
        scene.frame(self.surface, [hit])
        self.assertEqual(scene.hits[-1], (scene.clock.now_ms(), 'board'))
        self.assertEqual(scene.feedback[game.Kind.DON], scene.clock.now_ms())
        self.assertEqual(scene.cal_offsets[Align.RECEIVE], game.Config().board_offset_ms[Align.RECEIVE])

    def test_future_board_clock_cannot_save_a_negative_two_second_offset(self):
        g = make_game(self.dir, config=game.Config(board_offset_ms={Align.RECEIVE: -2182, Align.BOARD_CLOCK: 184}), entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        self.sync_clocks(g, clock)
        actions = [(self.click(2+i)+50, self.swing('don', i+1, self.click(2+i)+2370)) for i in range(8)]
        self.run_scene(g, clock, scene, actions, self.click(11))
        self.assertEqual(g.config.board_offset_ms[Align.RECEIVE], 50)
        self.assertEqual(g.config.board_offset_ms[Align.BOARD_CLOCK], 184)
        self.assertIn('板子時間超前', g.link.warning)

    def key_run(self, offsets):
        """Key hits that many ms after clicks 3, 4, ...; the keyboard starts calibrated to +7."""
        g = make_game(self.dir, config=game.Config(key_offset_ms=7), entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        actions = [(self.click(3 + i) + offset, pygame.K_f if i % 2 else pygame.K_k) for i, offset in enumerate(offsets)]
        return g, self.run_scene(g, clock, scene, actions, self.click(4 + len(offsets)))

    def test_eight_key_hits_20_ms_late_save_plus_20_by_themselves(self):
        g, scene = self.key_run([20] * 8 + [100])  # the 9th hit comes after the keyboard is done
        saved = game.load_config(g.config_path)
        self.assertEqual(saved.key_offset_ms, 20)  # raw: song time before calibration, not 20 - 7
        self.assertEqual(saved.board_offset_ms, game.Config().board_offset_ms)
        self.assertEqual(g.config, saved)

    def test_the_lowest_and_highest_hit_are_left_out(self):
        g, scene = self.key_run([18, 20, 22, 19, 21, 200, 20, 16])  # the plain mean is 42
        save(self.surface, 'calibration_key_result.png')
        self.assertEqual(game.load_config(g.config_path).key_offset_ms, 20)

    def test_eight_board_swings_250_ms_late_save_receive_plus_250(self):
        g = make_game(self.dir, entries=[])  # RECEIVE starts calibrated to +230
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        self.sync_clocks(g, clock)

        swing_error = [-8, 4, -2, 8, 0, -4, 2, 0]  # without -8 and 8: mean 0
        actions = []
        for i, error in enumerate(swing_error):
            actions.append((self.click(2 + i) + 250, self.swing('don' if i % 2 else 'ka', i + 1, self.click(2 + i) + error)))
            if i < 7:
                actions.append((self.click(2 + i) + 20, pygame.K_j))  # 7 key hits: one short of saving
        scene = self.run_scene(g, clock, scene, actions, self.click(11),
                               shots=[(self.click(5) + 262, 'calibration_mid.png')])
        save(self.surface, 'calibration_result.png')

        saved = game.load_config(g.config_path)
        self.assertEqual(saved.board_offset_ms, {Align.RECEIVE: 250, Align.BOARD_CLOCK: 3})
        self.assertEqual(saved.key_offset_ms, 0)
        self.assertEqual(g.config, saved)
        self.assertIsInstance(scene.on_key(pygame.K_SPACE), game.CalibrationScene)

    def test_the_metronome_keeps_clicking_after_the_keyboard_is_done_so_the_board_can_follow(self):
        g = make_game(self.dir, entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        self.sync_clocks(g, clock)
        keys = [(self.click(2 + i) + 20, pygame.K_f) for i in range(8)]
        scene = self.run_scene(g, clock, scene, keys, self.click(11))
        self.assertEqual(game.load_config(g.config_path).key_offset_ms, 20)
        self.assertIsNone(scene.stopped_ms)
        self.assertTrue(pygame.mixer.music.get_busy())

        swings = [(self.click(12 + i) + 250, self.swing('don', i + 1, self.click(12 + i))) for i in range(8)]
        scene = self.run_scene(g, clock, scene, swings, self.click(21))
        self.assertEqual(game.load_config(g.config_path).board_offset_ms[Align.RECEIVE], 250)
        self.assertIsNotNone(scene.stopped_ms)

    def test_swings_past_half_a_beat_late_land_on_their_own_click_before_clock_sync(self):
        offsets = {Align.RECEIVE: 330, Align.BOARD_CLOCK: 5}
        g = make_game(self.dir, config=game.Config(board_offset_ms=offsets), entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        g.link.events.put(('connected', (clock() * 1000, '127.0.0.1:5000')))  # no STATUS yet: no clock sync
        actions = [(self.click(2 + i) + 350, ('don', (i + 1, 5000 + 600 * i))) for i in range(8)]
        self.run_scene(g, clock, scene, actions, self.click(11))
        self.assertEqual(game.load_config(g.config_path).board_offset_ms, {Align.RECEIVE: 350, Align.BOARD_CLOCK: 5})

    def test_ripples_are_drawn_with_the_visual_offset(self):
        inner = {}
        cx, cy = game.CAL_CENTER
        for offset in (0, 100):
            g = make_game(self.dir, config=game.Config(visual_offset_ms=offset), entries=[])
            clock = FakeClock()
            scene = game.CalibrationScene(g, clock)
            clock.t += 2  # song time 0: the first click
            game.step(g, scene, self.surface)
            clock.t += 0.3
            game.step(g, scene, self.surface)
            inner[offset] = next(x for x in range(cx + game.DRUM_R + 1, game.W) if self.surface.get_at((x, cy)) != game.BG)
        self.assertAlmostEqual(inner[0] - inner[100], 100 * game.RIPPLE_PX_PER_MS, delta=2)

    def test_escape_before_eight_hits_does_not_save(self):
        g = make_game(self.dir, entries=[])
        clock = FakeClock()
        scene = game.CalibrationScene(g, clock)
        actions = [(self.click(k) + 20, pygame.K_f) for k in range(7)] + [(self.click(8), pygame.K_ESCAPE)]
        scene = self.run_scene(g, clock, scene, actions, self.click(9))
        self.assertIsInstance(scene, game.SelectScene)
        self.assertFalse(g.config_path.exists())


class SyncSceneTests(TimelineTest):
    def start(self, config=None):
        """A sync scene 1 s into its chart, drawn once."""
        g = make_game(self.dir, config=config, entries=[])
        clock = FakeClock()
        scene = game.SyncScene(g, clock)
        clock.t += 2  # the lead-in is over: the track starts
        game.step(g, scene, self.surface)
        clock.t += 1
        game.step(g, scene, self.surface)
        return g, scene

    def saved_offset(self, g):
        return game.load_config(g.config_path).visual_offset_ms

    def test_up_three_times_then_enter_saves_plus_3(self):
        g, scene = self.start()
        for _ in range(3):
            self.assertIs(scene.on_key(pygame.K_UP), scene)
        self.assertIsInstance(scene.on_key(pygame.K_RETURN), game.SelectScene)
        self.assertEqual(self.saved_offset(g), 3)

    def test_typed_value_moves_the_notes_live_and_confirm_saves_it(self):
        g, scene = self.start(game.Config(visual_offset_ms=12))
        before = note_edges(self.surface)
        for key in (pygame.K_MINUS, pygame.K_2, pygame.K_5):  # the field starts selected: typing replaces it
            scene.on_key(key)
        game.step(g, scene, self.surface)
        save(self.surface, 'sync.png')
        after = note_edges(self.surface)
        self.assertEqual(len(after), len(before))
        for b, a in zip(before, after):
            self.assertAlmostEqual(a - b, -37 * game.PX_PER_MS, delta=1)
        self.assertIs(scene.on_click((5, 5)), scene)
        self.assertIsInstance(scene.on_click(game.SYNC_CONFIRM.center), game.SelectScene)
        self.assertEqual(self.saved_offset(g), -25)

    def test_junk_and_out_of_range_input_is_refused(self):
        g, scene = self.start()
        for key in (pygame.K_4, pygame.K_0, pygame.K_0, pygame.K_a, pygame.K_PERIOD):  # 400 is out of range
            scene.on_key(key)
        scene.on_key(pygame.K_RETURN)
        self.assertEqual(self.saved_offset(g), 40)

        g, scene = self.start(game.Config(visual_offset_ms=1000))  # a hand-edited file: clamped
        scene.on_key(pygame.K_UP)
        scene.on_key(pygame.K_RETURN)
        self.assertEqual(self.saved_offset(g), 300)

    def test_escape_and_cancel_do_not_save(self):
        g, scene = self.start()
        scene.on_key(pygame.K_UP)
        self.assertIsInstance(scene.on_key(pygame.K_ESCAPE), game.SelectScene)
        g, scene = self.start()
        scene.on_key(pygame.K_UP)
        self.assertIsInstance(scene.on_click(game.SYNC_CANCEL.center), game.SelectScene)
        self.assertFalse(g.config_path.exists())

    def test_visual_offset_moves_the_notes_but_not_the_judging(self):
        chart = parse_tja('BPM:120\n#START\n1111,\n1111,\n#END\n', self.dir)  # a DON every 500 ms
        edges, judged = {}, {}
        for offset in (0, 30):
            g = make_game(self.dir, config=game.Config(visual_offset_ms=offset), entries=[])
            clock = FakeClock()
            scene = game.PlayScene(g, chart, clock)
            clock.t += 2  # the lead-in is over: song time 0
            game.step(g, scene, self.surface)
            clock.t += 0.2
            game.step(g, scene, self.surface)
            edges[offset] = note_edges(self.surface)
            for i, note in enumerate(chart.notes):  # 95 ms off: GOOD, but 15 ms more either way would be OK
                clock.t = 1002 + (note.t_ms + (95 if i % 2 else -95)) / 1000
                scene.on_key(pygame.K_f)
            judged[offset] = (scene.session.judge.grades, scene.session.judge.score)
        self.assertEqual(judged[30], judged[0])
        self.assertEqual(judged[0][0], [Grade.GOOD] * len(chart.notes))
        self.assertEqual(len(edges[30]), len(edges[0]))
        for b, a in zip(edges[0], edges[30]):
            self.assertAlmostEqual(a - b, 30 * game.PX_PER_MS, delta=1)

    def burst(self, g, scene, song_ms):
        """Whether the circle shows a 良 burst at its peak when drawn at that song time. The probe is left of the
        circle, where no note covers it: notes vanish there."""
        scene.host_clock.t = (self.ORIGIN + song_ms) / 1000
        game.step(g, scene, self.surface)
        return self.surface.get_at((game.JUDGE_X - game.NOTE_R - 4, game.LANE_Y)) == game.GRADE_COLOR[Grade.GOOD]

    def test_the_circle_bursts_when_a_note_is_drawn_on_it_whatever_the_player_does(self):
        note = game.SYNC_NOTE_MS[2]
        for offset in (0, 30):
            g, scene = self.start(game.Config(visual_offset_ms=offset))
            self.assertEqual([self.burst(g, scene, note + offset + dt) for dt in (-0.5, 0.5)], [False, True])

        scene.on_key(pygame.K_a)  # auto: keys are hits now
        note = game.SYNC_NOTE_MS[3]
        scene.host_clock.t = (self.ORIGIN + note + 10) / 1000
        scene.on_key(pygame.K_f)
        self.assertEqual([self.burst(g, scene, note + dt) for dt in (10.5, 29.5, 30.5)], [False, False, True])
        scene.on_key(pygame.K_ESCAPE)
        self.burst(g, scene, note + 30 + 60)
        save(self.surface, 'sync_manual.png')

    def auto_run(self, config, actions, end_ms, shots=()):
        """A sync scene that starts auto at note 1, then gets actions."""
        g = make_game(self.dir, config=config, entries=[])
        clock = FakeClock()
        scene = game.SyncScene(g, clock)
        self.sync_clocks(g, clock)
        scene = self.run_scene(g, clock, scene, [(self.click(1), pygame.K_a), *actions], end_ms, shots)
        return g, scene

    def test_eight_key_hits_put_their_result_in_the_field_and_only_enter_saves_it(self):
        # The keyboard was calibrated to J = 45 and the notes are drawn on time (D = 0). Hits that land 20 ms after
        # each note (raw 20) give D = 45 + 0 - 20 = +25; the lowest and highest are left out.
        late = [18, 22, 20, 120, 19, 21, 20, -40, 300]  # the 9th comes after the 8th has given the result
        actions = [(self.click(2 + i) + ms, pygame.K_j if i % 2 else pygame.K_d) for i, ms in enumerate(late)]
        g, scene = self.auto_run(game.Config(key_offset_ms=45), actions, self.click(12),
                                 shots=[(self.click(6) + 40, 'sync_auto_mid.png'), (self.click(11) + 50, 'sync_auto_result.png')])
        self.assertEqual((scene.text, scene.session.offset_ms, scene.session.auto), ('25', 25, None))
        self.assertEqual(scene.session.result, '自動偵測結果 +25 ms（用鍵盤 8 下）。按 Enter 或 確認 儲存')
        self.assertEqual(pygame.mixer.music.get_volume(), 1)
        self.assertFalse(g.config_path.exists())
        self.assertIsInstance(scene.on_key(pygame.K_RETURN), game.SelectScene)
        self.assertEqual(self.saved_offset(g), 25)

    def test_board_swings_use_the_active_timing_method_and_its_calibration(self):
        # J is 250 for 收到時間 and 10 for 板子時間, D = 5. Swings peak 17 ms after each note, which 板子時間 sees
        # 3 ms later (the STATUS delay): raw 20, so D = 10 + 5 - 20 = -5. They arrive 300 ms after the note:
        # 收到時間 gives D = 250 + 5 - 300 = -45.
        error = [-8, 4, -2, 8, 0, -4, 2, 0]  # without -8 and 8: mean 0
        actions = [(self.click(2 + i) + 300, self.swing('don' if i % 2 else 'ka', i + 1, self.click(2 + i) + 17 + e))
                   for i, e in enumerate(error)]
        for align, expected in ((Align.BOARD_CLOCK, -5), (Align.RECEIVE, -45)):
            with self.subTest(align=align):
                config = game.Config(visual_offset_ms=5, align=align,
                                     board_offset_ms={Align.RECEIVE: 250, Align.BOARD_CLOCK: 10})
                g, scene = self.auto_run(config, actions, self.click(11))
                self.assertEqual((scene.session.offset_ms, scene.session.auto), (expected, None))
                self.assertEqual(scene.session.result, f'自動偵測結果 {expected:+d} ms（用板子 8 下）。按 Enter 或 確認 儲存')

    def test_seven_hits_leave_the_field_alone_and_the_sound_off(self):
        actions = [(self.click(2 + i) + 20, pygame.K_f) for i in range(CAL_HITS - 1)]
        g, scene = self.auto_run(game.Config(visual_offset_ms=12, key_offset_ms=45), actions, self.click(11))
        self.assertEqual((scene.text, scene.session.offset_ms), ('12', 12))
        self.assertEqual(scene.session.auto.count('key'), CAL_HITS - 1)
        self.assertEqual(pygame.mixer.music.get_volume(), 0)
        scene.on_key(pygame.K_ESCAPE)

    def test_escape_stops_auto_with_the_old_value_and_sound_then_leaves_without_saving(self):
        actions = [(self.click(2 + i) + 20, pygame.K_f) for i in range(5)] + [(self.click(8), pygame.K_ESCAPE)]
        g, scene = self.auto_run(game.Config(visual_offset_ms=12, key_offset_ms=45), actions, self.click(9))
        self.assertIsInstance(scene, game.SyncScene)
        self.assertEqual((scene.text, scene.session.offset_ms, scene.session.auto), ('12', 12, None))
        self.assertEqual(pygame.mixer.music.get_volume(), 1)
        self.assertIsInstance(scene.on_key(pygame.K_ESCAPE), game.SelectScene)
        self.assertFalse(g.config_path.exists())

    def test_the_buttons_work_like_their_keys(self):
        g, scene = self.start(game.Config(visual_offset_ms=12))
        self.assertIs(scene.on_click(game.SYNC_AUTO.center), scene)
        self.assertEqual(pygame.mixer.music.get_volume(), 0)
        for key in (pygame.K_UP, pygame.K_5):  # the field is locked while auto runs
            scene.on_key(key)
        self.assertIs(scene.on_click(game.SYNC_CANCEL.center), scene)  # stops auto
        self.assertEqual((scene.text, scene.session.auto, pygame.mixer.music.get_volume()), ('12', None, 1))
        self.assertIsInstance(scene.on_click(game.SYNC_CANCEL.center), game.SelectScene)
        self.assertFalse(g.config_path.exists())


class ScreenTextTests(TimelineTest):
    """Every screen in each of its states, drawn headless. The player reads no internal name, and no text leaves the
    screen or runs into the text beside it."""

    INTERNAL = re.compile(r'RECEIVE|BOARD_CLOCK|EVENT_ONLY|DEBUG|主控台|對齊(?!聲音)')  # 對齊 must say what it lines up
    SEEN = ('板子：未連線', '埠被占用', '正在確認模式', '只傳揮擊結果', '調校模式', '計時：板子時間', '計時：收到時間',
            '板子沒做方向校正', '遊戲沒送出方向設定', '遊戲無法還原方向', '板子拒絕了', '秒沒回應', '跟存檔的',
            '遊戲讀不進來', '音樂　節拍器', '找不到音樂檔', '音符間隔不到', '用電腦收到訊息的時間', '準備', '連擊',
            '遊戲還沒對準板子的時鐘', '這次的板子揮擊紀錄', '節拍聲', '去掉最快和最慢', '沒有板子時間', 'Space 再校正一次',
            '音符延後', '數字越大', '聲音已關', '自動偵測結果', '改回預設嗎')  # one per state: the tour really drew it

    def setUp(self):
        super().setUp()
        self.texts = set()
        drawn = []
        draw_text, step = game.draw_text, game.step

        def recording_draw_text(surface, text, *args, **kwargs):
            rect = draw_text(surface, text, *args, **kwargs)
            drawn.append((text, rect))
            return rect

        def checked_step(g, scene, surface):
            drawn.clear()
            scene = step(g, scene, surface)
            self.check(drawn)
            return scene

        for name, fake in (('draw_text', recording_draw_text), ('step', checked_step)):
            patcher = mock.patch.object(game, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self, drawn):
        screen = self.surface.get_rect()
        for i, (text, rect) in enumerate(drawn):
            self.assertNotRegex(text, self.INTERNAL)
            self.assertTrue(screen.contains(rect), f'{text!r} leaves the screen at {rect}')
            for other, other_rect in drawn[i + 1:]:
                same_line = abs(rect.centery - other_rect.centery) < min(rect.h, other_rect.h) / 2
                self.assertFalse(same_line and rect.clip(other_rect).w, f'{text!r} runs into {other!r}')
        self.texts.update(text for text, _ in drawn)

    def board_game(self, *events, profile=None, pending=None, answer=None, entries=None):
        """A game whose board link got these events. profile is written to its direction file first. pending is a
        direction command then sent, and answer the board's reply to it."""
        directory = Path(tempfile.mkdtemp(dir=self.dir))
        if profile is not None:
            (directory / 'direction_settings.json').write_text(profile, encoding='utf-8')
        g = make_game(directory, entries=entries)
        for kind, value in events:
            g.link.events.put((kind, (host_ms(), value)))
        if pending is not None:
            g.link.poll()
            g.link.pending_direction = pending
        if answer is not None:
            g.link.events.put((answer[0], (host_ms(), answer[1])))
        return g

    def test_every_screen_speaks_plainly_and_fits(self):
        chart = game.read_chart(game.CHARTS / 'demo.tja')
        entries = [*game.load_entries(game.CHARTS), game.Entry(self.dir / 'bad.tja', None, "line 3: unsupported header 'FOO:1'"),
                   game.Entry(self.dir / 'fast.tja', dataclasses.replace(chart, wave=self.dir / 'gone.ogg'), warnings=('',) * 3)]
        connected = ('connected', '127.0.0.1:5000')
        status = lambda mode: ('board_status', (5_000, mode, 0, 0, 0, 0))
        v4, unset = ('classifier_info', 'TAIKO_DIRECTION_V4'), ('direction_status', (0, 0))
        saved = Path(self.dir / 'saved.json')
        save_profile(saved, (-1, 1))
        saved = saved.read_text(encoding='utf-8')
        boards = [
            self.board_game(),
            self.board_game(('error', 'Address already in use'), profile='{}'),
            self.board_game(connected),
            self.board_game(connected, status('EVENT_ONLY')),
            self.board_game(connected, status('DEBUG'), v4, unset),  # the longest status with the longest warning
            self.board_game(connected, status('EVENT_ONLY'), v4, unset, profile=saved),  # not connected for real
            self.board_game(connected, pending=(7, (-1, 1), host_ms()), answer=('command_error', (7, 'BAD_COMMAND'))),
            self.board_game(connected, pending=(8, (-1, 1), host_ms()), answer=('direction_ack', (8, 1, 1))),
            self.board_game(connected, pending=(9, (-1, 1), host_ms() - 6000)),
        ]
        for g in boards:
            g.entries = entries
            select = game.SelectScene(g)
            for g.selected in range(len(entries)):
                game.step(g, select, self.surface)
                if g is boards[4]:
                    save(self.surface, f'select_{entries[g.selected].path.stem}.png')
        select.on_key(pygame.K_TAB)
        game.step(g, select, self.surface)
        select.on_key(pygame.K_r)
        game.step(g, select, self.surface)
        select.on_key(pygame.K_ESCAPE)

        g = self.board_game(connected, status('EVENT_ONLY'))
        clock = FakeClock()
        hits = [(self.ORIGIN + note.t_ms, pygame.K_f if note.kind is Kind.DON else pygame.K_d) for note in chart.notes[:4]]
        self.run_scene(g, clock, game.PlayScene(g, chart, clock), hits, hits[-1][0] + 100)
        game.step(g, game.ResultScene(g, chart, Judge(chart), g.log_dir / '20261202-101010.csv', fallbacks=3),
                  self.surface)

        g = self.board_game(connected, entries=[])  # no STATUS: swings have no 板子時間
        clock = FakeClock()
        actions = [(self.click(2 + i) + 20, pygame.K_j) for i in range(CAL_HITS)]
        actions += [(self.click(2 + i) + 250, self.swing('don', i + 1, self.click(2 + i))) for i in range(CAL_HITS)]
        self.run_scene(g, clock, game.CalibrationScene(g, clock), actions, self.click(4 + CAL_HITS))

        g = make_game(self.dir, game.Config(key_offset_ms=45), entries=[])
        clock = FakeClock()
        actions = [(self.click(0), pygame.K_UP), (self.click(1), pygame.K_a)]
        actions += [(self.click(2 + i) + 20, pygame.K_f) for i in range(CAL_HITS)]
        self.run_scene(g, clock, game.SyncScene(g, clock), actions, self.click(4 + CAL_HITS))

        self.assertEqual([seen for seen in self.SEEN if not any(seen in text for text in self.texts)], [])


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


class TrackVolumeTests(unittest.TestCase):
    def test_ninja_music_gain_and_demo_restore(self):
        with mock.patch.object(pygame.mixer.music, 'load'), mock.patch.object(pygame.mixer.music, 'set_volume') as volume:
            game.load_track(game.read_chart(game.CHARTS / 'ninja2.tja'))
            volume.assert_called_with(0.375)
            game.load_track(game.read_chart(game.CHARTS / 'demo.tja'))
            volume.assert_called_with(1.0)
