"""Pure-standard-library interval certificates from complete daily GMT extrema.

No use of the suspect local summary, of neighboring stations or of a fitted model.
A certificate is conditional on both GMT summaries representing the same grid.
"""
from dataclasses import dataclass
from datetime import date,timedelta
from typing import Optional

@dataclass(frozen=True)
class Daily:
    low: int
    high: int
    low_minute: int
    high_minute: int
    complete: bool
    def valid(self,step):
        return (self.complete and self.low<=self.high and
                (self.low==self.high or self.low_minute!=self.high_minute) and
                all(0<=t<1440 and t%step==0 for t in (self.low_minute,self.high_minute)))
@dataclass(frozen=True)
class Bounds:
    low_lo: int
    low_hi: int
    high_lo: int
    high_hi: int
    def reaches(self,threshold):
        if self.high_lo>=threshold:return True
        if self.high_hi<threshold:return False
        return None
    def contains(self,low,high):
        return self.low_lo<=low<=self.low_hi and self.high_lo<=high<=self.high_hi
def needed(local_date:date,offset:int):
    if type(offset) is not int or abs(offset)>=24:raise ValueError("expected integer hour offset between -23 and 23")
    if offset==0:return (local_date,)
    first=local_date-timedelta(days=int(offset>0))
    return first,first+timedelta(days=1)
def bound(local_date:date,offset:int,step:int,gmt:dict[date,Daily])->Optional[Bounds]:
    if step not in (6,60):raise ValueError("expected 6 or 60 minute grid")
    keys=needed(local_date,offset)
    if any(k not in gmt or not gmt[k].valid(step) for k in keys):return None
    a=gmt[keys[0]]
    if len(keys)==1:return Bounds(a.low,a.low,a.high,a.high)
    b=gmt[keys[1]]
    split=(-offset*60)%1440
    # Every point from each nonempty intersection lies between that UTC
    # date's minimum and maximum. An extremum attained in the intersection
    # additionally fixes one endpoint for the local day.
    lower_max=max(a.high if a.high_minute>=split else a.low,
                  b.high if b.high_minute< split else b.low)
    upper_min=min(a.low if a.low_minute>=split else a.high,
                  b.low if b.low_minute< split else b.high)
    # A one-slot overlap may be pinned to the opposite extremum (an
    # hourly grid at offsets +/-1). At all actual study offsets each
    # overlap contains at least four hours.
    left_min=a.high if 1440-split==step and a.high_minute>=split else a.low
    right_min=b.high if split==step and b.high_minute<split else b.low
    left_max=a.low if 1440-split==step and a.low_minute>=split else a.high
    right_max=b.low if split==step and b.low_minute<split else b.high
    return Bounds(min(left_min,right_min),upper_min,lower_max,max(left_max,right_max))
def extract_gmt(payload,kind):
    """Parse complete daily pairs and independently usable maximum fields."""
    suffix={'h':'Hourly','6':'6Min'}[kind]
    out={}
    if not payload.get('data'):return {},{}
    for p in payload['data']:
        for tag in ('Max','Min'):
            for record in p.get('daily'+tag+suffix,[]):
                def get(x):return record[x+suffix]
                stamp=date.fromisoformat(get("date"))
                if tag in out.setdefault(stamp,{}):raise ValueError(f"Duplicate daily row on {stamp}")
                try:
                    hh,mm=map(int,get("time").split(':'))
                    if not 0<=hh<24 or not 0<=mm<60: raise ValueError()
                    v=float(get('value'))*1000
                    if abs(v-round(v))>1e-6:raise ValueError("fractional millimeter")
                    out[stamp][tag]=(round(v),60*hh+mm,
                                     float(get('pcComplete'))==100 and float(get('flag'))==0)
                except (ValueError,TypeError,KeyError,OverflowError,AttributeError):out[stamp][tag]=(0,0,False)
    days={d:Daily(x['Min'][0],x['Max'][0],x['Min'][1],x['Max'][1],x['Min'][2] and x['Max'][2])
            for d,x in out.items() if set(x)=={'Min','Max'}}
    peaks={d:(x['Max'][0],x['Max'][1],100,0) for d,x in out.items()
           if 'Max' in x and x['Max'][2] and not (d in days and days[d].complete
               and not days[d].valid(60 if kind=='h' else 6))}
    return days,peaks
def day_from_payload(payload,kind):
    return extract_gmt(payload,kind)[0]
