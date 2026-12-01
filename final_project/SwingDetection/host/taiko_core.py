"""Taiko chart parsing and judging. Pure logic: all times are song time in ms, 0 = audio start."""
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class Kind(Enum):
    DON = 'DON'
    KA = 'KA'


class Grade(Enum):
    GOOD = '良'
    OK = '可'
    BAD = '不可'


@dataclass(frozen=True)
class Note:
    t_ms: float
    kind: Kind


@dataclass(frozen=True)
class Chart:
    title: str
    bpm: float
    first_measure_ms: float
    wave: Path | None
    notes: tuple[Note, ...]
    end_ms: float
    measure_ms: tuple[float, ...]


@dataclass(frozen=True)
class Hit:
    t_ms: float
    kind: Kind
    source: str


GRADES = ((Grade.GOOD, 100, 300), (Grade.OK, 200, 150), (Grade.BAD, 250, 0))
WINDOW_MS = GRADES[-1][1]
SCORE = {grade: points for grade, _, points in GRADES}

HEADERS = {'TITLE': str, 'BPM': float, 'OFFSET': float, 'WAVE': str}
NOTE_KINDS = {'1': Kind.DON, '2': Kind.KA}


def parse_tja(text: str, base_dir: Path) -> Chart:
    header = {'TITLE': '', 'OFFSET': 0.0, 'WAVE': ''}
    measures = []
    pending = ''
    section = 'header'
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split('//', 1)[0].strip()
        if not line:
            continue
        if section == 'header':
            if line == '#START':
                section = 'body'
                continue
            key, colon, value = line.partition(':')
            if not colon or key not in HEADERS:
                raise ValueError(f'line {number}: unsupported header {line!r}')
            try:
                header[key] = HEADERS[key](value.strip())
            except ValueError:
                raise ValueError(f'line {number}: bad {key} value {value.strip()!r}') from None
        elif section == 'body':
            if line == '#END':
                if pending:
                    raise ValueError(f'line {number}: last measure is missing its ","')
                section = 'done'
                continue
            line = ''.join(line.split())
            if set(line) - set('012,'):
                raise ValueError(f'line {number}: unsupported chart line {line!r}')
            *complete, pending = (pending + line).split(',')
            measures.extend(complete)
        else:
            raise ValueError(f'line {number}: text after #END')
    if section != 'done':
        raise ValueError('chart has no #START' if section == 'header' else 'chart has no #END')
    if 'BPM' not in header or not header['BPM'] > 0:
        raise ValueError('chart needs a positive BPM:')

    measure_len = 240000 / header['BPM']
    first = -header['OFFSET'] * 1000
    notes = tuple(
        Note(first + (m + j / len(chars)) * measure_len, NOTE_KINDS[c])
        for m, chars in enumerate(measures)
        for j, c in enumerate(chars)
        if c != '0'
    )
    return Chart(
        title=header['TITLE'],
        bpm=header['BPM'],
        first_measure_ms=first,
        wave=base_dir / header['WAVE'] if header['WAVE'] else None,
        notes=notes,
        end_ms=first + (len(measures) + 1) * measure_len,
        measure_ms=tuple(first + m * measure_len for m in range(len(measures))),
    )


def chart_warnings(chart: Chart, min_gap_ms: float = 500) -> list[str]:
    return [
        f'note {i} at {b.t_ms:.0f} ms is {b.t_ms - a.t_ms:.0f} ms after the previous note '
        f'(board needs >= {min_gap_ms:.0f} ms)'
        for i, (a, b) in enumerate(zip(chart.notes, chart.notes[1:]), 1)
        if round(b.t_ms - a.t_ms, 6) < min_gap_ms
    ]


class Judge:
    def __init__(self, chart: Chart):
        self.chart = chart
        self.grades: list[Grade | None] = [None] * len(chart.notes)
        self.combo = 0
        self.max_combo = 0
        self.score = 0
        self.counts = {grade: 0 for grade in Grade}
        self._open = 0  # every note before this index is judged

    def hit(self, hit: Hit) -> tuple[int, Grade, float] | None:
        notes = self.chart.notes
        for i in range(self._open, len(notes)):
            dt = hit.t_ms - notes[i].t_ms
            if dt < -WINDOW_MS:
                break
            if self.grades[i] is None and notes[i].kind is hit.kind and dt <= WINDOW_MS:
                grade = next(grade for grade, window, _ in GRADES if abs(dt) <= window)
                self._record(i, grade)
                return i, grade, dt
        return None

    def expire(self, now_ms: float) -> list[int]:
        missed = []
        notes = self.chart.notes
        while self._open < len(notes) and now_ms > notes[self._open].t_ms + WINDOW_MS:
            if self.grades[self._open] is None:
                self._record(self._open, Grade.BAD)
                missed.append(self._open)
            self._open += 1
        return missed

    def finished(self, now_ms: float) -> bool:
        return now_ms >= self.chart.end_ms and None not in self.grades

    def _record(self, index: int, grade: Grade):
        self.grades[index] = grade
        self.counts[grade] += 1
        self.score += SCORE[grade]
        self.combo = 0 if grade is Grade.BAD else self.combo + 1
        self.max_combo = max(self.max_combo, self.combo)
