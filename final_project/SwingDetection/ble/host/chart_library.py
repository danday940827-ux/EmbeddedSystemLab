"""Editable BLE content, separate from the pinned game implementation."""
import math
from pathlib import Path

from taiko_core import chart_warnings, parse_tja

ROOT = Path(__file__).resolve().parents[1]
CHARTS = ROOT / 'charts'
SONGS = ROOT / 'songs'
PRIVATE = ROOT / 'private_practice'
MIN_GAP_MS = 80


def load_chart(path, *, songs_root=None):
    path = Path(path)
    chart = parse_tja(path.read_text(encoding='utf-8-sig'), path.parent)
    if not math.isfinite(chart.bpm) or chart.bpm <= 0:
        raise ValueError('BPM must be finite and positive')
    if not math.isfinite(chart.first_measure_ms):
        raise ValueError('OFFSET must be finite')
    if not math.isfinite(chart.end_ms) or any(not math.isfinite(n.t_ms) for n in chart.notes):
        raise ValueError('chart timing is outside the supported numeric range')
    if not chart.title.strip():
        raise ValueError('TITLE must not be empty')
    if not chart.notes:
        raise ValueError('chart must contain at least one DON or KA')
    if chart.wave is not None and not chart.wave.is_file():
        raise ValueError(f'WAVE file not found: {chart.wave}')
    if songs_root is not None and chart.wave is not None:
        if not chart.wave.resolve().is_relative_to(Path(songs_root).resolve()):
            raise ValueError('WAVE must stay inside the selected library songs directory')
    warnings = list(chart_warnings(chart, min_gap_ms=MIN_GAP_MS))
    if chart.notes[0].t_ms < 0:
        warnings.append('notes before audio time zero; check OFFSET')
    return chart, tuple(warnings)
