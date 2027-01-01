"""Run deterministic input checks, aggregation, tie audit, screen and focal tests in succession."""
from collect import gather, ROOT, pl, T
from ties import run
from network_rollup import network
from focus import focus
def validate():
    screen=pl.read_csv(ROOT/"network_screen.csv")
    focal=pl.read_csv(ROOT/"focus_windows.csv")
    exceptions=pl.read_csv(ROOT/"dwell_exceptions.csv",schema_overrides={"trip_id":pl.String})
    identity=pl.read_csv(ROOT/"identity_tests.csv")
    def item(d,w,col):
        return d.filter(T("window")==w)[col].item()
    for mode in ["base","lex","vehicle","unique","short","positive","known_or_not"]:
        p=screen.filter(T("variant")==mode)
        for col in ["eligible","missing"]:
            assert item(p,"full",col)==item(p,"early",col)+item(p,"late",col)
            assert item(p,"full",col)==sum(item(p,"2026-"+str(i).zfill(2),col) for i in range(7,13))
        assert item(p,"full","flagged")==0 and item(p,"early","flagged")==0 and item(p,"late","flagged")==1
        assert item(p,"late","pair1")=="Red|False|70075|70077"
    for col in ["n","null_move","raw_rows","raw_missing","raw_stop_missing","missing_with_dwell"]:
        assert item(focal,"full",col)==item(focal,"H2_before",col)+item(focal,"after",col)
    assert item(focal,"after","n")==item(focal,"after","null_move")==28230
    assert item(focal,"after","raw_rows")==item(focal,"after","raw_missing")==28278
    assert item(focal,"late","missing_with_both_neighbors_present")==15566
    assert item(focal,"full","missing_with_dwell")==exceptions.height==23
    assert exceptions["same_vehicle"].all() and exceptions["unambiguous"].all() and exceptions["dwell_in_gap"].all()
    assert item(identity,"full","n_base")==5504920 and item(identity,"full","miss_unique")==34378
    print("Partition, threshold, raw-row and exception checks passed.")
if __name__=="__main__":
    gather()
    run()
    network()
    focus()
    validate()
