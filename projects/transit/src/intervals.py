"""Partial identification of first-boardable trains from incomplete LAMP records.

The pure interval core makes no assumptions about headway distributions and
never imputes a single missing departure. Closed intervals are independent per
train within one decision. Tie order may be arbitrary. See METHODS.md.
"""
from __future__ import annotations
from bisect import bisect_left,bisect_right
from dataclasses import dataclass
from typing import NamedTuple
from collections import Counter,defaultdict
from pathlib import Path
import csv,datetime as dt,gzip,json,argparse
from replay import ROOT, TZ, HORIZON, reader

PLANNING={"park":133,"dt":322,"north":133}
ROUTES={"park":(False,("70075","70077","70079")),
        "dt":(False,("70077","70079")),
        "north":(True,("70076","70074","70072"))}
LIMIT=10**15


class Interval(NamedTuple):
    trip: str
    lo: int
    hi: int
    dest: int


class Answer(NamedTuple):
    lower: int
    upper: int
    candidates: tuple[Interval,...]
    may_miss_all: bool


def clip(stamp,t,horizon=HORIZON):
    return min(horizon,max(0,stamp-t))


class Index:
    """First feasible service at a threshold, with unknown chronological order."""
    def __init__(self, intervals):
        self.x=sorted(intervals,key=lambda z:(z.lo,z.trip))
        self.lows=[]; self.max_end=[]
        self.min_future=[LIMIT]*(len(self.x)+1)
        for z in self.x:
            if z.lo>z.hi or z.hi>z.dest:raise ValueError(z)
            self.lows.append(z.lo)
            self.max_end.append(max(z.hi,self.max_end[-1] if self.max_end else -LIMIT))
        for i in reversed(range(len(self.x))):
            self.min_future[i]=min(self.x[i].hi,self.min_future[i+1])

    def board(self,t,ready,horizon=HORIZON):
        if ready<t:raise ValueError("Ready cannot precede the decision")
        k=bisect_left(self.lows,ready)
        # All trains starting at or after ready are mandatory candidates.
        # The earliest of their latest possible departures is an upper bound
        # on the first departure. Any interval hitting [ready,deadline] can
        # be made first: put it at its earliest qualified instant, put all
        # earlier-starting competitors before ready, and all others at hi.
        deadline=self.min_future[k]
        i=bisect_left(self.max_end,ready)
        j=bisect_right(self.lows,deadline)
        eligible=tuple(z for z in self.x[i:j] if z.hi>=ready)
        times=[clip(z.dest,t,horizon) for z in eligible]
        may_miss_all=k==len(self.x)
        if may_miss_all: times.append(horizon)
        if not times: raise AssertionError((k,deadline,ready))
        return Answer(min(times),max(times),eligible,may_miss_all)


class Stop(NamedTuple):
    trip: str
    stop: str
    seq: int
    arr: int|None
    move: int|None
    vehicle: str|None


class Entry(NamedTuple):
    trip: str
    start: int
    next: int
    dest: int
    move: int|None
    strict: bool


def route_entries(trips,route):
    direction,path=ROUTES[route]
    rows=[]
    stats=Counter()
    for (dr,tid),records in trips.items():
        if dr!=direction or path[0] not in records:continue
        stats["starts"]+=1
        stops=[records.get(s) for s in path]
        if any(x is None or x.arr is None for x in stops):
            stats["absent_or_null"]+=1;continue
        if not all(v.seq==u.seq+10 and v.arr>u.arr for u,v in zip(stops,stops[1:])):
            stats["bad_order"]+=1;continue
        start,second=stops[:2]
        move=second.move
        stats["complete"]+=1
        if move is None:stats["null_move"]+=1
        elif not start.arr<=move<=second.arr:
            stats["outside_move"]+=1;move=None
        else:stats["valid_move"]+=1
        stringent=bool(start.vehicle and all(r.vehicle==start.vehicle for r in stops)
                        and all(v.arr-u.arr<=600 for u,v in zip(stops,stops[1:])))
        stats["same_vehicle_short"]+=int(stringent)
        rows.append(Entry(tid,start.arr,second.arr,stops[-1].arr,move,stringent))
    return rows,stats


