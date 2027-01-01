WITH RECURSIVE
trains AS MATERIALIZED (
  SELECT
    day,
    trip,
    CASE
      WHEN mov2 IS NOT NULL AND mov2 >= arr1 AND mov2 <= arr2 THEN mov2
      ELSE arr1
    END AS d_lo,
    CASE
      WHEN mov2 IS NOT NULL AND mov2 >= arr1 AND mov2 <= arr2 THEN mov2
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
      AND day IS NOT NULL
      AND trip IS NOT NULL
    GROUP BY day, trip
  )
  WHERE seq2 = seq1 + 10
    AND seq3 = seq2 + 10
    AND arr1 < arr2
    AND arr2 < arr3
),
riders_rn AS (
  SELECT
    day,
    line,
    feeder,
    t,
    t + 133 AS ready,
    ROW_NUMBER() OVER (
      PARTITION BY day
      ORDER BY t ASC, line COLLATE BINARY ASC, feeder COLLATE BINARY ASC
    ) AS rn
  FROM riders
),
riders_cutoff AS MATERIALIZED (
  SELECT
    day,
    line,
    feeder,
    t,
    ready,
    rn,
    CASE WHEN cutoff IS NULL THEN 1 ELSE 0 END AS may_miss,
    COALESCE(cutoff, 9223372036854775807) AS cutoff_eff
  FROM (
    SELECT
      day,
      line,
      feeder,
      t,
      ready,
      rn,
      kind,
      MIN(val) OVER (
        PARTITION BY day
        ORDER BY pos DESC, kind DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS cutoff
    FROM (
      SELECT
        day,
        d_lo AS pos,
        1 AS kind,
        d_hi AS val,
        NULL AS line,
        NULL AS feeder,
        NULL AS t,
        NULL AS ready,
        NULL AS rn
      FROM trains
      UNION ALL
      SELECT
        day,
        ready AS pos,
        0 AS kind,
        NULL AS val,
        line,
        feeder,
        t,
        ready,
        rn
      FROM riders_rn
    )
  )
  WHERE kind = 0
),
train_lo AS (
  SELECT day, trip, d_hi, dest_arr, rn_lo
  FROM (
    SELECT
      day,
      trip,
      d_hi,
      dest_arr,
      kind,
      MIN(rn) OVER (
        PARTITION BY day
        ORDER BY ord_val DESC, kind DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS rn_lo
    FROM (
      SELECT
        day,
        cutoff_eff AS ord_val,
        1 AS kind,
        rn,
        NULL AS trip,
        NULL AS d_hi,
        NULL AS dest_arr
      FROM riders_cutoff
      UNION ALL
      SELECT
        day,
        d_lo AS ord_val,
        0 AS kind,
        NULL AS rn,
        trip,
        d_hi,
        dest_arr
      FROM trains
    )
  )
  WHERE kind = 0
    AND rn_lo IS NOT NULL
),
train_bounds AS (
  SELECT day, trip, dest_arr, rn_lo, rn_hi
  FROM (
    SELECT
      day,
      trip,
      dest_arr,
      rn_lo,
      kind,
      MAX(rn) OVER (
        PARTITION BY day
        ORDER BY ord_val ASC, kind ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
      ) AS rn_hi
    FROM (
      SELECT
        day,
        ready AS ord_val,
        0 AS kind,
        rn,
        NULL AS trip,
        NULL AS dest_arr,
        NULL AS rn_lo
      FROM riders_cutoff
      UNION ALL
      SELECT
        day,
        d_hi AS ord_val,
        1 AS kind,
        NULL AS rn,
        trip,
        dest_arr,
        rn_lo
      FROM train_lo
    )
  )
  WHERE kind = 1
    AND rn_hi IS NOT NULL
    AND rn_lo <= rn_hi
),
pairs(day, trip, dest_arr, rn, rn_hi) AS (
  SELECT day, trip, dest_arr, rn_lo, rn_hi
  FROM train_bounds
  UNION ALL
  SELECT day, trip, dest_arr, rn + 1, rn_hi
  FROM pairs
  WHERE rn < rn_hi
),
agg_raw AS (
  SELECT
    p.day,
    p.rn,
    COUNT(*) OVER (
      PARTITION BY p.day, p.rn
      ORDER BY p.trip COLLATE BINARY ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS n_first,
    GROUP_CONCAT(p.trip, '|') OVER (
      PARTITION BY p.day, p.rn
      ORDER BY p.trip COLLATE BINARY ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS ids,
    MIN(CASE WHEN p.dest_arr - r.t < 1800 THEN p.dest_arr - r.t ELSE 1800 END) OVER (
      PARTITION BY p.day, p.rn
      ORDER BY p.trip COLLATE BINARY ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS min_dur,
    MAX(CASE WHEN p.dest_arr - r.t < 1800 THEN p.dest_arr - r.t ELSE 1800 END) OVER (
      PARTITION BY p.day, p.rn
      ORDER BY p.trip COLLATE BINARY ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS max_dur,
    LEAD(1) OVER (
      PARTITION BY p.day, p.rn
      ORDER BY p.trip COLLATE BINARY ASC
    ) AS has_next
  FROM pairs p
  JOIN riders_cutoff r
    ON r.day = p.day
   AND r.rn = p.rn
),
agg AS (
  SELECT day, rn, n_first, ids, min_dur, max_dur
  FROM agg_raw
  WHERE has_next IS NULL
)
SELECT
  r.day,
  r.line,
  r.feeder,
  r.t,
  COALESCE(a.n_first, 0) AS n_first,
  COALESCE(a.ids, '') AS ids,
  r.may_miss,
  COALESCE(a.min_dur, 1800) AS lo_s,
  CASE WHEN r.may_miss = 1 THEN 1800 ELSE a.max_dur END AS hi_s
FROM riders_cutoff r
LEFT JOIN agg a
  ON a.day = r.day
 AND a.rn = r.rn;