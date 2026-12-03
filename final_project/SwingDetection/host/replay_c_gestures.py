"""Compare C with Python on local CSVs; direction variant currently disables recovery for testing."""
import argparse
import json
import subprocess
from pathlib import Path
from study_gestures import load_trials, replay


def verify(executable, study, train, test, output, variant='direction-v3'):
    executable = Path(executable).resolve()
    config = json.loads(Path(study).read_text(encoding='utf-8'))
    results = []
    for split, folder in (('train', train), ('test', test)):
        for trial in load_trials(folder, split):
            if variant in ('or-v2','direction-v3'):
                from or_reference import replay as replay_or
                expected_events, expected_candidates = replay_or(trial, config['bias_dps'], directions=(-1,1) if variant=='direction-v3' else None,
                    cooldown_ms=250 if variant=='direction-v3' else 350, quiet_samples=4 if variant=='direction-v3' else 8,
                    recovery_enabled=variant!='direction-v3')
            else:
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
    summary = {}
    for split in ('train', 'test'):
        group=[r for r in results if r['split']==split]
        confusion={label:{} for label in ('DON','KA','OTHER','IDLE')}
        for r in group:
            predicted=r['events'][0][0] if len(r['events'])==1 else 'NONE' if not r['events'] else 'MULTIPLE'
            counts=confusion[r['expected_label']]
            counts[predicted]=counts.get(predicted,0)+1
        summary[split]=confusion
    output.write_text(json.dumps(dict(variant=variant,assumed_direction_signs=(-1,1) if variant=="direction-v3" else None,trials=len(results), c_python_identical=True,
                                     historical_test_is_not_new_blind_data=True,summary=summary,predictions=results), indent=2), encoding='utf-8')
    print(f'C/Python parity passed for all {len(results)} trials, including UNKNOWN and all timestamps.')
    print(json.dumps(summary,indent=2))
    return results


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('executable', 'study', 'train', 'test', 'output'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--variant', choices=('direction-v3','or-v2','gyro-v1'),default='direction-v3')
    a = p.parse_args()
    verify(a.executable, a.study, a.train, a.test, a.output,a.variant)
