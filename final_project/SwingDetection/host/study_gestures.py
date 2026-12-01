"""Train-only rule selection and one held-out, causal replay evaluation.

This is an offline study, not a change to the device's gesture detector.
"""
import argparse
import csv
import hashlib
import itertools
import json
import math
import statistics
from collections import Counter, deque
from pathlib import Path
from sensor_config import SUPPORTED_CONFIGS

AXES = ('gx_mdps', 'gy_mdps', 'gz_mdps')


def load_trials(folder, split):
    trials = []
    for path in sorted(Path(folder).glob('trial_*.json')):
        meta = json.loads(path.read_text(encoding='utf-8'))
        if meta['excluded'] or not meta['quality_ok']:
            continue
        if meta['split'] != split:
            raise ValueError(f'Unexpected split: {path.name}')
        config=tuple(meta['sensor'].get(k) for k in ('schema','sample_rate_hz','accel_range_g','gyro_range_dps'))
        if config not in SUPPORTED_CONFIGS:
            raise ValueError('Different IMU settings')
        raw = path.with_suffix('.csv').read_bytes()
        with path.with_suffix('.csv').open(newline='', encoding='utf-8') as handle:
            rows = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(handle)]
        if len(rows) != meta['sample_count']:
            raise ValueError('Sample count mismatch')
        trials.append(dict(name=path.stem, meta=meta, rows=rows, sha256=hashlib.sha256(raw).hexdigest()))
    if not trials:
        raise ValueError('No eligible trials')
    return trials


def classify(window, params):
    energy = [sum(row[axis]**2 for _, row in window) for axis in range(3)]
    total = sum(energy) or 1e-12
    positive = [max(row[axis] for _, row in window) for axis in range(3)]
    label = 'NONE'
    if energy[1]/total >= params['dominance'] and positive[1] >= params['positive_peak_dps']:
        label = 'DON'
    elif energy[2]/total >= params['dominance'] and positive[2] >= params['positive_peak_dps']:
        label = 'KA'
    return dict(label=label, energy_fraction=[v/total for v in energy], positive_peak=positive)


def replay(trial, bias, params):
    history = deque(maxlen=3)
    window = None
    quiet = above = 0
    armed = False
    last_trigger = -10000
    events, candidates = [], []
    for row in trial['rows']:
        ms = row['relative_ms']
        gyro = [(row[axis]/1000)-bias[k] for k, axis in enumerate(AXES)]
        sample = (ms, gyro)
        magnitude = math.sqrt(sum(v*v for v in gyro))
        if window is not None:
            window.append(sample)
            if ms - onset >= params['window_after_ms']:
                result = classify(window, params)
                result.update(onset_ms=onset, output_ms=ms)
                dominant = 1 if result['label'] == 'DON' else 2
                result['peak_ms'] = max(window, key=lambda v: v[1][dominant])[0]
                candidates.append(result)
                if result['label'] != 'NONE':
                    events.append(result)
                window = None
                armed = False
                quiet = above = 0
        else:
            quiet = quiet+1 if magnitude < params['quiet_dps'] else 0
            if quiet >= params['quiet_samples'] and ms-last_trigger >= params['cooldown_ms']:
                armed = True
            above = above+1 if magnitude >= params['trigger_dps'] else 0
            if armed and above >= 2:
                onset = ms
                last_trigger = ms
                window = list(history)+[sample]
                armed = False
                quiet = above = 0
        history.append(sample)
    return events, candidates


def evaluate(trials, bias, params):
    correct = wrong = missed = extras = false = 0
    rows, confusion = [], {label: Counter() for label in ('DON', 'KA', 'OTHER', 'IDLE')}
    latency = []
    for trial in trials:
        label = trial['meta']['label']
        expected = label if label in ('DON', 'KA') else 'NONE'
        events, candidates = replay(trial, bias, params)
        predicted = events[0]['label'] if len(events) == 1 else ('NONE' if not events else 'MULTIPLE')
        confusion[label][predicted] += 1
        if expected in ('DON', 'KA'):
            if predicted == expected:
                correct += 1
                latency.append(events[0]['output_ms']-events[0]['onset_ms'])
            elif not events:
                missed += 1
            else:
                wrong += 1
            extras += max(0, len(events)-1)
        elif events:
            false += len(events)
        rows.append(dict(trial=trial['name'], expected=label, predicted=predicted,
                         events=events, candidates=candidates))
    return dict(gesture_correct=correct, gesture_missed=missed, gesture_wrong_or_multiple=wrong,
                duplicate_events=extras, false_events_on_negative=false,
                exact_trial_correct=sum(row['predicted'] == (row['expected'] if row['expected'] in ('DON', 'KA') else 'NONE') for row in rows),
                trial_count=len(trials), confusion={k: dict(v) for k, v in confusion.items()},
                onset_to_output_ms=latency, predictions=rows)


