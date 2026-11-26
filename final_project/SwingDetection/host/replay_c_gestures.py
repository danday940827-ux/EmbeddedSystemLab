"""Compare the exact firmware C header with frozen Python replay on local CSVs."""
import argparse
import json
import subprocess
from pathlib import Path
from study_gestures import load_trials, replay


def verify(executable, study, train, test, output):
    executable = Path(executable).resolve()
    config = json.loads(Path(study).read_text(encoding='utf-8'))
    results = []
    for split, folder in (('train', train), ('test', test)):
        for trial in load_trials(folder, split):
            expected_events, expected_candidates = replay(trial, config['bias_dps'], config['params'])
            completed = subprocess.run([str(executable), '--replay', str(Path(folder)/f'{trial["name"]}.csv')],
                                       capture_output=True, text=True, check=True)
            observed = []
            for line in completed.stdout.splitlines():
                name, onset, decision, peak = line.split(',')
                observed.append((name, int(onset), int(decision), int(peak)))
            expected = [(e['label'] if e['label'] != 'NONE' else 'UNKNOWN', e['onset_ms'], e['output_ms'], e['peak_ms'])
                        for e in expected_candidates]
            if observed != expected:
                raise AssertionError(f'{split}/{trial["name"]}: C={observed}, Python={expected}')
            results.append(dict(split=split, trial=trial['name'], expected_label=trial['meta']['label'],
                                events=[e for e in observed if e[0] != 'UNKNOWN'],
                                unknown=sum(e[0] == 'UNKNOWN' for e in observed)))
    output = Path(output)
    output.write_text(json.dumps(dict(trials=len(results), c_python_identical=True, predictions=results), indent=2), encoding='utf-8')
    print(f'C/Python parity passed for all {len(results)} trials, including UNKNOWN and all timestamps.')
    return results


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('executable', 'study', 'train', 'test', 'output'):
        p.add_argument('--'+name, required=True)
    a = p.parse_args()
    verify(a.executable, a.study, a.train, a.test, a.output)
