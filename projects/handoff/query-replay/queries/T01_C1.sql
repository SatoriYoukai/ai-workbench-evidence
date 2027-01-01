WITH paired AS (
  SELECT
    day,
    route,
    direction,
    LAG(stop) OVER w AS prev_stop,
    stop,
    trip,
    seq,
    LAG(seq) OVER w AS prev_seq,
    arr,
    LAG(arr) OVER w AS prev_arr,
    CASE WHEN movement IS NULL THEN 1 ELSE 0 END AS is_missing
  FROM stops
  WINDOW w AS (
    PARTITION BY day, route, direction, trip
    ORDER BY seq, stop
  )
),
ordered AS (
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
  FROM paired
  WHERE prev_seq IS NOT NULL
    AND seq IS NOT NULL
    AND seq - prev_seq = 10
    AND prev_arr IS NOT NULL
    AND arr IS NOT NULL
    AND arr - prev_arr BETWEEN 1 AND 600
  WINDOW w AS (
    PARTITION BY day, route, direction, prev_stop, stop
    ORDER BY arr, trip, seq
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
      ORDER BY rn
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS streak_pos
  FROM ordered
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
    MAX(streak_pos) AS longest,
    CASE
      WHEN COUNT(*) >= 20 AND SUM(is_missing) * 20 >= COUNT(*) * 19 THEN 1
      ELSE 0
    END AS day95,
    MIN(
      CASE
        WHEN streak_pos = 20
        THEN json_array(
          printf('%012d', rn),
          CAST(lag19_trip AS TEXT),
          CAST(trip AS TEXT),
          CAST(arr AS INTEGER)
        )
      END
    ) AS hit_json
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
  day95,
  json_extract(hit_json, '$[1]') AS first_trip,
  json_extract(hit_json, '$[2]') AS hit_trip,
  json_extract(hit_json, '$[3]') AS hit_time
FROM agg;