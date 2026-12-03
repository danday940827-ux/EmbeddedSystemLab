import unittest
from or_reference import replay


class OrReferenceTests(unittest.TestCase):
    def trial(self, axis=2, gyro_axis=None, accel=1500):
        rows=[]
        for i,value in enumerate([0]*12+[accel]*4+[-accel]*4+[0]*50):
            a=[0,0,1000]; a[axis]+=value
            g=[2520,-3955,-875]
            if value and gyro_axis is not None: g[gyro_axis]+=180000
            rows.append(dict(relative_ms=i*20,ax_mg=a[0],ay_mg=a[1],az_mg=a[2],
                             gx_mdps=g[0],gy_mdps=g[1],gz_mdps=g[2]))
        return dict(rows=rows)

    def test_acceleration_without_rotation_is_a_complete_classification_path(self):
        for axis,label in ((2,'DON'),(1,'KA')):
            events,_=replay(self.trial(axis))
            self.assertEqual([e['label'] for e in events],[label])
            self.assertEqual(events[0]['trigger_mask'],2)
            self.assertEqual(events[0]['gyro_proposal'],'NONE')

    def test_confident_conflict_is_unknown(self):
        events,candidates=replay(self.trial(2,2))
        self.assertEqual(events,[])
        self.assertEqual(candidates[0]['gyro_proposal'],'KA')
        self.assertEqual(candidates[0]['accel_proposal'],'DON')

    def test_causal_and_no_rebound_duplicate(self):
        trial=self.trial()
        events,_=replay(trial)
        self.assertEqual(len(events),1)
        end=events[0]['output_ms']
        prefix=dict(rows=[r for r in trial['rows'] if r['relative_ms']<=end])
        self.assertEqual(replay(prefix)[0],events)
        self.assertEqual(replay(dict(rows=prefix['rows'][:-1]))[0],[])

    def test_invalid_accel_or_gap_cancels_pending_window(self):
        for variant in ('clip','gap'):
            t=self.trial()
            if variant=='clip': t['rows'][16]['az_mg']=3990
            else:
                for row in t['rows'][16:]: row['relative_ms']+=500
            self.assertEqual(replay(t)[0],[])

    def test_recovery_off_allows_continuous_candidates(self):
        t=self.trial()
        for r in t['rows']:
            r['az_mg']=1000
            r['gy_mdps']=-3955+180000
        self.assertEqual(replay(t,directions=(-1,-1))[1],[])
        _,candidates=replay(t,directions=(-1,-1),recovery_enabled=False)
        self.assertGreaterEqual(len(candidates),2)
        self.assertTrue(all(c['label']=='NONE' for c in candidates))  # direction still mandatory
