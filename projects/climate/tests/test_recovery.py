from pathlib import Path
import sys,unittest,datetime as dt,contextlib,io
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'code'))
import recover,collect
from pointcheck import raw_rows
class Offline(unittest.TestCase):
    def setUp(self):
        self.original=collect.RAW
        self.st=recover.station_info('8518750',ROOT/'results'/'stations.csv')
        self.days=[dt.date(2025,1,31),dt.date(2025,12,31)]
    def tearDown(self):collect.RAW=self.original
    def sample(self,th,force=False):
        with contextlib.redirect_stdout(io.StringIO()):
            return list(recover.decide(self.st,self.days,th,ROOT/'demo_cache',fetch=False,force_points=force))
    def test_fallback(self):
        x,y=self.sample(2600)
        self.assertEqual((x['proof'],x['reaches'],x['maximum_mm']),('GMT_extrema',1,2757))
        self.assertEqual((y['proof'],y['reaches'],y['maximum_mm']),('verified_240',0,2487))
        self.assertEqual(y['verified_slots'],240)
        a,b=self.sample(2600,True)
        self.assertEqual((a['reaches'],b['reaches']),(1,0))
    def test_unknown_height_can_classify(self):
        x,y=self.sample(self.st['nos_minor'])
        self.assertEqual((x['reaches'],y['reaches']),(0,0))
        self.assertIsNone(y['maximum_mm'])
    def test_explicit_highs(self):
        a,b=list(recover.decide(self.st,self.days,2600,ROOT/'demo_cache',fetch=False,request_highs=True))
        self.assertEqual((a['reaches'],a['proof'],a['maximum_mm']),(1,'GMT_highs_only',None))
        self.assertEqual((b['reaches'],b['proof'],b['maximum_mm']),(0,'verified_240',2487))
    def test_absent(self):
        with contextlib.redirect_stdout(io.StringIO()):
            r=list(recover.decide(self.st,[dt.date(2019,2,1)],3105,ROOT/'demo_cache',fetch=False))
        self.assertIsNone(r[0]['reaches'])
    def test_verified_only(self):
        buf=('Date Time, Water Level, Sigma, O or I (for verified), F, R, L, Quality \n'
             '2025-01-31 00:00,2.123,0.00,1,0,0,0,v\n'
             '2025-01-31 00:06,1.023,0.00,0,0,0,0,p\n').encode('utf8')
        grid,flags=raw_rows(buf,self.days[0])
        self.assertEqual(grid[:2],[2123,None]);self.assertEqual(flags['inferred'],1)
        self.assertEqual(flags['unverified'],1)
if __name__=='__main__':unittest.main()
