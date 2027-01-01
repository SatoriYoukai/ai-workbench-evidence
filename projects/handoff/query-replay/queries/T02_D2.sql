WITH
r_in AS (
    SELECT
        ROW_NUMBER() OVER () AS rid,
        day,
        line,
        feeder,
        t,
        t + 133 AS ready_t
    FROM riders
),
trains_raw AS (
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
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr1 END AS dep_lo,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr2 END AS dep_hi,
        arr3 AS dest_arr
    FROM trains_raw
    WHERE seq2 = seq1 + 10
      AND seq3 = seq2 + 10
      AND arr1 < arr2
      AND arr2 < arr3
),
events AS (
    SELECT
        rid,
        day,
        line,
        feeder,
        t,
        ready_t AS ts,
        0 AS kind,
        NULL AS val
    FROM r_in
    UNION ALL
    SELECT
        NULL AS rid,
        day,
        NULL AS line,
        NULL AS feeder,
        NULL AS t,
        dep_lo AS ts,
        1 AS kind,
        dep_hi AS val
    FROM trains
),
riders_m AS MATERIALIZED (
    SELECT
        rid,
        day,
        line,
        feeder,
        t,
        ts AS ready_t,
        m_val,
        CASE WHEN m_val IS NULL THEN 1 ELSE 0 END AS may_miss
    FROM (
        SELECT
            rid,
            day,
            line,
            feeder,
            t,
            ts,
            kind,
            MIN(val) OVER (
                PARTITION BY day
                ORDER BY ts DESC, kind DESC
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS m_val
        FROM events
    )
    WHERE kind = 0
),
matches AS (
    SELECT
        r.rid,
        tr.trip,
        CASE
            WHEN tr.dest_arr - r.t < 1800 THEN tr.dest_arr - r.t
            ELSE 1800
        END AS dur
    FROM riders_m AS r
    CROSS JOIN trains AS tr
    WHERE r.m_val IS NOT NULL
      AND tr.day = r.day
      AND tr.dep_lo >= r.ready_t
      AND tr.dep_lo <= r.m_val
    UNION ALL
    SELECT
        r.rid,
        tr.trip,
        CASE
            WHEN tr.dest_arr - r.t < 1800 THEN tr.dest_arr - r.t
            ELSE 1800
        END AS dur
    FROM trains AS tr
    CROSS JOIN riders_m AS r
    WHERE tr.dep_lo < tr.dep_hi
      AND r.day = tr.day
      AND r.ready_t > tr.dep_lo
      AND r.ready_t <= tr.dep_hi
),
match_win AS (
    SELECT
        rid,
        COUNT(*) OVER w AS n_first,
        GROUP_CONCAT(trip, '|') OVER w AS ids,
        MIN(dur) OVER w AS min_dur,
        MAX(dur) OVER w AS max_dur,
        LEAD(1) OVER (PARTITION BY rid ORDER BY trip COLLATE BINARY ASC) AS has_next
    FROM matches
    WINDOW w AS (
        PARTITION BY rid
        ORDER BY trip COLLATE BINARY ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
),
match_agg AS (
    SELECT
        rid,
        n_first,
        ids,
        min_dur,
        max_dur
    FROM match_win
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
    CASE
        WHEN r.may_miss = 1 THEN 1800
        ELSE COALESCE(a.max_dur, 1800)
    END AS hi_s
FROM riders_m AS r
LEFT JOIN match_agg AS a
  ON a.rid = r.rid;