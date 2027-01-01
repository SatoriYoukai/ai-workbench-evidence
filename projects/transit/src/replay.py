"""Streaming, event-clock historical replay. No ETAs or service identities from the future.

The core uses the standard library. DuckDB is used only as a single-threaded
Parquet reader. The pure functions also accept small in-memory test fixtures.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo
import argparse
import bisect
import csv
import datetime as dt
import gzip
import json

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York")
HORIZON = 1800
AGE_LIMIT = 3600
DEFAULT_LAG = 45
LAGS = (45, 15, 90, 180, 300)
O_PATH = ("70021", "70023", "70025", "70027")
G_PATH = ("70200", "70201", "70203", "70205")
ORANGE = ("Orange",)
GREEN = ("Green-D", "Green-E")
FEEDER = {
    1: ("Blue", False, "70041", "70039"),
    0: ("Red", True, "70078", "70076"),
}
# GTFS min_transfer_time includes suggested_buffer_time and is not a measured walk.
TIMES = {
    "planning": {1:(136,138), 0:(149,178)},
    "minimum": {1:(76,48), 0:(89,88)},
    "plus60": {1:(196,198), 0:(209,238)},
    "wheelchair": {1:(158,196), 0:(225,270)},
    "orange_plus60": {1:(196,138), 0:(209,178)},
    "green_plus60": {1:(136,198), 0:(149,238)},
}
# None of the age features is conditioned on a train's eventual destination,
# successful boarding, or presence of observations later in its trip.
STATIONS = {
    **dict(zip(("orugg","omass","oback","otuft","ochin","odtx","ostate","ohay","onorth"),
               ("70011","70013","70015","70017","70019",*O_PATH))),
    **dict(zip(("gcop","garl","gboy","gpark","ggov","ghay","gnorth"),
               ("70154","70156","70158",*G_PATH))),
}
FEATURES = ["blue","clock","weekday","walk_o","walk_g","lag"] + [
    name+"_"+suffix for name in STATIONS for suffix in ("age","prior")
]
FOCUS = tuple(dict.fromkeys([*STATIONS.values(), "70041", "70039", "70078", "70076"]))


class Row(NamedTuple):
    route: str
    direction: bool
    trip: str
    seq: int
    stop: str
    move: int|None
    arrival: int|None
    vehicle: str|None
    dwell: int|None


class Ride(NamedTuple):
    departure: int
    trip: str
    route: str
    arrival: int|None
    board_stop: int
    intermediate: int|None
    strict: int
    near_complete: int
    dwell_match: int


@dataclass
class Book:
    rides: list[Ride]
    clocks: list[int]

    @classmethod
    def from_trips(cls, rides):
        rows = sorted(rides, key=lambda r:(r.departure,r.trip,r.route))
        return cls(rows,[r.departure for r in rows])

    def first(self, ready: int|None):
        if ready is None:
            return None
        k = bisect.bisect_left(self.clocks,ready)
        return self.rides[k] if k<len(self.rides) else None


def reader():
    import duckdb
    c=duckdb.connect(config={"threads":1, "memory_limit":"64MB"})
    c.execute("SET preserve_insertion_order=false")
    return c


def read_day(c, path):
    """Raw projection only. All matching and timing checks are done below."""
    expected=int(path.name[:10].replace("-",""))
    meta=c.execute("""SELECT count(*), min(service_date), max(service_date)
                     FROM read_parquet(?)""",[str(path)]).fetchone()
    if not meta[0]:
        # LAMP can publish a valid zero-row Parquet file. Preserve it as a
        # missing date in coverage, never fabricate zero traffic or zero wait.
        return 0,[]
    if meta[1]!=expected or meta[2]!=expected:
        raise ValueError((path,meta))
    data=c.execute("""SELECT route_id,direction_id,trip_id,stop_sequence,
                             stop_id,move_timestamp,stop_timestamp,vehicle_id,dwell_time_seconds
                     FROM read_parquet(?) WHERE stop_id IN (SELECT unnest(?)) AND
                     ((direction_id=true AND route_id IN ('Orange','Green-D','Green-E','Red'))
                      OR (direction_id=false AND route_id='Blue'))""",[str(path),list(FOCUS)]).fetchall()
    return meta[0], [Row(*r) for r in data]


def split(date_int):
    if date_int<=20260915: return "train"
    if date_int<=20261014: return "validate"
    if date_int<=20261215: return "test"
    return "confirm"


def index_day(rows):
    # The official unique pair is trip + stop for one service day. Check it, don't
    # silently accept arbitrary row order or cartesian joins when it fails.
    trips=defaultdict(dict)
    for r in rows:
        key=(r.route,r.direction,r.trip)
        if r.stop in trips[key]:
            raise ValueError(f"Duplicate day/route/direction/trip/stop: {key}/{r.stop}")
        trips[key][r.stop]=r
    return trips


def collect_signals(rows):
    signals=defaultdict(list)
    for r in rows:
        if r.direction and r.arrival is not None:
            if r.route in ORANGE: signals[("o",r.stop)].append(r.arrival)
            elif r.route in GREEN: signals[("g",r.stop)].append(r.arrival)
    return {k:sorted(signals[(k[0],sid)]) for k,sid in STATIONS.items()}


def observable(signals,t,lag=DEFAULT_LAG):
    out={"lag":lag}
    for name,history in signals.items():
        k=bisect.bisect_right(history,t-lag)
        for n,suffix in ((1,"_age"),(2,"_prior")):
            out[name+suffix]=min(AGE_LIMIT,t-history[k-n]) if k>=n else AGE_LIMIT
    return out


def at_offset(trip,start,stop,distance):
    x=trip.get(stop)
    return x if x is not None and x.seq==start.seq+10*distance else None


def boarding_books(trips,path,routes,counts):
    """Construct three boarding event streams.

    Main uses earliest documented departure after ready, without deciding to
    skip a train just because its destination timestamp is absent. The STOP
    stream tests a different measurement mechanism when move is missing.
    The complete stream deliberately uses later arrival information to test
    the effect of erroneously skipping trains with missing destinations.
    """
    normal=[]; by_stop=[]; complete=[]
    for (route,direction,trip_id),trip in trips.items():
        if route not in routes or not direction: continue
        first=trip.get(path[0])
        if first is None: continue
        counts["board_rows"]+=1
        if first.arrival is None:
            counts["null_board_stop"]+=1
            continue
        a=first.arrival
        second=at_offset(trip,first,path[1],1)
        last=at_offset(trip,first,path[-1],len(path)-1)
        hay=at_offset(trip,first,path[-2],len(path)-2)
        arr=last.arrival if last is not None else None
        mid=hay.arrival if hay is not None else None
        if arr is None: counts["missing_terminal"]+=1
        if arr is not None and arr<=a: counts["inverted_terminal"]+=1
        by_stop.append(Ride(a,trip_id,route,arr if arr and arr>a else None,
                            a,mid if mid and mid>a else None,0,0,0))
        if second is None:
            counts["missing_next_row"]+=1
            continue
        d=second.move
        if d is None:
            counts["null_move"]+=1
            continue
        if d<a:
            counts["inverted_move"]+=1
            continue
        if arr is not None and arr<=d:
            counts["terminal_before_departure"]+=1
            arr=None
        if mid is not None and mid<=d: mid=None
        stops=[at_offset(trip,first,sid,j) for j,sid in enumerate(path)]
        all_stops=all(r is not None and r.arrival is not None for r in stops)
        coherent=all_stops and all(x.arrival<y.arrival for x,y in zip(stops,stops[1:]))
        prev_arrival_ok=coherent and all(x.move is not None and prior.arrival<=x.move<=x.arrival
                                         for prior,x in zip(stops,stops[1:]))
        dwell_match=int(first.dwell is not None and d-a==first.dwell)
        same_vehicle=all_stops and first.vehicle is not None and all(x.vehicle==first.vehicle for x in stops)
        strict=int(prev_arrival_ok and same_vehicle and first.move is not None and dwell_match)
        item=Ride(d,trip_id,route,arr,a,mid,strict,int(coherent),dwell_match)
        normal.append(item)
        if arr is not None: complete.append(item)
        counts["valid_departures"]+=1
        counts["complete_trips"]+=int(arr is not None)
        counts["dwell_match"]+=dwell_match
        counts["strict_trips"]+=strict
    counts["duplicate_departure_times"]=len(normal)-len({r.departure for r in normal})
    return {"main":Book.from_trips(normal),"stop":Book.from_trips(by_stop),
            "complete":Book.from_trips(complete)}


def main_cost(ride,t,horizon=HORIZON):
    arr=ride.arrival if ride else None
    return min(horizon,arr-t) if arr is not None else horizon


def supplementary(ride,t):
    a=ride.intermediate if ride else None
    return min(HORIZON,a-t) if a is not None else HORIZON


def day_events(service_date,rows,raw_count=None):
    """Event timestamps use UTC epoch seconds throughout, never naive wall time."""
    trips=index_day(rows)
    dt0=dt.datetime.strptime(str(service_date),"%Y%m%d").date()
    weekday=dt0.weekday()
    # On DST transition days the UTC offset at 00:00 differs from daytime offset.
    # Anchor at local noon to get correct local seconds from 06 to 22.
    anchor=int(dt.datetime.combine(dt0,dt.time(12),tzinfo=TZ).timestamp())-43200
    signals=collect_signals(rows)
    result=[]; quality=[]
    for blue,(route,direction,origin,following) in FEEDER.items():
        counts={"o":Counter(),"g":Counter(),"feeder":Counter()}
        stream={"o":boarding_books(trips,O_PATH[blue:],ORANGE,counts["o"]),
                "g":boarding_books(trips,G_PATH[blue:],GREEN,counts["g"])}
        # Do not require the future (second) feeder stop to enter this cohort.
        candidates=[]
        for (rt,dr,trip_id),trip in trips.items():
            if rt!=route or dr!=direction or origin not in trip: continue
            f=trip[origin]
            counts["feeder"]["all_stops"]+=1
            if f.arrival is None:
                counts["feeder"]["null_t"]+=1; continue
            if not anchor+21600<=f.arrival<anchor+79200:
                counts["feeder"]["outside_hours"]+=1; continue
            candidates.append((f,trip))
        for f,trip in sorted(candidates,key=lambda x:(x[0].arrival,x[0].trip)):
            t=f.arrival
            next_row=at_offset(trip,f,following,1)
            nxt=next_row.arrival if next_row is not None else None
            if nxt is not None and nxt<=t: nxt=None
            strict_feeder=int(bool(nxt and f.move is not None and f.move<=t and
                                   next_row.move is not None and t<=next_row.move<nxt and
                                   next_row.vehicle==f.vehicle and f.vehicle is not None))
            counts["feeder"]["decisions"]+=1
            counts["feeder"]["missing_next"]+=int(nxt is None)
            counts["feeder"]["strict_feeders"]+=strict_feeder
            event={"service_date":service_date,"split":split(service_date),
                   "blue":blue,"clock":t-anchor,"weekday":weekday,"t":t,
                   "trip_id":f.trip,"feeder_next":nxt,"feeder_strict":strict_feeder}
            for lag in LAGS:
                prefix="" if lag==DEFAULT_LAG else f"lag{lag}_"
                obs=observable(signals,t,lag)
                event.update({prefix+k:v for k,v in obs.items()})
            for j,side in enumerate(("o","g")):
                start=t if side=="o" else nxt
                books=stream[side]
                for scenario,walk in TIMES.items():
                    delay=walk[blue][j]
                    ready=start+delay if start is not None else None
                    ride=books["main"].first(ready)
                    if scenario!="planning":
                        event[f"{scenario}_cost_{side}"]=main_cost(ride,t)
                        continue
                    event[f"walk_{side}"]=delay
                    event[f"cost_{side}"]=main_cost(ride,t)
                    event[f"hay_cost_{side}"]=supplementary(ride,t)
                    event[f"route_{side}"]=ride.route if ride else None
                    event[f"trip_{side}"]=ride.trip if ride else None
                    event[f"board_{side}"]=ride.board_stop if ride else None
                    event[f"dep_{side}"]=ride.departure if ride else None
                    event[f"arr_{side}"]=ride.arrival if ride else None
                    event[f"strict_{side}"]=ride.strict if ride else 0
                    event[f"coherent_{side}"]=ride.near_complete if ride else 0
                    event[f"dwell_match_{side}"]=ride.dwell_match if ride else 0
                    event[f"documented_{side}"]=int(ride is not None and ride.arrival is not None and ride.arrival<=t+HORIZON)
                    event[f"margin_{side}"]=ride.departure-ready if ride else None
                    if ready is None: reason="missing_feeder_link"
                    elif ride is None: reason="no_departure"
                    elif ride.arrival is None: reason="missing_destination"
                    elif ride.arrival>t+HORIZON: reason="later_than_horizon"
                    else: reason="documented"
                    event[f"status_{side}"]=reason
                    for kind in ("stop","complete"):
                        alt=books[kind].first(ready)
                        event[f"{kind}_cost_{side}"]=main_cost(alt,t)
                    # Requiring a 15/30 second clearance models platform door closure before movement.
                    for sec in (15,30):
                        alt=books["main"].first(ready+sec if ready is not None else None)
                        event[f"door{sec}_cost_{side}"]=main_cost(alt,t)
            result.append(event)
        qrow={"service_date":service_date,"blue":blue,"daily_raw_rows":raw_count,"split":split(service_date)}
        qrow.update({k+"_"+key:value for k,sub in counts.items() for key,value in sub.items()})
        quality.append(qrow)
    return result,quality


def verify_gtfs(c,cache):
    for blue,(_,_,o,g) in FEEDER.items():
        for j,(src,dst) in enumerate([(o,O_PATH[blue]),(g,G_PATH[blue])]):
            rows=c.execute("""SELECT min_transfer_time,min_walk_time,suggested_buffer_time,
                min_wheelchair_time,wheelchair_transfer FROM read_parquet(?)
                WHERE from_stop_id=? AND to_stop_id=? AND transfer_type=2
                AND gtfs_active_date<=20260701 AND gtfs_end_date>=20261230""",
                [str(cache/"gtfs"/"transfers.parquet"),src,dst]).fetchall()
            if len(rows)!=1: raise ValueError((src,dst,rows))
            total,walk,buffer,wheel,accessible=rows[0]
            if not (total==walk+buffer==TIMES["planning"][blue][j] and
                    walk==TIMES["minimum"][blue][j] and
                    wheel+buffer==TIMES["wheelchair"][blue][j] and accessible==1):
                raise ValueError((src,dst,"Changed transfer assumptions",rows))


def run(cache,out,manifest,through):
    c=reader()
    verify_gtfs(c,cache)
    out.mkdir(exist_ok=True,parents=True)
    with manifest.open(encoding="utf-8",newline="") as f:
        rows=[r for r in csv.DictReader(f) if r["service_date"]<=through]
    if not rows: raise ValueError("Empty service date scope")
    quality=[]
    with gzip.open(out/"events.csv.gz","wt",encoding="utf-8",newline="") as f:
        writer=None
        for i,r in enumerate(rows):
            date=int(r["service_date"].replace("-",""))
            n,data=read_day(c,cache/r["file_url"].split("/")[-1])
            events,q=day_events(date,data,n)
            if events:
                if writer is None:
                    writer=csv.DictWriter(f,fieldnames=events[0].keys(),lineterminator="\n")
                    writer.writeheader()
                writer.writerows(events)
            quality.extend(q)
            if i%20==0: print(f"Read {i+1}/{len(rows)} service days",flush=True)
    keys=list(dict.fromkeys(k for q in quality for k in q))
    with (out/"quality.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=keys,restval=0,lineterminator="\n");w.writeheader();w.writerows(quality)
    print(f"Finished {len(rows)} days",flush=True)
    c.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--manifest",type=Path,default=ROOT/"data"/"manifest.csv")
    p.add_argument("--through",default="2026-12-30")
    args=p.parse_args()
    run(args.cache,args.output,args.manifest,args.through)

if __name__=="__main__": main()
