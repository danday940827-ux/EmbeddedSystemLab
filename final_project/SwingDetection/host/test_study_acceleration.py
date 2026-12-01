import math
import unittest
from study_acceleration import signals, replay


class AccelerationReplayTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(trigger_mg=500, window_ms=200, axis_peak_mg=600, dominance=0.55,
                      trigger_samples=2, quiet_mg=150, quiet_samples=8, cooldown_ms=350)

    def samples(self, axis, gyro=(0, 0, 0)):
        rows = []
        pulse = [0]*20+[1500]*4+[-1500]*4+[0]*60
        for i, value in enumerate(pulse):
            a = [0, 0, 1000]
            a[axis] += value
            g = gyro if value else (0, 0, 0)
            rows.append(dict(relative_ms=i*20, ax_mg=a[0], ay_mg=a[1], az_mg=a[2],
                             gx_mdps=g[0]*1000, gy_mdps=g[1]*1000, gz_mdps=g[2]*1000))
        return signals(dict(rows=rows), [0, 0, 0])

    def test_translation_can_trigger_with_zero_rotation(self):
        for axis, label in ((2, 'DON'), (1, 'KA')):
            with self.subTest(axis=axis):
                events, _ = replay(self.samples(axis), self.p)
                self.assertEqual([e['label'] for e in events], [label])
                fused, _ = replay(self.samples(axis), self.p, True)
                self.assertEqual([e['label'] for e in fused], [label])

    def test_conflicting_gyro_is_only_a_veto_not_a_required_gate(self):
        samples = self.samples(2, (0, 0, 200))
        events, _ = replay(samples, self.p)
        fused, candidates = replay(samples, self.p, True)
        self.assertEqual([e['label'] for e in events], ['DON'])
        self.assertEqual(fused, [])
        self.assertEqual(candidates[0]['accel_proposal'], 'DON')
        self.assertEqual(candidates[0]['gyro_proposal'], 'KA')

    def test_causal_window_and_rebound_suppression(self):
        samples = self.samples(2)
        events, _ = replay(samples, self.p)
        self.assertEqual(len(events), 1)
        end = events[0]['output_ms']
        early, _ = replay([s for s in samples if s[0] < end], self.p)
        self.assertEqual(early, [])
        prefix, _ = replay([s for s in samples if s[0] <= end], self.p)
        self.assertEqual(prefix, events)

    def test_static_gravity_and_rotated_gravity_are_not_equivalent(self):
        rows = [dict(relative_ms=i*20, ax_mg=0, ay_mg=0, az_mg=1000,
                     gx_mdps=0, gy_mdps=0, gz_mdps=0) for i in range(40)]
        static = signals(dict(rows=rows), [0]*3)
        self.assertEqual(replay(static, self.p)[0], [])
        # A rotation changes gravity's sensor-axis projection, even at constant |a|.
        for i in range(20, 40):
            angle = min((i-19)*math.pi/10, math.pi)
            rows[i]['ax_mg'] = 1000*math.sin(angle)
            rows[i]['az_mg'] = 1000*math.cos(angle)
        rotated = signals(dict(rows=rows), [0]*3)
        self.assertGreater(max(math.sqrt(sum(v*v for v in s[1])) for s in rotated), 500)
