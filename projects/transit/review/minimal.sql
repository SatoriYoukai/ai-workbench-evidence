-- Run in DuckDB from a directory containing the unmodified daily Parquet export.
WITH observations AS (
  SELECT trip_id, stop_id, stop_sequence, stop_timestamp, move_timestamp,
         lag(stop_id) OVER w AS p,
         lag(stop_sequence) OVER w AS seq,
         lag(stop_timestamp) OVER w AS a
  FROM read_parquet('2026-08-13-subway-on-time-performance-v1.parquet')
  WHERE route_id = 'Red' AND direction_id = false
  WINDOW w AS (
    PARTITION BY service_date, route_id, direction_id, trip_id
    ORDER BY stop_sequence, stop_id
  )
), pairs AS (
  SELECT trip_id, a, move_timestamp, stop_timestamp
  FROM observations
  WHERE p = '70075' AND stop_id = '70077'
    AND stop_sequence - seq = 10
    AND stop_timestamp - a BETWEEN 1 AND 600
)
SELECT a >= 1786640609 AS from_first_gap_record,
       count(*) AS pairs,
       count(move_timestamp) AS move_present,
       count(*) - count(move_timestamp) AS move_null
FROM pairs
GROUP BY 1
ORDER BY 1;

