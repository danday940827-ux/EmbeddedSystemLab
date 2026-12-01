"""Acceleration-led causal replay; firmware stays unchanged.

Old test sessions are development comparisons, not a fresh blind test.
"""
import argparse
import csv
import itertools
import json
import math
import statistics
from collections import Counter, deque
from pathlib import Path
from study_gestures import load_trials, replay as gyro_replay

A = ('ax_mg', 'ay_mg', 'az_mg')
G = ('gx_mdps', 'gy_mdps', 'gz_mdps')


def signals(trial, bias):
    gravity = None
    samples = []
    for row in trial['rows']:
        raw = [row[k] for k in A]
        if gravity is None:
            gravity = list(raw)
        dynamic = [v-base for v, base in zip(raw, gravity)]
        gravity = [base+(v-base)/16 for v, base in zip(raw, gravity)]
        gyro = [row[k]/1000-bias[i] for i, k in enumerate(G)]
        samples.append((row['relative_ms'], dynamic, gyro))
    return samples


def classify(window, p, veto):
    energy = [sum(row[1][i]**2 for row in window) for i in range(3)]
    total = sum(energy) or 1e-12
    peak = [max(abs(row[1][i]) for row in window) for i in range(3)]
    label = 'NONE'
    if energy[2]/total >= p['dominance'] and peak[2] >= p['axis_peak_mg']:
        label = 'DON'
    elif energy[1]/total >= p['dominance'] and peak[1] >= p['axis_peak_mg']:
        label = 'KA'
    proposed = label
    gyro_label = 'NONE'
    if veto:
        ge = [sum(row[2][i]**2 for row in window) for i in range(3)]
        gt = sum(ge) or 1e-12
        gp = [max(row[2][i] for row in window) for i in range(3)]
        if ge[1]/gt >= 0.55 and gp[1] >= 80:
            gyro_label = 'DON'
        elif ge[2]/gt >= 0.55 and gp[2] >= 80:
            gyro_label = 'KA'
        if label != 'NONE' and gyro_label not in ('NONE', label):
            label = 'NONE'
    return dict(label=label, accel_proposal=proposed, gyro_proposal=gyro_label,
                energy_fraction=[v/total for v in energy], absolute_peak_mg=peak)


def replay(samples, p, veto=False):
    history = deque(maxlen=3)
    window = None
    quiet = above = 0
    armed = False
    last_trigger = -10000
    events, candidates = [], []
    for sample in samples:
        ms, dynamic, _ = sample
        magnitude = math.sqrt(sum(v*v for v in dynamic))
        if window is not None:
            window.append(sample)
            if ms-onset >= p['window_ms']:
                result = classify(window, p, veto)
                result.update(onset_ms=onset, output_ms=ms)
                candidates.append(result)
                if result['label'] != 'NONE':
                    events.append(result)
                window = None
                armed = False
                quiet = above = 0
        else:
            quiet = quiet+1 if magnitude < p['quiet_mg'] else 0
            if quiet >= p['quiet_samples'] and ms-last_trigger >= p['cooldown_ms']:
                armed = True
            above = above+1 if magnitude >= p['trigger_mg'] else 0
            if armed and above >= p['trigger_samples']:
                onset = last_trigger = ms
                window = list(history)+[sample]
                armed = False
                quiet = above = 0
        history.append(sample)
    return events, candidates


def metrics(trials, predictions):
    confusion = {k: Counter() for k in ('DON', 'KA', 'OTHER', 'IDLE')}
    rows = []
    hit = missed = wrong = duplicate = false = exact = 0
    latency = []
    for trial, (events, candidates) in zip(trials, predictions):
        actual = trial['meta']['label']
        predicted = events[0]['label'] if len(events) == 1 else ('NONE' if not events else 'MULTIPLE')
        confusion[actual][predicted] += 1
        expected = actual if actual in ('DON', 'KA') else 'NONE'
        exact += predicted == expected
        if actual in ('DON', 'KA'):
            if predicted == actual:
                hit += 1
                latency.append(events[0]['output_ms']-events[0]['onset_ms'])
            elif not events:
                missed += 1
            else:
                wrong += 1
            duplicate += max(0, len(events)-1)
        else:
            false += len(events)
        rows.append(dict(trial=trial['name'], actual=actual, predicted=predicted,
                         events=events, candidates=candidates))
    return dict(exact_correct=exact, trials=len(trials), gesture_correct=hit, gesture_missed=missed,
                wrong_or_multiple=wrong, duplicates=duplicate, negative_false_events=false,
                confusion={k: dict(v) for k, v in confusion.items()},
                onset_to_output_ms=latency, predictions=rows)


def cost(m):
    return m['gesture_missed']+2*m['wrong_or_multiple']+2*m['duplicates']+2*m['negative_false_events']


