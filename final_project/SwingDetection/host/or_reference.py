"""Integer reference for the firmware OR V2. No fitting on historical test."""
from collections import deque


def div0(value, divisor):
    return (abs(value)//divisor) * (-1 if value < 0 else 1)


def replay(trial, bias_dps=(2.520, -3.955, -0.875), directions=None, cooldown_ms=350, quiet_samples=8, recovery_enabled=True, dedup_peaks=True, direction_post_onset_only=False):
    bias = [round(v*1000) for v in bias_dps]
    clip_mg=trial.get('meta',{}).get('sensor',{}).get('accel_range_g',4)*975
    gravity = None
    history = deque(maxlen=8 if directions is not None else 3)
    window = None
    armed = False
    quiet = ga = aa = 0
    last_trigger = -10000
    previous = None
    last_accepted_peak = None
    events, candidates = [], []
    for row in trial['rows']:
        ms = row['relative_ms']
        a = [row[k] for k in ('ax_mg', 'ay_mg', 'az_mg')]
        raw = [row[k] for k in ('gx_mdps', 'gy_mdps', 'gz_mdps')]
        if (previous is not None and (ms-previous) & 0xFFFFFFFF > 100) or any(abs(v)>=clip_mg for v in a) or any(abs(v)>=1120000 for v in raw):
            last_accepted_peak = None
            gravity = None
            history.clear()
            window = None
            armed = False
            quiet = ga = aa = 0
            last_trigger = -10000
            if any(abs(v)>=clip_mg for v in a) or any(abs(v)>=1120000 for v in raw):
                previous = None
                continue
        previous = ms
        if gravity is None:
            gravity = [v*256 for v in a]
        delta = [v*256-g for v, g in zip(a, gravity)]
        dyn = [div0(v, 256) for v in delta]
        gravity = [g+div0(v, 16) for g, v in zip(gravity, delta)]
        gyro = [v-b for v, b in zip(raw, bias)]
        gm, am = sum(v*v for v in gyro), sum(v*v for v in dyn)
        sample = (ms, gyro, dyn)
        if window is not None:
            window.append(sample)
            if (ms-onset) & 0xFFFFFFFF >= 200:
                ge = [sum(v[1][k]**2 for v in window) for k in range(3)]
                ae = [sum(v[2][k]**2 for v in window) for k in range(3)]
                gp = [max(v[1][k] for v in window) for k in range(3)]
                ap = [max(abs(v[2][k]) for v in window) for k in range(3)]
                gt, at = sum(ge), sum(ae)
                gl = al = 'NONE'
                if gt and ge[1]*100>=gt*55 and gp[1]>=80000: gl='DON'
                elif gt and ge[2]*100>=gt*55 and gp[2]>=80000: gl='KA'
                if at and ae[2]*100>=at*55 and ap[2]>=600: al='DON'
                elif at and ae[1]*100>=at*55 and ap[1]>=600: al='KA'
                label = gl if gl!='NONE' and al in ('NONE',gl) else al if gl=='NONE' and al!='NONE' else 'NONE'
                proposal=label
                early=[0,0,0]
                if directions is not None:
                    for axis in range(3):
                        count=0; sign=0
                        for t,_,a in window:
                            if (direction_post_onset_only and t<onset) or t-onset>60 or abs(a[axis])<150: continue
                            current=-1 if a[axis]<0 else 1
                            count=count+1 if current==sign else 1
                            sign=current
                            if count==2: early[axis]=sign; break
                    expected=directions[0] if label=='DON' else directions[1] if label=='KA' else 0
                    axis=2 if label=='DON' else 1
                    if not expected or early[axis]!=expected: label='NONE'
                peak = ms
                if label!='NONE':
                    if al==label:
                        axis=2 if label=='DON' else 1
                        peak=max(window,key=lambda v:abs(v[2][axis]))[0]
                    else:
                        axis=1 if label=='DON' else 2
                        peak=max(window,key=lambda v:v[1][axis])[0]
                duplicate_peak = bool(dedup_peaks and label != 'NONE' and peak == last_accepted_peak)
                if duplicate_peak:
                    label = 'NONE'
                elif label != 'NONE':
                    last_accepted_peak = peak
                result = dict(duplicate_peak=duplicate_peak, label=label,onset_ms=onset,output_ms=ms,peak_ms=peak,
                              gyro_proposal=gl,accel_proposal=al,trigger_mask=source,
                              early_sign=early,proposal=proposal)
                candidates.append(result)
                if label!='NONE': events.append(result)
                window=None
                armed=False
                quiet=ga=aa=0
        else:
            quiet=quiet+1 if gm<25000**2 and am<150**2 else 0
            if not recovery_enabled or (quiet>=quiet_samples and ms-last_trigger>=cooldown_ms): armed=True
            ga=ga+1 if gm>=90000**2 else 0
            aa=aa+1 if am>=500**2 else 0
            if armed and (ga>=2 or aa>=2):
                source=(1 if ga>=2 else 0)|(2 if aa>=2 else 0)
                onset=last_trigger=ms
                window=list(history)+[sample]
                armed=False
                quiet=ga=aa=0
        history.append(sample)
    return events,candidates
