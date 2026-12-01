"""Taiko chart parsing, judging, board time alignment and calibration.

Pure logic. Song times are ms with 0 = audio start; host times are ms on the PC's perf_counter clock;
board times are ms on the board's own clock.
"""
import statistics
from collections import deque
from collections.abc import Mapping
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

    def expire(self, now_ms: float, grace_ms: float = 0) -> list[int]:
        """Miss every unjudged note more than WINDOW_MS + grace_ms in the past.
        grace_ms keeps a note open while a late board event for it can still arrive."""
        missed = []
        notes = self.chart.notes
        while self._open < len(notes) and now_ms > notes[self._open].t_ms + WINDOW_MS + grace_ms:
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


def nearest_dt(notes: tuple[Note, ...], kind: Kind, t_ms: float) -> float | None:
    """Signed ms from the nearest note of the same kind to t_ms."""
    return min((t_ms - note.t_ms for note in notes if note.kind is kind), key=abs, default=None)


class Align(Enum):
    RECEIVE = 'RECEIVE'          # when the event reached the PC
    BOARD_CLOCK = 'BOARD_CLOCK'  # the swing peak on the board clock, mapped to the PC clock


SYNC_WINDOW_MS = 60000
SYNC_SKEW_SPAN_MS = 10000  # fit the skew only once the samples span this much board time
SYNC_PAIR_MIN_MS = 1000    # one heartbeat's STATUS, COUNTS and DIAG arrive together: no slope between them


class ClockSync:
    """Maps board time to host time from board messages stamped with their send time.

    The board clock runs up to about 0.6 % fast or slow (MSI without LSE), so host_ms - board_ms is a line
    in board_ms, and each sample sits above it by its network delay. The skew is the median slope between
    samples (Theil-Sen), which the few large Wi-Fi delays barely move; the line then rests on the least
    delayed sample. to_host(peak_ms) then lands on the swing peak plus that smallest delay, a constant the
    calibrated BOARD_CLOCK offset absorbs.
    """

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._samples: deque[tuple[float, float]] = deque()  # (host_ms, board_ms)

    def add(self, host_ms: float, board_ms: float) -> None:
        if self._samples and board_ms < self._samples[-1][1]:
            self.reset()  # board rebooted: its clock restarted
        self._samples.append((host_ms, board_ms))
        while self._samples[0][0] < host_ms - SYNC_WINDOW_MS:
            self._samples.popleft()

    def __len__(self) -> int:
        return len(self._samples)

    def offset(self) -> float | None:
        """host_ms - board_ms at the newest sample."""
        if not self._samples:
            return None
        board_ms = self._samples[-1][1]
        return self.to_host(board_ms) - board_ms

    def to_host(self, board_ms: float) -> float | None:
        if not self._samples:
            return None
        diffs = [(board, host - board) for host, board in self._samples]
        skew = 0.0
        if diffs[-1][0] - diffs[0][0] >= SYNC_SKEW_SPAN_MS:
            skew = statistics.median((d2 - d1) / (b2 - b1) for i, (b1, d1) in enumerate(diffs)
                                     for b2, d2 in diffs[i + 1:] if b2 - b1 >= SYNC_PAIR_MIN_MS)
        intercept = min(diff - skew * board for board, diff in diffs)
        return board_ms + intercept + skew * board_ms


@dataclass(frozen=True)
class BoardHit:
    kind: Kind
    event_id: int
    peak_ms: int
    host_ms: Mapping[Align, float | None]  # RECEIVE: receipt time; BOARD_CLOCK: peak via ClockSync, None before sync


def board_song_ms(hit: BoardHit, origin_ms: float, offsets: Mapping[Align, float]) -> dict[Align, float | None]:
    """Song time of a board swing under each alignment. origin_ms is the host time of song time 0."""
    return {align: None if host is None else host - origin_ms - offsets[align] for align, host in hit.host_ms.items()}


def pick(times: Mapping[Align, float | None], align: Align) -> tuple[float, Align]:
    """The time to judge with, and the alignment it came from: RECEIVE when align has no time yet."""
    if times[align] is None:
        return times[Align.RECEIVE], Align.RECEIVE
    return times[align], align


KEY = 'key'  # calibration column of the keyboard; the board's columns are the Align members
CAL_BPM = 100
CAL_BEAT_MS = 60000 / CAL_BPM
CAL_COUNT_IN = 4
CAL_BEATS = 8
CAL_MIN_HITS = 6


class Calibration:
    """Tap along with a metronome: CAL_COUNT_IN beats to listen, then CAL_BEATS beats to hit.

    Per column and beat it keeps the first hit's raw offset: its song time before calibration minus the
    beat. A column's median raw offset is its calibrated offset.
    """

    def __init__(self):
        self.beats_ms = tuple((CAL_COUNT_IN + i) * CAL_BEAT_MS for i in range(CAL_BEATS))
        self.offsets: dict[str | Align, list[float | None]] = {column: [None] * CAL_BEATS for column in (KEY, *Align)}

    def add(self, raw_ms: Mapping[str | Align, float | None], corrected_ms: float) -> int | None:
        """Record one hit and return its beat index, or None when it is off the hit beats or the beat
        already has a hit. raw_ms maps the hit's columns to song time before calibration (None: not
        measured). corrected_ms, the hit with today's offsets applied, picks the beat, so a board event
        that arrives more than half a beat late still lands on its own beat."""
        beat = round((corrected_ms - self.beats_ms[0]) / CAL_BEAT_MS)
        if not 0 <= beat < CAL_BEATS or any(self.offsets[column][beat] is not None for column in raw_ms):
            return None
        for column, t in raw_ms.items():
            if t is not None:
                self.offsets[column][beat] = t - self.beats_ms[beat]
        return beat

    def hits(self, column: str | Align) -> list[float]:
        return [offset for offset in self.offsets[column] if offset is not None]

    def medians(self) -> dict[str | Align, float]:
        """Median raw offset of every column with at least CAL_MIN_HITS hits."""
        return {column: statistics.median(self.hits(column)) for column in self.offsets
                if len(self.hits(column)) >= CAL_MIN_HITS}
