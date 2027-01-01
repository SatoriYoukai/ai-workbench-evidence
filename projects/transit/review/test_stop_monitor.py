"""Synthetic fixtures for the complementary checks, with actual Parquet I/O."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from stop_monitor import daily,evaluate,run,reader

class StopMonitorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.c=reader()
        self.c.execute("""CREATE TABLE sample(service_date INTEGER, route_id VARCHAR,direction_id BOOLEAN,
             trip_id VARCHAR,stop_id VARCHAR,parent_station VARCHAR,stop_timestamp BIGINT,
             move_timestamp BIGINT,stop_sequence INTEGER,vehicle_id VARCHAR)""")
        self.file=Path(self.tmp.name)/"2026-09-16-sample.parquet"

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def add(self,trip,seq,a,m,vehicle="vehicle",day=20260916):
        row=[day,"Blue",True,str(trip),str(seq),"p"+str(seq),a,m,seq,vehicle]
        self.c.execute("INSERT INTO sample VALUES(?,?,?,?,?,?,?,?,?,?)",row)

    def trio(self,i,a,m,c,obs=None,vehicle="vehicle"):
        self.add(i,10,a,a-10)
        self.add(i,20,obs,m,vehicle)
        self.add(i,30,c,c-10)

    def save(self):
        self.c.execute("COPY sample TO ? (FORMAT parquet)",[str(self.file)])

    def group(self,thresh=2):
        self.save()
        day,n,rows=daily(self.c,self.file)
        self.assertEqual(day,"2026-09-16")
        return {scope:r for k,scope,r in evaluate(rows,thresh) if k[2]=="20"}

    def test_interior_filter(self):
        self.trio(1,100,100,1300)
        self.trio(2,105,135,135)
        self.trio(3,100,1500,1700)
        self.trio(4,100,155,140)
        self.trio(5,100,115,175,vehicle="other")
        self.trio(6,100,105,120)
        self.add(6,10,100,90)
        self.trio(7,100,140,280)
        self.add(7,20,None,140)
        self.trio(8,100,140,280)
        self.add(8,30,220,215)
        z=self.group()
        self.assertEqual(z["interior"][:5],(2,2,2,1,1))
        self.assertEqual(z["all"][:3],(9,9,9))
        self.assertEqual(z["move"],z["all"])

    def test_no_movement_interrupts_all_only(self):
        self.trio(1,100,120,140)
        self.trio(2,200,220,240)
        self.add(3,20,180,None)
        z=self.group()
        self.assertEqual(z["all"][:5],(3,2,1,0,0))
        self.assertEqual(z["move"][:5],(2,2,2,1,1))
        self.assertEqual(z["move"],z["interior"])

    def test_equal_clocks_sort_by_trip_id(self):
        for i in (4,2,1,3):self.trio(i,10,20,30,obs=25 if i==2 else None)
        z=self.group()["interior"]
        self.assertEqual(z[:5],(4,3,2,0,1))
        self.assertEqual((z[5],z[7]),("3","4"))

    def test_empty_and_repeat_day(self):
        self.save()
        self.assertEqual(daily(self.c,self.file),("2026-09-16",0,[]))
        with self.assertRaisesRegex(ValueError,"Duplicate"):run([self.file,self.file])

    def test_missing_both(self):
        self.add(1,20,None,None)
        self.save()
        with self.assertRaises(ValueError):daily(self.c,self.file)

    def test_multiple_service_dates(self):
        self.add(1,20,20,15)
        self.add(2,20,25,22,day=20260917)
        self.save()
        with self.assertRaises(ValueError):daily(self.c,self.file)

if __name__=="__main__":unittest.main()

