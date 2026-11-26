import unittest
from study_gestures import replay


class CausalReplayTests(unittest.TestCase):
    def setUp(self):
        self.params = dict(trigger_dps=90, window_after_ms=200, positive_peak_dps=80,
                           dominance=0.55, quiet_dps=25, quiet_samples=8, cooldown_ms=350)

    def trial(self, vectors):
        return {'rows': [dict(relative_ms=i*20, gx_mdps=x*1000, gy_mdps=y*1000, gz_mdps=z*1000)
                         for i, (x, y, z) in enumerate(vectors)]}

    def test_one_downstroke_and_rebound_produce_one_event(self):
        vectors = [(0, 0, 0)]*12+[(0, 180, 0)]*8+[(0, -160, 0)]*8+[(0, 0, 0)]*20
        events, _ = replay(self.trial(vectors), [0, 0, 0], self.params)
        self.assertEqual([e['label'] for e in events], ['DON'])
        self.assertEqual(events[0]['output_ms']-events[0]['onset_ms'], 200)

    def test_ka_and_rejection_of_x_motion_and_negative_return(self):
        for vector, expected in (((0, 0, 180), ['KA']), ((180, 0, 0), []), ((0, -180, 0), [])):
            with self.subTest(vector=vector):
                events, _ = replay(self.trial([(0, 0, 0)]*12+[vector]*16+[(0, 0, 0)]*20), [0]*3, self.params)
                self.assertEqual([e['label'] for e in events], expected)

    def test_no_future_or_label_information_used(self):
        trial = self.trial([(0, 0, 0)]*12+[(0, 180, 0)]*16+[(0, 0, 0)]*20)
        events, _ = replay(trial, [0]*3, self.params)
        end = events[0]['output_ms']
        truncated = dict(rows=[r for r in trial['rows'] if r['relative_ms'] <= end], meta={'label': 'OTHER'})
        prefix_events, _ = replay(truncated, [0]*3, self.params)
        self.assertEqual(events[0], prefix_events[0])


if __name__ == '__main__':
    unittest.main()
