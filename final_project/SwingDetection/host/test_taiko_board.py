import os

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'

import taiko_testenv  # noqa: F401  (before the game imports live_plot)

import csv
import socket
import statistics
import tempfile
import time
import unittest
from pathlib import Path

import pygame
import taiko_game as game
from direction_profile import save_profile
from fake_board import FakeBoard
from taiko_board import BoardLink
from taiko_core import SYNC_SKEW_SPAN_MS, Align, BoardHit, Grade, Kind, parse_tja
from tcp_server import parse_message

SHOTS = os.environ.get('TAIKO_SCREENSHOT_DIR')

# 10 notes, 500 ms apart at the closest: as fast as the board detects.
TCP_CHART = '''TITLE:TCP 測試
BPM:120
OFFSET:-0.5
#START
1212,
2112,
21,
#END
'''


def setUpModule():
    # One pygame session per process, never quit: the game caches fonts and sounds for its whole life.
    game.init_audio()
    pygame.init()


class TempDirTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)


class BoardLinkTests(TempDirTest):
    """Drives BoardLink through the queue its Receiver fills, without sockets."""

    def setUp(self):
        super().setUp()
        self.link = BoardLink(0, profile_path=self.dir / 'direction_settings.json')

    def feed(self, kind, value, host_ms):
        self.link.events.put((kind, (host_ms, value)))

    def test_future_peak_uses_receive_time_and_warns_then_recovers(self):
        self.feed('board_status', (1000, 'EVENT_ONLY', 0, 0, 0, 0), 50000)
        self.feed('don', (1, 3500), 50100)
        hit, = self.link.poll()
        self.assertIsNone(hit.host_ms[Align.BOARD_CLOCK])
        self.assertEqual(hit.host_ms[Align.RECEIVE], 50100)
        self.assertIn('2400 ms', self.link.warning)
        self.feed('don', (2, 1150), 50200)
        hit, = self.link.poll()
        self.assertEqual(hit.host_ms[Align.BOARD_CLOCK], 50150)
        self.assertEqual(self.link.warning, '')

    def test_a_resent_event_counts_once_until_the_board_reboots(self):
        self.feed('connected', '10.0.0.7:5000', 50_000)
        self.feed('board_status', (2_000, 'EVENT_ONLY', 0, 0, 0, 0), 50_010)
        self.feed('don', (1, 1_900), 50_150)
        self.feed('don', (1, 1_900), 50_160)
        self.assertEqual(self.link.poll(), [BoardHit(Kind.DON, 1, 1_900, {Align.RECEIVE: 50_150, Align.BOARD_CLOCK: 49_910})])

        # The firmware resends an event it was unsure about once it reconnects.
        self.feed('disconnected', None, 52_000)
        self.feed('connected', '10.0.0.7:5001', 52_900)
        self.feed('don', (1, 1_900), 53_000)
        self.feed('ka', (2, 2_600), 53_010)
        # The board clock ran on, so the sync from before the reconnect still maps it.
        self.assertEqual(self.link.poll(), [BoardHit(Kind.KA, 2, 2_600, {Align.RECEIVE: 53_010, Align.BOARD_CLOCK: 50_610})])
        self.feed('board_status', (5_100, 'EVENT_ONLY', 2, 0, 0, 0), 53_020)
        self.feed('gesture_counts', (5_100, 1, 1, 0), 53_025)
        self.assertEqual((self.link.poll(), len(self.link.sync)), ([], 3))

        # Rebooted: the board clock went backward and event ids start over.
        self.feed('board_status', (300, 'DEBUG', 0, 0, 0, 0), 60_000)
        self.feed('don', (1, 1_900), 61_700)
        self.assertEqual(self.link.poll(), [BoardHit(Kind.DON, 1, 1_900, {Align.RECEIVE: 61_700, Align.BOARD_CLOCK: 61_600})])
        self.assertEqual(game.board_state(self.link)[0], '板子：已連線，但在調校模式（會傳六軸資料），請按板子的 RESET 重新連線')
        self.assertEqual(self.link.warning, '')  # the status line already says it

    def test_listen_failure_is_reported(self):
        with socket.create_server(('127.0.0.1', 0)) as busy:
            link = BoardLink(busy.getsockname()[1], profile_path=self.dir / 'none.json', host='127.0.0.1')
            link.start()
            link.receiver.join(timeout=3)
        link.poll()
        self.assertTrue(link.error)
        self.assertFalse(link.connected)


class FakeBoardTests(unittest.TestCase):
    def test_every_line_parses_and_commands_get_firmware_answers(self):
        with socket.create_server(('127.0.0.1', 0)) as server:
            board = FakeBoard('127.0.0.1', server.getsockname()[1], latency_ms=0, jitter_ms=0, seed=1)
            board.start()
            self.addCleanup(board.stop)
            server.settimeout(3)
            conn, _ = server.accept()
            with conn:
                conn.sendall(b'CMD,1,SET_MODE,EVENT_ONLY\nCMD,2,GET_DIRECTION\nCMD,3,SET_DIRECTION,-1,1\n'
                             b'CMD,4,GET_MODE\nCMD,5,FLY\n')
                board.swing('DON', time.perf_counter())
                board.swing('KA', time.perf_counter())
                conn.settimeout(3)
                data = b''
                deadline = time.monotonic() + 3
                while data.count(b"\n") < 13 and time.monotonic() < deadline:
                    data += conn.recv(4096)
        messages = [parse_message(line) for line in data.splitlines()]
        kinds = {kind for kind, _ in messages}
        self.assertLessEqual({'sensor_info', 'classifier_info', 'board_status', 'gesture_counts', 'direction_status',
                              'diagnostics', 'don', 'ka'}, kinds)
        for answer in (('mode_ack', (1, 'EVENT_ONLY')), ('direction_ack', (2, 0, 0)), ('direction_ack', (3, -1, 1)),
                       ('mode_ack', (4, 'EVENT_ONLY')), ('command_error', (5, 'BAD_COMMAND')),
                       ('classifier_info', 'TAIKO_DIRECTION_V4')):
            self.assertIn(answer, messages)


