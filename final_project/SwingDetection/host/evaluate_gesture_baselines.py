"""Fixed-parameter, retrospective comparison of three causal detectors."""
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

from gesture_baselines import configuration, replay_fsm, replay_peaks
from or_reference import replay


def edit_distance(a, b):
    row = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1]+1,row[j]+1,row[j-1]+(x!=y)))
        row = new
    return row[-1]


def evaluate(root=None):
    host = Path(__file__).resolve().parent
    root = Path(root) if root else host/'recordings'
    output = root/'baseline_study_v1'
    output.mkdir(exist_ok=True)
    results, inputs, skipped = [], [], []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or not folder.name[:8].isdigit():
            continue
        for path in sorted(folder.glob('trial_*.json')):
            meta = json.loads(path.read_text(encoding='utf-8'))
            if meta['excluded'] or not meta['quality_ok'] or meta['sensor']['sample_rate_hz'] != 104:
                skipped.append(str(path.relative_to(root)))
                continue
            with path.with_suffix('.csv').open() as f:
                rows = [{k:int(v) for k,v in row.items()} for row in csv.DictReader(f)]
            assert len(rows) == meta['sample_count'], path
            assert all(((b['seq']-a['seq']) & 0xffffffff)==1 and
                       ((b['board_ms']-a['board_ms']) & 0xffffffff) in (9,10)
                       for a,b in zip(rows,rows[1:])), path
            expected = meta.get('expected_sequence', [meta['label']] if meta['label'] in ('DON','KA') else [])
            signs = meta.get('direction_signs') or (-1,1)
            trial = dict(meta=meta,rows=rows)
            detectors = dict(current=replay(trial,directions=tuple(signs),recovery_enabled=False,
                                           dedup_peaks=True,direction_post_onset_only=False),
                             swing_fsm=replay_fsm(trial), peak_drop=replay_peaks(trial))
            result = dict(session=folder.name,trial=meta['trial'],label=meta['label'],
                group=meta.get('experiment',meta['label']),notes=meta.get('notes',''),
                original_split=meta['split'],expected=expected,detectors={})
            for name,(events,diagnostics) in detectors.items():
                predicted = [e['label'] for e in events]
                result['detectors'][name] = dict(predicted=predicted,events=events,
                    diagnostics=diagnostics,exact_match=predicted==expected,
                    edit_distance=edit_distance(expected,predicted),
                    extra_count_lower_bound=max(0,len(predicted)-len(expected)),
                    missing_count_lower_bound=max(0,len(expected)-len(predicted)))
            results.append(result)
            inputs.append(dict(path=str(path.relative_to(root)),
                csv_sha256=hashlib.sha256(path.with_suffix('.csv').read_bytes()).hexdigest(),
                metadata_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                assumed_direction_signs=meta.get('direction_signs') is None))
    summaries = []
    for scope in ('all','session','label','group','task'):
        groups = defaultdict(list)
        for r in results:
            key = ('all' if scope=='all' else r['session'] if scope=='session' else r['label']
                   if scope=='label' else ('negative' if not r['expected'] else 'single'
                   if len(r['expected'])==1 else 'double') if scope=='task'
                   else r['group']+' / '+r['notes'])
            groups[key].append(r)
        for key,trials in groups.items():
            for name in ('current','swing_fsm','peak_drop'):
                records = [r['detectors'][name] for r in trials]
                delays = [e['output_ms']-e['peak_ms'] for r in records for e in r['events']]
                summaries.append(dict(scope=scope,group=key,detector=name,trials=len(trials),
                    exact_matches=sum(r['exact_match'] for r in records),
                    sequence_edit_distance=sum(r['edit_distance'] for r in records),
                    extra_count_lower_bound=sum(r['extra_count_lower_bound'] for r in records),
                    missing_count_lower_bound=sum(r['missing_count_lower_bound'] for r in records),
                    negative_trials=sum(not t['expected'] for t in trials),
                    negative_trials_with_events=sum(not t['expected'] and bool(t['detectors'][name]['predicted']) for t in trials),
                    peak_to_output_median_ms=statistics.median(delays) if delays else None))
    manifest = dict(config=configuration(),input_trials=inputs,skipped=skipped,
        source_hashes={name:hashlib.sha256((host/name).read_bytes()).hexdigest() for name in
                       ('gesture_baselines.py','or_reference.py','evaluate_gesture_baselines.py')})
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (output/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    with (output/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(summaries[0]));writer.writeheader();writer.writerows(summaries)
    lines=['# 離線基準 v1（固定參數，沒有搜尋最佳門檻）','',
           '這是已看過資料的回顧比較，不是盲測，也不是整體準確率。韌體與板子沒有修改。','',
           '| 分組 | 方法 | 完整序列相符 | 多出事件數下限 | 缺少事件數下限 | 負樣本出事件試次 |',
           '|---|---|---:|---:|---:|---:|']
    for s in summaries:
        if s['scope'] not in ('all','label','task'):
            continue
        lines.append(f"| {s['group']} | {s['detector']} | {s['exact_matches']}/{s['trials']} | {s['extra_count_lower_bound']} | {s['missing_count_lower_bound']} | {s['negative_trials_with_events']}/{s['negative_trials']} |")
    lines += ['', '## 解讀限制','',
        '- current 是統一啟用同峰值去重、原方向規則的現行 Python 參考；不是直接拼接各時期板端版本。',
        '- FSM 用帶正負號的最強旋轉軸建立完整 swing，峰後下降 40 deg/s 確認；反向 swing 也進入恢復，不直接當作新的有效揮擊。',
        '- peak_drop 用三點局部正峰、谷底到峰上升量、峰後下降量與 80 ms 最短峰間隔。這是峰形基準，沒有重製論文二階導數方法。',
        '- 兩個新基準只用 gyro Y/Z；平移動作可能漏判，沒有完整姿態補償。若旋轉方向沒有通過零，不能期待峰值方法正確辨識主動作意圖。',
        '- 事件數差只是多算／漏算下限。沒有逐擊標註，不能計算可信的逐擊 precision/recall/F1，也不能確定哪一筆事件對應真實擊打。',
        '- peak-to-output 只是各方法選定峰值到確認的延遲，峰值定義不完全相同，不是相對人工真實擊打的延遲。',
        '- 每筆從零開始，與連續板端狀態不同；最早資料方向以 (-1,1) 假設。所有已看過的 test 現在都算探索資料。',
        '- 所有參數見 manifest.json，未根據本次結果搜尋或重新選參數；結果不好也照實保留。',
        '', '重現：在 host 執行 .venv/Scripts/python.exe evaluate_gesture_baselines.py。',
        '輸出 results.json（所有事件與狀態診斷）、summary.csv（分組比較）、manifest.json（來源、參數與資料雜湊）。']
    (output/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    plot_comparison(output, summaries)
    for s in summaries:
        if s['scope'] in ('all','task'):
            print(json.dumps(s,ensure_ascii=True))
    return output


def plot_comparison(output, summaries):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(10,5),layout='constrained');FigureCanvasAgg(fig)
    ax=fig.add_subplot()
    tasks=('single','double','negative')
    colors=('#64748b','#d97706','#2563eb')
    for i,name in enumerate(('current','swing_fsm','peak_drop')):
        data=[next(s for s in summaries if s['scope']=='task' and s['group']==task and s['detector']==name) for task in tasks]
        bars=ax.bar([j+(i-1)*.25 for j in range(3)],
            [s['exact_matches']/s['trials']*100 for s in data],width=.24,color=colors[i],label=name)
        ax.bar_label(bars,labels=[f"{s['exact_matches']}/{s['trials']}" for s in data],padding=3)
    ax.set_xticks(range(3),['Single hit','Double hit','Negative: no hit expected'])
    ax.set_ylabel('Exact expected-sequence matches (%)');ax.set_ylim(0,110)
    ax.set_title('Fixed-parameter offline baselines: retrospective comparison')
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.10),ncols=3)
    ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    fig.savefig(output/'comparison.png',dpi=150)


if __name__ == '__main__':
    evaluate()
