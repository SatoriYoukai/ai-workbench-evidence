WITH RECURSIVE
req AS (
  SELECT
    sid,
    day,
    CAST(ROUND(minor_m * 1000.0) AS INTEGER) AS thresh_mm
  FROM requested
),
obs_classified AS MATERIALIZED (
  SELECT
    r.sid,
    r.day,
    r.thresh_mm,
    substr(trim(o.stamp), 12, 5) AS hhmm,
    CAST(substr(trim(o.stamp), 12, 2) AS INTEGER) * 10
      + CAST(substr(trim(o.stamp), 15, 2) AS INTEGER) / 6 AS slot,
    CASE
      WHEN o.reading IS NULL OR trim(o.reading) IN ('', '-') THEN 1
      ELSE 0
    END AS is_blank,
    CASE
      WHEN NOT (o.reading IS NULL OR trim(o.reading) IN ('', '-'))
           AND trim(o.quality) IS 'v' THEN 1
      ELSE 0
    END AS is_verified,
    CASE
      WHEN NOT (o.reading IS NULL OR trim(o.reading) IN ('', '-'))
           AND trim(o.quality) IS NOT 'v' THEN 1
      ELSE 0
    END AS is_unverified,
    CASE
      WHEN NOT (o.reading IS NULL OR trim(o.reading) IN ('', '-'))
           AND trim(o.quality) IS 'v'
           AND (
             trim(o.flag_i) IS NOT '0'
             OR trim(o.flag_f) IS NOT '0'
             OR trim(o.flag_r) IS NOT '0'
             OR trim(o.flag_l) IS NOT '0'
           ) THEN 1
      ELSE 0
    END AS is_flagged,
    CASE
      WHEN NOT (o.reading IS NULL OR trim(o.reading) IN ('', '-'))
           AND trim(o.quality) IS 'v'
      THEN CAST(ROUND(CAST(trim(o.reading) AS REAL) * 1000.0) AS INTEGER)
      ELSE NULL
    END AS val_mm
  FROM req r
  JOIN obs o
    ON o.sid = r.sid AND o.day = r.day
),
day_counts AS (
  SELECT
    sid,
    day,
    COUNT(*) AS n_returned,
    SUM(is_blank) AS n_blank,
    SUM(is_unverified) AS n_unverified,
    SUM(is_verified) AS n_verified,
    SUM(is_flagged) AS n_flagged
  FROM obs_classified
  GROUP BY sid, day
),
verified_with_gaps AS (
  SELECT
    sid,
    day,
    thresh_mm,
    hhmm,
    slot,
    val_mm,
    slot - COALESCE(LAG(slot) OVER (PARTITION BY sid, day ORDER BY slot), -1) - 1 AS gap_before
  FROM obs_classified
  WHERE is_verified = 1
),
verified_agg AS MATERIALIZED (
  SELECT
    sid,
    day,
    COUNT(*) AS n_verified,
    MAX(val_mm) AS peak_mm,
    MIN(val_mm) AS trough_mm,
    MIN(CASE WHEN val_mm >= thresh_mm THEN hhmm END) AS first_seen,
    MAX(
      CASE
        WHEN gap_before > 0 THEN gap_before * 1000 + (999 - (slot - gap_before))
        ELSE 0
      END
    ) AS best_pre_score,
    CASE
      WHEN 239 - MAX(slot) > 0 THEN (239 - MAX(slot)) * 1000 + (999 - (MAX(slot) + 1))
      ELSE 0
    END AS trail_score
  FROM verified_with_gaps
  GROUP BY sid, day
),
verified_stats AS (
  SELECT
    sid,
    day,
    n_verified,
    peak_mm,
    trough_mm,
    first_seen,
    CASE
      WHEN best_pre_score >= trail_score THEN best_pre_score
      ELSE trail_score
    END AS best_score
  FROM verified_agg
),
peak_rows AS MATERIALIZED (
  SELECT
    o.sid,
    o.day,
    o.hhmm,
    ROW_NUMBER() OVER (PARTITION BY o.sid, o.day ORDER BY o.slot) AS rn,
    COUNT(*) OVER (PARTITION BY o.sid, o.day) AS cnt
  FROM obs_classified o
  JOIN verified_agg va
    ON va.sid = o.sid AND va.day = o.day
  WHERE va.n_verified = 240
    AND o.is_verified = 1
    AND o.val_mm = va.peak_mm
),
peak_concat(sid, day, rn, cnt, peak_times) AS (
  SELECT sid, day, rn, cnt, hhmm
  FROM peak_rows
  WHERE rn = 1
  UNION ALL
  SELECT p.sid, p.day, p.rn, p.cnt, c.peak_times || '|' || p.hhmm
  FROM peak_concat c
  JOIN peak_rows p
    ON p.sid = c.sid AND p.day = c.day AND p.rn = c.rn + 1
),
peak_final AS (
  SELECT sid, day, peak_times
  FROM peak_concat
  WHERE rn = cnt
)
SELECT
  r.sid,
  r.day,
  240 - COALESCE(dc.n_returned, 0) AS n_absent,
  COALESCE(dc.n_blank, 0) AS n_blank,
  COALESCE(dc.n_unverified, 0) AS n_unverified,
  COALESCE(dc.n_verified, 0) AS n_verified,
  COALESCE(dc.n_flagged, 0) AS n_flagged,
  CASE WHEN COALESCE(dc.n_verified, 0) = 240 THEN vs.peak_mm ELSE NULL END AS peak_mm,
  CASE WHEN COALESCE(dc.n_verified, 0) = 240 THEN vs.trough_mm ELSE NULL END AS trough_mm,
  CASE WHEN COALESCE(dc.n_verified, 0) = 240 THEN pf.peak_times ELSE NULL END AS peak_times,
  CASE
    WHEN vs.first_seen IS NOT NULL THEN 'yes'
    WHEN COALESCE(dc.n_verified, 0) = 240 THEN 'no'
    ELSE 'unknown'
  END AS reach,
  vs.first_seen AS first_seen,
  CASE
    WHEN COALESCE(dc.n_verified, 0) = 0 THEN 240
    WHEN vs.best_score = 0 THEN 0
    ELSE vs.best_score / 1000
  END AS longest_gap,
  CASE
    WHEN COALESCE(dc.n_verified, 0) = 0 THEN '00:00'
    WHEN vs.best_score = 0 THEN NULL
    ELSE printf(
      '%02d:%02d',
      (999 - (vs.best_score % 1000)) / 10,
      ((999 - (vs.best_score % 1000)) % 10) * 6
    )
  END AS gap_start
FROM req r
LEFT JOIN day_counts dc
  ON dc.sid = r.sid AND dc.day = r.day
LEFT JOIN verified_stats vs
  ON vs.sid = r.sid AND vs.day = r.day
LEFT JOIN peak_final pf
  ON pf.sid = r.sid AND pf.day = r.day;