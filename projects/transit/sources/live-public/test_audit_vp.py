"""Regression checks using made-up clocks and no passenger or operational data."""
from collections import defaultdict
import unittest
import audit_vp as a
import audit_red_probe as red
def observation(stamp,parsed,poll=1):
    return a.Obs(stamp,parsed,parsed-.005,stamp,poll,'test','70','STOPPED_AT')
def key(trip,route='Orange',stop='70011'):
    return a.Key(a.DAY,route,'1',str(trip),stop)
class AuditTest(unittest.TestCase):
    def test_clock_gating(self):
        self.assertEqual(a.visibility([observation(850,1000)],850,1000,850),'exact')
        self.assertEqual(a.visibility([observation(850,1000.001)],850,1000,850),'only_after_decision')
        self.assertEqual(a.visibility([observation(849,910)],850,1000,850),'same_trip_different_time')
        self.assertEqual(a.visibility([observation(851,910)],850,1000,850),'timestamp_too_new')
        self.assertEqual(a.visibility([],850,1000,850),'not_captured')
    def test_duplicates_left_edge_rank(self):
        t=5000
        history={'70011':[(5001,key(0)),(4955,key(1)),(4900,key(2)),(4800,key(3))]}
        obs={key(0):[observation(4900,5001)],key(1):[observation(4955,5001)],
            key(2):[observation(4900,4902),observation(4900,4922),observation(4920,4942)],
            key(3):[observation(4800,4811)]}
        slots=list(a.compare_slots(t,45,4000,history,obs,{'70011':4955}))
        self.assertEqual(len(slots),32)
        first,second=slots[:2]
        self.assertEqual((first['coverage'],first['raw_stamp']),('only_after_decision',4900))
        self.assertEqual((second['coverage'],second['raw_stamp']),('exact',4800))
        self.assertEqual(a.brief(slots)['ranked_exact'],0)
        self.assertEqual(a.brief(slots)['archive_pending'],30)
        self.assertEqual(a.brief(list(a.compare_slots(t,45,4910,history,obs,{'70011':4955})))['pre_window'],1)
        self.assertEqual(a.brief(list(a.compare_slots(t,45,4000,history,obs,{'70011':4954})))['archive_pending'],32)
        for lag,expected in [(45,[4955,4900]),(90,[4900,4800]),(180,[4800,None])]:
            rows=list(a.compare_slots(t,lag,4000,history,obs,{'70011':5000}))
            self.assertEqual([r['source_stamp'] for r in rows[:2]],expected)
        self.assertEqual(a.freshness(obs)[0]['same_stamp_repeats'],1)
    def test_watermark_lines(self):
        d=key(1,'Green-D','70200');e=key(2,'Green-E','70200')
        records={d:{'move':91,'stop':100},e:{'move':92,'stop':101}}
        _,p,_=a.station_clocks(records,{d:[observation(100,130)]})
        self.assertEqual(p['70200'],92)
        _,p,_=a.station_clocks(records,{d:[observation(100,130)],e:[observation(101,125)]})
        self.assertEqual(p['70200'],100)
    def test_boundary_unmatched_cap_and_ties(self):
        t=6000
        history={'70011':[(5800,key(2)),(5800,key(1))],'70013':[(2400,key(3,'Orange','70013'))]}
        slots=list(a.compare_slots(t,180,0,history,{},dict.fromkeys(a.SIGNALS,6000)))
        c=a.brief(slots)
        self.assertEqual(c['eligible'],2)
        self.assertEqual(c['source_ties_eligible'],2)
        self.assertEqual(c['capped_or_no_history'],30)
        row=a.lamp_to_raw({key(1):{'stop':5800,'vehicle':'test','seq':'70'}},{},'stop',0,5860)[0]
        self.assertEqual(row['visible_by_45s'],0)
        self.assertIsNone(row['visible_by_90s'])
    def test_directional_triples(self):
        def o(seq,poll,stamp,status='STOPPED_AT'):
            return dict(seq=seq,poll=poll,stamp=stamp,status=status,parsed=stamp+2,received=stamp+1)
        trip={'70075':[o(70,2,50),o(70,3,50)],'70077':[o(80,4,90)],
              '70079':[o(90,5,100,'INCOMING_AT'),o(90,6,120)]}
        sample={('0','1','test'):trip}
        lamp={('0','1',sid):dict(vehicle='test',stop=values[-1]['stamp'],move=None) for sid,values in trip.items()}
        r=red.analyze(sample,lamp,dict(start_s=40,end_s=170))
        self.assertEqual(r['red_trips'][0]['full_live'],1)
        self.assertEqual(r['red_status'][1]['full_adjacent_polls'],1)
        self.assertEqual(r['red_status'][1]['full_between_move'],0)
        self.assertEqual(r['red_status'][2]['full_between_move'],1)
        self.assertEqual(r['red_status'][1]['full_lamp_exact_here_null_move'],1)
        self.assertFalse(red.ordered(trip,red.STOPS['0'],60,170))
if __name__=='__main__':unittest.main()
