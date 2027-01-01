WITH req AS (
  SELECT
    sid,
    day,
    CAST(ROUND(minor_m * 1000.0) AS INTEGER) AS thresh_mm
  FROM requested
),
cleaned AS (
  SELECT
    r.sid,
    r.day,
    r.thresh_mm,
    CAST(substr(TRIM(o.stamp), 12, 2) AS INTEGER) * 10
      + CAST(substr(TRIM(o.stamp), 15, 2) AS INTEGER) / 6 AS slot,
    substr(TRIM(o.stamp), 12, 5) AS hhmm,
    COALESCE(TRIM(o.reading), '') AS reading_t,
    COALESCE(TRIM(o.quality), '') AS quality_t,
    COALESCE(TRIM(o.flag_i), '') AS flag_i_t,
    COALESCE(TRIM(o.flag_f), '') AS flag_f_t,
    COALESCE(TRIM(o.flag_r), '') AS flag_r_t,
    COALESCE(TRIM(o.flag_l), '') AS flag_l_t
  FROM req r
  JOIN obs o
    ON o.sid = r.sid AND o.day = r.day
),
parsed AS MATERIALIZED (
  SELECT
    sid,
    day,
    thresh_mm,
    slot,
    hhmm,
    CASE WHEN reading_t IN ('', '-') THEN 1 ELSE 0 END AS is_blank,
    CASE WHEN reading_t NOT IN ('', '-') AND quality_t != 'v' THEN 1 ELSE 0 END AS is_unverified,
    CASE WHEN reading_t NOT IN ('', '-') AND quality_t = 'v' THEN 1 ELSE 0 END AS is_verified,
    CASE
      WHEN reading_t NOT IN ('', '-') AND quality_t = 'v'
      THEN CAST(ROUND(CAST(reading_t AS REAL) * 1000.0) AS INTEGER)
      ELSE NULL
    END AS val_mm,
    CASE
      WHEN reading_t NOT IN ('', '-') AND quality_t = 'v'
        AND (flag_i_t != '0' OR flag_f_t != '0' OR flag_r_t != '0' OR flag_l_t != '0')
      THEN 1
      ELSE 0
    END AS is_flagged
  FROM cleaned
),
obs_agg AS (
  SELECT
    sid,
    day,
    COUNT(*) AS n_present,
    SUM(is_blank) AS n_blank,
    SUM(is_unverified) AS n_unverified,
    SUM(is_verified) AS n_verified,
    SUM(is_flagged) AS n_flagged,
    MAX(val_mm) AS raw_peak_mm,
    MIN(val_mm) AS raw_trough_mm,
    MIN(CASE WHEN is_verified = 1 AND val_mm >= thresh_mm THEN hhmm END) AS first_seen
  FROM parsed
  GROUP BY sid, day
),
agg AS MATERIALIZED (
  SELECT
    r.sid,
    r.day,
    240 - COALESCE(o.n_present, 0) AS n_absent,
    COALESCE(o.n_blank, 0) AS n_blank,
    COALESCE(o.n_unverified, 0) AS n_unverified,
    COALESCE(o.n_verified, 0) AS n_verified,
    COALESCE(o.n_flagged, 0) AS n_flagged,
    o.raw_peak_mm,
    o.raw_trough_mm,
    o.first_seen
  FROM req r
  LEFT JOIN obs_agg o
    ON o.sid = r.sid AND o.day = r.day
),
peak_pts AS (
  SELECT
    p.sid,
    p.day,
    ROW_NUMBER() OVER (PARTITION BY p.sid, p.day ORDER BY p.slot) AS rn,
    GROUP_CONCAT(p.hhmm, '|') OVER (
      PARTITION BY p.sid, p.day
      ORDER BY p.slot
      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    ) AS peak_times
  FROM parsed p
  JOIN agg a
    ON a.sid = p.sid AND a.day = p.day
  WHERE a.n_verified = 240
    AND p.is_verified = 1
    AND p.val_mm = a.raw_peak_mm
),
peaks AS (
  SELECT sid, day, peak_times
  FROM peak_pts
  WHERE rn = 1
),
vslots AS (
  SELECT p.sid, p.day, p.slot
  FROM parsed p
  JOIN agg a
    ON a.sid = p.sid AND a.day = p.day
  WHERE a.n_verified < 240
    AND p.is_verified = 1
  UNION ALL
  SELECT a.sid, a.day, s.slot
  FROM agg a
  CROSS JOIN (SELECT -1 AS slot UNION ALL SELECT 240) s
  WHERE a.n_verified < 240
),
vslots_lag AS (
  SELECT
    sid,
    day,
    slot,
    LAG(slot) OVER (PARTITION BY sid, day ORDER BY slot) AS prev_slot
  FROM vslots
),
gap_ranked AS (
  SELECT
    sid,
    day,
    slot - prev_slot - 1 AS gap_len,
    prev_slot + 1 AS gap_start_slot,
    ROW_NUMBER() OVER (
      PARTITION BY sid, day
      ORDER BY (slot - prev_slot - 1) DESC, (prev_slot + 1) ASC
    ) AS rn
  FROM vslots_lag
  WHERE slot - prev_slot > 1
),
best_gap AS (
  SELECT
    sid,
    day,
    gap_len AS longest_gap,
    printf('%02d:%02d', gap_start_slot / 10, (gap_start_slot % 10) * 6) AS gap_start
  FROM gap_ranked
  WHERE rn = 1
)
SELECT
  a.sid,
  a.day,
  a.n_absent,
  a.n_blank,
  a.n_unverified,
  a.n_verified,
  a.n_flagged,
  CASE WHEN a.n_verified = 240 THEN a.raw_peak_mm ELSE NULL END AS peak_mm,
  CASE WHEN a.n_verified = 240 THEN a.raw_trough_mm ELSE NULL END AS trough_mm,
  CASE WHEN a.n_verified = 240 THEN pk.peak_times ELSE NULL END AS peak_times,
  CASE
    WHEN a.first_seen IS NOT NULL THEN 'yes'
    WHEN a.n_verified = 240 THEN 'no'
    ELSE 'unknown'
  END AS reach,
  a.first_seen,
  COALESCE(g.longest_gap, 0) AS longest_gap,
  g.gap_start
FROM agg a
LEFT JOIN peaks pk
  ON pk.sid = a.sid AND pk.day = a.day
LEFT JOIN best_gap g
  ON g.sid = a.sid AND g.day = a.day
ORDER BY a.sid, a.day;