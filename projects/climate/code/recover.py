"""Audit local calendar dates from NOAA observations. For historical research only."""
import argparse,csv,sys,os,json,gzip,datetime as dt,time
from pathlib import Path
import collect
from certify import needed,bound,extract_gmt
from peaks import peak_rule
from pointcheck import raw_rows

def decide(station,days,threshold,cache_dir,fetch=True,force_points=False,peak_only_ok=False,request_highs=False):
    """Return one output row per unique date. Never infer an unobserved no-event.

    The cadence is six minutes throughout. A raw day is accepted when it has 240
    verified nonblank slots. Flags are disclosed, and the strict column abstains
    on any point flagged I/F/R/L. A certificate refers to daily summaries only.
    """
    if force_points and request_highs:raise ValueError('contradictory retrieval modes')
    sid=station['id'];off=station['timezonecorr']
    days=sorted(set(days))
    if not days:raise ValueError('supply one or more dates')
    collect.RAW=Path(cache_dir)
    def get(key,url):
        p=collect.RAW/(key+'.gz')
        if not fetch and not (p.exists() and (collect.RAW/(key+'.meta.json')).exists()):return None
        path=collect.cache(key,url)
        with gzip.open(path,'rb') as f:return f.read()
    utc={};peaks={}
    if not force_points:
        start=needed(days[0],off)[0];end=needed(days[-1],off)[-1]
        while start<=end:
            # Stay within ten calendar years, including leap days. Split the
            # outer padding at a year boundary instead of discarding it.
            stop=min(end,dt.date(start.year+9,12,31))
            a,b=f'{start:%Y%m%d}',f'{stop:%Y%m%d}'
            folder='highs' if request_highs else 'gmt'
            url=collect.query(sid,'daily_max_min',a,b,'6',zone='gmt')
            if request_highs:url+='&max_min_type=max'
            g=get(f'{folder}/{sid}_{a}_{b}.json',url)
            if g:
                data=json.loads(g)
                if data.get('metadata',{}).get('id')!=sid and 'data' in data:raise ValueError("station mismatch")
                values,good_highs=extract_gmt(data,'6')
                if utc.keys() & values.keys() or peaks.keys() & good_highs.keys():raise ValueError("overlapping daily data")
                if any(d<start or d>stop for d in values.keys()|good_highs.keys()):raise ValueError('out-of-range daily data')
                if not request_highs:utc.update(values)
                peaks.update(good_highs)
            start=stop+dt.timedelta(days=1)
    for d in days:
        bounds=bound(d,off,6,utc)
        verdict=bounds.reaches(threshold) if bounds else None
        row=dict(station=sid,lst_date=d,offset_hours=off,threshold_stnd_mm=threshold,
                 lower_mm=bounds.high_lo if bounds else None,upper_mm=bounds.high_hi if bounds else None,
                 maximum_mm=None,reaches=None,proof='unknown',verified_slots=None,inferred=None,
                 other_flags=None,strict_raw_reaches=None,observed_high_mm=None,verified_positive_witness=None)
        if verdict is not None:
            row.update(reaches=int(verdict),proof="GMT_extrema")
            if bounds.high_lo==bounds.high_hi:row['maximum_mm']=bounds.high_lo
            yield row;continue
        if not bounds and (peak_only_ok or request_highs):
            answer=peak_rule(d,off,6,peaks,threshold)
            if answer is not None:
                row.update(reaches=int(answer),proof='GMT_highs_only')
                yield row;continue
        day=f'{d:%Y%m%d}'
        buf=get(f'points/{sid}_{day}.csv',collect.query(sid,'water_level',day,day,fmt='csv'))
        if buf:
            vals,flags=raw_rows(buf,d)
            row.update(verified_slots=240-vals.count(None),inferred=flags['inferred'],other_flags=flags['other_flags'])
            peak=max((x for x in vals if x is not None),default=None)
            row['observed_high_mm']=peak
            if peak is not None and peak>=threshold:row['verified_positive_witness']=1
            if None not in vals:
                answer=int(max(vals)>=threshold)
                row.update(maximum_mm=max(vals),reaches=answer,proof='verified_240')
                if not any(flags.values()):row['strict_raw_reaches']=answer
            else:row['proof']='insufficient_points'
        yield row
def station_info(sid,path):
    if not sid.isdigit() or len(sid)!=7:raise ValueError("expected 7 digit NOAA station id")
    with open(path,encoding='utf8') as f:
        for s in csv.DictReader(f):
            if s['id']==sid:return dict(id=sid,timezonecorr=int(s['offset']),nos_minor=round(float(s['nos_minor'])))
    raise ValueError("station absent from snapshot")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('station')
    p.add_argument('dates',nargs='+',type=dt.date.fromisoformat,help='LST YYYY-MM-DD (space separated)')
    p.add_argument('--threshold-mm',type=int,help='STND millimeters, defaults to the frozen NOS minor threshold')
    modes=p.add_mutually_exclusive_group()
    modes.add_argument('--only-points',action='store_true',help='bypass daily products, query each day directly')
    modes.add_argument('--accept-peak-only',action='store_true',help='also use complete unflagged GMT highs when minima are unavailable or flagged')
    modes.add_argument('--highs-only',action='store_true',help='request only GMT maximum fields then query raw points on unresolved dates')
    p.add_argument('--offline',action='store_true',help='read cached responses only')
    p.add_argument('--cache',type=Path,default=Path('cache'))
    p.add_argument('--stations',type=Path,default=collect.BASE/'results'/'stations.csv')
    a=p.parse_args()
    st=station_info(a.station,a.stations)
    threshold=st['nos_minor'] if a.threshold_mm is None else a.threshold_mm
    # Keep stdout strictly CSV; status lines from the data collector go to stderr.
    import contextlib
    with contextlib.redirect_stdout(sys.stderr):
        rows=list(decide(st,a.dates,threshold,a.cache,fetch=not a.offline,force_points=a.only_points,
                         peak_only_ok=a.accept_peak_only,request_highs=a.highs_only))
    w=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader();w.writerows(rows)
if __name__=='__main__':main()
