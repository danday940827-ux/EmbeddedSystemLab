"""Taiko chart parsing, judging, board time alignment and calibration.

Pure logic. Song times are ms with 0 = audio start; host times are ms on the PC's perf_counter clock;
board times are ms on the board's own clock.
"""
import bisect
import math
import statistics
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


from board_events import Align, BoardHit, Kind  # compatibility exports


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


GRADES = ((Grade.GOOD, 100, 100), (Grade.OK, 200, 50), (Grade.BAD, 250, 0))  # grade, window ms, % of a note's points
WINDOW_MS = GRADES[-1][1]
WEIGHT = {grade: percent for grade, _, percent in GRADES}
JUDGE_POINTS = 900_000  # shared equally by the notes
COMBO_POINTS = 100_000  # for the longest combo, as a share of the notes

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


BOARD_MIN_GAP_MS = 500  # the board needs this long between swings


def chart_warnings(chart: Chart, min_gap_ms: float = BOARD_MIN_GAP_MS) -> list[str]:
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
        self.hit_notes: set[int] = set()  # judged by a swing, not by running out of time
        self._hits: list[Hit] = []  # every swing so far, in the order they were swung
        self._missed: set[int] = set()  # ran out of time; no later swing takes them
        self._open = 0  # every note before this index is judged
        self._horizon_ms = -math.inf  # notes before this song time have run out of time

    @property
    def counts(self) -> dict[Grade, int]:
        return {grade: self.grades.count(grade) for grade in Grade}

    @property
    def combo(self) -> int:
        """The run of GOOD and OK up to the last judged note. Notes still waiting for a late swing do not end it."""
        run = 0
        for grade in reversed(self.grades):
            if grade is Grade.BAD:
                break
            run += grade is not None
        return run

    @property
    def max_combo(self) -> int:
        """The longest run of GOOD and OK in note order. A missed note is judged late, after hits on the notes behind it,
        so counting in the order of judging would join the runs on both sides of it."""
        longest = run = 0
        for grade in self.grades:
            run = run + 1 if grade in (Grade.GOOD, Grade.OK) else 0
            longest = max(longest, run)
        return longest

    @property
    def score(self) -> int:
        """0 to 1,000,000, whatever the number of notes. All GOOD is exactly 1,000,000."""
        if not self.grades:
            return 0
        percents = sum(WEIGHT[grade] * count for grade, count in self.counts.items())
        return (JUDGE_POINTS * percents + COMBO_POINTS * 100 * self.max_combo) // (100 * len(self.grades))

    def hit(self, hit: Hit) -> tuple[int, Grade, float] | None:
        """Judge a swing. Two boards' events can arrive in the wrong order: when this one was swung before others that
        are already judged, all of them are judged again in the order they were swung."""
        if not self._hits or hit.t_ms >= self._hits[-1].t_ms:
            self._hits.append(hit)
            return self._match(hit, self._open)
        if hit.t_ms < self._horizon_ms:
            return None
        bisect.insort(self._hits, hit, key=lambda other: other.t_ms)
        self.grades = [Grade.BAD if i in self._missed else None for i in range(len(self.grades))]
        self.hit_notes.clear()
        judged = None
        for other in self._hits:
            result = self._match(other, 0)
            if other is hit:
                judged = result
        for i in range(self._open):
            if self.grades[i] is None:
                self._miss(i)
        return judged

    def _match(self, hit: Hit, start: int) -> tuple[int, Grade, float] | None:
        notes = self.chart.notes
        for i in range(start, len(notes)):
            dt = hit.t_ms - notes[i].t_ms
            if dt < -WINDOW_MS:
                break
            if self.grades[i] is None and notes[i].kind is hit.kind and dt <= WINDOW_MS:
                grade = next(grade for grade, window, _ in GRADES if abs(dt) <= window)
                self.grades[i] = grade
                self.hit_notes.add(i)
                return i, grade, dt
        return None

    def expire(self, now_ms: float, grace_ms: float = 0) -> list[int]:
        """Miss every unjudged note more than WINDOW_MS + grace_ms in the past.
        grace_ms keeps a note open while a late board event for it can still arrive."""
        missed = []
        notes = self.chart.notes
        self._horizon_ms = max(self._horizon_ms, now_ms - WINDOW_MS - grace_ms)
        while self._open < len(notes) and now_ms > notes[self._open].t_ms + WINDOW_MS + grace_ms:
            if self.grades[self._open] is None:
                self._miss(self._open)
                missed.append(self._open)
            self._open += 1
        return missed

    def finished(self, now_ms: float) -> bool:
        return now_ms >= self.chart.end_ms and None not in self.grades

    def _miss(self, index: int):
        self.grades[index] = Grade.BAD
        self._missed.add(index)


