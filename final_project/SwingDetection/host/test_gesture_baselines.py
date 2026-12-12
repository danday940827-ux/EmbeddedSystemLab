import unittest
from gesture_baselines import replay_fsm, replay_peaks
from evaluate_gesture_baselines import edit_distance


def trial(pulses):
    rows=[]
    for i,(gy,gz) in enumerate(pulses):
        rows.append(dict(seq=i,relative_ms=i*10,board_ms=1000+i*10,
            ax_mg=0,ay_mg=0,az_mg=1000,gx_mdps=2520,
            gy_mdps=round(gy*1000)-3955,gz_mdps=round(gz*1000)-875))
    return dict(meta=dict(sensor=dict(accel_range_g=8)),rows=rows)


class BaselineTests(unittest.TestCase):
    def test_two_separate_swings_and_axis_selection(self):
        data=trial([(0,0)]*10+[(v,0) for v in (100,180,250,200,100,0)]+
                   [(0,0)]*15+[(0,v) for v in (100,180,250,200,100,0)]+[(0,0)]*15)
        for detector in (replay_fsm,replay_peaks):
            events,_=detector(data)
            self.assertEqual([e['label'] for e in events],['DON','KA'])
            self.assertTrue(all(e['peak_ms']<e['output_ms'] for e in events))

    def test_reverse_cycle_return_does_not_rearm_fsm(self):
        data=trial([(0,0)]*5+[(v,0) for v in (-100,-250,-180,-50,80,200,100,0)]+[(0,0)]*15)
        events,diagnostics=replay_fsm(data)
        self.assertEqual(events,[])
        self.assertTrue(any(d['reason']=='reverse_cycle' for d in diagnostics))
        self.assertEqual(len(replay_peaks(data)[0]),1)  # Known difference, not hidden.

    def test_shoulder_and_low_amplitude_noise(self):
        data=trial([(0,0)]*5+[(v,0) for v in (100,200,195,205,190,140,0)]+[(20,0)]*20)
        for detector in (replay_fsm,replay_peaks):
            self.assertEqual(len(detector(data)[0]),1)

    def test_clipping_breaks_candidate(self):
        data=trial([(0,0)]*5+[(100,0),(200,0),(50,0)]+[(0,0)]*15)
        data['rows'][7]['az_mg']=7900
        for detector in (replay_fsm,replay_peaks):
            self.assertEqual(detector(data)[0],[])

    def test_output_is_causal(self):
        data=trial([(0,0)]*5+[(v,0) for v in (100,200,300,220,100,0)]+[(0,0)]*15)
        for detector in (replay_fsm,replay_peaks):
            full=detector(data)[0]
            for n in range(1,len(data['rows'])+1):
                prefix=dict(data,rows=data['rows'][:n])
                self.assertEqual(detector(prefix)[0],[e for e in full if e['output_ms']<=prefix['rows'][-1]['relative_ms']])

    def test_gap_breaks_temporal_evidence(self):
        data=trial([(0,0)]*5+[(100,0),(200,0),(50,0)]+[(0,0)]*15)
        for row in data['rows'][7:]:
            row['relative_ms']+=200
        for detector in (replay_fsm,replay_peaks):
            self.assertEqual(detector(data)[0],[])

    def test_sequence_metrics(self):
        self.assertEqual(edit_distance(['DON','KA'],['DON','DON']),1)
        self.assertEqual(edit_distance([],['KA','KA']),2)


if __name__ == '__main__':
    unittest.main()
