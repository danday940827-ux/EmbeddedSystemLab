"""Sensitivity study prioritizing positive-hit coverage proxies over movement rejection.

No per-hit timing ground truth: count sufficiency and label subsequences must not
be called recall. Each variant changes one parameter from guarded90_ratio1.5.
"""
import csv
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from collections import defaultdict
from gesture_baselines import Config
from gesture_followup import replay_guarded_peaks


def lcs_length(expected, predicted):
    row=[0]*(len(predicted)+1)
    for label in expected:
        new=[0]
        for j,value in enumerate(predicted,1):
            new.append(row[j-1]+1 if label==value else max(row[j],new[-1]))
        row=new
    return row[-1]


def metrics(trials,name):
    positive=[r for r in trials if r['expected']]
    negative=[r for r in trials if not r['expected']]
    return dict(method=name,positive_trials=len(positive),
        positive_count_sufficient=sum(len(r['methods'][name]['predicted'])>=len(r['expected']) for r in positive),
        positive_label_sequence_covered=sum(lcs_length(r['expected'],r['methods'][name]['predicted'])==len(r['expected']) for r in positive),
        positive_exact=sum(r['methods'][name]['predicted']==r['expected'] for r in positive),
        positive_count_deficit=sum(max(0,len(r['expected'])-len(r['methods'][name]['predicted'])) for r in positive),
        positive_label_deficit=sum(len(r['expected'])-lcs_length(r['expected'],r['methods'][name]['predicted']) for r in positive),
        positive_extra_count=sum(max(0,len(r['methods'][name]['predicted'])-len(r['expected'])) for r in positive),
        negative_trials=len(negative),negative_trials_with_events=sum(bool(r['methods'][name]['predicted']) for r in negative))


def evaluate():
    host=Path(__file__).resolve().parent;root=host/'recordings'
    source=root/'baseline_followup_v1/results.json'
    existing=json.loads(source.read_text(encoding='utf-8'))
    output=root/'hit_priority_study_v1';output.mkdir(exist_ok=True)
    # Finite sensitivity comparisons; no grid search or automatic winner.
    variants={'guarded90_ratio1.5':(Config(),1.5),
              'start70_only':(replace(Config(),start_dps=70),1.5),
              'drop20_only':(replace(Config(),drop_dps=20),1.5),
              'ratio1_only':(Config(),1.0)}
    results=[];input_hashes=[]
    for old in existing:
        folder=root/old['session']
        path=next(folder.glob(f'trial_{old["trial"]:04d}_*.json'))
        meta=json.loads(path.read_text(encoding='utf-8'))
        assert not meta['excluded'] and meta['quality_ok']
        with path.with_suffix('.csv').open() as f:
            rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(f)]
        trial=dict(meta=meta,rows=rows)
        result={k:old[k] for k in ('session','trial','label','group','notes','expected')}
        result['methods']={'current':old['detectors']['current']}
        for name,(config,ratio) in variants.items():
            events,diagnostics=replay_guarded_peaks(trial,config=config,ratio=ratio)
            result['methods'][name]=dict(predicted=[e['label'] for e in events],events=events,diagnostics=diagnostics)
        assert result['methods']['guarded90_ratio1.5']['predicted']==old['detectors']['guarded_ratio_1.5']['predicted']
        results.append(result)
        input_hashes.append(dict(path=str(path.relative_to(root)),
            csv_sha256=hashlib.sha256(path.with_suffix('.csv').read_bytes()).hexdigest(),
            metadata_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    summaries=[]
    for scope in ('all','session','label'):
        groups=defaultdict(list)
        for r in results:
            groups['all' if scope=='all' else r[scope]].append(r)
        for key,group in groups.items():
            for name in results[0]['methods']:
                summaries.append(dict(scope=scope,group=key,**metrics(group,name)))
    with (output/'summary.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(summaries[0]));writer.writeheader();writer.writerows(summaries)
    (output/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'manifest.json').write_text(json.dumps(dict(
        objective='Prioritize true-hit retention; general movement false positives secondary. Keep duplicate counting visible.',
        variants={name:dict(start_dps=c.start_dps,drop_dps=c.drop_dps,ratio=ratio) for name,(c,ratio) in variants.items()},
        input_hashes=input_hashes,exploratory_only=True,
        upstream_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        source_hashes={name:hashlib.sha256((host/name).read_bytes()).hexdigest() for name in
                       ('gesture_followup.py','gesture_baselines.py','evaluate_hit_priority.py')},
        limitations=['No per-hit temporal ground truth: counts can hide substitution of a return for a missed intended strike.',
                     'Label subsequence can hide extra events and wrong timing; not precision or recall.',
                     'Fixed-grip gyro only; pure translation and very rapid/weak alternating strokes unverified.',
                     'Previously inspected recordings, no blind validation.']),ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 優先保留揮擊的敏感度比較','',
           '依使用者新優先順序：先看正樣本事件數不足與類別序列覆蓋；一般搬動誤觸次要，但同一擊重複計數仍列出。','',
           '| 方法 | 正樣本事件數足夠 /98 | 正確類別序列可找到 /98 | 正樣本完整相符 /98 | 正樣本額外事件數 | 負樣本出事件 /41 |',
           '|---|---:|---:|---:|---:|---:|']
    for s in summaries:
        if s['scope']=='all':
            lines.append(f"| {s['method']} | {s['positive_count_sufficient']} | {s['positive_label_sequence_covered']} | {s['positive_exact']} | {s['positive_extra_count']} | {s['negative_trials_with_events']} |")
            print(json.dumps(s))
    lines+=['','注意：事件數足夠與類別子序列覆蓋不是實際逐擊 recall，回手事件可能補足被漏掉的一擊。',
        '三種敏感度版本各只改 start 90→70、drop 40→20 或 ratio 1.5→1.0；沒有自動挑最高總分。',
        '未修改韌體，也未因此調整資料標籤或排除錯誤試次。']
    (output/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':
    evaluate()
