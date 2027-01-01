"""Construct independent witnesses for both endpoints and actual intermediate arrays."""
import sys,unittest,random,itertools,datetime as dt
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'code'))
from certify import Daily,Bounds,bound,needed,day_from_payload
DAY=dt.date(2020,2,29)
def rec(vals,step,rng):
    lo=min(vals);hi=max(vals)
    i=rng.choice([i for i,v in enumerate(vals) if v==lo])
    j=rng.choice([i for i,v in enumerate(vals) if v==hi])
    return Daily(lo,hi,i*step,j*step,True)
def fill(row,start,when,endpoint,step):
    stamp=start.hour*60+start.minute
    if stamp==row.low_minute:return row.low
    if stamp==row.high_minute:return row.high
    return row.low if endpoint==0 else row.high
class TestExtrema(unittest.TestCase):
    def test_dates(self):
        tomorrow=dt.date(2020,3,1)
        self.assertEqual((DAY,tomorrow),needed(DAY,-5))
        self.assertEqual((DAY,),needed(DAY,0))
        self.assertEqual((dt.date(2019,12,31),dt.date(2020,1,1)),needed(dt.date(2020,1,1),12))
    def test_attainment(self):
        rng=random.Random(5102027)
        # UTC records sorted according to timestamps independently of the algorithm.
        ncases=0
        for step,offset,trial in itertools.product((6,60),range(-12,15),range(40)):
            n=1440//step
            utcstart=dt.datetime.combine(DAY,dt.time())-dt.timedelta(hours=offset)
            times=[utcstart+dt.timedelta(minutes=k*step) for k in range(n)]
            grids={d:[rng.randrange(-4,9) for _ in range(n)] for d in sorted({t.date() for t in times})}
            if trial%4==0:
                for k in grids:grids[k]=[0]*n
            if trial%4==1:
                for k in grids:grids[k]=list(range(n))
            if trial%4==2:
                for k in grids:grids[k]=list(range(n,0,-1))
            utc={k:rec(v,step,rng) for k,v in grids.items()}
            b=bound(DAY,offset,step,utc)
            actual=[grids[t.date()][(t.hour*60+t.minute)//step] for t in times]
            self.assertTrue(b.contains(min(actual),max(actual)))
            for q in [b.high_lo,b.high_hi,b.high_hi+1,b.high_lo+1,0]:
                ans=b.reaches(q)
                if ans is not None:self.assertEqual(ans,max(actual)>=q)
            # Fill every unpinned sample in *both* dates with the global
            # low or high for its GMT day. Ties allow all listed times.
            witnesses=[[fill(utc[t.date()],t,DAY,h,step) for t in times] for h in (0,1)]
            lo,hi=witnesses
            self.assertEqual(b,Bounds(min(lo),min(hi),max(lo),max(hi)))
            ncases+=1
        self.assertEqual(ncases,2160)
    def test_abstention(self):
        x,y=needed(DAY,-5)
        for bad in (Daily(0,1,0,0,True),Daily(4,3,0,60,True),Daily(0,2,0,77,True),Daily(1,2,0,60,False)):
            self.assertIsNone(bound(DAY,-5,6,{x:bad,y:Daily(0,0,0,0,True)}))
        self.assertIsNone(bound(DAY,-5,6,{}))
    def test_event_equality(self):
        b=Bounds(0,0,1027,1050)
        self.assertTrue(b.reaches(1027))
        self.assertIsNone(b.reaches(1050))
        self.assertFalse(b.reaches(1051))
if __name__=='__main__':unittest.main()
