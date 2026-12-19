"""Taiko game screen: pygame scenes, drawing, keyboard and board input, audio playback."""
import bisect
import csv
import dataclasses
import functools
import io
import json
import math
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pygame

import taiko_sound
from performance_log import PerformanceLog
from taiko_board import BoardLink, DualBoardLink
from taiko_core import (BOARD_MIN_GAP_MS, CAL_BEAT_MS, CAL_BPM, CAL_HITS, KEY, Align, Calibration, Chart, Grade, Hit,
                        Judge, Kind, board_song_ms, chart_warnings, nearest_dt, parse_tja, pick)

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
DRUM_R = 60
STATUS_H = 54
DETAIL_X = 632  # the select screen's right column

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

ALIGN_NAMES = {Align.RECEIVE: '收到時間', Align.BOARD_CLOCK: '板子時間'}  # what the player reads for each method
ALIGN_CHOICES = {Align.RECEIVE: '用電腦收到訊息的時間', Align.BOARD_CLOCK: '用板子記錄的揮擊時間（較準）'}
COLUMN_NAMES = {KEY: '鍵盤', **ALIGN_NAMES}  # calibrated offsets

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
    visual_offset_ms: float = 0.0  # notes, bar lines and ripples are drawn this much later; never moves judging
    key_offset_ms: float = 0.0
    board_offset_ms: dict[Align, float] = field(default_factory=lambda: {Align.RECEIVE: 230.0, Align.BOARD_CLOCK: 0.0})
    align: Align = Align.RECEIVE  # v1.0 validated path; board-clock sync remains experimental
    board_grace_ms: float = 400.0
    port: int = 8002
    left_port: int = 8003
    left_board_offset_ms: dict[Align, float] = field(default_factory=lambda: {Align.RECEIVE: 230.0, Align.BOARD_CLOCK: 0.0})

    def offsets_for(self, hand):
        return self.left_board_offset_ms if hand == "left" else self.board_offset_ms

    def offset_ms(self, column) -> float:
        return self.key_offset_ms if column == KEY else self.board_offset_ms[column]

    def calibrated(self, offsets, hand='right') -> 'Config':
        """Calibrated offsets replace the current ones, column by column."""
        def value(column):
            return round(offsets[column], 1) if column in offsets else (self.key_offset_ms if column == KEY else self.offsets_for(hand)[column])
        board_key = "left_board_offset_ms" if hand == "left" else "board_offset_ms"
        return dataclasses.replace(self, key_offset_ms=value(KEY), **{board_key: {a: value(a) for a in Align}})

    def uncalibrated(self) -> 'Config':
        """Every calibrated value back to its default; the timing method, grace and port stay."""
        default = Config()
        return dataclasses.replace(self, visual_offset_ms=default.visual_offset_ms, key_offset_ms=default.key_offset_ms,
                                   board_offset_ms=default.board_offset_ms, left_board_offset_ms=default.left_board_offset_ms)


def _port(value) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise ValueError(port)
    return port


