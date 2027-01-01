WITH req AS (
    SELECT
        sid,
        day,
        CAST(ROUND(minor_m * 1000.0) AS INTEGER) AS minor_mm
    FROM requested
),
parsed AS (
    SELECT
        sid,
        day,
        hhmm,
        slot,
        is_blank,
        CASE WHEN is_blank = 0 AND is_verified = 0 THEN 1 ELSE 0 END AS is_unverified,
        is_verified,
        CASE WHEN is_verified = 1 AND has_flag = 1 THEN 1 ELSE 0 END AS is_flagged,
        val_mm,
        CASE WHEN val_mm >= minor_mm THEN hhmm END AS reach_hhmm
    FROM (
        SELECT
            r.sid,
            r.day,
            r.minor_mm,
            substr(o.stamp, 12, 5) AS hhmm,
            CAST(substr(o.stamp, 12, 2) AS INTEGER) * 10
                + CAST(substr(o.stamp, 15, 2) AS INTEGER) / 6 AS slot,
            CASE WHEN o.reading IS NULL OR trim(o.reading) IN ('', '-') THEN 1 ELSE 0 END AS is_blank,
            CASE WHEN o.reading IS NOT NULL AND trim(o.reading) NOT IN ('', '-') AND trim(o.quality) IS 'v' THEN 1 ELSE 0 END AS is_verified,
            CASE WHEN trim(o.flag_i) IS NOT '0'
                      OR trim(o.flag_f) IS NOT '0'
                      OR trim(o.flag_r) IS NOT '0'
                      OR trim(o.flag_l) IS NOT '0'
                 THEN 1 ELSE 0 END AS has_flag,
            CASE WHEN o.reading IS NOT NULL AND trim(o.reading) NOT IN ('', '-') AND trim(o.quality) IS 'v'
                 THEN CAST(ROUND(CAST(trim(o.reading) AS REAL) * 1000.0) AS INTEGER)
            END AS val_mm
        FROM req r
        JOIN obs o
          ON o.sid = r.sid AND o.day = r.day
    ) AS raw_parsed
),
daily_stats AS (
    SELECT
        sid,
        day,
        COUNT(*) AS n_present,
        SUM(is_blank) AS n_blank,
        SUM(is_unverified) AS n_unverified,
        SUM(is_verified) AS n_verified,
        SUM(is_flagged) AS n_flagged,
        MAX(val_mm) AS max_val_mm,
        MIN(val_mm) AS min_val_mm,
        MIN(reach_hhmm) AS first_seen
    FROM parsed
    GROUP BY sid, day
),
verified_seq AS (
    SELECT
        p.sid,
        p.day,
        p.slot,
        LAG(p.slot, 1, -1) OVER (PARTITION BY p.sid, p.day ORDER BY p.slot) AS prev_slot,
        LEAD(p.slot, 1, 240) OVER (PARTITION BY p.sid, p.day ORDER BY p.slot) AS next_slot
    FROM parsed p
    JOIN daily_stats d
      ON d.sid = p.sid AND d.day = p.day
    WHERE p.is_verified = 1
      AND d.n_verified < 240
),
gap_stats AS (
    SELECT
        sid,
        day,
        MAX(CASE WHEN g1 >= g2 THEN g1 ELSE g2 END) AS max_gap_score
    FROM (
        SELECT
            sid,
            day,
            CASE WHEN slot - prev_slot - 1 > 0
                 THEN (slot - prev_slot - 1) * 1000 + (999 - (prev_slot + 1))
                 ELSE 0 END AS g1,
            CASE WHEN next_slot = 240 AND 239 - slot > 0
                 THEN (239 - slot) * 1000 + (999 - (slot + 1))
                 ELSE 0 END AS g2
        FROM verified_seq
    ) AS gap_candidates
    GROUP BY sid, day
),
peak_rows AS (
    SELECT
        p.sid,
        p.day,
        p.slot,
        p.hhmm
    FROM parsed p
    JOIN daily_stats d
      ON d.sid = p.sid AND d.day = p.day
    WHERE d.n_verified = 240
      AND p.is_verified = 1
      AND p.val_mm = d.max_val_mm
),
peak_times_cte AS (
    SELECT
        sid,
        day,
        peak_times
    FROM (
        SELECT
            sid,
            day,
            group_concat(hhmm, '|') OVER (
                PARTITION BY sid, day
                ORDER BY slot
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS peak_times,
            LEAD(slot) OVER (
                PARTITION BY sid, day
                ORDER BY slot
            ) AS next_slot
        FROM peak_rows
    ) AS peak_win
    WHERE next_slot IS NULL
)
SELECT
    r.sid,
    r.day,
    240 - COALESCE(d.n_present, 0) AS n_absent,
    COALESCE(d.n_blank, 0) AS n_blank,
    COALESCE(d.n_unverified, 0) AS n_unverified,
    COALESCE(d.n_verified, 0) AS n_verified,
    COALESCE(d.n_flagged, 0) AS n_flagged,
    CASE WHEN d.n_verified = 240 THEN d.max_val_mm ELSE NULL END AS peak_mm,
    CASE WHEN d.n_verified = 240 THEN d.min_val_mm ELSE NULL END AS trough_mm,
    CASE WHEN d.n_verified = 240 THEN pt.peak_times ELSE NULL END AS peak_times,
    CASE
        WHEN d.first_seen IS NOT NULL THEN 'yes'
        WHEN d.n_verified = 240 THEN 'no'
        ELSE 'unknown'
    END AS reach,
    d.first_seen,
    CASE
        WHEN COALESCE(d.n_verified, 0) = 240 THEN 0
        WHEN COALESCE(d.n_verified, 0) = 0 THEN 240
        ELSE g.max_gap_score / 1000
    END AS longest_gap,
    CASE
        WHEN COALESCE(d.n_verified, 0) = 240 THEN NULL
        WHEN COALESCE(d.n_verified, 0) = 0 THEN '00:00'
        ELSE printf(
            '%02d:%02d',
            (999 - (g.max_gap_score % 1000)) / 10,
            ((999 - (g.max_gap_score % 1000)) % 10) * 6
        )
    END AS gap_start
FROM req r
LEFT JOIN daily_stats d
  ON d.sid = r.sid AND d.day = r.day
LEFT JOIN gap_stats g
  ON g.sid = r.sid AND g.day = r.day
LEFT JOIN peak_times_cte pt
  ON pt.sid = r.sid AND pt.day = r.day;