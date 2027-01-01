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
    ORDER BY seq, stop
  )
),
tagged AS MATERIALIZED (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    seq,
    arr,
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_missing,
    SUM(CASE WHEN movement IS NULL THEN 0 ELSE 1 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY arr, trip, seq
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS run_grp
  FROM lagged
  WHERE seq - prev_seq = 10
    AND arr - prev_arr BETWEEN 1 AND 600
),
base_stats AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    COUNT(*) AS n,
    SUM(is_missing) AS missing,
    CASE
      WHEN COUNT(*) >= 20 AND SUM(is_missing) * 20 >= COUNT(*) * 19 THEN 1
      ELSE 0
    END AS day95
  FROM tagged
  GROUP BY day, route, direction, prev_stop, stop
),
missing_ranked AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    run_grp,
    trip,
    arr,
    ROW_NUMBER() OVER (
      PARTITION BY day, route, direction, prev_stop, stop, run_grp
      ORDER BY arr, trip, seq
    ) AS pos
  FROM tagged
  WHERE is_missing = 1
),
runs AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    run_grp,
    COUNT(*) AS run_len,
    MAX(CASE WHEN pos = 1 THEN trip END) AS first_trip,
    MAX(CASE WHEN pos = 20 THEN trip END) AS hit_trip,
    MAX(CASE WHEN pos = 20 THEN arr END) AS hit_time
  FROM missing_ranked
  GROUP BY day, route, direction, prev_stop, stop, run_grp
),
runs_ranked AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    run_len,
    first_trip,
    hit_trip,
    hit_time,
    ROW_NUMBER() OVER (
      PARTITION BY day, route, direction, prev_stop, stop,
                   CASE WHEN run_len >= 20 THEN 1 ELSE 0 END
      ORDER BY run_grp
    ) AS hit_rn
  FROM runs
),
missing_summary AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    MAX(run_len) AS longest,
    MAX(CASE WHEN run_len >= 20 AND hit_rn = 1 THEN first_trip END) AS first_trip,
    MAX(CASE WHEN run_len >= 20 AND hit_rn = 1 THEN hit_trip END) AS hit_trip,
    MAX(CASE WHEN run_len >= 20 AND hit_rn = 1 THEN hit_time END) AS hit_time
  FROM runs_ranked
  GROUP BY day, route, direction, prev_stop, stop
)
SELECT
  b.day,
  b.route,
  b.direction,
  b.prev_stop,
  b.stop,
  b.n,
  b.missing,
  COALESCE(m.longest, 0) AS longest,
  b.day95,
  m.first_trip,
  m.hit_trip,
  m.hit_time
FROM base_stats AS b
LEFT JOIN missing_summary AS m
  ON m.day = b.day
  AND m.route = b.route
  AND m.direction = b.direction
  AND m.prev_stop = b.prev_stop
  AND m.stop = b.stop;