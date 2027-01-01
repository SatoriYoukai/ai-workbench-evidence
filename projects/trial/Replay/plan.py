"""Seed schedule frozen after calibrating one published trajectory per setting."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parent
def h(x):return hashlib.sha256(x).hexdigest()
def plan():
    seq=sorted(range(9001,9400),key=lambda n:h(f'NB201-20270101-1/{n}'.encode()))
    return {'calibration':[9000],'gate':seq[:64],'holdout':seq[64:128],'extension':seq[128:],
            'files':{f:h((ROOT/f).read_bytes()) for f in ('search.py','run.py','prepare.py','tables.json','方案.md','plan.py')}}
if __name__=='__main__':
    with (ROOT/'frozen.json').open('x',encoding='utf8') as f:json.dump(plan(),f,indent=2)

