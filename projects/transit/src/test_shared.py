"""Audit shared extrema by enumerating every departure and priority order."""
import random,itertools,unittest
from shared import choose,Interval,scores


def brute(rows,events,delta,horizon):
    totals=[]
    for dep in itertools.product(*(range(z.lo,z.hi+1) for z in rows)):
        for order in itertools.permutations(range(len(rows))):
            total=0
            for t in events:
                usable=[i for i in order if dep[i]>=t+delta]
                if not usable:total+=horizon
                else:
                    chosen=min(usable,key=lambda i:dep[i])
                    total+=min(horizon,rows[chosen].dest-t)
            totals.append(total)
    return min(totals),max(totals)


class SharedTest(unittest.TestCase):
    def test_joint_max_conflict(self):
        rows=[Interval("A",0,3,8),Interval("B",2,2,5),Interval("C",4,4,6)]
        detail,_=scores(rows,[1,3],0)
        self.assertEqual(detail["outer_hi"],12)
        self.assertEqual(detail["joint_hi"],10)
        self.assertEqual(detail["joint_lo"],detail["outer_lo"])

    def test_all_tie_orders_on_small_cases(self):
        rng=random.Random(20270101)
        for _ in range(650):
            trs=[]
            for i in range(rng.randrange(5)):
                l=rng.randrange(8);u=l+rng.randrange(3)
                trs.append(Interval(str(i),l,u,u+rng.randrange(6)))
            ev=[rng.randrange(9) for j in range(rng.randrange(6))]
            delta=rng.randrange(4);cap=rng.randrange(1,13)
            expected=brute(trs,ev,delta,cap)
            got=tuple(choose(trs,ev,delta,b,cap).score for b in (False,True))
            self.assertEqual(got,expected,(trs,ev,delta,cap))

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):choose([Interval("A",10,9,20)],[7],1)
        with self.assertRaises(ValueError):choose([Interval("A",10,21,20)],[7],1)


if __name__=="__main__":unittest.main()