def indexes(rows):
    # Keep point alternatives useful for falsification separate from the bounds.
    known=[Interval(z.trip,z.move,z.move,z.dest) for z in rows if z.move is not None]
    observed=[Interval(z.trip,z.start,z.next,z.dest) if z.move is None else
              Interval(z.trip,z.move,z.move,z.dest) for z in rows]
    masked=[Interval(z.trip,z.start,z.next,z.dest) for z in rows]
    short={z.trip for z in rows if z.strict}
    release_order=[]
    chronological=sorted(rows,key=lambda r:(r.start,r.trip))
    # Sensitivity: a train whose departure is not recorded must leave no
    # later than the next train's observed arrival at this same platform.
    # Do not overwrite an actual recorded move with this assumption.
    for j,z in enumerate(chronological):
        if z.move is not None:
            release_order.append(Interval(z.trip,z.move,z.move,z.dest))
            continue
        end=z.next
        if j+1<len(chronological) and chronological[j+1].start>z.start:
            end=min(end,chronological[j+1].start-1)
        release_order.append(Interval(z.trip,z.start,end,z.dest))
    return {
        "recorded":Index(known),
        "interval":Index(observed),
        "strict":Index(z for z in observed if z.trip in short),
        "without_prefix":Index(z for z in observed if not z.trip.startswith("NONREV-")),
        "numeric":Index(z for z in observed if z.trip.isdecimal()),
        "platform":Index(release_order),
        "hidden":Index(masked),
        # Simulate hiding the move only for links where it was recorded.
        "mask_valid":Index(Interval(z.trip,z.start,z.next,z.dest) for z in rows if z.move is not None),
        "start_valid":Index(Interval(z.trip,z.start,z.start,z.dest) for z in rows if z.move is not None),
        "mid_valid":Index(Interval(z.trip,(z.start+z.next)//2,(z.start+z.next)//2,z.dest)
                          for z in rows if z.move is not None)
    }


def query_day(c,path):
    raw=c.execute("""SELECT route_id,direction_id,trip_id,stop_id,stop_sequence,
                            stop_timestamp,move_timestamp,vehicle_id
         FROM read_parquet(?)
         WHERE (route_id='Red' AND ((direction_id=false AND stop_id IN ('70075','70077','70079'))
                              OR (direction_id=true AND stop_id IN ('70076','70074','70072'))))
           OR (route_id IN ('Green-D','Green-E','Green-B','Green-C') AND direction_id=true
                AND stop_id IN ('70158','70200'))
         """,[str(path)]).fetchall()
    red=defaultdict(dict);green=[]; counts=Counter();feeder_stops={}
    service_date=dt.date.fromisoformat(path.name[:10])
    anchor=int(dt.datetime.combine(service_date,dt.time(12),tzinfo=TZ).timestamp())-43200
    for route,dr,tid,sid,seq,arr,move,vehicle in raw:
        if route=="Red":
            if sid in red[dr,tid]:raise ValueError(("duplicate",tid,sid))
            red[dr,tid][sid]=Stop(tid,sid,seq,arr,move,vehicle)
        elif sid=="70158":
            feeder_stops[(route,tid)]=(seq,arr,vehicle)
        else:
            counts["feeder_all"]+=1
            if arr is None:counts["feeder_null"]+=1
            elif 21600<=arr-anchor<79200:green.append((arr,route,tid,seq,vehicle))
            else:counts["feeder_outside"]+=1
    counts["feeder_events"]=len(green)
    return anchor,sorted(green),red,counts,feeder_stops


def pack(zs):
    return "|".join(f"{z.trip}@{z.lo},{z.hi},{z.dest}" for z in zs)


def day(c,path):
    anchor,green,red,counts,previous=query_day(c,path)
    service_date=int(path.name[:10].replace("-",""))
    books={}
    metadata={"service_date":service_date,**counts}
    for route in ROUTES:
        rows,stats=route_entries(red,route)
        if route=="park":
            complete_ids={z.trip for z in rows}
            incomplete_times=sorted(r.arr for (direction,tid),stops in red.items()
                                    if not direction and tid not in complete_ids
                                    for r in stops.values() if r.arr is not None)
            metadata["incomplete_unlocated"]=sum(not any(r.arr for r in stops.values())
                                                  for (direction,tid),stops in red.items()
                                                  if not direction and tid not in complete_ids)
        books[route]=indexes(rows)
        metadata.update({route+"_"+key:v for key,v in stats.items()})
    evidence=[]
    aliases=Counter((v or tid,t) for t,line,tid,seq,v in green)
    trip_count=Counter(tid for t,line,tid,seq,v in green)
    for t,line,tid,seq,vehicle in green:
        event={"service_date":service_date,"t":t,"clock":t-anchor,"feeder_line":line,"feeder_trip":tid}
        prior=previous.get((line,tid))
        event["strong_feeder"]=int(bool(prior and prior[1] and prior[0]+10==seq and
                                        0<t-prior[1]<=600 and vehicle and prior[2]==vehicle))
        event["simultaneous_vehicle_rows"]=aliases[vehicle or tid,t]
        event["same_trip_rows"]=trip_count[tid]
        event["prefix_flag"]=int(tid.startswith("NONREV-"))
        event["incomplete_nearby"]=int(bool(metadata["incomplete_unlocated"] or
                             bisect_right(incomplete_times,t+1800)>bisect_left(incomplete_times,t-900)))
        for route,book in books.items():
            ready=t+PLANNING[route]
            ref=book["interval"].board(t,ready)
            event[route+"_trains"]=pack(ref.candidates)
            event[route+"_count"]=len(ref.candidates)
            event[route+"_no_forced"]=int(ref.may_miss_all)
            for method in ("recorded","interval","strict","hidden","mask_valid","start_valid","mid_valid","without_prefix","numeric","platform"):
                if route=="dt" and method in ("mask_valid","start_valid","mid_valid"):continue
                choice=ref if method=="interval" else book[method].board(t,ready)
                event[f"{route}_{method}_lo"]=choice.lower
                event[f"{route}_{method}_hi"]=choice.upper
            if route!="north":
                for name,delta in (("shortest",-90),("slow",60),("door",15),("fast30",-30),("slow30",30)):
                    alt=book["interval"].board(t,ready+delta)
                    event[f"{route}_{name}_lo"]=alt.lower
                    event[f"{route}_{name}_hi"]=alt.upper
        evidence.append(event)
    return metadata,evidence


def check_transfers(c,cache):
    for route,(direction,path) in ROUTES.items():
        r=c.execute("""SELECT min_transfer_time,min_walk_time,suggested_buffer_time
                       FROM read_parquet(?) WHERE from_stop_id='70200' AND to_stop_id=?
                       AND gtfs_active_date<=20260701 AND gtfs_end_date>=20261230
                       AND transfer_type=2""",[str(cache/"gtfs"/"transfers.parquet"),path[0]]).fetchall()
        if r!=[(PLANNING[route],PLANNING[route]-90,90)]:
            raise ValueError((route,r))


def run(cache,out,manifest):
    out.mkdir(exist_ok=True,parents=True)
    c=reader()
    check_transfers(c,cache)
    with manifest.open(encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
    meta=[]
    with gzip.open(out/"transfer_bounds.csv.gz","wt",encoding="utf-8",newline="",compresslevel=4) as f:
        w=None
        for i,r in enumerate(rows):
            path=cache/r["file_url"].split("/")[-1]
            counts,events=day(c,path)
            meta.append(counts)
            if events:
                if not w:
                    w=csv.DictWriter(f,fieldnames=list(events[0]),lineterminator="\n")
                    w.writeheader()
                w.writerows(events)
            if i%30==0:print(f"Transfer audit {i+1}/{len(rows)} days",flush=True)
    keys=list(dict.fromkeys(k for row in meta for k in row))
    with (out/"receiving_trains.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys,lineterminator="\n",restval=0)
        w.writeheader();w.writerows(meta)
    c.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    args=p.parse_args()
    run(args.cache,args.output,args.manifest)

