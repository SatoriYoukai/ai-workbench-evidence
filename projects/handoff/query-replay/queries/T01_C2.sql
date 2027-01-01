WITH adj AS (
  SELECT
    day,
    route,
    direction,
    trip,
    LAG(stop) OVER w AS prev_stop,
    stop,
    LAG(seq) OVER w AS prev_seq,
    seq,
    LAG(arr) OVER w AS prev_arr,
    arr,
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_missing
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
    arr,
    trip,
    is_missing,
    ROW_NUMBER() OVER w AS rn,
    LAG(trip, 19) OVER w AS lag19_trip
  FROM adj
  WHERE prev_seq IS NOT NULL
    AND seq IS NOT NULL
    AND seq - prev_seq = 10
    AND prev_arr IS NOT NULL
    AND arr IS NOT NULL
    AND arr - prev_arr BETWEEN 1 AND 600
  WINDOW w AS (
    PARTITION BY day, route, direction, prev_stop, stop
    ORDER BY arr ASC, trip ASC
  )
),
with_pos AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    arr,
    trip,
    is_missing,
    rn,
    lag19_trip,
    rn - MAX(CASE WHEN is_missing = 0 THEN rn ELSE 0 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY rn ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS pos
  FROM valid
),
with_hit AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    arr,
    trip,
    is_missing,
    rn,
    lag19_trip,
    pos,
    MIN(CASE WHEN pos = 20 THEN rn END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
    ) AS first_hit_rn
  FROM with_pos
)
SELECT
  day,
  route,
  direction,
  prev_stop,
  stop,
  COUNT(*) AS n,
  SUM(is_missing) AS missing,
  MAX(pos) AS longest,
  CASE
    WHEN COUNT(*) >= 20 AND SUM(is_missing) * 20 >= COUNT(*) * 19 THEN 1
    ELSE 0
  END AS day95,
  MAX(CASE WHEN rn = first_hit_rn THEN lag19_trip END) AS first_trip,
  MAX(CASE WHEN rn = first_hit_rn THEN trip END) AS hit_trip,
  MAX(CASE WHEN rn = first_hit_rn THEN arr END) AS hit_time
FROM with_hit
GROUP BY day, route, direction, prev_stop, stop
ORDER BY day, route, direction, prev_stop, stop;