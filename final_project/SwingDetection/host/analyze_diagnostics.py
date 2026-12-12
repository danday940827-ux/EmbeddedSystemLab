"""Summarize board traces; expected sequences are intentions, not hit timestamps."""
import csv
import json
from pathlib import Path

NAMES = {0: 'NONE', 1: 'DON', 2: 'KA', 3: 'UNKNOWN'}


def reason(trace):
    if trace.get('peak_reason'):
        return {1:'accepted', 2:'opposite_lobe_stronger', 3:'peak_lockout', 4:'peak_timeout'}[trace['peak_reason']]
    if trace['stage'] == 1:
        return 'candidate_started'
    if trace['stage'] == 3:
        return 'sample_gap' if trace['gap_cancelled'] else 'sensor_clipping'
    if trace['kind'] in (1, 2):
        return 'accepted'
    if trace.get('duplicate_peak'):
        return 'duplicate_peak_rejected'
    gyro, accel = trace['gyro_kind'], trace['accel_kind']
    if gyro and accel and gyro != accel:
        return 'classifier_conflict'
    if not gyro and not accel:
        return 'insufficient_classification_evidence'
    return 'direction_rejected'


def analyze_diagnostics(folder):
    folder = Path(folder)
    trials, traces = [], []
    for path in sorted(folder.glob('trial_*.json')):
        meta = json.loads(path.read_text(encoding='utf-8'))
        if meta['excluded'] or not meta['quality_ok']:
            continue
        captured = meta.get('candidate_traces', [])
        observed = [NAMES[t['kind']] for t in captured if t['stage'] == 2 and t['kind'] in (1, 2)]
        available = meta.get('diagnostics_available', False)
        expected = meta.get('expected_sequence')
        trials.append(dict(trial=path.stem, experiment=meta.get('experiment', 'legacy'),
                           notes=meta.get('notes', ''), expected=expected,
                           diagnostics_available=available, observed=observed if available else None,
                           exact_sequence_match=(observed == expected) if available and expected is not None else None,
                           candidates_started=sum(t['stage'] == 1 for t in captured),
                           candidates_finished=sum(t['stage'] == 2 for t in captured)))
        for trace in captured:
            traces.append(dict(trial=path.stem, **trace, reason=reason(trace)))
    output = folder / 'analysis'
    output.mkdir(exist_ok=True)
    (output/'diagnostic_summary.json').write_text(json.dumps(dict(trials=trials,
        notes=['Live traces are associated by board sample time, not network arrival time.',
               'Expected sequence is user intent; no individual hit timing ground truth.',
               'Candidates crossing trial boundaries can produce incomplete traces.',
               'Missing data/quality-failed trials must not be used as detection failures.']),
        ensure_ascii=False, indent=2), encoding='utf-8')
    with (output/'candidate_traces.csv').open('w', newline='', encoding='utf-8') as f:
        keys = list(dict.fromkeys(key for row in traces for key in row)) if traces else ['trial', 'reason']
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(traces)
    return trials
