"""Inspect labelled recordings; summarize features without training a classifier."""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path
from recording import LABELS

AXES = ('ax_mg', 'ay_mg', 'az_mg', 'gx_mdps', 'gy_mdps', 'gz_mdps')


def analyze_session(folder):
    folder = Path(folder).resolve()
    manifests = sorted(folder.glob('trial_*.json'))
    if not manifests:
        raise ValueError('此 session 尚無試次，請先錄製至少一筆')
    output = folder / 'analysis'
    output.mkdir(exist_ok=True)
    features, examples = [], {}
    summary = dict(trials=len(manifests), included=0, excluded_or_flagged=0,
                   counts={split: {label: 0 for label in LABELS} for split in ('train', 'test')},
                   quality_flags={}, notes=[
                       'Quality checks do not validate gesture labels or classification accuracy.',
                       'Acceleration baseline uses first 0.5 s, not full orientation compensation.',
                       'Keep different recording sessions for training and evaluation.'])
    for path in manifests:
        meta = json.loads(path.read_text(encoding='utf-8'))
        if meta.get('schema') != 'taiko_trial_v1':
            raise ValueError(f'不支援的 metadata: {path.name}')
        for flag in meta['flags']:
            summary['quality_flags'][flag] = summary['quality_flags'].get(flag, 0) + 1
        if meta['excluded'] or not meta['quality_ok']:
            summary['excluded_or_flagged'] += 1
            continue
        with path.with_suffix('.csv').open(newline='', encoding='utf-8') as handle:
            rows = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(handle)]
        if len(rows) < 2 or len(rows) != meta['sample_count']:
            raise ValueError(f'CSV 與 metadata 不一致: {path.name}')
        result = dict(session=meta['session'], trial=meta['trial'], label=meta['label'],
                      split=meta['split'], samples=len(rows), duration_s=rows[-1]['relative_ms']/1000,
                      observed_sample_rate_hz=meta.get('observed_sample_rate_hz', 0))
        baseline_rows = [r for r in rows if r['relative_ms'] < 500]
        for axis in AXES:
            baseline = statistics.mean(r[axis] for r in baseline_rows)
            values = [r[axis] - baseline for r in rows]
            result[axis + '_baseline'] = baseline
            result[axis + '_positive_peak'] = max(values)
            result[axis + '_negative_peak'] = min(values)
            result[axis + '_rms'] = math.sqrt(statistics.mean(v*v for v in values))
            if axis.startswith('g'):
                result[axis.replace('_mdps', '_relative_rotation_deg')] = sum(
                    (a+b)*0.5*(right['relative_ms']-left['relative_ms'])/1e6
                    for a, b, left, right in zip(values, values[1:], rows, rows[1:]))
        features.append(result)
        summary['included'] += 1
        summary['counts'][meta['split']][meta['label']] += 1
        examples.setdefault(meta['label'], (rows, meta))
    if features:
        with (output/'features.csv').open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(features[0]))
            writer.writeheader()
            writer.writerows(features)
    else:
        (output/'features.csv').write_text('session,trial,label,split\n', encoding='utf-8')
    (output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    # Separate Figures and Agg canvas keep the GUI's live Tk figure independent.
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    labels = [label for label in LABELS if label in examples]
    fig = Figure(figsize=(max(6, 4*len(labels)), 7), layout='constrained')
    FigureCanvasAgg(fig)
    if not labels:
        fig.add_subplot().text(0.1, 0.5, 'No quality-passed trials; inspect metadata flags.')
    for i, label in enumerate(labels):
        rows, meta = examples[label]
        for panel in range(2):
            ax = fig.add_subplot(2, len(labels), panel*len(labels)+i+1)
            for axis, color in zip(AXES[panel*3:panel*3+3], ('#2563eb', '#d97706', '#15803d')):
                divisor = 1000 if panel else 1
                ax.plot([r['relative_ms']/1000 for r in rows], [r[axis]/divisor for r in rows],
                        color=color, label=axis[:2].upper())
            ax.set_title(f'{label} #{meta["trial"]} ({meta["split"]})')
            ax.set_xlabel('Board-relative time (s)')
            ax.set_ylabel('Angular rate (dps)' if panel else 'Acceleration (mg)')
            ax.grid(alpha=0.25)
            ax.legend(fontsize=8)
    fig.savefig(output/'examples.png', dpi=140)
    from analyze_diagnostics import analyze_diagnostics
    analyze_diagnostics(folder)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', help='Path to one recordings/session folder')
    args = parser.parse_args()
    print(analyze_session(args.session))
