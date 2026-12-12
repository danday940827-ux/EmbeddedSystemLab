"""Exploratory ablations of rearm and polarity; not firmware or selected defaults."""
from collections import deque
from gesture_baselines import Config, AXIS_LABELS, dominant, samples, replay_peaks


def replay_axis_rearm(trial, config=Config()):
    """Positive swing may rearm after its own axis releases, without full rest.

    Negative-first cycles still require global rest. This asymmetric convention
    is a hypothesis about intent, not a physically guaranteed distinction.
    """
    events, diagnostics = [], []
    state, quiet_since, released = 'IDLE', None, False
    axis = sign = onset = peak_ms = 0
    peak, last_decision = 0., -100000
    for ms, values in samples(trial):
        if values is None:
            state, quiet_since, released = 'IDLE', None, False
            last_decision = -100000
            continue
        chosen = dominant(values, config)
        start = state == 'IDLE' and chosen is not None and abs(values[chosen]) >= config.start_dps
        if state == 'HOLD' and sign > 0:
            released = released or values[axis] <= config.quiet_dps
            start = (released and ms-last_decision >= config.lockout_ms and chosen is not None
                     and values[chosen] >= config.start_dps)
        if start:
            axis = chosen
            sign = 1 if values[axis] >= 0 else -1
            onset = peak_ms = ms
            peak = abs(values[axis])
            state, released = 'SWING', False
            diagnostics.append(dict(reason='swing_started',output_ms=ms,axis=axis+1,sign=sign))
            continue
        if state == 'SWING':
            value = sign*values[axis]
            if value > peak:
                peak, peak_ms = value, ms
            if peak-value >= config.drop_dps or ms-onset >= config.max_swing_ms:
                timeout = ms-onset >= config.max_swing_ms
                accepted = sign > 0 and not timeout
                decision = dict(label=AXIS_LABELS[axis] if accepted else 'UNKNOWN',
                    onset_ms=onset,peak_ms=peak_ms,output_ms=ms,peak_dps=peak,axis=axis+1,
                    reason='accepted' if accepted else 'swing_timeout' if timeout else 'reverse_cycle')
                diagnostics.append(decision)
                if accepted:
                    events.append(decision)
                state, quiet_since, released, last_decision = 'HOLD', None, False, ms
        elif state == 'HOLD':
            if max(map(abs, values)) <= config.quiet_dps:
                if quiet_since is None:
                    quiet_since = ms
                if ms-last_decision >= config.lockout_ms and ms-quiet_since >= config.quiet_ms:
                    state, quiet_since = 'IDLE', None
            else:
                quiet_since = None
    return events, diagnostics


def replay_lobe_ratio(trial, ratio=1.5, lookback_ms=400, config=Config()):
    """Peak must exceed preceding opposite rotation within bounded history.

    Postfilter of causal peak detector: no future samples, no trial-label input.
    All candidate peaks retain the original 80 ms protection; rejected peaks do
    not silently change that underlying detector, allowing a controlled ablation.
    """
    if ratio <= 0 or lookback_ms <= 0:
        raise ValueError('Positive ratio and lookback required')
    peaks, original = replay_peaks(trial,config)
    by_output = {}
    for peak in peaks:
        by_output.setdefault(peak['output_ms'],[]).append(peak)
    history = deque()
    events, diagnostics = [], [d for d in original if d['reason'] != 'accepted']
    for ms, values in samples(trial):
        if values is None:
            history.clear()
            continue
        history.append((ms,values))
        while history and ms-history[0][0] > lookback_ms+config.max_swing_ms:
            history.popleft()
        for peak in by_output.get(ms,[]):
            axis=peak['axis']-1
            earlier=[v[axis] for t,v in history if peak['peak_ms']-lookback_ms <= t <= peak['peak_ms']]
            opposite=max(0.,-min(earlier,default=0.))
            accepted=peak['peak_dps'] >= ratio*opposite
            decision=dict(peak,opposite_peak_dps=opposite,
                polarity_ratio=peak['peak_dps']/opposite if opposite else None,
                reason='accepted' if accepted else 'opposite_lobe_stronger')
            diagnostics.append(decision)
            if accepted:
                events.append(decision)
    diagnostics.sort(key=lambda d:d['output_ms'])
    return events,diagnostics


def replay_guarded_peaks(trial, ratio=1.5, lookback_ms=400, config=Config()):
    """Apply polarity evidence before committing the accepted-event lockout.

    Unlike the postfilter ablation, a rejected weak cross-axis peak cannot
    consume the global accepted-peak protection and mask a subsequent hit.
    """
    if ratio <= 0 or lookback_ms <= 0:
        raise ValueError('Positive ratio and lookback required')
    events,diagnostics=[],[]
    history=deque(maxlen=3);recent=deque()
    valleys=[0.,0.];pending=[None,None];last_peak=-100000
    for ms,values in samples(trial):
        if values is None:
            history.clear();recent.clear()
            valleys,pending,last_peak=[0.,0.],[None,None],-100000
            continue
        recent.append((ms,values))
        while recent and ms-recent[0][0]>lookback_ms+config.max_swing_ms:
            recent.popleft()
        for k in range(2):
            valleys[k]=min(valleys[k],values[k])
        history.append((ms,values))
        if len(history)<3:
            continue
        left,middle,right=history
        proposals=[]
        for k in range(2):
            height=middle[1][k]
            if (height>=config.start_dps and height>left[1][k] and height>=right[1][k]
                    and height-valleys[k]>=config.drop_dps and dominant(middle[1],config)==k):
                if pending[k] is None or height>pending[k]['peak_dps']:
                    pending[k]=dict(label=AXIS_LABELS[k],peak_ms=middle[0],peak_dps=height,
                                    onset_ms=left[0],axis=k+1)
            candidate=pending[k]
            if candidate and ms-candidate['peak_ms']>config.max_swing_ms:
                diagnostics.append(dict(candidate,output_ms=ms,reason='peak_timeout'))
                pending[k]=candidate=None
            if candidate and candidate['peak_dps']-values[k]>=config.drop_dps:
                pending[k]=None
                opposite=max(0.,-min((v[k] for t,v in recent
                    if candidate['peak_ms']-lookback_ms<=t<=candidate['peak_ms']),default=0.))
                decision=dict(candidate,output_ms=ms,opposite_peak_dps=opposite,
                    polarity_ratio=candidate['peak_dps']/opposite if opposite else None)
                if candidate['peak_dps']<ratio*opposite:
                    diagnostics.append(dict(decision,reason='opposite_lobe_stronger'))
                else:
                    proposals.append(decision)
        if proposals:
            candidate=max(proposals,key=lambda c:c['peak_dps'])
            accepted=candidate['peak_ms']-last_peak>=config.lockout_ms
            decision=dict(candidate,reason='accepted' if accepted else 'peak_lockout')
            diagnostics.append(decision)
            if accepted:
                events.append(decision);last_peak=candidate['peak_ms']
                valleys=list(values);pending=[None,None]
    return events,diagnostics
