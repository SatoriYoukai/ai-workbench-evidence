WITH RECURSIVE
red_pivoted AS (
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
),
trains AS MATERIALIZED (
    SELECT
        day,
        trip,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr1 END AS lo_dep,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr2 END AS hi_dep,
        arr3
    FROM red_pivoted
    WHERE seq2 = seq1 + 10
      AND seq3 = seq2 + 10
      AND arr1 < arr2
      AND arr2 < arr3
),
rider_indexed AS (
    SELECT
        day,
        t,
        t + 133 AS r,
        ROW_NUMBER() OVER (PARTITION BY day ORDER BY t ASC) AS r_idx
    FROM (
        SELECT DISTINCT day, t
        FROM riders
    )
),
timeline_h AS (
    SELECT
        day,
        kind,
        t,
        r_idx,
        k AS r,
        MIN(hi_dep) OVER (
            PARTITION BY day
            ORDER BY k DESC, kind DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS h_val
    FROM (
        SELECT day, lo_dep AS k, 1 AS kind, NULL AS t, NULL AS r_idx, hi_dep
        FROM trains
        UNION ALL
        SELECT day, r AS k, 0 AS kind, t, r_idx, NULL AS hi_dep
        FROM rider_indexed
    )
),
rider_info AS MATERIALIZED (
    SELECT
        day,
        t,
        r_idx,
        r,
        h_val,
        CASE WHEN h_val IS NULL THEN 1 ELSE 0 END AS may_miss
    FROM timeline_h
    WHERE kind = 0
),
train_starts AS (
    SELECT
        day,
        trip,
        arr3,
        i_start
    FROM (
        SELECT
            day,
            kind,
            trip,
            arr3,
            MIN(r_idx) OVER (
                PARTITION BY day
                ORDER BY is_inf DESC, k DESC, kind ASC
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS i_start
        FROM (
            SELECT
                day,
                CASE WHEN h_val IS NULL THEN 1 ELSE 0 END AS is_inf,
                COALESCE(h_val, 0) AS k,
                0 AS kind,
                r_idx,
                NULL AS trip,
                NULL AS arr3
            FROM rider_info
            UNION ALL
            SELECT
                day,
                0 AS is_inf,
                lo_dep AS k,
                1 AS kind,
                NULL AS r_idx,
                trip,
                arr3
            FROM trains
        )
    )
    WHERE kind = 1
),
train_ends AS (
    SELECT
        day,
        trip,
        i_end
    FROM (
        SELECT
            day,
            kind,
            trip,
            MAX(r_idx) OVER (
                PARTITION BY day
                ORDER BY k ASC, kind ASC
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS i_end
        FROM (
            SELECT
                day,
                r AS k,
                0 AS kind,
                r_idx,
                NULL AS trip
            FROM rider_info
            UNION ALL
            SELECT
                day,
                hi_dep AS k,
                1 AS kind,
                NULL AS r_idx,
                trip
            FROM trains
        )
    )
    WHERE kind = 1
),
train_matches(day, r_idx, i_end, trip, arr3) AS (
    SELECT
        ts.day,
        ts.i_start,
        te.i_end,
        ts.trip,
        ts.arr3
    FROM train_starts AS ts
    JOIN train_ends AS te
      ON te.day = ts.day AND te.trip = ts.trip
    WHERE ts.i_start <= te.i_end
    UNION ALL
    SELECT
        day,
        r_idx + 1,
        i_end,
        trip,
        arr3
    FROM train_matches
    WHERE r_idx < i_end
),
matches_win AS (
    SELECT
        day,
        r_idx,
        COUNT(*) OVER w_run AS n_first,
        GROUP_CONCAT(trip, '|') OVER w_run AS ids,
        MIN(arr3) OVER w_run AS min_arr3,
        MAX(arr3) OVER w_run AS max_arr3,
        LEAD(1) OVER w_ord AS next_flag
    FROM train_matches
    WINDOW
        w_ord AS (PARTITION BY day, r_idx ORDER BY trip COLLATE BINARY ASC),
        w_run AS (
            PARTITION BY day, r_idx
            ORDER BY trip COLLATE BINARY ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )
),
agg_matches AS (
    SELECT
        day,
        r_idx,
        n_first,
        ids,
        min_arr3,
        max_arr3
    FROM matches_win
    WHERE next_flag IS NULL
)
SELECT
    r.day,
    r.line,
    r.feeder,
    r.t,
    COALESCE(am.n_first, 0) AS n_first,
    COALESCE(am.ids, '') AS ids,
    ri.may_miss,
    CASE
        WHEN am.min_arr3 IS NULL THEN 1800
        WHEN am.min_arr3 - r.t < 1800 THEN am.min_arr3 - r.t
        ELSE 1800
    END AS lo_s,
    CASE
        WHEN ri.may_miss = 1 THEN 1800
        WHEN am.max_arr3 - r.t < 1800 THEN am.max_arr3 - r.t
        ELSE 1800
    END AS hi_s
FROM riders AS r
JOIN rider_info AS ri
  ON ri.day = r.day AND ri.t = r.t
LEFT JOIN agg_matches AS am
  ON am.day = ri.day AND am.r_idx = ri.r_idx;