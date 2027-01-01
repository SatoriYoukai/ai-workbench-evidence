WITH lagged AS (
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
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_missing,
    ROW_NUMBER() OVER w AS rn,
    LAG(trip, 19) OVER w AS lag19_trip
  FROM lagged
  WHERE prev_seq IS NOT NULL
    AND seq IS NOT NULL
    AND seq - prev_seq = 10
    AND prev_arr IS NOT NULL
    AND arr IS NOT NULL
    AND arr - prev_arr BETWEEN 1 AND 600
  WINDOW w AS (
    PARTITION BY day, route, direction, prev_stop, stop
    ORDER BY arr ASC, trip ASC, seq ASC
  )
),
runs AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
    is_missing,
    rn,
    lag19_trip,
    rn - MAX(CASE WHEN is_missing = 0 THEN rn ELSE 0 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY rn ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS streak
  FROM valid
),
marked AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
    is_missing,
    streak,
    lag19_trip,
    SUM(CASE WHEN streak = 20 THEN 1 ELSE 0 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY rn ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS hit_seq
  FROM runs
)
SELECT
  day,
  route,
  direction,
  prev_stop,
  stop,
  COUNT(*) AS n,
  SUM(is_missing) AS missing,
  MAX(streak) AS longest,
  CASE
    WHEN COUNT(*) >= 20 AND SUM(is_missing) * 20 >= COUNT(*) * 19 THEN 1
    ELSE 0
  END AS day95,
  MAX(CASE WHEN streak = 20 AND hit_seq = 1 THEN lag19_trip END) AS first_trip,
  MAX(CASE WHEN streak = 20 AND hit_seq = 1 THEN trip END) AS hit_trip,
  MAX(CASE WHEN streak = 20 AND hit_seq = 1 THEN arr END) AS hit_time
FROM marked
GROUP BY day, route, direction, prev_stop, stop;