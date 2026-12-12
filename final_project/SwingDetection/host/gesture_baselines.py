"""Causal offline baselines; no firmware changes and no parameter search.

FSM: signed swing -> peak drop -> hold until both motion axes are quiet.
Peaks: three-sample positive maximum + rise/drop prominence + short lockout.
Parameters are explicit starting hypotheses, not copied raw sensor thresholds.
"""
from collections import deque
from dataclasses import asdict, dataclass

BIAS_MDPS = (2520, -3955, -875)
AXIS_LABELS = ('DON', 'KA')  # board-fixed positive gyro Y / Z


@dataclass(frozen=True)
class Config:
    start_dps: float = 90
    drop_dps: float = 40
    quiet_dps: float = 25
    quiet_ms: int = 30
    lockout_ms: int = 80
    max_swing_ms: int = 400
    dominance: float = 0.55


def samples(trial):
    """Invalid samples/gaps break all temporal evidence. No future smoothing."""
    previous = None
    clip = trial['meta']['sensor']['accel_range_g'] * 975
    for row in trial['rows']:
        ms = row['relative_ms']
        raw = [row[k] for k in ('gx_mdps', 'gy_mdps', 'gz_mdps')]
        broken = previous is not None and not 0 < ms-previous <= 100
        clipped = any(abs(row[k]) >= clip for k in ('ax_mg','ay_mg','az_mg')) or any(abs(v)>=1120000 for v in raw)
        if broken or clipped:
            yield ms, None
        previous = ms
        if not clipped:
            yield ms, tuple((raw[i]-BIAS_MDPS[i])/1000 for i in (1,2))


def dominant(values, config):
    axis = max(range(2), key=lambda k: abs(values[k]))
    energy = sum(v*v for v in values)
    return axis if energy and values[axis]**2 >= config.dominance*energy else None


def replay_fsm(trial, config=Config()):
    events, diagnostics = [], []
    state = 'IDLE'
    quiet_since = None
    last_decision = -100000
    axis = sign = onset = peak_ms = 0
    peak = 0.0
    for ms, values in samples(trial):
        if values is None:
            if state != 'IDLE':
                diagnostics.append(dict(reason='discontinuity_reset', output_ms=ms))
            state, quiet_since = 'IDLE', None
            last_decision = -100000
            continue
        if state == 'IDLE':
            chosen = dominant(values, config)
            if chosen is not None and abs(values[chosen]) >= config.start_dps:
                axis = chosen
                sign = 1 if values[axis] >= 0 else -1
                onset = peak_ms = ms
                peak = abs(values[axis])
                state = 'SWING'
                diagnostics.append(dict(reason='swing_started',output_ms=ms,
                                        onset_ms=onset,axis=axis+1,sign=sign))
        elif state == 'SWING':
            value = sign*values[axis]
            if value > peak:
                peak, peak_ms = value, ms
            if peak-value >= config.drop_dps or ms-onset >= config.max_swing_ms:
                timed_out = ms-onset >= config.max_swing_ms
                accepted = sign > 0 and not timed_out
                decision = dict(label=AXIS_LABELS[axis] if accepted else 'UNKNOWN',
                    onset_ms=onset, peak_ms=peak_ms, output_ms=ms,
                    peak_dps=peak, axis=axis+1, sign=sign,
                    reason='accepted' if accepted else 'swing_timeout' if timed_out else 'reverse_cycle')
                diagnostics.append(decision)
                if accepted:
                    events.append(decision)
                # Reverse movements also own a whole cycle, including their return.
                state, quiet_since, last_decision = 'HOLD', None, ms
        else:
            if max(map(abs, values)) <= config.quiet_dps:
                if quiet_since is None:
                    quiet_since = ms
                if ms-last_decision >= config.lockout_ms and ms-quiet_since >= config.quiet_ms:
                    state, quiet_since = 'IDLE', None
                    diagnostics.append(dict(reason='rearmed',output_ms=ms))
            else:
                quiet_since = None
    return events, diagnostics


def replay_peaks(trial, config=Config()):
    events, diagnostics = [], []
    history = deque(maxlen=3)
    valleys = [0.0, 0.0]
    pending = [None, None]
    last_peak = -100000
    for ms, values in samples(trial):
        if values is None:
            history.clear()
            valleys, pending, last_peak = [0.0,0.0], [None,None], -100000
            continue
        for k in range(2):
            valleys[k] = min(valleys[k], values[k])
        history.append((ms, values))
        if len(history) < 3:
            continue
        left, middle, right = history
        proposals = []
        for k in range(2):
            height = middle[1][k]
            if (height >= config.start_dps and height > left[1][k] and height >= right[1][k]
                    and height-valleys[k] >= config.drop_dps and dominant(middle[1],config) == k):
                # A stronger new peak supersedes a not-yet-confirmed shoulder.
                if pending[k] is None or height > pending[k]['peak_dps']:
                    pending[k] = dict(label=AXIS_LABELS[k], peak_ms=middle[0], peak_dps=height,
                                      onset_ms=left[0], axis=k+1)
            candidate = pending[k]
            if candidate and ms-candidate['peak_ms'] > config.max_swing_ms:
                diagnostics.append(dict(candidate, output_ms=ms, reason='peak_timeout'))
                pending[k] = candidate = None
            if candidate and candidate['peak_dps']-values[k] >= config.drop_dps:
                proposals.append(candidate)
                pending[k] = None
        if proposals:
            candidate = max(proposals, key=lambda c:c['peak_dps'])
            accepted = candidate['peak_ms']-last_peak >= config.lockout_ms
            decision = dict(candidate, output_ms=ms,
                            reason='accepted' if accepted else 'peak_lockout')
            diagnostics.append(decision)
            if accepted:
                events.append(decision)
                last_peak = candidate['peak_ms']
                valleys = list(values)
                pending = [None, None]
    return events, diagnostics


def configuration():
    return dict(parameters=asdict(Config()), gyro_bias_mdps=BIAS_MDPS,
        axes='positive gyro Y=DON, positive gyro Z=KA, fixed board grip',
        sources=['https://github.com/Arpanmondalz/Space-Drums-2.0/blob/main/firmware/stick_firmware.ino',
                 'https://yannidd.github.io/posts/2019-10-10-drumless/img/dissertation.pdf#page=25'],
        provenance='90/25 dps from existing detector scales; 80 ms reference lockout; '
                   '40 dps drop, 30 ms quiet, 400 ms timeout are unoptimized starting hypotheses.',
        limitations=['Gyro-only: pure translational strikes can be missed.',
                     'Gyro sign is rotational direction, not world-frame translation.',
                     'FSM deliberately holds an entire reverse cycle; peak baseline does not.',
                     'Peak baseline is not a reproduction of the thesis curvature algorithm.',
                     'A fixed grip is assumed; no orientation fusion.',
                     'All data have already been inspected; no blind test claims.'])
