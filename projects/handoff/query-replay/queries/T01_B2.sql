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
    LAG(seq) OVER w AS prev_seq,
    LAG(stop) OVER w AS prev_stop,
    LAG(arr) OVER w AS prev_arr
  FROM stops
  WINDOW w AS (
    PARTITION BY day, route, direction, trip
    ORDER BY seq ASC, stop ASC
  )
),
valid AS MATERIALIZED (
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
    SUM(CASE WHEN movement IS NOT NULL THEN 1 ELSE 0 END) OVER (
      w ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS run_id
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
base AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    COUNT(*) AS n,
    SUM(is_missing) AS missing
  FROM valid
  GROUP BY day, route, direction, prev_stop, stop
),
miss_pos AS MATERIALIZED (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
    rn,
    ROW_NUMBER() OVER w AS pos_in_run,
    FIRST_VALUE(trip) OVER (
      w ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS run_first_trip
  FROM valid
  WHERE is_missing = 1
  WINDOW w AS (
    PARTITION BY day, route, direction, prev_stop, stop, run_id
    ORDER BY rn ASC
  )
),
miss_longest AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    MAX(pos_in_run) AS longest
  FROM miss_pos
  GROUP BY day, route, direction, prev_stop, stop
),
first_hit AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    run_first_trip,
    trip,
    arr
  FROM (
    SELECT
      day,
      route,
      direction,
      prev_stop,
      stop,
      run_first_trip,
      trip,
      arr,
      ROW_NUMBER() OVER (
        PARTITION BY day, route, direction, prev_stop, stop
        ORDER BY rn ASC
      ) AS hit_ord
    FROM miss_pos
    WHERE pos_in_run = 20
  )
  WHERE hit_ord = 1
)
SELECT
  b.day,
  b.route,
  b.direction,
  b.prev_stop,
  b.stop,
  b.n,
  b.missing,
  COALESCE(ml.longest, 0) AS longest,
  CASE WHEN b.n >= 20 AND b.missing * 20 >= b.n * 19 THEN 1 ELSE 0 END AS day95,
  fh.run_first_trip AS first_trip,
  fh.trip AS hit_trip,
  fh.arr AS hit_time
FROM base AS b
LEFT JOIN miss_longest AS ml
  ON ml.day = b.day
 AND ml.route = b.route
 AND ml.direction = b.direction
 AND ml.prev_stop = b.prev_stop
 AND ml.stop = b.stop
LEFT JOIN first_hit AS fh
  ON fh.day = b.day
 AND fh.route = b.route
 AND fh.direction = b.direction
 AND fh.prev_stop = b.prev_stop
 AND fh.stop = b.stop;