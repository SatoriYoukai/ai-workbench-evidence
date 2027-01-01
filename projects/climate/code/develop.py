"""Create a deliberately restricted development extract. Never exports test outcomes."""
from records import *
import argparse
def extract(dest):
    count=0
    with gzip.open(dest,'wt',encoding='utf8',newline='',compresslevel=2) as f:
        for sid,s in stations().iterrows():
            if s.holdout:continue
            path=WORK/'by_station'/f'{sid}_model.csv.gz'
            if not path.exists():continue
            a=pd.read_csv(path)
            a=a.loc[(a.date<'2022-01-01') & a.model_ok].drop(columns=['next_all','day_h','day_min','model_ok','pair','clean_h'])
            a.insert(0,'station',sid)
            if len(a)==0:continue
            a.to_csv(f,index=False,header=count==0,float_format='%.4f')
            count+=1
    print(count,"stations")
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dest',type=Path);args=p.parse_args()
    extract(args.dest)
