"""Predeclared architecture ablations; report all ratios, not just best score."""
import csv
import hashlib
import json
from pathlib import Path
from collections import defaultdict
from gesture_followup import replay_axis_rearm, replay_lobe_ratio, replay_guarded_peaks
from evaluate_gesture_baselines import edit_distance


def evaluate():
    host=Path(__file__).resolve().parent
    root=host/'recordings'
    baseline=root/'baseline_study_v1'
    manifest=json.loads((baseline/'manifest.json').read_text(encoding='utf-8'))
    original=json.loads((baseline/'results.json').read_text(encoding='utf-8'))
    originals={(r['session'],r['trial']):r for r in original}
    output=root/'baseline_followup_v1';output.mkdir(exist_ok=True)
    all_results=[]
    for entry in manifest['input_trials']:
        path=root/entry['path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['metadata_sha256']
        assert hashlib.sha256(path.with_suffix('.csv').read_bytes()).hexdigest()==entry['csv_sha256']
        meta=json.loads(path.read_text(encoding='utf-8'))
        with path.with_suffix('.csv').open() as f:
            rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
        source=originals[(path.parent.name,meta['trial'])]
        result={k:v for k,v in source.items() if k!='detectors'}
        result['detectors']={k:v for k,v in source['detectors'].items()}
        trial=dict(meta=meta,rows=rows)
        variants=dict(axis_rearm=replay_axis_rearm(trial))
        for ratio in (1.0,1.5,2.0):
            variants[f'lobe_ratio_{ratio}']=replay_lobe_ratio(trial,ratio=ratio)
            variants[f'guarded_ratio_{ratio}']=replay_guarded_peaks(trial,ratio=ratio)
        for name,(events,diagnostics) in variants.items():
            predicted=[e['label'] for e in events]
            result['detectors'][name]=dict(predicted=predicted,events=events,diagnostics=diagnostics,
                exact_match=predicted==result['expected'],
                edit_distance=edit_distance(result['expected'],predicted),
                extra_count_lower_bound=max(0,len(predicted)-len(result['expected'])),
                missing_count_lower_bound=max(0,len(result['expected'])-len(predicted)))
        all_results.append(result)
    summaries=[]
    methods=list(all_results[0]['detectors'])
    for scope in ('all','task','session','label'):
        groups=defaultdict(list)
        for r in all_results:
            key=('all' if scope=='all' else r['session'] if scope=='session' else r['label']
                 if scope=='label' else 'negative' if not r['expected'] else 'single'
                 if len(r['expected'])==1 else 'double')
            groups[key].append(r)
        for key,group in groups.items():
            for name in methods:
                records=[r['detectors'][name] for r in group]
                summaries.append(dict(scope=scope,group=key,method=name,n=len(group),
                    matches=sum(r['exact_match'] for r in records),
                    edits=sum(r['edit_distance'] for r in records),
                    extra_lower_bound=sum(r['extra_count_lower_bound'] for r in records),
                    missing_lower_bound=sum(r['missing_count_lower_bound'] for r in records)))
    (output/'results.json').write_text(json.dumps(all_results,ensure_ascii=False,indent=2),encoding='utf-8')
    with (output/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(summaries[0]));writer.writeheader();writer.writerows(summaries)
    (output/'manifest.json').write_text(json.dumps(dict(inputs=manifest['input_trials'],
        baseline_manifest_sha256=hashlib.sha256((baseline/'manifest.json').read_bytes()).hexdigest(),
        variants=dict(axis_rearm='Positive cycle: own-axis release then new positive swing; reverse cycle retains quiet recovery',
                      lobe_ratio='Positive peak >= ratio * preceding negative gyro magnitude in same axis, lookback 400 ms',
                      guarded_ratio='Same polarity gate before accepted-event lockout; rejected peaks do not occupy protection'),
        ratios=[1.0,1.5,2.0],parameter_search=False,
        source_hashes={name:hashlib.sha256((host/name).read_bytes()).hexdigest() for name in
                       ('gesture_followup.py','evaluate_gesture_followup.py','gesture_baselines.py')},
        warning='Previously inspected data. All variants retained; no best-parameter validation claim.'),
        ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 恢復與正反波瓣的探索比較','',
           '固定同一批 139 筆資料，未改韌體。所有比例都報告；不是在盲測上選最佳參數。','',
           '| 方法 | 單擊相符 /34 | 雙擊相符 /64 | 負樣本零事件 /41 | 全部相符 /139 |',
           '|---|---:|---:|---:|---:|']
    for name in methods:
        def score(scope,key):
            return next(s['matches'] for s in summaries if s['scope']==scope and s['group']==key and s['method']==name)
        lines.append(f'| {name} | {score("task","single")} | {score("task","double")} | {score("task","negative")} | {score("all","all")} |')
    lines+=['','這些不是逐擊正確率。正反波瓣比例是本專案假設，不是文獻證明的通用規則。',
        'axis_rearm 僅改恢復條件；lobe_ratio 僅在既有峰值候選上加同軸前向／反向強度比較。',
        '無旋轉平移、跨軸旋轉、回位與刻意擊打物理相同時，這些 gyro-only 基準仍可能失敗。',
        '看總分外必須檢查每個 session、UP、RIGHT、OTHER 負樣本與失敗案例；詳見 summary.csv 及 results.json。']
    (output/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('\n'.join(lines))


if __name__=='__main__':
    evaluate()