def nearest_dt(notes: tuple[Note, ...], kind: Kind, t_ms: float) -> float | None:
    """Signed ms from the nearest note of the same kind to t_ms."""
    return min((t_ms - note.t_ms for note in notes if note.kind is kind), key=abs, default=None)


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

    def __init__(self, skew_span_ms=SYNC_SKEW_SPAN_MS, pair_min_ms=SYNC_PAIR_MIN_MS):
        self.skew_span_ms = skew_span_ms
        self.pair_min_ms = pair_min_ms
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

    @property
    def span_ms(self):
        return self._samples[-1][1]-self._samples[0][1] if self._samples else 0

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
        if diffs[-1][0] - diffs[0][0] >= self.skew_span_ms:
            skew = statistics.median((d2 - d1) / (b2 - b1) for i, (b1, d1) in enumerate(diffs)
                                     for b2, d2 in diffs[i + 1:] if b2 - b1 >= self.pair_min_ms)
        intercept = min(diff - skew * board for board, diff in diffs)
        return board_ms + intercept + skew * board_ms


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
CAL_HITS = 8


class Calibration:
    """Hit along with a metronome that clicks every CAL_BEAT_MS from song time 0, for as long as it takes.

    Per column and click it keeps the first hit's raw offset: its song time before calibration minus the
    click. The keyboard is a source with one column. The board is a source whose two columns, its
    alignments, come from the same swings. A source is done at CAL_HITS hits, and each of its columns is
    then calibrated to the mean of its raw offsets without the lowest and the highest.
    """

    def __init__(self):
        self.offsets: dict[str | Align, dict[int, float | None]] = {column: {} for column in (KEY, *Align)}

    def add(self, raw_ms: Mapping[str | Align, float | None], corrected_ms: float) -> int | None:
        """Record one hit and return its click, or None when that click is before the first, already has a
        hit from this source, or the source is done. raw_ms maps the hit's columns to song time before
        calibration (None: not measured). corrected_ms, the hit with today's offsets applied, picks the
        click, so a board event that arrives more than half a beat late still lands on its own click."""
        click = round(corrected_ms / CAL_BEAT_MS)
        if click < 0 or any(click in self.offsets[column] or self.done(column) for column in raw_ms):
            return None
        for column, t in raw_ms.items():
            self.offsets[column][click] = None if t is None else t - click * CAL_BEAT_MS
        return click

    def count(self, column: str | Align) -> int:
        """Hits of the column's source so far, measured in this column or not."""
        return len(self.offsets[column])

    def done(self, column: str | Align) -> bool:
        return self.count(column) >= CAL_HITS

    def hits(self, column: str | Align) -> list[float]:
        return [offset for offset in self.offsets[column].values() if offset is not None]

    def dropped(self, column: str | Align) -> set[int]:
        """Where in hits(column) the lowest and the highest hit are, once there are CAL_HITS: the two the
        calibrated offset leaves out. Ties drop the first lowest and the last highest."""
        hits = self.hits(column)
        if len(hits) < CAL_HITS:
            return set()
        return {min(range(len(hits)), key=hits.__getitem__), max(reversed(range(len(hits))), key=hits.__getitem__)}

    def trimmed_mean(self, column: str | Align) -> float | None:
        """The column's calibrated offset, once its source is done and every one of its hits measured it."""
        hits, dropped = self.hits(column), self.dropped(column)
        return statistics.fmean(h for i, h in enumerate(hits) if i not in dropped) if dropped else None
