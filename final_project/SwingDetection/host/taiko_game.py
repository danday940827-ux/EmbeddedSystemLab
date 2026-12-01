"""Taiko game screen: pygame scenes, drawing, keyboard input and audio playback."""
import functools
import io
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import pygame

import taiko_sound
from taiko_core import Chart, Grade, Hit, Judge, Kind, chart_warnings, parse_tja

HERE = Path(__file__).resolve().parent
CHARTS = HERE / 'charts'
LOCAL_CONFIG = HERE / 'taiko_local.json'

SIZE = W, H = 1280, 720
LANE_TOP, LANE_H = 230, 140
LANE_Y = LANE_TOP + LANE_H // 2
PANEL_W = 200
JUDGE_X = 260
NOTE_R = 32
PX_PER_MS = 0.45
LEAD_IN_MS = 2000
FLASH_MS, BURST_MS, POPUP_MS = 160, 220, 450

KEYS = {pygame.K_f: Kind.DON, pygame.K_j: Kind.DON, pygame.K_d: Kind.KA, pygame.K_k: Kind.KA}

BG = (18, 18, 26)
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


def load_config(path: Path) -> Config:
    if not path.exists():
        return Config()
    config = Config(float(json.loads(path.read_text(encoding='utf-8')).get('audio_offset_ms', 0)))
    print(f'{path.name}: audio_offset_ms={config.audio_offset_ms:g}')
    return config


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


class PlaySession:
    def __init__(self, chart: Chart, config: Config):
        self.chart = chart
        self.config = config
        self.judge = Judge(chart)
        self.sounds = {Kind.DON: pygame.mixer.Sound(buffer=taiko_sound.don_pcm()),
                       Kind.KA: pygame.mixer.Sound(buffer=taiko_sound.ka_pcm())}
        self.now_ms = -float(LEAD_IN_MS)
        self.vanished: set[int] = set()
        self.flash = {Kind.DON: -math.inf, Kind.KA: -math.inf}
        self.burst = (-math.inf, Grade.GOOD)
        self.popup = (-math.inf, Grade.GOOD)

    @property
    def finished(self) -> bool:
        return self.judge.finished(self.now_ms)

    def update(self, now_ms: float, hits: list[Hit]):
        self.now_ms = now_ms
        for hit in hits:
            self.sounds[hit.kind].play()
            self.flash[hit.kind] = now_ms
            judged = self.judge.hit(hit)
            if judged is not None:
                index, grade, _ = judged
                self.vanished.add(index)
                self.burst = self.popup = (now_ms, grade)
        if self.judge.expire(now_ms):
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
        draw_text(surface, 'F J 咚　D K 咖　Esc 返回選曲', 22, DIM, (W // 2, H - 32), 'center')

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
    def __init__(self, entries: list[Entry], config: Config):
        self.entries = entries
        self.config = config
        self.index = 0

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            return None
        if key in (pygame.K_UP, pygame.K_DOWN) and self.entries:
            self.index = (self.index + (1 if key == pygame.K_DOWN else -1)) % len(self.entries)
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.entries:
            chart = self.entries[self.index].chart
            if chart is not None:
                return PlayScene(self, chart)
        return self

    def frame(self, surface):
        surface.fill(BG)
        draw_text(surface, '太鼓 Taiko', 56, WHITE, (64, 36))
        draw_text(surface, '選擇譜面', 26, DIM, (68, 108))
        if not self.entries:
            draw_text(surface, f'{CHARTS.name}/ 裡沒有 .tja 譜面', 30, ERROR, (68, 180))
        for row, entry in enumerate(self.entries):
            y = 170 + row * 60
            if row == self.index:
                pygame.draw.rect(surface, (60, 54, 72), (52, y - 6, 540, 52), border_radius=8)
                pygame.draw.rect(surface, NOTE_COLOR[Kind.DON], (52, y - 6, 6, 52), border_radius=3)
            if entry.chart is None:
                draw_text(surface, f'{entry.path.name}（譜面錯誤）', 30, ERROR, (76, y))
            else:
                draw_text(surface, entry.chart.title or entry.path.stem, 30, WHITE, (76, y))
        if self.entries:
            self.draw_details(surface, self.entries[self.index])

        draw_text(surface, '↑ ↓ 選曲　Enter / Space 開始　Esc 離開', 24, DIM, (64, H - 112))
        draw_note(surface, Kind.DON, (80, H - 50), 14)
        x = draw_text(surface, 'F  J  咚 DON', 24, WHITE, (106, H - 50), 'midleft').right + 48
        draw_note(surface, Kind.KA, (x, H - 50), 14)
        draw_text(surface, 'D  K  咖 KA', 24, WHITE, (x + 26, H - 50), 'midleft')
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


class PlayScene:
    def __init__(self, select: SelectScene, chart: Chart):
        self.select = select
        self.session = PlaySession(chart, select.config)
        load_track(chart)
        self.audio_start = time.perf_counter() + LEAD_IN_MS / 1000
        self.playing = False
        self.hits: list[Hit] = []

    def now_ms(self) -> float:
        return (time.perf_counter() - self.audio_start) * 1000 - self.session.config.audio_offset_ms

    def on_key(self, key):
        if key == pygame.K_ESCAPE:
            pygame.mixer.music.stop()
            return self.select
        if key in KEYS:
            self.hits.append(Hit(self.now_ms(), KEYS[key], 'key'))
        return self

    def frame(self, surface):
        if not self.playing and time.perf_counter() >= self.audio_start:
            pygame.mixer.music.play()
            self.audio_start = time.perf_counter()
            self.playing = True
        now = self.now_ms()
        self.session.update(now, self.hits)
        self.hits = []
        self.session.draw(surface, now)
        if self.session.finished:
            pygame.mixer.music.fadeout(800)
            return ResultScene(self.select, self.session.chart, self.session.judge)
        return self


class ResultScene:
    def __init__(self, select: SelectScene, chart: Chart, judge: Judge):
        self.select = select
        self.chart = chart
        self.judge = judge

    def on_key(self, key):
        if key == pygame.K_SPACE:
            return PlayScene(self.select, self.chart)
        if key == pygame.K_ESCAPE:
            return self.select
        return self

    def frame(self, surface):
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
        draw_text(surface, 'Space 再玩一次　Esc 返回選曲', 24, DIM, (W // 2, H - 60), 'center')
        return self


def run(screen, scene):
    clock = pygame.time.Clock()
    while scene is not None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if event.type == pygame.KEYDOWN:
                scene = scene.on_key(event.key)
                if scene is None:
                    return
        scene = scene.frame(screen)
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
    run(screen, SelectScene(load_entries(CHARTS), config))
    pygame.quit()


if __name__ == '__main__':
    main()
