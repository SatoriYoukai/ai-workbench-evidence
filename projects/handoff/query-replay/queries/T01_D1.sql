WITH adj AS (
  SELECT
    day,
    route,
    direction,
    trip,
    LAG(stop) OVER w AS prev_stop,
    stop,
    seq,
    LAG(seq) OVER w AS prev_seq,
    arr,
    LAG(arr) OVER w AS prev_arr,
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_missing
  FROM stops
  WINDOW w AS (
    PARTITION BY day, route, direction, trip
    ORDER BY seq ASC, stop ASC
  )
),
seq_rows AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    trip,
    arr,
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
    ORDER BY arr ASC, trip ASC, seq ASC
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
    is_missing,
    rn,
    lag19_trip,
    rn - MAX(CASE WHEN is_missing = 0 THEN rn ELSE 0 END) OVER (
      PARTITION BY day, route, direction, prev_stop, stop
      ORDER BY rn ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS streak
  FROM seq_rows
),
agg AS (
  SELECT
    day,
    route,
    direction,
    prev_stop,
    stop,
    COUNT(*) AS n,
    SUM(is_missing) AS missing,
    MAX(streak) AS longest,
    MIN(
      CASE
        WHEN streak = 20 THEN json_array(
          printf('%012d', rn),
          CAST(lag19_trip AS TEXT),
          CAST(trip AS TEXT),
          CAST(arr AS INTEGER)
        )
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
  json_extract(first_hit, '$[1]') AS first_trip,
  json_extract(first_hit, '$[2]') AS hit_trip,
  CAST(json_extract(first_hit, '$[3]') AS INTEGER) AS hit_time
FROM agg;