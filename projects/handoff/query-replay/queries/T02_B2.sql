WITH RECURSIVE
raw_trips AS (
  SELECT
    day,
    trip,
    MAX(CASE WHEN stop = '70075' THEN seq END) AS seq1,
    MAX(CASE WHEN stop = '70077' THEN seq END) AS seq2,
    MAX(CASE WHEN stop = '70079' THEN seq END) AS seq3,
    MAX(CASE WHEN stop = '70075' THEN arr END) AS a1,
    MAX(CASE WHEN stop = '70077' THEN arr END) AS a2,
    MAX(CASE WHEN stop = '70079' THEN arr END) AS a3,
    MAX(CASE WHEN stop = '70077' THEN movement END) AS m2
  FROM red
  WHERE stop IN ('70075', '70077', '70079')
  GROUP BY day, trip
),
trips AS MATERIALIZED (
  SELECT
    day,
    trip,
    l,
    u,
    a3,
    ROW_NUMBER() OVER (PARTITION BY day ORDER BY l ASC, trip COLLATE BINARY ASC) AS l_idx
  FROM (
    SELECT
      day,
      trip,
      CASE
        WHEN m2 IS NOT NULL AND m2 >= a1 AND m2 <= a2 THEN m2
        ELSE a1
      END AS l,
      CASE
        WHEN m2 IS NOT NULL AND m2 >= a1 AND m2 <= a2 THEN m2
        ELSE a2
      END AS u,
      a3
    FROM raw_trips
    WHERE seq1 IS NOT NULL
      AND seq2 = seq1 + 10
      AND seq3 = seq2 + 10
      AND a1 IS NOT NULL
      AND a2 IS NOT NULL
      AND a3 IS NOT NULL
      AND a1 < a2
      AND a2 < a3
  )
),
unc_trips AS MATERIALIZED (
  SELECT
    day,
    trip,
    l,
    u,
    a3,
    u_idx,
    MIN(l) OVER (
      PARTITION BY day
      ORDER BY u_idx DESC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS suf_min_l
  FROM (
    SELECT
      day,
      trip,
      l,
      u,
      a3,
      ROW_NUMBER() OVER (PARTITION BY day ORDER BY u ASC, l ASC, trip COLLATE BINARY ASC) AS u_idx
    FROM trips
    WHERE l < u
  )
),
r0 AS MATERIALIZED (
  SELECT
    ROW_NUMBER() OVER () AS rid,
    day,
    line,
    feeder,
    t,
    t + 133 AS r_time
  FROM riders
),
rider_m AS MATERIALIZED (
  SELECT
    rid,
    day,
    line,
    feeder,
    t,
    r_time,
    m_val,
    lo_l_idx
  FROM (
    SELECT
      rid,
      day,
      line,
      feeder,
      t,
      r_time,
      is_trip,
      MIN(u) OVER (
        PARTITION BY day
        ORDER BY key_time DESC, is_trip DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS m_val,
      MIN(l_idx) OVER (
        PARTITION BY day
        ORDER BY key_time DESC, is_trip DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS lo_l_idx
    FROM (
      SELECT
        rid,
        day,
        line,
        feeder,
        t,
        r_time,
        r_time AS key_time,
        0 AS is_trip,
        NULL AS u,
        NULL AS l_idx
      FROM r0
      UNION ALL
      SELECT
        NULL AS rid,
        day,
        NULL AS line,
        NULL AS feeder,
        NULL AS t,
        NULL AS r_time,
        l AS key_time,
        1 AS is_trip,
        u,
        l_idx
      FROM trips
    )
  )
  WHERE is_trip = 0
),
rider_u AS (
  SELECT
    rid,
    day,
    r_time,
    lo_u_idx
  FROM (
    SELECT
      rid,
      day,
      r_time,
      is_trip,
      MIN(u_idx) OVER (
        PARTITION BY day
        ORDER BY key_time DESC, is_trip DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS lo_u_idx
    FROM (
      SELECT
        rid,
        day,
        r_time,
        r_time AS key_time,
        0 AS is_trip,
        NULL AS u_idx
      FROM r0
      UNION ALL
      SELECT
        NULL AS rid,
        day,
        NULL AS r_time,
        u AS key_time,
        1 AS is_trip,
        u_idx
      FROM unc_trips
    )
  )
  WHERE is_trip = 0
    AND lo_u_idx IS NOT NULL
),
case1(rid, day, m_val, l_idx, trip, a3) AS (
  SELECT
    rm.rid,
    rm.day,
    rm.m_val,
    tr.l_idx,
    tr.trip,
    tr.a3
  FROM rider_m rm
  JOIN trips tr
    ON tr.day = rm.day
   AND tr.l_idx = rm.lo_l_idx
   AND tr.l <= rm.m_val
  WHERE rm.lo_l_idx IS NOT NULL
  UNION ALL
  SELECT
    c.rid,
    c.day,
    c.m_val,
    tr.l_idx,
    tr.trip,
    tr.a3
  FROM case1 c
  JOIN trips tr
    ON tr.day = c.day
   AND tr.l_idx = c.l_idx + 1
   AND tr.l <= c.m_val
),
case2(rid, day, r_time, u_idx, trip, l, a3) AS (
  SELECT
    ru.rid,
    ru.day,
    ru.r_time,
    ut.u_idx,
    ut.trip,
    ut.l,
    ut.a3
  FROM rider_u ru
  JOIN unc_trips ut
    ON ut.day = ru.day
   AND ut.u_idx = ru.lo_u_idx
   AND ut.suf_min_l < ru.r_time
  UNION ALL
  SELECT
    c.rid,
    c.day,
    c.r_time,
    ut.u_idx,
    ut.trip,
    ut.l,
    ut.a3
  FROM case2 c
  JOIN unc_trips ut
    ON ut.day = c.day
   AND ut.u_idx = c.u_idx + 1
   AND ut.suf_min_l < c.r_time
),
cand AS (
  SELECT rid, trip, a3 FROM case1
  UNION ALL
  SELECT rid, trip, a3 FROM case2 WHERE l < r_time
),
agg AS (
  SELECT
    rid,
    n_first,
    ids,
    min_a3,
    max_a3
  FROM (
    SELECT
      rid,
      ROW_NUMBER() OVER w AS rn,
      COUNT(*) OVER wf AS n_first,
      GROUP_CONCAT(trip, '|') OVER wf AS ids,
      MIN(a3) OVER wf AS min_a3,
      MAX(a3) OVER wf AS max_a3
    FROM cand
    WINDOW
      w AS (PARTITION BY rid ORDER BY trip COLLATE BINARY ASC),
      wf AS (PARTITION BY rid ORDER BY trip COLLATE BINARY ASC ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
  )
  WHERE rn = 1
)
SELECT
  rm.day,
  rm.line,
  rm.feeder,
  rm.t,
  COALESCE(a.n_first, 0) AS n_first,
  COALESCE(a.ids, '') AS ids,
  CASE WHEN rm.m_val IS NULL THEN 1 ELSE 0 END AS may_miss,
  CASE
    WHEN a.min_a3 IS NULL THEN 1800
    WHEN a.min_a3 - rm.t < 1800 THEN a.min_a3 - rm.t
    ELSE 1800
  END AS lo_s,
  CASE
    WHEN rm.m_val IS NULL OR a.max_a3 IS NULL THEN 1800
    WHEN a.max_a3 - rm.t < 1800 THEN a.max_a3 - rm.t
    ELSE 1800
  END AS hi_s
FROM rider_m rm
LEFT JOIN agg a
  ON a.rid = rm.rid;