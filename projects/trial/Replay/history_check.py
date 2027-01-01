"""Public-trajectory check only. Does not open validation-driven proposals."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from outcomes import *
for stage in ('gate','holdout','extension','calibration'):
    details=[]
    for seed in FROZEN[stage]:
        p=ROOT/'runs'/stage/'pub'/f'{seed}.json'
        if not p.exists():continue
        rec=json.loads(p.read_bytes())
        assert rec['seed']==seed and rec['role']=='pub' and rec['cohort']==stage
        for proposal in rec['series']:
            ids=inspect(proposal,seed)
            details.append(check(proposal['dataset'],proposal['mode'],seed,ids))
    if not details:continue
    total=sum(x['n'] for x in details)
    matched=sum(x['mismatch']==0 for x in details)
    last=sum(x['replayed_last']==x['reported_last'] for x in details)
    print(stage,'trajectories',len(details),'all exact',matched,'end exact',last,'points',total,'mismatches',sum(x['mismatch'] for x in details))
    failures=[x for x in details if x['mismatch']>0]
    if failures:print('First disagreement:',failures[0])

