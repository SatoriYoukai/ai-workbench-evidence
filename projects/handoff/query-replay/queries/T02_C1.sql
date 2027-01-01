WITH RECURSIVE
riders_id AS MATERIALIZED (
  SELECT
    ROW_NUMBER() OVER () AS rid,
    day,
    line,
    feeder,
    t,
    t + 133 AS r
  FROM riders
),
trips_raw AS (
  SELECT
    day,
    trip,
    CASE
      WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2
      ELSE arr1
    END AS d_lo,
    CASE
      WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2
      ELSE arr2
    END AS d_hi,
    arr3 AS dest_arr
  FROM (
    SELECT
      day,
      trip,
      MAX(CASE WHEN stop = '70075' THEN seq END) AS seq1,
      MAX(CASE WHEN stop = '70077' THEN seq END) AS seq2,
      MAX(CASE WHEN stop = '70079' THEN seq END) AS seq3,
      MAX(CASE WHEN stop = '70075' THEN arr END) AS arr1,
      MAX(CASE WHEN stop = '70077' THEN arr END) AS arr2,
      MAX(CASE WHEN stop = '70079' THEN arr END) AS arr3,
      MAX(CASE WHEN stop = '70077' THEN movement END) AS mov2
    FROM red
    WHERE stop IN ('70075', '70077', '70079')
    GROUP BY day, trip
  )
  WHERE seq2 = seq1 + 10
    AND seq3 = seq2 + 10
    AND arr1 < arr2
    AND arr2 < arr3
),
trips AS MATERIALIZED (
  SELECT
    day,
    trip,
    d_lo,
    d_hi,
    dest_arr,
    ROW_NUMBER() OVER (
      PARTITION BY day
      ORDER BY d_lo ASC, trip COLLATE BINARY ASC
    ) AS rn,
    MAX(d_hi) OVER (
      PARTITION BY day
      ORDER BY d_lo ASC, trip COLLATE BINARY ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS pref_max_hi
  FROM trips_raw
),
rider_cap AS (
  SELECT
    day,
    rid,
    t,
    r,
    m_cap
  FROM (
    SELECT
      day,
      rid,
      t,
      r,
      is_trip,
      MIN(val) OVER (
        PARTITION BY day
        ORDER BY key_t DESC, is_trip DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS m_cap
    FROM (
      SELECT
        day,
        NULL AS rid,
        NULL AS t,
        NULL AS r,
        1 AS is_trip,
        d_lo AS key_t,
        d_hi AS val
      FROM trips
      UNION ALL
      SELECT
        day,
        rid,
        t,
        r,
        0 AS is_trip,
        r AS key_t,
        NULL AS val
      FROM riders_id
    )
  )
  WHERE is_trip = 0
),
rider_lo AS (
  SELECT
    day,
    rid,
    t,
    r,
    m_cap,
    COALESCE(skip_rn, 0) AS skip_rn
  FROM (
    SELECT
      day,
      rid,
      t,
      r,
      m_cap,
      is_trip,
      MAX(val) OVER (
        PARTITION BY day
        ORDER BY key_t ASC, is_trip ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS skip_rn
    FROM (
      SELECT
        day,
        NULL AS rid,
        NULL AS t,
        NULL AS r,
        NULL AS m_cap,
        1 AS is_trip,
        pref_max_hi AS key_t,
        rn AS val
      FROM trips
      UNION ALL
      SELECT
        day,
        rid,
        t,
        r,
        m_cap,
        0 AS is_trip,
        r AS key_t,
        NULL AS val
      FROM rider_cap
    )
  )
  WHERE is_trip = 0
),
rider_bounds AS MATERIALIZED (
  SELECT
    day,
    rid,
    t,
    r,
    m_cap,
    skip_rn + 1 AS lo_rn,
    COALESCE(hi_rn, 0) AS hi_rn
  FROM (
    SELECT
      day,
      rid,
      t,
      r,
      m_cap,
      skip_rn,
      is_trip,
      MAX(val) OVER (
        PARTITION BY day
        ORDER BY is_inf ASC, key_t ASC, is_trip DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS hi_rn
    FROM (
      SELECT
        day,
        NULL AS rid,
        NULL AS t,
        NULL AS r,
        NULL AS m_cap,
        NULL AS skip_rn,
        1 AS is_trip,
        0 AS is_inf,
        d_lo AS key_t,
        rn AS val
      FROM trips
      UNION ALL
      SELECT
        day,
        rid,
        t,
        r,
        m_cap,
        skip_rn,
        0 AS is_trip,
        CASE WHEN m_cap IS NULL THEN 1 ELSE 0 END AS is_inf,
        m_cap AS key_t,
        NULL AS val
      FROM rider_lo
    )
  )
  WHERE is_trip = 0
),
cand_rns(day, rid, t, r, rn, hi_rn) AS (
  SELECT day, rid, t, r, lo_rn, hi_rn
  FROM rider_bounds
  WHERE lo_rn <= hi_rn
  UNION ALL
  SELECT day, rid, t, r, rn + 1, hi_rn
  FROM cand_rns
  WHERE rn < hi_rn
),
matched AS (
  SELECT
    c.rid,
    tr.trip,
    CASE
      WHEN tr.dest_arr - c.t < 1800 THEN tr.dest_arr - c.t
      ELSE 1800
    END AS dur
  FROM cand_rns c
  JOIN trips tr
    ON tr.day = c.day
   AND tr.rn = c.rn
  WHERE tr.d_hi >= c.r
),
matched_agg AS (
  SELECT
    rid,
    n_first,
    ids,
    min_dur,
    max_dur
  FROM (
    SELECT
      rid,
      ROW_NUMBER() OVER (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
      ) AS seq_in_rider,
      COUNT(*) OVER (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
      ) AS n_first,
      GROUP_CONCAT(trip, '|') OVER (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
      ) AS ids,
      MIN(dur) OVER (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
      ) AS min_dur,
      MAX(dur) OVER (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
      ) AS max_dur
    FROM matched
  )
  WHERE seq_in_rider = 1
)
SELECT
  ri.day,
  ri.line,
  ri.feeder,
  ri.t,
  COALESCE(ma.n_first, 0) AS n_first,
  COALESCE(ma.ids, '') AS ids,
  CASE WHEN rb.m_cap IS NULL THEN 1 ELSE 0 END AS may_miss,
  COALESCE(ma.min_dur, 1800) AS lo_s,
  CASE
    WHEN rb.m_cap IS NULL THEN 1800
    ELSE ma.max_dur
  END AS hi_s
FROM riders_id ri
JOIN rider_bounds rb
  ON rb.rid = ri.rid
LEFT JOIN matched_agg ma
  ON ma.rid = ri.rid;