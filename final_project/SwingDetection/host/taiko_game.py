"""Taiko game screen: pygame scenes, drawing, keyboard and board input, audio playback."""
import csv
import dataclasses
import functools
import io
import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pygame

import taiko_sound
from taiko_board import BoardLink
from taiko_core import (CAL_BEAT_MS, CAL_BEATS, CAL_BPM, CAL_COUNT_IN, CAL_MIN_HITS, KEY, WINDOW_MS, Align, Calibration,
                        Chart, Grade, Hit, Judge, Kind, board_song_ms, chart_warnings, nearest_dt, parse_tja, pick)

HERE = Path(__file__).resolve().parent
CHARTS = HERE / 'charts'
LOCAL_CONFIG = HERE / 'taiko_local.json'
LOG_DIR = HERE / 'taiko_logs'

SIZE = W, H = 1280, 720
LANE_TOP, LANE_H = 230, 140
LANE_Y = LANE_TOP + LANE_H // 2
PANEL_W = 200
JUDGE_X = 260
NOTE_R = 32
PX_PER_MS = 0.45
LEAD_IN_MS = 2000
FLASH_MS, BURST_MS, POPUP_MS = 160, 220, 450
STATUS_H = 30

KEYS = {pygame.K_f: Kind.DON, pygame.K_j: Kind.DON, pygame.K_d: Kind.KA, pygame.K_k: Kind.KA}

BG = (18, 18, 26)
STATUS_BG = (30, 30, 42)
LANE_BG = (44, 40, 50)
LANE_EDGE = (96, 88, 104)
PANEL = (92, 34, 40)
MEASURE = (120, 116, 132)
WHITE = (245, 245, 245)
DIM = (150, 150, 165)
OUTLINE = (16, 14, 18)
AMBER = (240, 170, 60)
ERROR = (235, 95, 95)
NOTE_COLOR = {Kind.DON: (235, 70, 45), Kind.KA: (70, 175, 220)}
GRADE_COLOR = {Grade.GOOD: (255, 205, 60), Grade.OK: WHITE, Grade.BAD: (130, 150, 185)}

COLUMN_NAMES = {KEY: '鍵盤', Align.RECEIVE: 'RECEIVE', Align.BOARD_CLOCK: 'BOARD_CLOCK'}  # calibrated offsets

FONT_FILES = (
    'C:/Windows/Fonts/msjh.ttc',
    'C:/Windows/Fonts/msjhbd.ttc',
    '/System/Library/Fonts/PingFang.ttc',
    '/System/Library/Fonts/STHeiti Medium.ttc',
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
)
FONT_NAMES = ('microsoftjhenghei', 'pingfangtc', 'heititc', 'notosanscjktc', 'notosanscjk', 'arialunicodems')


@dataclass(frozen=True)
class Config:
    audio_offset_ms: float = 0.0
    key_offset_ms: float = 0.0
    board_offset_ms: dict[Align, float] = field(default_factory=lambda: {Align.RECEIVE: 230.0, Align.BOARD_CLOCK: 0.0})
    align: Align = Align.BOARD_CLOCK
    board_grace_ms: float = 400.0
    port: int = 8002

    def offset_ms(self, column) -> float:
        return self.key_offset_ms if column == KEY else self.board_offset_ms[column]

    def calibrated(self, medians) -> 'Config':
        """Calibrated offsets replace the current ones, column by column."""
        def value(column):
            return round(medians[column], 1) if column in medians else self.offset_ms(column)
        return dataclasses.replace(self, key_offset_ms=value(KEY), board_offset_ms={a: value(a) for a in Align})


def _port(value) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise ValueError(port)
    return port


CONFIG_KEYS = {
    'audio_offset_ms': float,
    'key_offset_ms': float,
    'board_offset_ms': lambda v: {a: float(v.get(a.value, Config().board_offset_ms[a])) for a in Align},
    'align': Align,
    'board_grace_ms': float,
    'port': _port,
}


