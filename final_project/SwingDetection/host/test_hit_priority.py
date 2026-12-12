import unittest
from dataclasses import replace
from gesture_baselines import Config
from gesture_followup import replay_guarded_peaks
from evaluate_hit_priority import lcs_length, metrics
from test_gesture_baselines import trial


class HitPriorityTests(unittest.TestCase):
    def test_count_does_not_hide_wrong_label_in_coverage(self):
        records=[dict(expected=['DON'],methods={'candidate':dict(predicted=['KA'])}),
                 dict(expected=['DON','KA'],methods={'candidate':dict(predicted=['DON','DON','KA'])}),
                 dict(expected=[],methods={'candidate':dict(predicted=['DON'])})]
        result=metrics(records,'candidate')
        self.assertEqual(result['positive_count_sufficient'],2)
        self.assertEqual(result['positive_label_sequence_covered'],1)
        self.assertEqual(result['positive_exact'],0)
        self.assertEqual(result['positive_extra_count'],1)
        self.assertEqual(result['negative_trials_with_events'],1)

    def test_subsequence_preserves_order(self):
        self.assertEqual(lcs_length(['DON','KA'],['KA','DON']),1)
        self.assertEqual(lcs_length(['DON','DON'],['DON']),1)
        self.assertEqual(lcs_length([],['DON']),0)

    def test_low_threshold_can_retain_genuinely_weaker_synthetic_hit(self):
        data=trial([(0,0)]*10+[(v,0) for v in (30,75,85,60,20,0)]+[(0,0)]*15)
        self.assertEqual(replay_guarded_peaks(data)[0],[])
        events,_=replay_guarded_peaks(data,config=replace(Config(),start_dps=70))
        self.assertEqual([e['label'] for e in events],['DON'])


if __name__=='__main__':
    unittest.main()