def fit(train):
    idle = [row for trial in train if trial['meta']['label'] == 'IDLE' for row in trial['rows']]
    if not idle:
        raise ValueError('Need training IDLE data for gyro bias')
    bias = [statistics.median(row[k]/1000 for row in idle) for k in AXES]
    ranked = []
    # All candidate choices fixed before opening the held-out files.
    for trigger, window, peak, dominance in itertools.product((50, 70, 90), (80, 120, 160, 200), (80, 100, 120), (0.55, 0.65, 0.75)):
        params = dict(trigger_dps=trigger, window_after_ms=window, positive_peak_dps=peak,
                      dominance=dominance, quiet_dps=25, quiet_samples=8, cooldown_ms=350)
        metrics = evaluate(train, bias, params)
        cost = (metrics['gesture_missed'] + 2*metrics['gesture_wrong_or_multiple'] +
                2*metrics['duplicate_events'] + 2*metrics['false_events_on_negative'])
        ranked.append((cost, -metrics['exact_trial_correct'], window, -dominance, trigger, peak, params, metrics))
    ranked.sort(key=lambda r: r[:6])
    winner = ranked[0]
    leaderboard = [dict(cost=r[0], params=r[6], exact_correct=r[7]['exact_trial_correct']) for r in ranked[:12]]
    return bias, winner[6], winner[7], leaderboard


def plot_report(train, test, bias, report, output):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(12, 5), layout='constrained')
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(121)
    colors = dict(DON='#d94841', KA='#2563eb', OTHER='#a16207', IDLE='#15803d')
    for trials, marker, split in ((train, 'o', 'train'), (test, '^', 'test')):
        for label in colors:
            points = []
            for trial in trials:
                if trial['meta']['label'] != label:
                    continue
                points.append([math.sqrt(statistics.mean((row[AXES[k]]/1000-bias[k])**2 for row in trial['rows'])) for k in (1, 2)])
            ax.scatter([p[0] for p in points], [p[1] for p in points], marker=marker,
                       color=colors[label], label=f'{split} {label}', alpha=0.8)
    ax.set_xlabel('Whole-trial GY RMS (dps)')
    ax.set_ylabel('Whole-trial GZ RMS (dps)')
    ax.set_title('Data overview (not the online decision feature)')
    ax.grid(alpha=0.2)
    ax.legend(fontsize=8)
    ax = fig.add_subplot(122)
    labels, predictions = ('DON', 'KA', 'OTHER', 'IDLE'), ('DON', 'KA', 'NONE', 'MULTIPLE')
    values = [[report['test']['confusion'][k].get(p, 0) for p in predictions] for k in labels]
    ax.imshow(values, cmap='Blues', vmin=0)
    for i, line in enumerate(values):
        for j, value in enumerate(line):
            ax.text(j, i, str(value), ha='center', va='center')
    ax.set_xticks(range(4), predictions)
    ax.set_yticks(range(4), labels)
    ax.set_xlabel('Predicted output')
    ax.set_ylabel('Recorded label')
    ax.set_title('Held-out test: exact one-event trial evaluation')
    fig.savefig(output/'heldout_results.png', dpi=150)


def run(train_folder, test_folder, output):
    train_folder, test_folder = Path(train_folder).resolve(), Path(test_folder).resolve()
    if train_folder == test_folder:
        raise ValueError('Train and test must be different sessions')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    train = load_trials(train_folder, 'train')
    bias, params, metrics, leaderboard = fit(train)
    # Commit parameters to disk before reading test observations/labels.
    (output/'locked_parameters.json').write_text(json.dumps(dict(bias_dps=bias, params=params,
        selection='Training trials only; false/wrong/duplicate errors weighted 2, misses weighted 1',
        train_source=str(train_folder)), indent=2), encoding='utf-8')
    test = load_trials(test_folder, 'test')
    if {t['sha256'] for t in train} & {t['sha256'] for t in test}:
        raise ValueError('Duplicate raw trial across splits')
    result = dict(bias_dps=bias, params=params, train=metrics, test=evaluate(test, bias, params),
                  training_leaderboard=leaderboard,
                  scope='One right-handed user, fixed grip, two separately recorded sessions; no continuous-song validation',
                  units='Angular velocities in dps; energy is sum of squared bias-corrected samples',
                  files={split: [dict(trial=t['name'], sha256=t['sha256']) for t in trials]
                         for split, trials in (('train', train), ('test', test))})
    (output/'evaluation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    with (output/'predictions.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=('split', 'trial', 'expected', 'predicted', 'event_count', 'first_onset_ms', 'first_output_ms'))
        writer.writeheader()
        for split in ('train', 'test'):
            for row in result[split]['predictions']:
                events = row['events']
                writer.writerow(dict(split=split, trial=row['trial'], expected=row['expected'], predicted=row['predicted'],
                    event_count=len(events), first_onset_ms=events[0]['onset_ms'] if events else '', first_output_ms=events[0]['output_ms'] if events else ''))
    plot_report(train, test, bias, result, output)
    print(json.dumps({k: result[k] for k in ('bias_dps', 'params')}, indent=2))
    for split in ('train', 'test'):
        print(split, json.dumps({k: v for k, v in result[split].items() if k not in ('predictions', 'onset_to_output_ms')}, indent=2))
    print('OUTPUT', output.resolve())
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train', required=True)
    parser.add_argument('--test', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    run(args.train, args.test, args.output)