class EndToEndTests(TempDirTest):
    """The game and the fake board over real TCP on an ephemeral port, in real time."""

    def setUp(self):
        super().setUp()
        self.surface = pygame.Surface(game.SIZE)

    def run_until(self, g, scene, done, timeout_s):
        deadline = time.perf_counter() + timeout_s
        while not done(scene):
            self.assertLess(time.perf_counter(), deadline, 'timed out')
            scene = game.step(g, scene, self.surface)
            time.sleep(0.004)
        return scene

    def test_fake_board_plays_a_chart(self):
        self.play(drift_ppm=0)

    def test_board_clock_follows_a_drifting_board(self):
        # The board runs from MSI without LSE: HAL_GetTick drifts up to about 0.6 % from the PC. A slow board is
        # the hard case: the least delayed sample is the oldest one, so a plain min filter would lag behind.
        self.play(drift_ppm=-6000, warmup_ms=SYNC_SKEW_SPAN_MS)

    def play(self, drift_ppm, warmup_ms=0):
        """The fake board connects, waits warmup_ms of board time, then plays TCP_CHART perfectly."""
        started = time.perf_counter()
        profile = self.dir / 'direction_settings.json'
        save_profile(profile, (-1, 1))
        link = BoardLink(0, profile_path=profile, host='127.0.0.1')
        link.start()
        self.addCleanup(link.stop)
        g = game.Game(game.load_entries(game.CHARTS), game.Config(align=Align.BOARD_CLOCK), link,
                      config_path=self.dir / 'taiko_local.json', log_dir=self.dir / 'logs')

        scene = self.run_until(g, game.SelectScene(g), lambda s: link.address, 3)
        board = FakeBoard('127.0.0.1', int(link.address.rsplit(':', 1)[1]),
                          latency_ms=212, jitter_ms=60, net_ms=20, drift_ppm=drift_ppm, seed=5)  # directions (0, 0)
        board.start()
        self.addCleanup(board.stop)
        scene = self.run_until(g, scene, lambda s: link.mode == 'EVENT_ONLY' and link.directions == (-1, 1)
                               and len(link.sync) and not link.pending_direction, 5)
        ready_s = time.perf_counter() + warmup_ms / 1000 / board.rate
        scene = self.run_until(g, scene, lambda s: time.perf_counter() >= ready_s, warmup_ms / 1000 + 1)
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            pygame.image.save(self.surface, str(Path(SHOTS) / 'select_board.png'))

        chart = parse_tja(TCP_CHART, self.dir)
        scene = self.run_until(g, game.PlayScene(g, chart), lambda s: s.clock.playing, 3)
        origin_s = scene.clock.origin_ms / 1000
        for i, note in enumerate(chart.notes):
            # Resend mid-song: the reconnect must not cost BOARD_CLOCK its sync.
            board.swing(note.kind.name, origin_s + note.t_ms / 1000, resend=i == len(chart.notes) // 2)
        scene = self.run_until(g, scene, lambda s: isinstance(s, game.ResultScene), 15)
        elapsed = time.perf_counter() - started

        self.assertEqual(scene.judge.grades, [Grade.GOOD] * len(chart.notes))
        self.assertEqual(scene.fallbacks, 0)

        self.assertEqual(board.commands.count('SET_MODE,EVENT_ONLY'), 2)  # once per connection
        self.assertEqual(board.commands.count('SET_DIRECTION,-1,1'), 1)
        self.assertEqual((board.connections, board.directions, link.warning), (2, (-1, 1), ''))

        events = board.event_lines
        self.assertEqual(len(events), len(chart.notes) + 1)
        mid = len(chart.notes) // 2
        self.assertEqual(events[mid], events[mid + 1])  # sent, connection dropped, sent again
        with scene.log_path.open(encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(r['event_id']) for r in rows], list(range(1, len(chart.notes) + 1)))
        self.assertEqual({r['align'] for r in rows}, {'BOARD_CLOCK'})
        self.assertEqual({r['grade'] for r in rows}, {'GOOD'})

        dt = {a: [float(r[f'dt_{a.value.lower()}']) for r in rows] for a in Align}
        stats = {a: (max(map(abs, v)), max(v) - min(v), statistics.mean(v)) for a, v in dt.items()}
        print(f'\nTCP run {elapsed:.1f} s, drift {drift_ppm:+.0f} ppm, {len(rows)} board hits, latency 212 +- 60 ms, '
              f'heartbeat net 0-20 ms')
        for a, (worst, spread, mean) in stats.items():
            print(f'  {a.value:<11} max |dt| {worst:5.1f} ms  spread {spread:5.1f} ms  mean {mean:+6.1f} ms')
        self.assertLess(stats[Align.BOARD_CLOCK][0], 30)
        self.assertGreater(stats[Align.RECEIVE][1], stats[Align.BOARD_CLOCK][1])


if __name__ == '__main__':
    unittest.main()
