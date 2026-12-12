"""Verify every C peak decision and accepted event against the causal reference."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path
from gesture_followup import replay_guarded_peaks


def verify():
    host=Path(__file__).resolve().parent;root=host/'recordings'
    manifest=json.loads((root/'baseline_study_v1/manifest.json').read_text(encoding='utf-8'))
    exe=host.parent/'tests/test_peak_detector.exe';results=[]
    reasons={'accepted':1,'opposite_lobe_stronger':2,'peak_lockout':3,'peak_timeout':4}
    for item in manifest['input_trials']:
        path=root/item['path'];meta=json.loads(path.read_text(encoding='utf-8'))
        assert hashlib.sha256(path.with_suffix('.csv').read_bytes()).hexdigest()==item['csv_sha256']
        with path.with_suffix('.csv').open() as f:
            rows=[{k:int(v) for k,v in row.items()} for row in csv.DictReader(f)]
        events,diagnostics=replay_guarded_peaks(dict(meta=meta,rows=rows))
        expected=[','.join(map(str,[d['output_ms'],d['onset_ms'],d['peak_ms'],d['axis'],reasons[d['reason']],
                  round(d['peak_dps']*1000),round(d.get('opposite_peak_dps',0)*1000)])) for d in diagnostics]
        observed=subprocess.check_output([str(exe),'--trace',str(path.with_suffix('.csv'))],text=True).splitlines()
        assert observed==expected,(str(path),observed,expected)
        expected_events=[','.join(map(str,[e['label'],e['onset_ms'],e['output_ms'],e['peak_ms']])) for e in events]
        observed_events=subprocess.check_output([str(exe),'--replay',str(path.with_suffix('.csv'))],text=True).splitlines()
        assert observed_events==expected_events,(str(path),observed_events,expected_events)
        results.append(dict(trial=str(path.relative_to(root)),events=len(events),decisions=len(diagnostics)))
    output=root/'peak_firmware_v1';output.mkdir(exist_ok=True)
    report=dict(trials=len(results),all_events_and_diagnostics_identical=True,results=results,
                parameters=dict(start_mdps=90000,drop_mdps=40000,lookback_ms=400,ratio=[3,2],lockout_ms=80),
                executable_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    (output/'parity.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'All {len(results)} trials: C/Python accepted events, rejection reasons, heights and timestamps identical.')


if __name__=='__main__':
    verify()
