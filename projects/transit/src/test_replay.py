"""Synthetic edge-case tests. Run using python -m unittest discover -s src."""
import datetime as dt
import unittest
from replay import *
from trajectory import stream,replay_messages,Tracker


def fixture(date="2026-10-07",clock="08:20:00"):
    t=int(dt.datetime.fromisoformat(date+"T"+clock).replace(tzinfo=TZ).timestamp())
    def feed(rt,dr,tid,start,stops,arrivals,moves):
        return [Row(rt,dr,tid,start+10*j,sid,t+mv if mv is not None else None,
                    t+ar if ar is not None else None,tid+"v",
                    (moves[j+1]-ar) if j+1<len(moves) and moves[j+1] is not None and ar is not None else None)
                for j,(sid,ar,mv) in enumerate(zip(stops,arrivals,moves))]
    rows=feed("Blue",False,"blue",90,("70041","70039"),(0,80),(-30,50))
    rows+=feed("Orange",True,"o1",100,O_PATH,(40,100,180,250),(-10,85,136,210))
    rows+=feed("Orange",True,"o2",100,O_PATH,(50,110,170,240),(-5,90,151,200))
    rows+=feed("Green-D",True,"g1",600,G_PATH,(40,190,260,360),(-10,90,218,290))
    rows+=feed("Green-E",True,"g2",600,G_PATH,(80,200,280,400),(0,150,245,315))
    return t,rows


class ReplayTests(unittest.TestCase):
    def test_boarding_uses_next_move_and_first_departure(self):
        t,rows=fixture();events,_=day_events(20261007,rows)
        self.assertEqual(len(events),1)
        row=events[0]
        self.assertEqual((row["dep_o"],row["trip_o"],row["cost_o"]),(t+136,"o1",250))
        self.assertEqual((row["dep_g"],row["trip_g"],row["cost_g"]),(t+218,"g1",360))
        # o2 arrives earlier, but it departs after o1. No arrival cherry-picking.
        self.assertEqual(row["door15_cost_o"],240)
        self.assertEqual(row["door15_cost_g"],400)
        self.assertEqual(row["stop_cost_o"],1800)
        self.assertEqual(row["margin_o"],0)
        self.assertEqual(row["strict_o"],1)
        self.assertEqual(row["hay_cost_g"],260)
    def test_missing_arrival_does_not_select_next_train(self):
        t,rows=fixture()
        rows=[r for r in rows if not(r.trip=="o1" and r.stop=="70027")]
        event=day_events(20261007,rows)[0][0]
        self.assertEqual((event["trip_o"],event["cost_o"],event["status_o"]),("o1",1800,"missing_destination"))
        self.assertEqual(event["complete_cost_o"],240)
    def test_invalid_departure_order(self):
        t,rows=fixture()
        rows=[r._replace(move=t+90) if r.trip=="o1" and r.stop=="70025" else r for r in rows]
        event=day_events(20261007,rows)[0][0]
        self.assertEqual(event["trip_o"],"o2")
    def test_missing_feeder_retains_decision(self):
        _,rows=fixture()
        event=day_events(20261007,[r for r in rows if r.stop!="70039"])[0][0]
        self.assertEqual(event["cost_g"],1800)
        self.assertEqual(event["status_g"],"missing_feeder_link")
        self.assertEqual(event["cost_o"],250)
    def test_wrong_sequence_rejected(self):
        _,rows=fixture()
        rows=[r._replace(seq=220) if r.stop=="70039" else r for r in rows]
        event=day_events(20261007,rows)[0][0]
        self.assertIsNone(event["feeder_next"])
    def test_dst(self):
        _,rows=fixture("2026-11-01","06:00:00")
        self.assertEqual(day_events(20261101,rows)[0][0]["clock"],21600)
        for clock in ("05:59:59","22:00:00"):
            _,rows=fixture("2026-11-01",clock)
            self.assertFalse(day_events(20261101,rows)[0])
    def test_no_data(self):
        events,quality=day_events(20260716,[],0)
        self.assertEqual(len(quality),2)
        self.assertFalse(events)
    def test_red_branch(self):
        t,rows=fixture()
        rows=[r for r in rows if r.route!="Blue"]
        rows.extend([Row("Red",True,"r1",140,"70078",t-130,t-109,"v",50),
                     Row("Red",True,"r1",150,"70076",t-59,t-88,"v",45)])
        event=day_events(20261007,rows)[0][0]
        self.assertEqual((event["blue"],event["walk_o"],event["walk_g"]),(0,149,178))
        self.assertEqual((event["dep_o"],event["dep_g"]),(t+85,t+90))
    def test_uplink_boundary(self):
        t,rows=fixture()
        rows.extend(Row("Orange",True,f"past{i}",60,"70013",None,t-a,"v",None)
                    for i,a in enumerate([44,45,199,3601]))
        signals=collect_signals(rows)
        obs=observable(signals,t,45)
        self.assertEqual((obs["omass_age"],obs["omass_prior"]),(45,199))
        self.assertEqual(observable(signals,t,300)["omass_age"],3600)
        self.assertEqual(obs,observable(collect_signals([r for r in rows if r.arrival<=t-45]),t,45))
    def test_tracker_unaffected_by_future(self):
        t,rows=fixture()
        rows.append(Row("Orange",True,"past",60,"70013",t-120,t-75,"v",20))
        params={"1f":{"median":90,"sd":25},"1o_omass":{"median":530,"sd":60}}
        for s in ("o","g"):
            params["1"+s+"_head"]={"median":350}
            params["1"+s+"_run"]={"median":170}
        before=stream([r for r in rows if r.arrival<=t-45])
        self.assertEqual(replay_messages(before,[(t,1)],params),replay_messages(stream(rows),[(t,1)],params))
        tracker=Tracker()
        tracker.update((t+1,"Orange","early","omass"))
        with self.assertRaises(ValueError):tracker.features(params,t,1,"o",45)
    def test_duplicated_trip_stop_raises(self):
        _,rows=fixture()
        with self.assertRaises(ValueError):index_day(rows+[rows[0]])

if __name__=="__main__":unittest.main()

