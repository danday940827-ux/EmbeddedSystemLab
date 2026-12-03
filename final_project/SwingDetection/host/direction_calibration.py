"""Guided first-lobe polarity calibration for the fixed-grip direction gate."""
import time
from or_reference import replay
from sensor_config import DEFAULT_CONFIG, accel_clip_mg


def estimate_sign(rows, label, accel_range_g=8):
    _, candidates = replay({'rows': rows, 'meta': {'sensor': {'accel_range_g': accel_range_g}}}, directions=(0, 0), cooldown_ms=250, quiet_samples=4)
    if len(candidates) != 1:
        raise ValueError('請只做一次清楚的揮動，不要先反向蓄力或連續揮動。')
    c = candidates[0]
    axis = 2 if label == 'DON' else 1
    if c['proposal'] != label or not c['early_sign'][axis]:
        raise ValueError('前段方向不夠明確，請維持握法，從靜止直接揮一次再重試。')
    return c['early_sign'][axis]


class DirectionCalibration:
    def __init__(self):
        self.config = DEFAULT_CONFIG
        self.phase = 'idle'
        self.message = ''
        self.result = None

    @property
    def busy(self):
        return self.phase != 'idle'

    def start(self, label):
        if self.busy:
            return
        if label not in ('DON', 'KA'):
            raise ValueError('Unknown calibration target')
        self.label = label
        self.deadline = time.monotonic()+3
        self.phase = 'countdown'
        self.rows = []
        self.result = None

    def cancel(self, message='校正已取消，既有方向設定保留。'):
        self.phase = 'idle'
        self.message = message
        self.result = None

    def tick(self):
        now = time.monotonic()
        target = '下揮 DON' if getattr(self, 'label', None) == 'DON' else '向左揮 KA'
        if self.phase == 'countdown':
            remaining = self.deadline-now
            self.message = f'{target}校正：準備 {max(1, int(remaining)+1)}…'
            if remaining <= 0:
                self.phase = 'capture'
                self.started = now
                self.message = '先保持準備姿勢…'
        elif self.phase == 'capture':
            if now-self.started > 6:
                self.cancel('校正未收到完整資料，請確認調校模式與連線後重試。')

    def ingest(self, row):
        if self.phase != 'capture':
            return
        seq, ms, *axes = row
        if any(abs(v)>=accel_clip_mg(self.config) for v in axes[:3]) or any(abs(v)>=1120000 for v in axes[3:]):
            self.cancel('校正動作已接近量程上限，請減小幅度後重試。')
            return
        if self.rows:
            old = self.rows[-1]
            delta = (ms-old['board_ms']) & 0xFFFFFFFF
            if seq != (old['seq']+1) & 0xFFFFFFFF or not 10 <= delta <= 40:
                self.cancel('校正資料不連續，請等連線穩定後重試。')
                return
        relative = ((ms-self.rows[0]['board_ms']) & 0xFFFFFFFF) if self.rows else 0
        values = dict(zip(('ax_mg','ay_mg','az_mg','gx_mdps','gy_mdps','gz_mdps'), axes))
        self.rows.append(dict(seq=seq, board_ms=ms, relative_ms=relative, **values))
        target = '向下揮一次！' if self.label == 'DON' else '向左揮一次！'
        self.message = '保持準備姿勢…' if relative < 800 else target if relative < 1800 else '回位並靜止…'
        if relative >= 3000:
            if time.monotonic()-self.started < 2:
                self.cancel('收到的可能是補送舊資料，請等連線穩定後再校正。')
                return
            try:
                sign = estimate_sign(self.rows, self.label, self.config[2])
            except ValueError as exc:
                self.cancel(str(exc))
            else:
                self.result = self.label, sign
                self.phase = 'pending'
                self.message = '方向樣本有效，等待板端套用確認…'