def load_config(path: Path) -> Config:
    """Every key is optional; a bad value falls back to its default."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return Config()
    except ValueError as exc:
        print(f'{path.name}: unreadable, using defaults ({exc})')
        return Config()
    if not isinstance(data, dict):
        print(f'{path.name}: not a JSON object, using defaults')
        return Config()
    values = {}
    for key, parse in CONFIG_KEYS.items():
        if key in data:
            try:
                values[key] = parse(data[key])
            except (TypeError, ValueError, AttributeError):
                print(f'{path.name}: ignoring bad {key} {data[key]!r}')
    config = Config(**values)
    print(f'{path.name}: {config_json(config)}')
    return config


def config_json(config: Config) -> dict:
    return {
        'audio_offset_ms': config.audio_offset_ms,
        'key_offset_ms': config.key_offset_ms,
        'board_offset_ms': {a.value: ms for a, ms in config.board_offset_ms.items()},
        'align': config.align.value,
        'board_grace_ms': config.board_grace_ms,
        'port': config.port,
    }


def save_config(path: Path, config: Config):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(config_json(config), indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


@dataclass(frozen=True)
class Entry:
    path: Path
    chart: Chart | None
    error: str = ''
    warnings: tuple[str, ...] = ()


def read_chart(path: Path) -> Chart:
    return parse_tja(path.read_text(encoding='utf-8-sig'), path.parent)


def load_entries(directory: Path) -> list[Entry]:
    entries = []
    for path in sorted(directory.glob('*.tja')):
        try:
            chart = read_chart(path)
        except ValueError as exc:
            print(f'{path.name}: {exc}')
            entries.append(Entry(path, None, str(exc)))
            continue
        warnings = tuple(chart_warnings(chart))
        for warning in warnings:
            print(f'{path.name}: {warning}')
        entries.append(Entry(path, chart, warnings=warnings))
    return entries


def wave_file(chart: Chart) -> Path | None:
    return chart.wave if chart.wave is not None and chart.wave.is_file() else None


def load_track(chart: Chart):
    path = wave_file(chart)
    if path is not None:
        pygame.mixer.music.load(str(path))
    else:
        wav = taiko_sound.metronome_wav(chart.bpm, chart.first_measure_ms, chart.end_ms)
        pygame.mixer.music.load(io.BytesIO(wav), 'wav')


def init_audio():
    pygame.mixer.init(taiko_sound.RATE, -16, 1, 512, allowedchanges=0)


@functools.cache
def hit_sounds() -> dict[Kind, pygame.mixer.Sound]:
    return {Kind.DON: pygame.mixer.Sound(buffer=taiko_sound.don_pcm()),
            Kind.KA: pygame.mixer.Sound(buffer=taiko_sound.ka_pcm())}


@functools.cache
def font_path() -> str | None:
    path = next((f for f in FONT_FILES if Path(f).is_file()), None) or pygame.font.match_font(FONT_NAMES)
    print(f'font: {path or "pygame default"}')
    return path


@functools.cache
def font(size: int) -> pygame.font.Font:
    return pygame.font.Font(font_path(), size)


def draw_text(surface, text, size, color, pos, anchor='topleft', alpha=255):
    image = font(size).render(text, True, color)
    image.set_alpha(alpha)
    rect = image.get_rect(**{anchor: pos})
    surface.blit(image, rect)
    return rect


def draw_note(surface, kind, center, r=NOTE_R):
    pygame.draw.circle(surface, OUTLINE, center, r + 7)
    pygame.draw.circle(surface, WHITE, center, r + 5)
    pygame.draw.circle(surface, NOTE_COLOR[kind], center, r)


def mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def fade(age_ms, duration_ms):
    return 1 - age_ms / duration_ms if 0 <= age_ms < duration_ms else 0.0


def csv_ms(value: float | None) -> str:
    return '' if value is None else f'{value:.1f}'


class Game:
    """What outlives scenes: charts, config, the board link and where files go."""

    def __init__(self, entries: list[Entry], config: Config, link: BoardLink,
                 config_path: Path = LOCAL_CONFIG, log_dir: Path = LOG_DIR):
        self.entries = entries
        self.config = config
        self.link = link
        self.config_path = config_path
        self.log_dir = log_dir
        self.selected = 0

    def update_config(self, config: Config):
        self.config = config
        save_config(self.config_path, config)

    @property
    def grace_ms(self) -> float:
        return self.config.board_grace_ms if self.link.connected else 0.0


class SongClock:
    """Song time from a host clock in seconds: 0 when the track starts playing, minus audio_offset_ms."""

    def __init__(self, audio_offset_ms: float, clock=time.perf_counter):
        self.clock = clock
        self.audio_offset_ms = audio_offset_ms
        self.start_s = clock() + LEAD_IN_MS / 1000
        self.playing = False

    def tick(self):
        if not self.playing and self.clock() >= self.start_s:
            pygame.mixer.music.play()
            self.start_s = self.clock()
            self.playing = True

    @property
    def origin_ms(self) -> float:
        """Host ms of song time 0."""
        return self.start_s * 1000 + self.audio_offset_ms

    def now_ms(self) -> float:
        return self.clock() * 1000 - self.origin_ms


LOG_FIELDS = ('wall_time', 'event_id', 'kind', 'peak_ms', 'recv_host_ms', 'song_ms_receive', 'song_ms_board_clock',
              'dt_receive', 'dt_board_clock', 'align', 'grade')


class BoardLog:
    """One CSV row per board hit of a play, in log_dir from the first hit on."""

    def __init__(self, directory: Path, chart: Chart):
        self.directory = directory
        self.chart = chart
        self.path: Path | None = None
        self._file = None

    def write(self, hit, times, used: Align, judged):
        if self._file is None:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path = self.directory / f'{datetime.now():%Y%m%d-%H%M%S}.csv'
            self._file = self.path.open('w', newline='', encoding='utf-8')
            self._writer = csv.writer(self._file)
            self._writer.writerow(LOG_FIELDS)
        dts = {a: None if t is None else nearest_dt(self.chart.notes, hit.kind, t) for a, t in times.items()}
        self._writer.writerow([
            datetime.now().isoformat(timespec='milliseconds'), hit.event_id, hit.kind.name, hit.peak_ms,
            csv_ms(hit.host_ms[Align.RECEIVE]), csv_ms(times[Align.RECEIVE]), csv_ms(times[Align.BOARD_CLOCK]),
            csv_ms(dts[Align.RECEIVE]), csv_ms(dts[Align.BOARD_CLOCK]), used.value,
            judged[1].name if judged else '',
        ])
        self._file.flush()

    def close(self):
        if self._file is not None:
            self._file.close()


class PlaySession:
    def __init__(self, chart: Chart):
        self.chart = chart
        self.judge = Judge(chart)
        self.sounds = hit_sounds()
        self.now_ms = -float(LEAD_IN_MS)
        self.vanished: set[int] = set()
        self.flash = {Kind.DON: -math.inf, Kind.KA: -math.inf}
        self.burst = (-math.inf, Grade.GOOD)
        self.popup = (-math.inf, Grade.GOOD)

    @property
    def finished(self) -> bool:
        return self.judge.finished(self.now_ms)

    def hit(self, hit: Hit, now_ms: float) -> tuple[int, Grade, float] | None:
        """Sound and drum flash now, on arrival; judging at the hit's own song time."""
        self.sounds[hit.kind].play()
        self.flash[hit.kind] = now_ms
        judged = self.judge.hit(hit)
        if judged is not None:
            index, grade, _ = judged
            self.vanished.add(index)
            self.burst = self.popup = (now_ms, grade)
        return judged

    def update(self, now_ms: float, grace_ms: float = 0):
        self.now_ms = now_ms
        if self.judge.expire(now_ms, grace_ms):
            self.popup = (now_ms, Grade.BAD)

    def draw(self, surface: pygame.Surface, now_ms: float):
        chart, judge = self.chart, self.judge
        surface.fill(BG)
        draw_text(surface, chart.title, 32, WHITE, (24, 18))
        draw_text(surface, str(judge.score), 48, WHITE, (W - 24, 12), 'topright')

        pygame.draw.rect(surface, LANE_BG, (PANEL_W, LANE_TOP, W - PANEL_W, LANE_H))
        for y in (LANE_TOP, LANE_TOP + LANE_H - 1):
            pygame.draw.line(surface, LANE_EDGE, (PANEL_W, y), (W, y), 2)
        for t in chart.measure_ms:
            x = round(JUDGE_X + (t - now_ms) * PX_PER_MS)
            if PANEL_W < x < W:
                pygame.draw.line(surface, MEASURE, (x, LANE_TOP + 6), (x, LANE_TOP + LANE_H - 7))

        pygame.draw.circle(surface, (64, 60, 72), (JUDGE_X, LANE_Y), NOTE_R + 8)
        pygame.draw.circle(surface, (170, 168, 180), (JUDGE_X, LANE_Y), NOTE_R + 8, 3)
        pygame.draw.circle(surface, (112, 110, 124), (JUDGE_X, LANE_Y), NOTE_R - 6, 2)
        burst_t, burst_grade = self.burst
        if k := fade(now_ms - burst_t, BURST_MS):
            pygame.draw.circle(surface, mix(LANE_BG, GRADE_COLOR[burst_grade], k), (JUDGE_X, LANE_Y),
                               round(NOTE_R + 8 + 44 * (1 - k)), max(1, round(7 * k)))

        for i in reversed(range(len(chart.notes))):
            note = chart.notes[i]
            x = JUDGE_X + (note.t_ms - now_ms) * PX_PER_MS
            if i not in self.vanished and -2 * NOTE_R < x < W + 2 * NOTE_R:
                draw_note(surface, note.kind, (round(x), LANE_Y))

        self.draw_drum(surface, now_ms)

        popup_t, popup_grade = self.popup
        if k := fade(now_ms - popup_t, POPUP_MS):
            draw_text(surface, popup_grade.value, 44, GRADE_COLOR[popup_grade],
                      (JUDGE_X, round(LANE_TOP + 14 - 34 * (1 - k))), 'midbottom', round(255 * min(1, 2 * k)))
        if judge.combo >= 3:
            draw_text(surface, str(judge.combo), 52, WHITE, (PANEL_W // 2, LANE_TOP - 22), 'midbottom')
            draw_text(surface, '連擊', 22, DIM, (PANEL_W // 2, LANE_TOP - 2), 'midbottom')

        bar_y = LANE_TOP + LANE_H + 14
        progress = min(1.0, max(0.0, now_ms / chart.end_ms))
        pygame.draw.rect(surface, (52, 50, 62), (PANEL_W, bar_y, W - PANEL_W - 24, 6))
        pygame.draw.rect(surface, (205, 205, 215), (PANEL_W, bar_y, round((W - PANEL_W - 24) * progress), 6))
        x = PANEL_W
        for grade in Grade:
            x = draw_text(surface, f'{grade.value} {judge.counts[grade]}', 24, GRADE_COLOR[grade],
                          (x, bar_y + 22)).right + 28

        if now_ms < 0:
            draw_text(surface, '準備', 72, WHITE, ((JUDGE_X + W) // 2, LANE_Y), 'center')
        draw_text(surface, 'F J 咚　D K 咖　Esc 返回選曲', 22, DIM, (W // 2, H - STATUS_H - 30), 'center')

    def draw_drum(self, surface, now_ms):
        pygame.draw.rect(surface, PANEL, (0, LANE_TOP, PANEL_W, LANE_H))
        center = (PANEL_W // 2, LANE_Y)
        don = fade(now_ms - self.flash[Kind.DON], FLASH_MS)
        ka = fade(now_ms - self.flash[Kind.KA], FLASH_MS)
        pygame.draw.circle(surface, OUTLINE, center, 60)
        pygame.draw.circle(surface, mix((150, 98, 60), (120, 215, 255), ka), center, 57)
        pygame.draw.circle(surface, OUTLINE, center, 44)
        pygame.draw.circle(surface, mix((232, 218, 190), (255, 90, 50), don), center, 42)


class SelectScene:
    def __init__(self, game: Game):
        self.game = game

    def on_key(self, key):
        game, entries = self.game, self.game.entries
        if key == pygame.K_ESCAPE:
            return None
        if key in (pygame.K_UP, pygame.K_DOWN) and entries:
            game.selected = (game.selected + (1 if key == pygame.K_DOWN else -1)) % len(entries)
        if key == pygame.K_TAB:
            game.update_config(dataclasses.replace(game.config, align=next(a for a in Align if a is not game.config.align)))
        if key == pygame.K_c:
            return CalibrationScene(game)
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and entries:
            chart = entries[game.selected].chart
            if chart is not None:
                return PlayScene(game, chart)
        return self

    def frame(self, surface, board_hits):
        entries = self.game.entries
        surface.fill(BG)
        draw_text(surface, '太鼓 Taiko', 56, WHITE, (64, 36))
        draw_text(surface, '選擇譜面', 26, DIM, (68, 108))
        if not entries:
            draw_text(surface, f'{CHARTS.name}/ 裡沒有 .tja 譜面', 30, ERROR, (68, 180))
        for row, entry in enumerate(entries):
            y = 170 + row * 60
            if row == self.game.selected:
                pygame.draw.rect(surface, (60, 54, 72), (52, y - 6, 540, 52), border_radius=8)
                pygame.draw.rect(surface, NOTE_COLOR[Kind.DON], (52, y - 6, 6, 52), border_radius=3)
            if entry.chart is None:
                draw_text(surface, f'{entry.path.name}（譜面錯誤）', 30, ERROR, (76, y))
            else:
                draw_text(surface, entry.chart.title or entry.path.stem, 30, WHITE, (76, y))
        if entries:
            self.draw_details(surface, entries[self.game.selected])
        self.draw_settings(surface, 660, 430)

        draw_text(surface, '↑ ↓ 選曲　Enter / Space 開始　Tab 切換對齊　C 校正　Esc 離開', 24, DIM, (64, H - STATUS_H - 112))
        y = H - STATUS_H - 50
        draw_note(surface, Kind.DON, (80, y), 14)
        x = draw_text(surface, 'F  J  咚 DON', 24, WHITE, (106, y), 'midleft').right + 48
        draw_note(surface, Kind.KA, (x, y), 14)
        draw_text(surface, 'D  K  咖 KA', 24, WHITE, (x + 26, y), 'midleft')
        return self

    def draw_details(self, surface, entry):
        x, y = 660, 170
        draw_text(surface, entry.path.name, 24, DIM, (x, y))
        if entry.chart is None:
            draw_text(surface, entry.error, 24, ERROR, (x, y + 44))
            return
        chart = entry.chart
        seconds = round(chart.end_ms / 1000)
        draw_text(surface, chart.title or entry.path.stem, 40, WHITE, (x, y + 36))
        draw_text(surface, f'BPM {chart.bpm:g}　音符 {len(chart.notes)}　長度 {seconds // 60}:{seconds % 60:02d}',
                  26, WHITE, (x, y + 100))
        wave = wave_file(chart)
        if wave is not None:
            draw_text(surface, f'音訊　{wave.name}', 26, WHITE, (x, y + 144))
        elif chart.wave is None:
            draw_text(surface, '音訊　節拍器', 26, WHITE, (x, y + 144))
        else:
            draw_text(surface, f'找不到 {chart.wave.name}，改用節拍器', 26, AMBER, (x, y + 144))
        if entry.warnings:
            draw_text(surface, f'{len(entry.warnings)} 處音符間隔太短，板子可能打不到（詳見主控台）',
                      22, AMBER, (x, y + 188))

    def draw_settings(self, surface, x, y):
        config = self.game.config
        draw_text(surface, f'板子對齊　{config.align.value}', 26, WHITE, (x, y))
        offsets = '　'.join(f'{name} {config.offset_ms(column):+.0f}' for column, name in COLUMN_NAMES.items())
        draw_text(surface, f'校正值　{offsets} ms', 22, DIM, (x, y + 40))


class PlayScene:
    def __init__(self, game: Game, chart: Chart, clock=time.perf_counter):
        self.game = game
        self.session = PlaySession(chart)
        load_track(chart)
        self.clock = SongClock(game.config.audio_offset_ms, clock)
        self.log = BoardLog(game.log_dir, chart)
        self.fallbacks = 0

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            pygame.mixer.music.stop()
            self.log.close()
            return SelectScene(self.game)
        if key in KEYS:
            now = self.clock.now_ms()
            self.session.hit(Hit(now - self.game.config.key_offset_ms, KEYS[key], 'key'), now)
        return self

    def frame(self, surface, board_hits):
        self.clock.tick()
        now = self.clock.now_ms()
        config = self.game.config
        for board_hit in board_hits:
            times = board_song_ms(board_hit, self.clock.origin_ms, config.board_offset_ms)
            t, used = pick(times, config.align)
            self.fallbacks += used is not config.align
            judged = self.session.hit(Hit(t, board_hit.kind, 'board'), now)
            self.log.write(board_hit, times, used, judged)
        self.session.update(now, self.game.grace_ms)
        self.session.draw(surface, now)
        if self.session.finished:
            pygame.mixer.music.fadeout(800)
            self.log.close()
            return ResultScene(self.game, self.session.chart, self.session.judge, self.log.path, self.fallbacks)
        return self


class ResultScene:
    def __init__(self, game: Game, chart: Chart, judge: Judge, log_path: Path | None = None, fallbacks: int = 0):
        self.game = game
        self.chart = chart
        self.judge = judge
        self.log_path = log_path
        self.fallbacks = fallbacks

    def on_key(self, key):
        if key == pygame.K_SPACE:
            return PlayScene(self.game, self.chart)
        if key == pygame.K_ESCAPE:
            return SelectScene(self.game)
        return self

    def frame(self, surface, board_hits):
        judge = self.judge
        surface.fill(BG)
        draw_text(surface, '結算', 30, DIM, (W // 2, 70), 'center')
        draw_text(surface, self.chart.title, 44, WHITE, (W // 2, 126), 'center')
        draw_text(surface, str(judge.score), 96, GRADE_COLOR[Grade.GOOD], (W // 2, 240), 'center')
        for row, grade in enumerate(Grade):
            y = 340 + row * 56
            draw_text(surface, grade.value, 40, GRADE_COLOR[grade], (W // 2 - 40, y), 'midright')
            draw_text(surface, str(judge.counts[grade]), 40, WHITE, (W // 2 + 40, y), 'midleft')
        draw_text(surface, f'最大連擊 {judge.max_combo}', 32, WHITE, (W // 2, 520), 'center')
        if self.fallbacks:
            draw_text(surface, f'板端時鐘尚未同步，{self.fallbacks} 下改用接收時間判定', 22, AMBER, (W // 2, 566), 'center')
        if self.log_path is not None:
            draw_text(surface, f'板子紀錄　{self.log_path.parent.name}/{self.log_path.name}', 22, DIM, (W // 2, 600), 'center')
        draw_text(surface, 'Space 再玩一次　Esc 返回選曲', 24, DIM, (W // 2, H - STATUS_H - 40), 'center')
        return self


class CalibrationScene:
    """Tap along with a metronome; each column's median offset can replace its calibrated value."""

    def __init__(self, game: Game, clock=time.perf_counter):
        self.game = game
        self.cal = Calibration()
        wav = taiko_sound.metronome_wav(CAL_BPM, 0, self.cal.beats_ms[-1] + CAL_BEAT_MS / 2)
        pygame.mixer.music.load(io.BytesIO(wav), 'wav')
        self.clock = SongClock(game.config.audio_offset_ms, clock)
        self.done = False

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            pygame.mixer.music.stop()
            return SelectScene(self.game)
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.done:
            medians = self.cal.medians()
            if medians:
                self.game.update_config(self.game.config.calibrated(medians))
            return SelectScene(self.game)
        if key in KEYS and not self.done:
            hit_sounds()[KEYS[key]].play()
            raw = self.clock.now_ms()
            self.cal.add({KEY: raw}, raw - self.game.config.key_offset_ms)
        return self

    def frame(self, surface, board_hits):
        self.clock.tick()
        now = self.clock.now_ms()
        if not self.done:
            # No hit sound for board swings here: hearing it ~250 ms late would pull the player off the beat.
            origin, offsets = self.clock.origin_ms, self.game.config.board_offset_ms
            for hit in board_hits:
                corrected, _ = pick(board_song_ms(hit, origin, offsets), Align.BOARD_CLOCK)
                self.cal.add(board_song_ms(hit, origin, dict.fromkeys(Align, 0.0)), corrected)
            self.done = now > self.cal.beats_ms[-1] + WINDOW_MS + self.game.grace_ms
        self.draw(surface, now)
        return self

    def draw(self, surface, now):
        cal, config = self.cal, self.game.config
        surface.fill(BG)
        draw_text(surface, '校正', 56, WHITE, (64, 36))
        draw_text(surface, f'節拍器 BPM {CAL_BPM}：先聽 {CAL_COUNT_IN} 拍，再跟著後面 {CAL_BEATS} 拍各打一下'
                           '（鍵盤 F J D K 或板子揮動，可同時）', 24, DIM, (68, 108))
        first = cal.beats_ms[0]
        label = '完成' if self.done else '打！' if now > first - CAL_BEAT_MS / 2 else '預備'
        draw_text(surface, label, 64, AMBER if label == '打！' else WHITE, (W - 64, 40), 'topright')

        beat_now = math.floor(now / CAL_BEAT_MS)
        flash = fade(now - beat_now * CAL_BEAT_MS, 300)
        for k in range(CAL_COUNT_IN + CAL_BEATS):
            center = (130 + k * 92, 186)
            r = 10 if k < CAL_COUNT_IN else 18
            pygame.draw.circle(surface, mix(LANE_BG, WHITE, flash) if k == beat_now else LANE_BG, center, r)
            pygame.draw.circle(surface, DIM if k < CAL_COUNT_IN else WHITE, center, r, 2)

        columns = {KEY: 470, Align.RECEIVE: 760, Align.BOARD_CLOCK: 1060}
        top = 244
        draw_text(surface, '拍', 24, DIM, (150, top), 'midtop')
        for column, x in columns.items():
            name = COLUMN_NAMES[column]
            draw_text(surface, name if column == KEY else f'板子 {name}', 24, DIM, (x, top), 'midtop')
        for i in range(CAL_BEATS):
            y = top + 40 + i * 32
            draw_text(surface, str(i + 1), 24, WHITE, (150, y), 'midtop')
            for column, x in columns.items():
                offset = cal.offsets[column][i]
                draw_text(surface, '—' if offset is None else f'{offset:+.0f} ms', 24,
                          DIM if offset is None else WHITE, (x, y), 'midtop')

        y = top + 48 + CAL_BEATS * 32
        pygame.draw.line(surface, LANE_EDGE, (100, y - 6), (W - 100, y - 6), 1)
        draw_text(surface, '中位數', 24, DIM, (150, y + 4), 'midtop')
        draw_text(surface, '目前', 22, DIM, (150, y + 40), 'midtop')
        medians = cal.medians()
        for column, x in columns.items():
            n = len(cal.hits(column))
            if column in medians:
                draw_text(surface, f'{medians[column]:+.0f} ms', 28, GRADE_COLOR[Grade.GOOD], (x, y), 'midtop')
            else:
                draw_text(surface, f'{n} 下（需 {CAL_MIN_HITS} 下）', 22, DIM, (x, y + 4), 'midtop')
            draw_text(surface, f'{config.offset_ms(column):+.0f} ms', 22, DIM, (x, y + 40), 'midtop')

        if not self.done:
            hint = 'Esc 取消'
        elif medians:
            hint = f'Enter 儲存達 {CAL_MIN_HITS} 下的中位數　Esc 取消'
        else:
            hint = f'沒有來源達 {CAL_MIN_HITS} 下，Enter 不儲存　Esc 取消'
        draw_text(surface, hint, 24, WHITE if self.done else DIM, (W // 2, H - STATUS_H - 36), 'center')


def board_state(link: BoardLink) -> tuple[str, tuple[int, int, int]]:
    if link.error:
        return f'板子 無法監聽連接埠 {link.port}（調校 GUI 開著嗎？）鍵盤照常可玩', ERROR
    if not link.connected:
        return f'板子 未連線（等待連接埠 {link.port}）', DIM
    mode = {'EVENT_ONLY': '事件模式', None: '確認模式中'}.get(link.mode, f'{link.mode} 模式')
    return f'板子 已連線・{mode}　時鐘同步 {len(link.sync)} 筆', WHITE


def draw_status(surface, game: Game):
    pygame.draw.rect(surface, STATUS_BG, (0, H - STATUS_H, W, STATUS_H))
    y = H - STATUS_H // 2
    text, color = board_state(game.link)
    x = draw_text(surface, text, 18, color, (16, y), 'midleft').right
    draw_text(surface, f'對齊 {game.config.align.value}', 18, WHITE, (x + 28, y), 'midleft')
    if warning := game.link.warning:
        draw_text(surface, warning, 18, AMBER, (W - 16, y), 'midright')


def step(game: Game, scene, surface):
    """One frame of any scene: board input, the scene, then the status line on top."""
    scene = scene.frame(surface, game.link.poll())
    draw_status(surface, game)
    return scene


def run(screen, game: Game):
    clock = pygame.time.Clock()
    scene = SelectScene(game)
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN:
                scene = scene.on_key(event.key)
                if scene is None:
                    return
        scene = step(game, scene, screen)
        pygame.display.flip()
        clock.tick(120)


def main():
    config = load_config(LOCAL_CONFIG)
    init_audio()
    pygame.init()
    screen = pygame.display.set_mode(SIZE)
    pygame.display.set_caption('太鼓 Taiko')
    pygame.key.stop_text_input()
    font_path()
    link = BoardLink(config.port)
    link.start()
    try:
        run(screen, Game(load_entries(CHARTS), config, link))
    finally:
        link.stop()
        pygame.quit()


if __name__ == '__main__':
    main()