CONFIG_KEYS = {
    'visual_offset_ms': float,
    'key_offset_ms': float,
    'board_offset_ms': lambda v: {a: float(v.get(a.value, Config().board_offset_ms[a])) for a in Align},
    'align': Align,
    'board_grace_ms': float,
    'port': _port,
    'left_port': _port,
    'left_board_offset_ms': lambda v: {a: float(v.get(a.value, Config().left_board_offset_ms[a])) for a in Align},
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
    offsets = dict(config.board_offset_ms)
    for align, value in offsets.items():
        if not math.isfinite(value) or abs(value) > 1000:
            print(f'{path.name}: ignoring implausible {align.value} calibration {value}; recalibrate with C')
            offsets[align] = Config().board_offset_ms[align]
    left_offsets = dict(config.left_board_offset_ms)
    for align, value in left_offsets.items():
        if not math.isfinite(value) or abs(value) > 1000:
            left_offsets[align] = Config().left_board_offset_ms[align]
    if config.left_port == config.port:
        config = dataclasses.replace(config, left_port=8003 if config.port != 8003 else 8002)
    config = dataclasses.replace(config, board_offset_ms=offsets, left_board_offset_ms=left_offsets)
    print(f'{path.name}: {config_json(config)}')
    return config


def config_json(config: Config) -> dict:
    return {
        'visual_offset_ms': config.visual_offset_ms,
        'key_offset_ms': config.key_offset_ms,
        'board_offset_ms': {a.value: ms for a, ms in config.board_offset_ms.items()},
        'align': config.align.value,
        'board_grace_ms': config.board_grace_ms,
        'port': config.port,
        'left_port': config.left_port,
        'left_board_offset_ms': {a.value: ms for a, ms in config.left_board_offset_ms.items()},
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
    pygame.mixer.music.set_volume(0.375 if path is not None and path.name == 'ninja-adventure-2.ogg' else 1.0)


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
        self.performance = PerformanceLog(log_dir, enabled=False)
        self.selected = 0

    def update_config(self, config: Config):
        self.config = config
        save_config(self.config_path, config)

    @property
    def grace_ms(self) -> float:
        if not self.link.connected:
            return 0.0
        # Only corrected sample-clock events can recover their original hit time.
        # Bound the late-event wait; RECEIVE behavior and immediate feedback are unchanged.
        if self.config.align is Align.BOARD_CLOCK and self.link.sample_clock_ready:
            return max(self.config.board_grace_ms, 2000.0)
        return self.config.board_grace_ms


class SongClock:
    """Song time from a host clock in seconds: 0 when the track starts playing."""

    def __init__(self, clock=time.perf_counter, loops: int = 0):
        self.clock = clock
        self.loops = loops
        self.start_s = clock() + LEAD_IN_MS / 1000
        self.playing = False

    def tick(self):
        if not self.playing and self.clock() >= self.start_s:
            pygame.mixer.music.play(self.loops)
            self.start_s = self.clock()
            self.playing = True

    @property
    def origin_ms(self) -> float:
        """Host ms of song time 0."""
        return self.start_s * 1000

    def now_ms(self) -> float:
        return self.clock() * 1000 - self.origin_ms


LOG_FIELDS = ('wall_time', 'event_id', 'kind', 'peak_ms', 'recv_host_ms', 'song_ms_receive', 'song_ms_board_clock',
              'dt_receive', 'dt_board_clock', 'align', 'grade', 'device_id', 'hand', 'generation', 'sample_epoch', 'processed_host_ms', 'host_queue_ms')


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
        processed_ms = time.perf_counter() * 1000
        self._writer.writerow([
            datetime.now().isoformat(timespec='milliseconds'), hit.event_id, hit.kind.name, hit.peak_ms,
            csv_ms(hit.host_ms[Align.RECEIVE]), csv_ms(times[Align.RECEIVE]), csv_ms(times[Align.BOARD_CLOCK]),
            csv_ms(dts[Align.RECEIVE]), csv_ms(dts[Align.BOARD_CLOCK]), used.value,
            judged[1].name if judged else '',
            hit.device_id, hit.hand, hit.generation,
            '' if hit.sample_epoch is None else hit.sample_epoch,
            csv_ms(processed_ms), csv_ms(max(0, processed_ms-hit.host_ms[Align.RECEIVE])),
        ])
        self._file.flush()

    def close(self):
        if self._file is not None:
            self._file.close()


def draw_drum(surface, center, flash, now_ms):
    """The drum, its rim lit by a KA and its face by a DON flashed in the last FLASH_MS."""
    don = fade(now_ms - flash[Kind.DON], FLASH_MS)
    ka = fade(now_ms - flash[Kind.KA], FLASH_MS)
    pygame.draw.circle(surface, OUTLINE, center, DRUM_R)
    pygame.draw.circle(surface, mix((150, 98, 60), (120, 215, 255), ka), center, DRUM_R - 3)
    pygame.draw.circle(surface, OUTLINE, center, 44)
    pygame.draw.circle(surface, mix((232, 218, 190), (255, 90, 50), don), center, 42)


class PlaySession:
    hint = 'F J 咚　D K 咖　Esc 返回選曲'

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
            self.burst = self.popup = (now_ms, judged[1])
        self.vanished = set(self.judge.hit_notes)
        return judged

    def update(self, now_ms: float, grace_ms: float = 0):
        self.now_ms = now_ms
        if self.judge.expire(now_ms, grace_ms):
            self.popup = (now_ms, Grade.BAD)

    def hud(self) -> tuple[str, int, list[tuple[str, tuple[int, int, int]]]]:
        """The score text, the combo and the stats line under the progress bar."""
        judge = self.judge
        return f'{judge.score:,}', judge.combo, [(f'{g.value} {judge.counts[g]}', GRADE_COLOR[g]) for g in Grade]

    def draw(self, surface: pygame.Surface, now_ms: float, visual_offset_ms: float):
        chart = self.chart
        score, combo, stats = self.hud()
        seen_ms = now_ms - visual_offset_ms  # the song time notes, bar lines and the lead-in are drawn at
        surface.fill(BG)
        draw_text(surface, chart.title, 32, WHITE, (24, 18))
        draw_text(surface, score, 48, WHITE, (W - 24, 12), 'topright')

        pygame.draw.rect(surface, LANE_BG, (PANEL_W, LANE_TOP, W - PANEL_W, LANE_H))
        for y in (LANE_TOP, LANE_TOP + LANE_H - 1):
            pygame.draw.line(surface, LANE_EDGE, (PANEL_W, y), (W, y), 2)
        for t in chart.measure_ms:
            x = round(JUDGE_X + (t - seen_ms) * PX_PER_MS)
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
            x = JUDGE_X + (note.t_ms - seen_ms) * PX_PER_MS
            if i not in self.vanished and -2 * NOTE_R < x < W + 2 * NOTE_R:
                draw_note(surface, note.kind, (round(x), LANE_Y))

        pygame.draw.rect(surface, PANEL, (0, LANE_TOP, PANEL_W, LANE_H))
        draw_drum(surface, (PANEL_W // 2, LANE_Y), self.flash, now_ms)

        popup_t, popup_grade = self.popup
        if k := fade(now_ms - popup_t, POPUP_MS):
            draw_text(surface, popup_grade.value, 44, GRADE_COLOR[popup_grade],
                      (JUDGE_X, round(LANE_TOP + 14 - 34 * (1 - k))), 'midbottom', round(255 * min(1, 2 * k)))
        if combo >= 3:
            draw_text(surface, str(combo), 52, WHITE, (PANEL_W // 2, LANE_TOP - 22), 'midbottom')
            draw_text(surface, '連擊', 22, DIM, (PANEL_W // 2, LANE_TOP - 2), 'midbottom')

        bar_y = LANE_TOP + LANE_H + 14
        progress = min(1.0, max(0.0, now_ms / chart.end_ms))
        pygame.draw.rect(surface, (52, 50, 62), (PANEL_W, bar_y, W - PANEL_W - 24, 6))
        pygame.draw.rect(surface, (205, 205, 215), (PANEL_W, bar_y, round((W - PANEL_W - 24) * progress), 6))
        x = PANEL_W
        for text, color in stats:
            x = draw_text(surface, text, 24, color, (x, bar_y + 22)).right + 28

        if seen_ms < 0:
            draw_text(surface, '準備', 72, WHITE, ((JUDGE_X + W) // 2, LANE_Y), 'center')
        draw_text(surface, self.hint, 22, DIM, (W // 2, H - STATUS_H - 30), 'center')


class SelectScene:
    def __init__(self, game: Game):
        self.game = game
        self.confirming_reset = False  # R asks first; only Enter or Esc answer it

    def on_key(self, key):
        game, entries = self.game, self.game.entries
        if self.confirming_reset:
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if game.config_path.exists():
                    shutil.copyfile(game.config_path, game.config_path.with_suffix(game.config_path.suffix + '.bak'))
                game.update_config(game.config.uncalibrated())
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
                self.confirming_reset = False
            return self
        if key == pygame.K_r:
            self.confirming_reset = True
        if key == pygame.K_ESCAPE:
            return None
        if key in (pygame.K_UP, pygame.K_DOWN) and entries:
            game.selected = (game.selected + (1 if key == pygame.K_DOWN else -1)) % len(entries)
        if key == pygame.K_TAB:
            game.update_config(dataclasses.replace(game.config, align=next(a for a in Align if a is not game.config.align)))
        if key == pygame.K_c:
            return CalibrationScene(game)
        if key == pygame.K_v:
            return SyncScene(game)
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and entries:
            chart = entries[game.selected].chart
            if chart is not None:
                return PlayScene(game, chart)
        return self

    def frame(self, surface, board_hits):
        entries = self.game.entries
        surface.fill(BG)
        draw_text(surface, '太鼓 Taiko', 56, WHITE, (64, 36))
        if self.confirming_reset:
            self.draw_reset_question(surface)
            return self
        draw_text(surface, '選擇譜面', 26, DIM, (68, 108))
        if not entries:
            draw_text(surface, f'{CHARTS.name} 資料夾裡沒有譜面檔（.tja）', 30, ERROR, (68, 180))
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
        self.draw_settings(surface, DETAIL_X, 410)

        draw_text(surface, '換電腦或螢幕時：先按 C 量打擊延遲，再按 V 對齊聲音和畫面　R 把校正值改回預設', 22, DIM,
                  (64, H - STATUS_H - 138))
        draw_text(surface, '↑ ↓ 選曲　Enter / Space 開始　C 打擊延遲校正　V 聲音畫面同步　Tab 切換板子的計時方式　Esc 離開',
                  24, DIM, (64, H - STATUS_H - 102))
        y = H - STATUS_H - 46
        draw_note(surface, Kind.DON, (80, y), 14)
        x = draw_text(surface, 'F  J  咚 DON', 24, WHITE, (106, y), 'midleft').right + 48
        draw_note(surface, Kind.KA, (x, y), 14)
        draw_text(surface, 'D  K  咖 KA', 24, WHITE, (x + 26, y), 'midleft')
        return self

    def draw_reset_question(self, surface):
        config, default = self.game.config, Config().uncalibrated()
        box = pygame.Rect(0, 0, 860, 430)
        box.center = (W // 2, (H - STATUS_H) // 2)
        pygame.draw.rect(surface, (40, 36, 50), box, border_radius=12)
        pygame.draw.rect(surface, AMBER, box, 2, border_radius=12)
        x, y = box.x + 40, box.y + 30
        draw_text(surface, '要把校正值全部改回預設嗎？', 32, WHITE, (x, y))
        rows = [('打擊延遲（鍵盤）', config.key_offset_ms, default.key_offset_ms)]
        rows += [(f'打擊延遲（板子，{ALIGN_NAMES[a]}）', config.board_offset_ms[a], default.board_offset_ms[a]) for a in Align]
        rows += [(f'打擊延遲（左手，{ALIGN_NAMES[a]}）', config.left_board_offset_ms[a], default.left_board_offset_ms[a]) for a in Align]
        rows.append(('聲音畫面偏移', config.visual_offset_ms, default.visual_offset_ms))
        for row, (name, now, then) in enumerate(rows):
            draw_text(surface, f'{name}　{now:+.0f} ms → {then:+.0f} ms', 24, WHITE, (x, y + 60 + 36 * row))
        draw_text(surface, '板子計時方式不會改。原本的值會備份成 taiko_local.json.bak', 22, DIM, (x, y + 300))
        draw_text(surface, 'Enter 改回預設　Esc 取消', 26, AMBER, (x, y + 344))

    def draw_details(self, surface, entry):
        x, y = DETAIL_X, 164
        draw_text(surface, entry.path.name, 24, DIM, (x, y))
        if entry.chart is None:
            draw_text(surface, '這個譜面檔有錯，遊戲讀不進來：', 24, ERROR, (x, y + 44))
            draw_text(surface, entry.error, 22, ERROR, (x, y + 80))
            return
        chart = entry.chart
        seconds = round(chart.end_ms / 1000)
        draw_text(surface, chart.title or entry.path.stem, 40, WHITE, (x, y + 34))
        draw_text(surface, f'BPM {chart.bpm:g}　音符 {len(chart.notes)}　長度 {seconds // 60}:{seconds % 60:02d}',
                  26, WHITE, (x, y + 96))
        wave = wave_file(chart)
        if wave is not None:
            draw_text(surface, f'音樂　{wave.name}', 26, WHITE, (x, y + 136))
        elif chart.wave is None:
            draw_text(surface, '音樂　節拍器', 26, WHITE, (x, y + 136))
        else:
            draw_text(surface, f'找不到音樂檔 {chart.wave.name}，改放節拍器', 26, AMBER, (x, y + 136))
        if entry.warnings:
            draw_text(surface, f'有 {len(entry.warnings)} 處音符間隔不到 {BOARD_MIN_GAP_MS / 1000:g} 秒，板子可能來不及偵測',
                      22, AMBER, (x, y + 178))
            draw_text(surface, '（清單印在終端機）', 22, AMBER, (x, y + 206))

    def draw_settings(self, surface, x, y):
        config = self.game.config
        clock, receive = (config.board_offset_ms[a] for a in (Align.BOARD_CLOCK, Align.RECEIVE))
        draw_text(surface, f'板子計時方式　{ALIGN_CHOICES[config.align]}', 26, WHITE, (x, y))
        label = draw_text(surface, '打擊延遲　', 22, DIM, (x, y + 42))
        draw_text(surface, f'鍵盤 {config.key_offset_ms:+.0f} ms', 22, DIM, label.topright)
        draw_text(surface, f'右手 {config.board_offset_ms[config.align]:+.0f} ms ／ 左手 {config.left_board_offset_ms[config.align]:+.0f} ms（目前計時）', 22, DIM, (label.right, y + 70))
        draw_text(surface, f'聲音畫面偏移　{config.visual_offset_ms:+.0f} ms', 22, DIM, (x, y + 102))


class PlayScene:
    def __init__(self, game: Game, chart: Chart, clock=time.perf_counter):
        self.game = game
        self.session = PlaySession(chart)
        load_track(chart)
        self.clock = SongClock(clock)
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
            times = board_song_ms(board_hit, self.clock.origin_ms, config.offsets_for(board_hit.hand))
            t, used = pick(times, config.align)
            self.fallbacks += used is not config.align
            judged = self.session.hit(Hit(t, board_hit.kind, 'board'), now)
            self.log.write(board_hit, times, used, judged)
        self.session.update(now, self.game.grace_ms)
        self.session.draw(surface, now, config.visual_offset_ms)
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
        draw_text(surface, f'{judge.score:,}', 96, GRADE_COLOR[Grade.GOOD], (W // 2, 240), 'center')
        for row, grade in enumerate(Grade):
            y = 340 + row * 56
            draw_text(surface, grade.value, 40, GRADE_COLOR[grade], (W // 2 - 40, y), 'midright')
            draw_text(surface, str(judge.counts[grade]), 40, WHITE, (W // 2 + 40, y), 'midleft')
        draw_text(surface, f'最大連擊 {judge.max_combo}', 32, WHITE, (W // 2, 520), 'center')
        if self.fallbacks:
            draw_text(surface, f'有 {self.fallbacks} 下揮擊發生時，遊戲還沒對準板子的時鐘，這幾下改用收到訊息的時間判定',
                      22, AMBER, (W // 2, 566), 'center')
        if self.log_path is not None:
            draw_text(surface, f'這次的板子揮擊紀錄存在 {self.log_path.parent.name}/{self.log_path.name}', 22, DIM,
                      (W // 2, 600), 'center')
        draw_text(surface, 'Space 再玩一次　Esc 返回選曲', 24, DIM, (W // 2, H - STATUS_H - 40), 'center')
        return self


CAL_TRACK_MS = 100 * CAL_BEAT_MS  # a whole number of beats, so the looping track keeps the beat
CAL_CENTER = (380, 420)
CAL_TEXT_X = 660  # right of the widest ripple
RIPPLE_PX_PER_MS = 0.3  # a hit 20 ms late rings 6 px inside its click
LABEL_MS = 900
CLICK_RIPPLE = WHITE
DROPPED = (92, 92, 106)  # the lowest and highest hit, left out of the calibrated offset
CAL_SOURCES = {  # name, columns (the first counts the source's hits), ripple color
    'key': ('鍵盤', (KEY,), AMBER),
    'board': ('板子', tuple(Align), (90, 190, 250)),
}
CAL_LEGEND = (('白圈＝節拍聲', CLICK_RIPPLE), ('橘圈＝鍵盤打擊', CAL_SOURCES['key'][2]),
              ('藍圈＝收到板子打擊', CAL_SOURCES['board'][2]))


def offset_text(dt_ms: float) -> str:
    ms = round(dt_ms)
    return f'{ms:+d} ms {"晚" if ms > 0 else "早"}' if ms else '0 ms'


def draw_ripple(surface, age_ms, color):
    """A ring that leaves the drum's edge at age 0 and fades out over one beat."""
    if k := fade(age_ms, CAL_BEAT_MS):
        pygame.draw.circle(surface, mix(BG, color, k), CAL_CENTER, round(DRUM_R + age_ms * RIPPLE_PX_PER_MS),
                           max(1, round(5 * k)))


class CalibrationScene:
    """打擊延遲校正: hit along with a metronome that runs until both sources have CAL_HITS hits, or Esc. A ring ripples
    from the drum at each click and at each hit's song time, so a late hit's ring trails inside its click's.
    Board receipt feedback is immediate; numerical calibration still uses event times.
    A source saves its trimmed mean raw offset the moment it is done."""

    def __init__(self, game: Game, clock=time.perf_counter, hand="right"):
        self.hand = hand
        self.game = game
        self.before = game.config
        self.cal = Calibration()
        pygame.mixer.music.load(io.BytesIO(taiko_sound.metronome_wav(CAL_BPM, 0, CAL_TRACK_MS)), 'wav')
        self.clock = SongClock(clock, loops=-1)
        self.stopped_ms: float | None = None  # song time the metronome stopped at
        self.hits: list[tuple[float, str]] = []  # (song ms, source) of every hit, for its ripple
        self.label = (-math.inf, '', WHITE)  # (when, text, color) of the last hit that landed on a click
        # A corrupt old receive offset must not move calibration several beats into the future.
        self.cal_offsets = dict(game.config.offsets_for(self.hand))
        for align, value in self.cal_offsets.items():
            if not math.isfinite(value) or abs(value) > 1000:
                self.cal_offsets[align] = Config().board_offset_ms[align]
        self.feedback = {Kind.DON: -math.inf, Kind.KA: -math.inf}

    def on_key(self, key):
        if key in (pygame.K_l, pygame.K_r):
            return CalibrationScene(self.game, self.clock.clock, hand="left" if key == pygame.K_l else "right")
        if key in (pygame.K_ESCAPE, pygame.K_SPACE):
            pygame.mixer.music.stop()
            return SelectScene(self.game) if key == pygame.K_ESCAPE else CalibrationScene(self.game, self.clock.clock, hand=self.hand)
        if key in KEYS:
            hit_sounds()[KEYS[key]].play()
            now = self.clock.now_ms()
            corrected = now - self.game.config.key_offset_ms
            self.hit('key', {KEY: now}, corrected, corrected, now)
        return self

    def hit(self, source, raw_ms, corrected_ms, shown_ms, now_ms, feedback_ms=None):
        """corrected_ms picks the click and raw_ms is recorded on it. shown_ms is the
        numerical error; optional feedback_ms keeps board receipt feedback immediate."""
        _, columns, color = CAL_SOURCES[source]
        self.hits.append((shown_ms if feedback_ms is None else feedback_ms, source))
        click = self.cal.add(raw_ms, corrected_ms)
        if click is None:
            return
        self.label = (now_ms, offset_text(shown_ms - click * CAL_BEAT_MS), color)
        if self.cal.done(columns[0]):
            means = {column: mean for column in columns if (mean := self.cal.trimmed_mean(column)) is not None}
            self.game.update_config(self.game.config.calibrated(means, hand=self.hand))
            # Keep clicking after one source is done, so the player can go on to calibrate the other.
            if all(self.cal.done(cols[0]) for _, cols, _ in CAL_SOURCES.values()):
                pygame.mixer.music.stop()
                self.stopped_ms = now_ms

    def frame(self, surface, board_hits):
        self.clock.tick()
        now = self.clock.now_ms()
        origin, config = self.clock.origin_ms, self.game.config
        for board_hit in board_hits:
            if board_hit.hand != self.hand:
                continue
            # No hit sound for board swings here: hearing it ~250 ms late would pull the player off the beat.
            times = board_song_ms(board_hit, origin, self.cal_offsets)
            # Receipt feedback is independent of historical judging/calibration timestamps.
            self.feedback[board_hit.kind] = now
            self.hit('board', board_song_ms(board_hit, origin, dict.fromkeys(Align, 0.0)),
                     pick(times, Align.BOARD_CLOCK)[0], pick(times, config.align)[0], now,
                     feedback_ms=now - config.visual_offset_ms)
        self.draw(surface, now)
        return self

    def result(self, column) -> list[str]:
        hits, dropped, mean = self.cal.hits(column), self.cal.dropped(column), self.cal.trimmed_mean(column)
        if mean is None:
            return [f'有 {CAL_HITS - len(hits)} 下沒有{COLUMN_NAMES[column]}，{COLUMN_NAMES[column]}的設定不變']
        kept = [h for i, h in enumerate(hits) if i not in dropped]
        return [f'去掉最快和最慢各一下，其餘 {len(kept)} 下平均 {mean:+.0f} ms',
                f'這 {len(kept)} 下最多相差 {max(kept) - min(kept):.0f} ms　'
                f'設定從 {(self.before.key_offset_ms if column == KEY else self.before.offsets_for(self.hand)[column]):+.0f} 改成 {(self.game.config.key_offset_ms if column == KEY else self.game.config.offsets_for(self.hand)[column]):+.0f} ms']

    def draw(self, surface, now_ms):
        cal = self.cal
        seen_ms = now_ms - self.game.config.visual_offset_ms  # the song time the ripples are drawn at
        surface.fill(BG)
        draw_text(surface, '打擊延遲校正 · ' + ('左手' if self.hand == 'left' else '右手') + '（L / R 切換）', 46, WHITE, (64, 36))
        draw_text(surface, f'量你打下去到遊戲收到之間的延遲。聽節拍聲，鍵盤和板子各打滿 {CAL_HITS} 下，遊戲會自動存起來',
                  24, DIM, (68, 108))

        last = math.floor(seen_ms / CAL_BEAT_MS)
        for click in (last - 1, last):
            if click >= 0 and (self.stopped_ms is None or click * CAL_BEAT_MS <= self.stopped_ms):
                draw_ripple(surface, seen_ms - click * CAL_BEAT_MS, CLICK_RIPPLE)
        for t, source in self.hits:
            draw_ripple(surface, seen_ms - t, CAL_SOURCES[source][2])
        draw_drum(surface, CAL_CENTER, self.feedback, now_ms)
        draw_text(surface, '聽節拍聲，在響的時候打', 40, WHITE, (CAL_CENTER[0], 146), 'midtop')

        x = CAL_TEXT_X
        label_t, text, color = self.label
        if k := fade(now_ms - label_t, LABEL_MS):
            draw_text(surface, text, 56, color, (x, 146), alpha=round(255 * min(1, 2 * k)))
        legend_x = x
        for text, color in CAL_LEGEND:
            legend_x = draw_text(surface, text, 22, color, (legend_x, 236), 'midleft').right + 22
        for top, (name, columns, color) in zip((280, 420), CAL_SOURCES.values()):
            n, done = cal.count(columns[0]), cal.done(columns[0])
            draw_text(surface, f'{name}　{"已儲存" if done else f"{n} / {CAL_HITS}"}', 28, color if n else DIM, (x, top))
            for row, column in enumerate(columns if n else ()):
                y = top + 40 + row * 86
                hit_x = x if column == KEY else draw_text(surface, COLUMN_NAMES[column], 20, DIM, (x, y)).right + 14
                dropped = cal.dropped(column)
                for i, offset in enumerate(cal.hits(column)):
                    rect = draw_text(surface, f'{offset:+.0f}', 20, DROPPED if i in dropped else WHITE if dropped else DIM,
                                     (hit_x, y))
                    if i in dropped:
                        pygame.draw.line(surface, DROPPED, rect.midleft, rect.midright, 2)
                    hit_x = rect.right + 12
                for line, text in enumerate(self.result(column) if done else ()):
                    draw_text(surface, text, 22, WHITE, (x, y + 26 + 26 * line))
        hint = 'Space 再校正一次　Esc 回選曲' if self.stopped_ms is not None else \
            f'用 F J D K 或揮板子都可以，咚咖都算　Space 重來　Esc 回選曲（已打滿 {CAL_HITS} 下的會保留）'
        draw_text(surface, hint, 22, DIM, (W // 2, H - STATUS_H - 30), 'center')


# One note per beat from song time 0, so the notes fall on Calibration's clicks.
SYNC_CHART = parse_tja(f'TITLE:聲音畫面同步\nBPM:{CAL_BPM}\n#START\n' + '1111,\n' * 16 + '#END\n', HERE)
SYNC_NOTE_MS = tuple(note.t_ms for note in SYNC_CHART.notes)
SYNC_LIMIT_MS = 300
SYNC_FIELD = pygame.Rect(470, 460, 180, 60)
SYNC_CONFIRM = pygame.Rect(680, 460, 140, 60)
SYNC_CANCEL = pygame.Rect(840, 460, 140, 60)
SYNC_AUTO = pygame.Rect(470, 540, 200, 50)
SYNC_BUTTONS = ((SYNC_CONFIRM, pygame.K_RETURN), (SYNC_CANCEL, pygame.K_ESCAPE), (SYNC_AUTO, pygame.K_a))
SYNC_LINES = [('↑ ↓ 調 1 ms，也可以直接輸入數字', DIM), (f'範圍 -{SYNC_LIMIT_MS} ~ +{SYNC_LIMIT_MS} ms', DIM),
              ('數字越大，音符越晚碰到圈圈', DIM)]
DIGITS = {getattr(pygame, f'K_{d}'): str(d) for d in range(10)} | {getattr(pygame, f'K_KP{d}'): str(d) for d in range(10)}


class SyncSession(PlaySession):
    """The metronome chart on the play screen, drawn offset_ms late. Nothing is judged: each note vanishes into a
    良 burst when it is drawn on the circle, so the picture marks the moment the click should sound.

    While auto runs (自動偵測) the hits of each source are recorded in its column: the keyboard's, or the active
    timing method's for the board."""

    def __init__(self, offset_ms: int, board_column: Align):
        super().__init__(SYNC_CHART)
        self.offset_ms = offset_ms
        self.columns = {'key': KEY, 'board': board_column}
        self.auto: Calibration | None = None
        self.result = ''  # what the last auto run found, shown until the next edit

    @property
    def hint(self):
        if self.auto is not None:
            return '用 F J D K 或揮板子都可以，咚咖都算　Esc 停止自動偵測'
        return '調整數字，讓音符碰到圈圈的那一刻剛好響一聲　Enter 儲存　Esc 取消'

    def hud(self):
        if self.auto is not None:
            lines = [('聲音已關。用右手或鍵盤，看音符碰圈時打', AMBER),
                     *((f'{name} {self.auto.count(self.columns[source])} / {CAL_HITS}', color)
                       for source, (name, _, color) in CAL_SOURCES.items())]
        else:
            lines = [(self.result, AMBER)] if self.result else SYNC_LINES
        return f'{self.offset_ms:+d} ms', 0, lines

    def draw(self, surface, now_ms, visual_offset_ms):
        passed = bisect.bisect_right(SYNC_NOTE_MS, now_ms - visual_offset_ms)
        self.vanished = set(range(passed))
        if passed:
            self.burst = (SYNC_NOTE_MS[passed - 1] + visual_offset_ms, Grade.GOOD)
        super().draw(surface, now_ms, visual_offset_ms)


class SyncScene:
    """聲音畫面同步: set visual_offset_ms live, with Up/Down or by typing it, until each note reaches the circle on its
    click. The chart loops.

    自動偵測 finds it instead: with the clicks muted the player hits when a note reaches the circle, so a hit's raw
    offset (song time before input calibration minus the note) is D + V + I, where D is visual_offset_ms, V the
    display latency and I the source's input latency. 打擊延遲校正 measured J = A + I for the source, A being the
    audio latency, so notes reach the circle with the sound at D = A - V = J + D - raw."""

    def __init__(self, game: Game, clock=time.perf_counter):
        self.game = game
        self.host_clock = clock
        self.session = SyncSession(round(max(-SYNC_LIMIT_MS, min(SYNC_LIMIT_MS, game.config.visual_offset_ms))),
                                   game.config.align)
        self.text = str(self.session.offset_ms)
        self.selected = True  # the field's text is selected: the next edit replaces it
        self.restart()

    def restart(self):
        load_track(SYNC_CHART)
        self.clock = SongClock(self.host_clock)

    def set_auto(self, auto: Calibration | None):
        """Start (a fresh Calibration) or stop auto; the clicks are muted while it runs."""
        self.session.auto = auto
        pygame.mixer.music.set_volume(1.0 if auto is None else 0.0)

    def edit(self, text: str):
        """Take the field's new text if it is a whole number in range, or a number still being typed."""
        if text not in ('', '-'):
            try:
                value = int(text)
            except ValueError:
                return
            if abs(value) > SYNC_LIMIT_MS:
                return
            self.session.offset_ms = value
        self.text = text
        self.selected = False
        self.session.result = ''

    def close(self, save: bool):
        self.set_auto(None)
        if save:
            self.game.update_config(dataclasses.replace(self.game.config, visual_offset_ms=self.session.offset_ms))
        pygame.mixer.music.stop()
        return SelectScene(self.game)

    def on_key(self, key):
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return self.close(save=True)
        if self.session.auto is not None:
            if key == pygame.K_ESCAPE:
                self.set_auto(None)
            elif key in KEYS:
                now = self.clock.now_ms()
                self.hit('key', now, KEYS[key], now)
            return self
        text = '' if self.selected else self.text
        if key == pygame.K_ESCAPE:
            return self.close(save=False)
        if key == pygame.K_a:
            self.text, self.selected, self.session.result = str(self.session.offset_ms), True, ''
            self.set_auto(Calibration())
        elif key in (pygame.K_UP, pygame.K_DOWN):
            self.edit(str(self.session.offset_ms + (1 if key == pygame.K_UP else -1)))
            self.selected = True
        elif key in DIGITS:
            self.edit(text.removesuffix('0') + DIGITS[key] if text in ('0', '-0') else text + DIGITS[key])
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.edit(text.removeprefix('-') if text.startswith('-') else '-' + text)
        elif key == pygame.K_BACKSPACE:
            self.edit(text[:-1])
        return self

    def on_click(self, pos):
        key = next((key for rect, key in SYNC_BUTTONS if rect.collidepoint(pos)), None)
        return self if key is None else self.on_key(key)

    def hit(self, source, raw_ms, kind, now_ms):
        """One auto hit. raw_ms is its song time before input calibration, None when the active timing method has
        none. Matched to a note by its corrected time, as 打擊延遲校正 does; the first source to reach CAL_HITS
        hits puts its result in the field."""
        session = self.session
        session.flash[kind] = now_ms
        column = session.columns[source]
        j = self.game.config.offset_ms(column)
        if raw_ms is None or raw_ms - j >= SYNC_NOTE_MS[-1] + CAL_BEAT_MS / 2:  # past the last note
            return
        if session.auto.add({column: raw_ms}, raw_ms - j) is None or not session.auto.done(column):
            return
        value = round(max(-SYNC_LIMIT_MS, min(SYNC_LIMIT_MS, j + session.offset_ms - session.auto.trimmed_mean(column))))
        self.set_auto(None)
        self.edit(str(value))
        self.selected = True
        session.result = f'自動偵測結果 {value:+d} ms（用{CAL_SOURCES[source][0]} {CAL_HITS} 下）。按 Enter 或 確認 儲存'

    def frame(self, surface, board_hits):
        self.clock.tick()
        if self.clock.now_ms() >= SYNC_CHART.end_ms:
            self.restart()
        now = self.clock.now_ms()
        if self.session.auto is not None:  # otherwise nothing is hit here
            for board_hit in board_hits:
                if board_hit.hand == 'left':
                    continue
                raw = board_song_ms(board_hit, self.clock.origin_ms, dict.fromkeys(Align, 0.0))
                self.hit('board', raw[self.session.columns['board']], board_hit.kind, now)
        self.session.draw(surface, now, self.session.offset_ms)

        field = SYNC_FIELD
        draw_text(surface, '音符延後', 28, WHITE, (field.left - 20, field.centery), 'midright')
        pygame.draw.rect(surface, LANE_BG, field, border_radius=8)
        pygame.draw.rect(surface, AMBER if self.text in ('', '-') else WHITE, field, 2, border_radius=8)
        text_w, text_h = font(36).size(self.text)
        right = field.right - 64
        if self.selected:
            pygame.draw.rect(surface, (64, 92, 150), (right - text_w - 4, field.centery - text_h // 2, text_w + 8, text_h))
        else:
            pygame.draw.line(surface, WHITE, (right + 3, field.centery - 16), (right + 3, field.centery + 16), 2)
        draw_text(surface, self.text, 36, WHITE, (right, field.centery), 'midright')
        draw_text(surface, 'ms', 26, DIM, (field.right - 14, field.centery), 'midright')
        auto = ('偵測中…', (52, 52, 64)) if self.session.auto is not None else ('自動偵測（A）', (60, 96, 150))
        for rect, (label, color) in zip((SYNC_CONFIRM, SYNC_CANCEL, SYNC_AUTO),
                                        (('確認', (196, 64, 48)), ('取消', (70, 70, 86)), auto)):
            pygame.draw.rect(surface, color, rect, border_radius=8)
            draw_text(surface, label, 26, WHITE, rect.center, 'center')
        draw_text(surface, '自動偵測要先用同一種輸入做過 C 打擊延遲校正，結果才準', 22, DIM,
                  (SYNC_AUTO.left, SYNC_AUTO.bottom + 8))
        return self


def board_state(link: BoardLink) -> tuple[str, tuple[int, int, int]]:
    if link.error:
        return f'板子：{link.port} 埠被占用，可能是調校 GUI 還開著，請先關掉它。鍵盤照常可玩', ERROR
    if not link.connected:
        return f'板子：未連線（遊戲在 {link.port} 埠等板子連上）', DIM
    if link.mode is None:
        return '板子：已連線，正在確認模式', WHITE
    if link.mode == 'EVENT_ONLY':
        clock_text = '取樣對時已就緒' if link.sample_clock_ready else '取樣對時未就緒'
        return f'板子：已連線，只傳揮擊結果　已收到 {len(link.sync)} 筆板子時間　{clock_text}', WHITE
    return '板子：已連線，但在調校模式（會傳六軸資料），請按板子的 RESET 重新連線', AMBER


def draw_status(surface, game: Game):
    pygame.draw.rect(surface, STATUS_BG, (0, H - STATUS_H, W, STATUS_H))
    y = H - STATUS_H // 2
    if isinstance(game.link, DualBoardLink):
        parts = []
        for name, link in zip(('右手', '左手'), game.link.links):
            state = '埠錯誤' if link.error else '未連線' if not link.connected else '事件模式' if link.mode == 'EVENT_ONLY' else '切換模式中'
            sync = '／對時就緒' if link.connected and link.sample_clock_ready else ''
            parts.append(f'{name} {link.port}：{state}{sync}')
        draw_text(surface, '　'.join(parts) + f'　計時：{ALIGN_NAMES[game.config.align]}', 18, WHITE, (16, H - STATUS_H + 14), 'midleft')
        if game.link.warning:
            draw_text(surface, game.link.warning, 16, AMBER, (16, H - 14), 'midleft')
        return
    text, color = board_state(game.link)
    x = draw_text(surface, text, 18, color, (16, y), 'midleft').right
    draw_text(surface, f'計時：{ALIGN_NAMES[game.config.align]}', 18, WHITE, (x + 28, y), 'midleft')
    if warning := game.link.warning:
        draw_text(surface, warning, 18, AMBER, (W - 16, y), 'midright')


def step(game: Game, scene, surface):
    """One frame of any scene: board input, the scene, then the status line on top."""
    game.performance.frame()
    stage_begin = time.perf_counter()
    hits = game.link.poll()
    poll_ms = (time.perf_counter()-stage_begin)*1000
    if poll_ms >= 20:
        game.performance.write("slow_host_stage",payload={"stage":"board_poll","duration_ms":poll_ms})
    game.performance.drain(game.link)
    for hit in hits:
        game.performance.write('hit_dispatch',hit.device_id,hit.generation,hit.host_ms[Align.RECEIVE],
                               {'event_id':hit.event_id,'epoch':hit.sample_epoch,'peak_ms':hit.peak_ms,
                                'mapped_peak_host_ms':hit.host_ms[Align.BOARD_CLOCK]})
    stage_begin = time.perf_counter()
    scene = scene.frame(surface, hits)
    draw_status(surface, game)
    render_ms = (time.perf_counter()-stage_begin)*1000
    if render_ms >= 20:
        game.performance.write("slow_host_stage",payload={"stage":"scene_and_draw","duration_ms":render_ms})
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
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and hasattr(scene, 'on_click'):
                scene = scene.on_click(event.pos)
        scene = step(game, scene, screen)
        flip_begin = time.perf_counter()
        pygame.display.flip()
        flip_ms = (time.perf_counter()-flip_begin)*1000
        if flip_ms >= 20:
            game.performance.write("slow_host_stage",payload={"stage":"display_flip","duration_ms":flip_ms})
        clock.tick(120)


def main():
    config = load_config(LOCAL_CONFIG)
    init_audio()
    pygame.init()
    screen = pygame.display.set_mode(SIZE)
    pygame.display.set_caption('太鼓 Taiko')
    pygame.key.stop_text_input()
    font_path()
    link = DualBoardLink(config.port, config.left_port)
    link.start()
    game = Game(load_entries(CHARTS), config, link)
    game.performance.enabled = True
    try:
        run(screen, game)
    finally:
        game.performance.close()
        link.stop()
        pygame.quit()


if __name__ == '__main__':
    main()
