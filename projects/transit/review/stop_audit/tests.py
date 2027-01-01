"""Small synthetic tests to check filtering before the raw scan."""
from stop_scan import *
def check():
    d=[]
    def trip(label,a=100,b=190,c=220,m=135,va="v",vb="v",vc="v",duplicate=(),extra=()):
        for n,st,mo,v in [(10,a,80,va),(20,b,m,vb),(30,c,210,vc),*extra]:
            r=dict(service_date=20260313,route_id="Red",direction_id=False,trip_id=label,stop_sequence=n,stop_id="S"+str(n),parent_station="P"+str(n),direction="South",vehicle_id=v,move_timestamp=mo,stop_timestamp=st)
            d.append(r)
            if n in duplicate:d.append(dict(r,stop_id="OTHER"))
    trip("normal")
    trip("target_missing",b=None)
    trip("same_move_and_left",m=100)
    trip("same_move_and_right",m=220)
    trip("boundary",c=1300)
    trip("nonadjacent",extra=[(15,126,123,"v")])
    trip("no_left",a=None)
    trip("no_right",c=None)
    trip("no_move",m=None)
    trip("bad_gap",c=1301)
    trip("zero_gap",a=135,c=135)
    trip("before_left",m=99)
    trip("after_right",m=221)
    trip("dirty_left",duplicate=[10])
    trip("dirty_right",duplicate=[30])
    trip("dirty_target",duplicate=[20])
    trip("changed_vehicle",vc="v2")
    trip("no_vehicle",va=None)
    trip("empty_vehicle",va="",vb="",vc="")
    x=pl.from_dicts(d).with_row_index("row")
    y=trip_context(x)
    t=y.filter((T("stop_id")=="S20")&T("middle"))
    assert set(t["trip_id"].to_list())==set(["normal","target_missing","same_move_and_left","same_move_and_right","boundary","nonadjacent"])
    assert t.filter(~T("nearest"))["trip_id"].to_list()==["nonadjacent"]
    assert y.filter((T("trip_id")=="no_move")&(T("stop_id")=="S20"))["clock"].item()==190
    trip("double_null",m=None,b=None)
    try:trip_context(pl.from_dicts(d).with_row_index("row"))
    except ValueError:pass
    else:raise AssertionError("Should reject an unorderable row")
    print("Synthetic checks passed",flush=True)
if __name__=="__main__":check()