def fit(train, cached):
    ranked = []
    for trigger, window, peak, dominance, consecutive in itertools.product(
            (300, 500, 700, 900), (80, 120, 160, 200), (600, 800, 1000), (0.55, 0.65, 0.75), (1, 2)):
        p = dict(trigger_mg=trigger, window_ms=window, axis_peak_mg=peak, dominance=dominance,
                 trigger_samples=consecutive, quiet_mg=150, quiet_samples=8, cooldown_ms=350)
        m = metrics(train, [replay(s, p) for s in cached])
        ranked.append((cost(m), -m['exact_correct'], window, -dominance, consecutive, trigger, peak, p, m))
    ranked.sort(key=lambda r: r[:7])
    top = ranked[0]
    return top[-2], top[-1], [dict(cost=r[0], exact_correct=r[-1]['exact_correct'], params=r[-2]) for r in ranked[:12]]


def run(train_folder, test_folder, frozen_gyro, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    train = load_trials(train_folder, 'train')
    gyro = json.loads(Path(frozen_gyro).read_text(encoding='utf-8'))
    train_signals = [signals(t, gyro['bias_dps']) for t in train]
    params, train_accel, leaderboard = fit(train, train_signals)
    (output/'locked_parameters.json').write_text(json.dumps(dict(params=params,
        gravity='Causal IIR alpha=1/16; residual before filter update, not world-frame acceleration',
        classification='DON: dynamic AZ energy, KA: dynamic AY energy; fixed grip',
        selection='Train only; historical test is reused for development comparison'), indent=2), encoding='utf-8')
    test = load_trials(test_folder, 'test')
    if {t['sha256'] for t in train} & {t['sha256'] for t in test}:
        raise ValueError('Duplicate trial across splits')
    report = dict(params=params, training_leaderboard=leaderboard, models={},
        caveats=['Historical test has been used before; this is not a fresh blind evaluation.',
                 'Recorded sessions contain wrist rotation; less-rotation gestures need new data.',
                 'IIR removes a slowly varying baseline, not exact gravity during rapid rotation.',
                 'Trial boundaries provide a quiet start; continuous play is not validated.',
                 'No firmware or GUI detector changed by this study.'])
    for split, trials, cache in (('train', train, train_signals),
                                 ('historical_test', test, [signals(t, gyro['bias_dps']) for t in test])):
        report['models'][split] = dict(
            gyro=metrics(trials, [gyro_replay(t, gyro['bias_dps'], gyro['params']) for t in trials]),
            accel=metrics(trials, [replay(s, params) for s in cache]),
            accel_gyro_veto=metrics(trials, [replay(s, params, True) for s in cache]))
    target_norms = []
    for t in train+test:
        if t['meta']['label'] not in ('DON', 'KA'):
            continue
        maximum = max(math.sqrt(sum((row[k]/1000-gyro['bias_dps'][i])**2 for i, k in enumerate(G))) for row in t['rows'])
        target_norms.append(maximum)
    report['target_gyro_max_dps'] = dict(min=min(target_norms), median=statistics.median(target_norms),
        max=max(target_norms), trials_below_90=sum(v<90 for v in target_norms), total=len(target_norms))
    report['files'] = {split: [dict(trial=t['name'], sha256=t['sha256']) for t in trials]
                       for split, trials in (('train', train), ('historical_test', test))}
    (output/'evaluation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    with (output/'predictions.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('split', 'model', 'trial', 'actual', 'predicted', 'events'))
        for split, models in report['models'].items():
            for name, m in models.items():
                for row in m['predictions']:
                    writer.writerow((split, name, row['trial'], row['actual'], row['predicted'], len(row['events'])))
    plot_report(report, output)
    print('PARAMETERS', json.dumps(params))
    print('GYRO_COVERAGE', json.dumps(report['target_gyro_max_dps']))
    for split, models in report['models'].items():
        for name, m in models.items():
            print(split, name, json.dumps({k: v for k, v in m.items() if k not in ('predictions', 'onset_to_output_ms')}))
            if m['onset_to_output_ms']:
                print('LATENCY', split, name, min(m['onset_to_output_ms']), statistics.median(m['onset_to_output_ms']), max(m['onset_to_output_ms']))
    return report


def plot_report(report, output):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(13, 5), layout='constrained')
    FigureCanvasAgg(fig)
    for i, (model, name) in enumerate((('gyro', 'Current gyro'), ('accel', 'Acceleration only'), ('accel_gyro_veto', 'Accel + gyro conflict veto'))):
        ax = fig.add_subplot(1, 3, i+1)
        labels, outputs = ('DON', 'KA', 'OTHER', 'IDLE'), ('DON', 'KA', 'NONE', 'MULTIPLE')
        m = report['models']['historical_test'][model]
        counts = [[m['confusion'][k].get(v, 0) for v in outputs] for k in labels]
        ax.imshow(counts, cmap='Blues', vmin=0, vmax=10)
        for r, line in enumerate(counts):
            for c, value in enumerate(line):
                ax.text(c, r, str(value), ha='center', va='center')
        ax.set_xticks(range(4), outputs, rotation=25)
        ax.set_yticks(range(4), labels)
        ax.set_title(name)
        ax.set_xlabel('Predicted output')
    fig.suptitle('Previously used test session: development comparison, not a fresh blind test')
    fig.savefig(output/'model_comparison.png', dpi=150)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('train', 'test', 'gyro_parameters', 'output'):
        p.add_argument('--'+key.replace('_', '-'), required=True)
    a = p.parse_args()
    run(a.train, a.test, a.gyro_parameters, a.output)
