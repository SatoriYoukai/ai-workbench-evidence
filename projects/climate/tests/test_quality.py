"""Independent boundary and corruption checks for the date-recovery tool."""
import datetime as dt,csv,json,gzip,tempfile,sys,unittest,shutil,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'code'))
from certify import Daily,bound,needed,extract_gmt
from peaks import peak_rule
from pointcheck import raw_rows
import collect,recover
DAY=dt.date(2016,1,10)
A,B=needed(DAY,-6)
class Quality(unittest.TestCase):
    def test_berwick(self):
        # Both UTC peaks fall outside the LST day, both lows suffice.
        highs={A:(7010,162,100,0),B:(6955,1422,100,0)}
        pair={A:Daily(6897,7010,1212,162,True),B:Daily(6904,6955,6,1422,True)}
        self.assertIsNone(peak_rule(DAY,-6,6,highs,6640))
        self.assertTrue(bound(DAY,-6,6,pair).reaches(6640))
    def test_max_only(self):
        def item(d,t):
            return dict(date6Min=d.isoformat(),time6Min=t,value6Min=2.017,flag6Min="0",pcComplete6Min=100)
        x,y=item(A,'06:00'),item(B,'06:00')
        payload={'data':[{'dailyMax6Min':[x,y]}]}
        days,peaks=extract_gmt(payload,'6')
        self.assertFalse(days)
        self.assertTrue(peak_rule(DAY,-6,6,peaks,2017))
        self.assertFalse(peak_rule(DAY,-6,6,peaks,2018))
        x['time6Min']='05:54'
        self.assertIsNone(peak_rule(DAY,-6,6,extract_gmt(payload,'6')[1],2017))
        y['flag6Min']='1'
        self.assertIsNone(peak_rule(DAY,-6,6,extract_gmt(payload,'6')[1],2018))
    def test_malformed_time_or_value(self):
        for badfield,value in [('time6Min','00:01'),('time6Min',None),('flag6Min',''),('pcComplete6Min',99),('value6Min',1.1234)]:
            rec=dict(date6Min=DAY.isoformat(),time6Min="00:00",value6Min=2.0,flag6Min="0",pcComplete6Min=100)
            rec[badfield]=value
            _,maxima=extract_gmt({'data':[{'dailyMax6Min':[rec]}]},'6')
            self.assertIsNone(peak_rule(DAY,0,6,maxima,2018))
        with self.assertRaises(ValueError):needed(DAY,5.5)
    def test_duplicate_and_offgrid(self):
        header=b"Date Time, Water Level, Sigma, O or I (for verified), F, R, L, Quality\n"
        p=b"2016-01-10 00:06,1.000,0,0,0,0,0,p\n"
        v=p.replace(b',p',b',v')
        for s in (p+v,v+p,v+v,v.replace(b'00:06,',b'00:06:10,')):
            with self.assertRaises(ValueError):raw_rows(header+s,DAY)
    def test_wrong_source_or_body(self):
        sid='8518750';d=dt.date(2025,1,31);e=dt.date(2025,12,31)
        old=collect.RAW
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cp=Path(tmp)/'data';shutil.copytree(ROOT/'demo_cache',cp)
                st={'id':sid,'timezonecorr':-5}
                g=next((cp/'gmt').glob('*.json.gz'))
                m=g.with_suffix('.meta.json')
                cfg=json.loads(m.read_text(encoding='utf8'))
                cfg['url']=cfg['url'].replace('STND','MLLW')
                m.write_text(json.dumps(cfg),encoding='utf8')
                with self.assertRaisesRegex(RuntimeError,'Source mismatch'):
                    list(recover.decide(st,[d,e],3105,cp,fetch=False))
                cfg['url']=cfg['url'].replace('MLLW','STND')
                m.write_text(json.dumps(cfg),encoding='utf8')
                g.write_bytes(gzip.compress(b'{}'))
                with self.assertRaisesRegex(RuntimeError,'checksum'):
                    list(recover.decide(st,[d,e],3105,cp,fetch=False))
        finally:collect.RAW=old
if __name__=='__main__':unittest.main()
