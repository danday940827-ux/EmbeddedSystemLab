import unittest
from gesture_followup import replay_axis_rearm, replay_lobe_ratio, replay_guarded_peaks
from gesture_baselines import replay_fsm
from test_gesture_baselines import trial


class FollowupTests(unittest.TestCase):
    def test_positive_axis_rearm_without_global_stillness(self):
        data=trial([(0,0)]*10+[(v,0) for v in (100,200,300,220,100)]+
            [(-100,0)]*10+[(v,0) for v in (100,200,300,220,100)]+[(0,0)]*15)
        self.assertEqual(len(replay_fsm(data)[0]),1)
        self.assertEqual(len(replay_axis_rearm(data)[0]),2)

    def test_stronger_reverse_lobe_blocks_return(self):
        data=trial([(0,0)]*5+[(v,0) for v in (-100,-400,-200,0,100,200,150,0)]+[(0,0)]*15)
        for method in (replay_lobe_ratio,replay_guarded_peaks):
            events,diags=method(data,ratio=1.5)
            self.assertEqual(events,[])
            self.assertTrue(any(d['reason']=='opposite_lobe_stronger' for d in diags))

    def test_rejected_cross_axis_peak_does_not_consume_lockout(self):
        data=trial([(0,0)]*5+[(0,-300),(0,-200),(0,0),(0,100),(0,50),
                           (100,0),(300,0),(200,0),(0,0)]+[(0,0)]*15)
        # Postfilter rejects KA after it has already occupied the base lockout.
        self.assertEqual(replay_lobe_ratio(data)[0],[])
        self.assertEqual([e['label'] for e in replay_guarded_peaks(data)[0]],['DON'])

    def test_no_future_data(self):
        data=trial([(0,0)]*5+[(v,0) for v in (-50,100,300,200,0)]+[(0,0)]*15)
        for method in (replay_axis_rearm,replay_lobe_ratio,replay_guarded_peaks):
            full=method(data)[0]
            for n in range(1,len(data['rows'])+1):
                prefix=dict(data,rows=data['rows'][:n])
                self.assertEqual(method(prefix)[0],[e for e in full if e['output_ms']<=prefix['rows'][-1]['relative_ms']])

    def test_invalid_sample_clears_reverse_history(self):
        data=trial([(0,0)]*5+[(v,0) for v in (-400,0,100,300,200,0)]+[(0,0)]*15)
        data['rows'][6]['az_mg']=7900
        self.assertEqual([e['label'] for e in replay_guarded_peaks(data)[0]],['DON'])


if __name__=='__main__':
    unittest.main()
