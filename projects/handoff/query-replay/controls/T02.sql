WITH trains AS MATERIALIZED (
    SELECT
        day,
        trip,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr1 END AS lo_dep,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr2 END AS hi_dep,
        arr3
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
        HAVING seq2 = seq1 + 10
           AND seq3 = seq2 + 10
           AND arr1 < arr2
           AND arr2 < arr3
    )
),
day_span AS (
    SELECT
        day,
        MAX(hi_dep - lo_dep) AS max_span
    FROM trains
    GROUP BY day
),
rider_times AS (
    SELECT DISTINCT day, t
    FROM riders
),
timeline AS (
    SELECT day, lo_dep AS k, 1 AS kind, NULL AS t, hi_dep
    FROM trains
    UNION ALL
    SELECT day, t + 132 AS k, 0 AS kind, t, NULL AS hi_dep
    FROM rider_times
),
timeline_min AS (
    SELECT
        day,
        kind,
        t,
        k AS r,
        MIN(hi_dep) OVER (
            PARTITION BY day
            ORDER BY k DESC, kind DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS m_val
    FROM timeline
),
rider_bounds AS MATERIALIZED (
    SELECT
        tm.day,
        tm.t,
        tm.r,
        CASE WHEN tm.m_val IS NULL THEN 1 ELSE 0 END AS may_miss,
        tm.r - ds.max_span AS lo_bound,
        COALESCE(tm.m_val, tm.r - 1) AS hi_bound
    FROM timeline_min AS tm
    LEFT JOIN day_span AS ds
      ON ds.day = tm.day
    WHERE tm.kind = 0
),
matches AS (
    SELECT
        rb.day,
        rb.t,
        tr.trip,
        tr.arr3
    FROM rider_bounds AS rb
    CROSS JOIN trains AS tr
    WHERE tr.day = rb.day
      AND tr.lo_dep >= rb.lo_bound
      AND tr.lo_dep <= rb.hi_bound
      AND tr.hi_dep >= rb.r
),
matches_win AS (
    SELECT
        day,
        t,
        ROW_NUMBER() OVER (
            PARTITION BY day, t
            ORDER BY trip COLLATE BINARY ASC
        ) AS rn,
        COUNT(*) OVER (
            PARTITION BY day, t
            ORDER BY trip COLLATE BINARY ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS n_first,
        GROUP_CONCAT(trip, '|') OVER (
            PARTITION BY day, t
            ORDER BY trip COLLATE BINARY ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS ids,
        MIN(arr3) OVER (
            PARTITION BY day, t
            ORDER BY trip COLLATE BINARY ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS min_arr3,
        MAX(arr3) OVER (
            PARTITION BY day, t
            ORDER BY trip COLLATE BINARY ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) AS max_arr3
    FROM matches
),
agg_matches AS (
    SELECT
        day,
        t,
        n_first,
        ids,
        min_arr3,
        max_arr3
    FROM matches_win
    WHERE rn = 1
)
SELECT
    r.day,
    r.line,
    r.feeder,
    r.t,
    COALESCE(am.n_first, 0) AS n_first,
    COALESCE(am.ids, '') AS ids,
    rb.may_miss,
    CASE
        WHEN am.min_arr3 - r.t < 1800 THEN am.min_arr3 - r.t
        ELSE 1800
    END AS lo_s,
    CASE
        WHEN rb.may_miss = 1 THEN 1800
        WHEN am.max_arr3 - r.t < 1800 THEN am.max_arr3 - r.t
        ELSE 1800
    END AS hi_s
FROM riders AS r
JOIN rider_bounds AS rb
  ON rb.day = r.day AND rb.t = r.t
LEFT JOIN agg_matches AS am
  ON am.day = r.day AND am.t = r.t;