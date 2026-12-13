"""One-variable ratio A/B replay, with complete C/Python decision parity.

Requires local recordings; previously inspected data is exploratory, not a blind
test. Latest-session label corrections come only from its existing analysis file.
Does not change input labels, recordings or firmware defaults.
"""
import argparse
import csv
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from evaluate_hit_priority import metrics
from gesture_followup import replay_guarded_peaks


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_c(executable, csv_path, events, decisions):
    codes = {'accepted': 1, 'opposite_lobe_stronger': 2, 'peak_lockout': 3, 'peak_timeout': 4}
    expected = [','.join(map(str, [d['output_ms'], d['onset_ms'], d['peak_ms'], d['axis'],
                codes[d['reason']], round(d['peak_dps'] * 1000),
                round(d.get('opposite_peak_dps', 0) * 1000)])) for d in decisions]
    observed = subprocess.check_output([str(executable), '--trace', str(csv_path)], text=True).splitlines()
    if observed != expected:
        raise AssertionError(f'C/Python decision mismatch: {csv_path}, {executable}')
    expected = [','.join(map(str, [e['label'], e['onset_ms'], e['output_ms'], e['peak_ms']])) for e in events]
    observed = subprocess.check_output([str(executable), '--replay', str(csv_path)], text=True).splitlines()
    if observed != expected:
        raise AssertionError(f'C/Python event mismatch: {csv_path}, {executable}')


def evaluate(baseline_exe, relaxed_exe, output):
    host = Path(__file__).resolve().parent
    root = host / 'recordings'
    baseline_manifest = root / 'baseline_study_v1/manifest.json'
    items = json.loads(baseline_manifest.read_text(encoding='utf-8'))['input_trials']
    inputs = []
    for item in items:
        path = root / item['path'].replace('\\', '/')
        if digest(path.with_suffix('.csv')) != item['csv_sha256'] or digest(path) != item['metadata_sha256']:
            raise AssertionError(f'Historical input hash changed: {path}')
        inputs.append(('historical139', path, None))
    latest = root / '20261212T095546Z_b04f25a4'
    corrections_path = latest / 'analysis/board_trial_results.json'
    corrections = {r['trial']: r['expected'] for r in json.loads(corrections_path.read_text(encoding='utf-8'))['trials']}
    inputs += [('first_board_session', p, corrections) for p in sorted(latest.glob('trial_*.json'))]
    variants = {'ratio1.5': (1.5, Path(baseline_exe).resolve()), 'ratio1.0': (1.0, Path(relaxed_exe).resolve())}
    results, hashes, skipped = [], [], []
    for cohort, path, corrected in inputs:
        meta = json.loads(path.read_text(encoding='utf-8'))
        if meta['excluded'] or not meta['quality_ok']:
            skipped.append(dict(path=path.relative_to(root).as_posix(), excluded=meta['excluded'], quality_ok=meta['quality_ok']))
            continue
        with path.with_suffix('.csv').open(newline='', encoding='utf-8-sig') as file:
            rows = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(file)]
        expected = (corrected[meta['trial']] if corrected is not None else
                    meta.get('expected_sequence', [meta['label']] if meta['label'] in ('DON', 'KA') else []))
        result = dict(cohort=cohort, session=path.parent.name, trial=meta['trial'], label=meta['label'],
                      expected=expected, raw_expected=meta.get('expected_sequence'), methods={})
        for name, (ratio, executable) in variants.items():
            events, decisions = replay_guarded_peaks(dict(meta=meta, rows=rows), ratio=ratio)
            check_c(executable, path.with_suffix('.csv'), events, decisions)
            result['methods'][name] = dict(predicted=[e['label'] for e in events], events=events, diagnostics=decisions)
        results.append(result)
        hashes.append(dict(path=path.relative_to(root).as_posix(), csv_sha256=digest(path.with_suffix('.csv')), metadata_sha256=digest(path)))
    groups = defaultdict(list)
    for result in results:
        groups[result['cohort']].append(result)
    summaries = [dict(cohort=cohort, **metrics(group, name)) for cohort, group in groups.items() for name in variants]
    changes = [r for r in results if r['methods']['ratio1.5']['predicted'] != r['methods']['ratio1.0']['predicted']]
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    for name, data in (('results.json', results), ('summary.json', summaries), ('changes.json', changes),
                       ('manifest.json', dict(exploratory_only=True, c_python_all_decisions_identical=True,
                         variants={n: dict(ratio=v[0], executable_sha256=digest(v[1])) for n, v in variants.items()},
                         historical_manifest_sha256=digest(baseline_manifest),
                         latest_expected_source=str(corrections_path.relative_to(root)),
                         latest_expected_sha256=digest(corrections_path), input_hashes=hashes, skipped=skipped,
                         source_hashes={n: digest(host/n) for n in ('evaluate_peak_ratio.py', 'gesture_followup.py', 'gesture_baselines.py')},
                         limitations=['Previously inspected data, not blind validation.',
                                      'No per-hit timing ground truth; count and sequence metrics are not recall.',
                                      'Only ratio changes; cross-axis arbitration remains unchanged.']))):
        (output/name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for summary in summaries:
        print(json.dumps(summary, ensure_ascii=False))
    print(f'{len(results)} trials: both C profiles match all Python events and decisions; {len(changes)} changed sequences; {len(skipped)} excluded/invalid.')
    print(f'Outputs: {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-exe', required=True)
    parser.add_argument('--relaxed-exe', required=True)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent/'recordings/peak_ratio_ab_v1')
    args = parser.parse_args()
    evaluate(args.baseline_exe, args.relaxed_exe, args.output)
