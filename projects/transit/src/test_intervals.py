"""Independent finite enumeration of all feasible first boardings, including ties."""
import itertools
import unittest
from intervals import Interval,Index,clip,route_entries,Stop


def oracle(intervals,t,ready,horizon):
    realized=set(); identities=set();miss=False
    for times in itertools.product(*(range(a.lo,a.hi+1) for a in intervals)):
        next_time=min((d for d in times if d>=ready),default=None)
        if next_time is None:
            realized.add(horizon);miss=True
        for d,z in zip(times,intervals):
            if d==next_time:
                realized.add(min(horizon,z.dest-t));identities.add(z.trip)
    return min(realized),max(realized),identities,miss


class IntervalTests(unittest.TestCase):
    def test_exhaustive_ordering_and_censoring(self):
        options=[(a,b) for a in range(4) for b in range(a,4)]
        num=0
        for n in range(4):
            for intervals in itertools.product(options,repeat=n):
                links=[Interval(str(i),a,b,7-i) for i,(a,b) in enumerate(intervals)]
                index=Index(links)
                for ready in range(5):
                    for cap in (6,10):
                        hit=index.board(0,ready,cap)
                        got=hit.lower,hit.upper,{z.trip for z in hit.candidates},hit.may_miss_all
                        self.assertEqual(got,oracle(links,0,ready,cap))
                        num+=1
        self.assertEqual(num,11110)

    def test_no_departure_information(self):
        arrivals=[Interval("A",20,60,80),Interval("B",90,100,110)]
        view=Index(arrivals)
        self.assertEqual((view.board(0,10).lower,view.board(0,10).upper),(80,80))
        self.assertEqual((view.board(0,55).lower,view.board(0,55).upper),(80,110))
        self.assertEqual((view.board(0,85).lower,view.board(0,85).upper),(110,110))
        self.assertTrue(view.board(0,99).may_miss_all)

    def test_invalid_endpoint_does_not_create_reliable_departure(self):
        trips={(False,"trip"):{
            "70075":Stop("trip","70075",100,20,10,"car"),
            "70077":Stop("trip","70077",110,70,90,"car"),
            "70079":Stop("trip","70079",120,120,95,"car")}}
        observed,counts=route_entries(trips,"park")
        self.assertIsNone(observed[0].move)
        self.assertEqual(counts["outside_move"],1)
        self.assertEqual(counts["complete"],1)

    def test_invalid_ranges_and_ties(self):
        with self.assertRaises(ValueError):Index([Interval("a",3,1,9)])
        with self.assertRaises(ValueError):Index([Interval("a",3,8,5)])
        tie=Index([Interval("b",3,3,9),Interval("a",3,3,6)])
        self.assertEqual(tie.board(0,3).lower,6)
        self.assertEqual(tie.board(0,3).upper,9)

if __name__=="__main__":unittest.main()

