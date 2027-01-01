WITH grouped AS (
    SELECT start_date AS d, direction_id AS dr, trip_id AS tid, vehicle_id AS vid,
        minIf(toUnixTimestamp(timestamp), current_status='STOPPED_AT' AND stop_id IN ('70075','70076')) AS a,
        minIf(toUnixTimestamp(timestamp), current_status='STOPPED_AT' AND stop_id IN ('70077','70074')) AS b,
        minIf(toUnixTimestamp(timestamp), current_status='STOPPED_AT' AND stop_id IN ('70079','70072')) AS c,
        groupArrayIf(toUnixTimestamp(timestamp), current_status IN ('INCOMING_AT','IN_TRANSIT_TO') AND stop_id IN ('70077','70074')) AS ms,
        groupArrayIf(toUnixTimestamp(timestamp), current_status IN ('INCOMING_AT','IN_TRANSIT_TO') AND stop_id IN ('70079','70072')) AS ns
    FROM gtfs_vehicle_positions
    WHERE feed='MBTA' AND route_id='Red' AND start_date IN ('2026-12-02','2026-12-16','2026-12-30')
        AND ((timestamp>=toDateTime('2026-12-02 11:00:00','UTC') AND timestamp<toDateTime('2026-12-03 03:00:00','UTC'))
        OR (timestamp>=toDateTime('2026-12-16 11:00:00','UTC') AND timestamp<toDateTime('2026-12-17 03:00:00','UTC'))
        OR (timestamp>=toDateTime('2026-12-30 11:00:00','UTC') AND timestamp<toDateTime('2026-12-31 03:00:00','UTC')))
        AND toDate(timestamp,'America/New_York')=start_date
        AND toHour(timestamp,'America/New_York')>=6 AND toHour(timestamp,'America/New_York')<22
        AND trip_id!='' AND vehicle_id!='' AND ((direction_id=0 AND stop_id IN ('70075','70077','70079'))
        OR (direction_id=1 AND stop_id IN ('70076','70074','70072')))
    GROUP BY d,dr,tid,vid
), grouped2 AS (
    SELECT *, a>0 AND b>a AND c>b AND b<=a+600 AND c<=b+600 AS ok FROM grouped
)
SELECT d,dr,count() AS any_status,countIf(b>0) AS mid_stop,countIf(notEmpty(ms)) AS mid_move,
    countIf(ok) AS triples,countIf(ok AND arrayExists(x -> a<=x AND x<=b,ms)) AS first_move,
    countIf(ok AND arrayExists(x -> b<=x AND x<=c,ns)) AS second_move,
    argMinIf(concat(tid,'/',vid,'/',toString(a),'/',toString(b),'/',toString(c)),(a,tid),ok) AS earliest
FROM grouped2 GROUP BY d,dr ORDER BY d,dr LIMIT 6
