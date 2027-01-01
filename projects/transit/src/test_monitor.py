"""Regression cases for the day-file check."""
import unittest
from pathlib import Path
from monitor import stats,path_date


def streak(sequence,n):
    return stats(((1680000000+i,str(i),v) for i,v in enumerate(sequence)),n)


class MonitorTest(unittest.TestCase):
    def test_first_reaching_run_only(self):
        data=streak([True,False,True,True,False,True,True,True],2)
        self.assertEqual(data[:5],(8,6,3,0,1))
        self.assertEqual((data[5],data[7]),("2","3"))

    def test_day_rule_not_necessarily_a_streak(self):
        data=streak([True]*11+[False]+[True]*8,20)
        self.assertEqual(data,(20,19,11,1,0,"","","",""))

    def test_empty_and_one_record(self):
        self.assertEqual(streak([],1),(0,0,0,0,0,"","","",""))
        self.assertEqual(streak([True],1)[:5],(1,1,1,1,1))

    def test_dates(self):
        self.assertEqual(path_date(Path("2026-08-13-file.parquet"),None),"2026-08-13")
        self.assertEqual(path_date(Path("local.parquet"),20261101),"2026-11-01")
        with self.assertRaises(ValueError):path_date(Path("empty.parquet"),None)


if __name__=="__main__":unittest.main()

