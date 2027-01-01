WITH adj AS (
  SELECT
    day,
    route,
    direction,
    trip,
    stop,
    seq,
    arr,
    movement,
    LAG(stop) OVER w AS prev_stop,
    LAG(seq) OVER w AS prev_seq,
    LAG(arr) OVER w AS prev_arr
  FROM stops
  WINDOW w AS (
    PARTITION BY day, route, direction, trip
    ORDER BY seq ASC, stop ASC
  )
),
valid AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_miss,
    ROW_NUMBER() OVER w AS rn,
    LAG(trip, 19) OVER w AS trip_lag19
  FROM adj
  WHERE seq - prev_seq = 10
    AND prev_arr IS NOT NULL
    AND arr IS NOT NULL
    AND arr - prev_arr BETWEEN 1 AND 600
  WINDOW w AS (
    PARTITION BY day, route, direction, prev_stop, stop
    ORDER BY arr ASC, trip ASC
  )
),
streaks AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
    is_miss,
    rn,
    trip_lag19,
    rn - MAX(CASE WHEN is_miss = 0 THEN rn ELSE 0 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY rn ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cur_streak
  FROM valid
),
agg AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    COUNT(*) AS n,
    SUM(is_miss) AS missing,
    MAX(cur_streak) AS longest,
    MIN(
      CASE
        WHEN cur_streak = 20
        THEN printf('%012d', rn) || json_array(trip_lag19, trip, arr)
      END
    ) AS first_hit
  FROM streaks
  GROUP BY day, route, direction, prev_stop, stop
)
SELECT
  day,
  route,
  direction,
  prev_stop,
  stop,
  n,
  missing,
  longest,
  CASE WHEN n >= 20 AND missing * 20 >= n * 19 THEN 1 ELSE 0 END AS day95,
  json_extract(substr(first_hit, 13), '$[0]') AS first_trip,
  json_extract(substr(first_hit, 13), '$[1]') AS hit_trip,
  CAST(json_extract(substr(first_hit, 13), '$[2]') AS INTEGER) AS hit_time
FROM agg;