"""A simpler benchmark for threshold decisions using only GMT maximum fields."""
from certify import needed

def peak_rule(day,offset,step,peaks,threshold):
    """peaks[date] = (mm, minute, completeness, inferred flag) from GMT.
    No minimum completeness or flag is needed. Require valid maxima on all
    UTC dates intersecting the LST day to avoid decisions from missing data.
    """
    if step not in (6,60):raise ValueError('unexpected cadence')
    keys=needed(day,offset)
    records=[peaks.get(k) for k in keys]
    if any(r is None or r[2]!=100 or r[3]!=0 or r[1]%step or not 0<=r[1]<1440 for r in records):return None
    if max(z[0] for z in records)<threshold:return False
    if len(records)==1:return True
    split=(-offset*60)%1440
    a,b=records
    if a[0]>=threshold and a[1]>=split or b[0]>=threshold and b[1]<split:return True
    return None

