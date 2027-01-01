WITH
red_pivoted AS (
    SELECT
        day,
        trip,
        MAX(CASE WHEN stop = '70075' THEN seq END) AS seq1,
        MAX(CASE WHEN stop = '70075' THEN arr END) AS arr1,
        MAX(CASE WHEN stop = '70077' THEN seq END) AS seq2,
        MAX(CASE WHEN stop = '70077' THEN arr END) AS arr2,
        MAX(CASE WHEN stop = '70077' THEN movement END) AS mov2,
        MAX(CASE WHEN stop = '70079' THEN seq END) AS seq3,
        MAX(CASE WHEN stop = '70079' THEN arr END) AS arr3
    FROM red
    WHERE stop IN ('70075', '70077', '70079')
      AND trip IS NOT NULL
    GROUP BY day, trip
),
trains AS (
    SELECT
        day,
        trip,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr1 END AS dep_lo,
        CASE WHEN mov2 BETWEEN arr1 AND arr2 THEN mov2 ELSE arr2 END AS dep_hi,
        arr3 AS dest_arr
    FROM red_pivoted
    WHERE seq2 = seq1 + 10
      AND seq3 = seq2 + 10
      AND arr1 < arr2
      AND arr2 < arr3
),
day_span AS (
    SELECT
        day,
        MAX(dep_hi - dep_lo) AS max_span
    FROM trains
    GROUP BY day
),
events AS (
    SELECT
        rid,
        day,
        line,
        feeder,
        t,
        ready,
        kind,
        MIN(dep_hi) OVER (
            PARTITION BY day
            ORDER BY evt_time DESC, kind DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS m_hi
    FROM (
        SELECT
            ROW_NUMBER() OVER () AS rid,
            day,
            line,
            feeder,
            t,
            t + 133 AS ready,
            t + 133 AS evt_time,
            0 AS kind,
            NULL AS dep_hi
        FROM riders
        UNION ALL
        SELECT
            NULL AS rid,
            day,
            NULL AS line,
            NULL AS feeder,
            NULL AS t,
            NULL AS ready,
            dep_lo AS evt_time,
            1 AS kind,
            dep_hi
        FROM trains
    )
),
rider_bounds AS (
    SELECT
        e.rid,
        e.day,
        e.line,
        e.feeder,
        e.t,
        e.ready,
        CASE WHEN e.m_hi IS NULL THEN 1 ELSE 0 END AS may_miss,
        e.ready - ds.max_span AS lo_bound,
        COALESCE(e.m_hi, e.ready - 1) AS hi_bound
    FROM events e
    LEFT JOIN day_span ds
      ON ds.day = e.day
    WHERE e.kind = 0
),
matches AS (
    SELECT
        rb.rid,
        tr.trip,
        MIN(1800, tr.dest_arr - rb.t) AS dur
    FROM rider_bounds rb
    JOIN trains tr
      ON tr.day = rb.day
     AND tr.dep_lo >= rb.lo_bound
     AND tr.dep_lo <= rb.hi_bound
     AND tr.dep_hi >= rb.ready
),
ranked_matches AS (
    SELECT
        rid,
        GROUP_CONCAT(trip, '|') OVER w_run AS ids,
        COUNT(*) OVER w_run AS n_first,
        MIN(dur) OVER w_run AS min_dur,
        MAX(dur) OVER w_run AS max_dur,
        LEAD(trip) OVER w_ord AS next_trip
    FROM matches
    WINDOW
        w_ord AS (PARTITION BY rid ORDER BY trip COLLATE BINARY),
        w_run AS (PARTITION BY rid ORDER BY trip COLLATE BINARY ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
),
agg_matches AS (
    SELECT
        rid,
        ids,
        n_first,
        min_dur,
        max_dur
    FROM ranked_matches
    WHERE next_trip IS NULL
)
SELECT
    rb.day,
    rb.line,
    rb.feeder,
    rb.t,
    COALESCE(am.n_first, 0) AS n_first,
    COALESCE(am.ids, '') AS ids,
    rb.may_miss,
    COALESCE(am.min_dur, 1800) AS lo_s,
    CASE
        WHEN rb.may_miss = 1 THEN 1800
        ELSE am.max_dur
    END AS hi_s
FROM rider_bounds rb
LEFT JOIN agg_matches am
  ON am.rid = rb.rid;