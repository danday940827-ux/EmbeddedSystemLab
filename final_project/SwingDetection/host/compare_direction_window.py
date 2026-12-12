"""One-variable replay: direction history allowed versus onset..+60 ms only."""
import csv
import json
import subprocess
from pathlib import Path
from or_reference import replay


def compare():
    host = Path(__file__).resolve().parent
    output = host / 'recordings/direction_window_study'
    output.mkdir(exist_ok=True)
    trials, summaries = [], []
    for folder in sorted((host/'recordings').glob('20261212T*')):
        group = []
        for path in sorted(folder.glob('trial_*.json')):
            meta = json.loads(path.read_text(encoding='utf-8'))
            if meta['excluded'] or not meta['quality_ok'] or meta['sensor']['sample_rate_hz'] != 104:
                continue
            with path.with_suffix('.csv').open() as f:
                rows = [{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
            expected = meta.get('expected_sequence', [meta['label']] if meta['label'] in ('DON','KA') else [])
            result = dict(session=folder.name, trial=meta['trial'], expected=expected,
                          group=meta.get('experiment',meta['label']), notes=meta.get('notes',''))
            for enabled, name, executable in ((False,'before','test_direction_baseline.exe'),
                                              (True,'after','test_direction_experiment.exe')):
                events, candidates = replay(dict(rows=rows,meta=meta),
                    directions=tuple(meta.get('direction_signs') or (-1,1)), recovery_enabled=False,
                    dedup_peaks=True, direction_post_onset_only=enabled)
                lines = subprocess.check_output([str(host.parent/'tests'/executable), '--replay',
                                                 str(path.with_suffix('.csv'))],text=True).splitlines()
                expected_lines = [','.join(map(str,[c['label'] if c['label']!='NONE' else 'UNKNOWN',
                    c['onset_ms'],c['output_ms'],c['peak_ms']])) for c in candidates]
                assert lines == expected_lines, (folder.name,path.name,name)
                result[name] = [e['label'] for e in events]
                result[name+'_candidates'] = candidates
            group.append(result)
        if group:
            summary = dict(session=folder.name,n=len(group),
                before_matches=sum(r['before']==r['expected'] for r in group),
                after_matches=sum(r['after']==r['expected'] for r in group),
                improved=[r['trial'] for r in group if r['before']!=r['expected'] and r['after']==r['expected']],
                regressed=[r['trial'] for r in group if r['before']==r['expected'] and r['after']!=r['expected']],
                remaining=[r['trial'] for r in group if r['after']!=r['expected']],
                changes=[dict(trial=r['trial'],before=r['before'],after=r['after'])
                         for r in group if r['before']!=r['after']])
            summaries.append(summary)
            trials.extend(group)
    data = dict(c_python_identical=True,total=len(trials),sessions=summaries,trials=trials,
        limitations=['Per-trial reset, not continuous live execution.',
                     'Oldest session direction signs assumed (-1,1); no per-trial calibration snapshot.',
                     'Expected sequences are intentions, not individual hit timestamps.',
                     'Same recordings used for diagnosis; no blind prospective validation.'])
    (output/'results.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(total=len(trials),sessions=summaries),indent=2))


if __name__ == '__main__':
    compare()
