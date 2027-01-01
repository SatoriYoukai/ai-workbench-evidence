WITH
req AS (
  SELECT
    sid,
    day,
    CAST(ROUND(minor_m * 1000.0) AS INTEGER) AS minor_mm
  FROM requested
),
classified AS (
  SELECT
    o.sid,
    o.day,
    CAST(substr(o.stamp, 12, 2) AS INTEGER) * 10
      + CAST(substr(o.stamp, 15, 2) AS INTEGER) / 6 AS slot,
    substr(o.stamp, 12, 5) AS hhmm,
    CASE
      WHEN COALESCE(o.reading, '') IN ('', '-') THEN 1
      ELSE 0
    END AS is_blank,
    CASE
      WHEN COALESCE(o.reading, '') NOT IN ('', '-') AND o.quality IS NOT 'v' THEN 1
      ELSE 0
    END AS is_unverified,
    CASE
      WHEN COALESCE(o.reading, '') NOT IN ('', '-') AND o.quality = 'v' THEN 1
      ELSE 0
    END AS is_verified,
    CASE
      WHEN COALESCE(o.reading, '') NOT IN ('', '-') AND o.quality = 'v'
       AND (
         o.flag_i IS NOT '0'
         OR o.flag_f IS NOT '0'
         OR o.flag_r IS NOT '0'
         OR o.flag_l IS NOT '0'
       )
      THEN 1
      ELSE 0
    END AS is_flagged,
    CASE
      WHEN COALESCE(o.reading, '') NOT IN ('', '-') AND o.quality = 'v'
      THEN CAST(ROUND(CAST(o.reading AS REAL) * 1000.0) AS INTEGER)
    END AS val_mm,
    r.minor_mm
  FROM obs o
  JOIN req r
    ON r.sid = o.sid AND r.day = o.day
),
win AS MATERIALIZED (
  SELECT
    sid,
    day,
    slot,
    hhmm,
    is_blank,
    is_unverified,
    is_verified,
    is_flagged,
    val_mm,
    minor_mm,
    COALESCE(
      LAG(slot) OVER (PARTITION BY sid, day, is_verified ORDER BY slot),
      -1
    ) AS prev_ver_slot,
    COUNT(*) OVER (
      PARTITION BY sid, day, is_verified
      ORDER BY slot
      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    ) AS part_cnt,
    MAX(val_mm) OVER (
      PARTITION BY sid, day, is_verified
      ORDER BY slot
      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    ) AS part_peak_mm
  FROM classified
),
daily_agg AS (
  SELECT
    sid,
    day,
    COUNT(*) AS n_present,
    SUM(is_blank) AS n_blank,
    SUM(is_unverified) AS n_unverified,
    SUM(is_verified) AS n_verified,
    SUM(is_flagged) AS n_flagged,
    MAX(val_mm) AS peak_mm,
    MIN(val_mm) AS trough_mm,
    MIN(CASE WHEN val_mm >= minor_mm THEN hhmm END) AS first_seen,
    MAX(
      CASE
        WHEN is_verified = 1
        THEN (slot - prev_ver_slot - 1) * 256 + (255 - (prev_ver_slot + 1))
      END
    ) AS best_before_score,
    MAX(CASE WHEN is_verified = 1 THEN slot END) AS max_ver_slot
  FROM win
  GROUP BY sid, day
),
peak_rows AS (
  SELECT
    sid,
    day,
    slot,
    hhmm
  FROM win
  WHERE is_verified = 1
    AND part_cnt = 240
    AND val_mm = part_peak_mm
),
peak_concat AS (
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
),
peak_agg AS (
  SELECT
    sid,
    day,
    peak_times
  FROM peak_concat
  WHERE next_slot IS NULL
),
daily_with_gap AS (
  SELECT
    r.sid,
    r.day,
    240 - COALESCE(d.n_present, 0) AS n_absent,
    COALESCE(d.n_blank, 0) AS n_blank,
    COALESCE(d.n_unverified, 0) AS n_unverified,
    COALESCE(d.n_verified, 0) AS n_verified,
    COALESCE(d.n_flagged, 0) AS n_flagged,
    d.peak_mm,
    d.trough_mm,
    d.first_seen,
    CASE
      WHEN COALESCE(d.n_verified, 0) = 0 THEN 240 * 256 + 255
      ELSE MAX(
        d.best_before_score,
        (239 - d.max_ver_slot) * 256 + (255 - (d.max_ver_slot + 1))
      )
    END AS best_gap_score
  FROM req r
  LEFT JOIN daily_agg d
    ON d.sid = r.sid AND d.day = r.day
)
SELECT
  g.sid,
  g.day,
  g.n_absent,
  g.n_blank,
  g.n_unverified,
  g.n_verified,
  g.n_flagged,
  CASE WHEN g.n_verified = 240 THEN g.peak_mm END AS peak_mm,
  CASE WHEN g.n_verified = 240 THEN g.trough_mm END AS trough_mm,
  CASE WHEN g.n_verified = 240 THEN p.peak_times END AS peak_times,
  CASE
    WHEN g.first_seen IS NOT NULL THEN 'yes'
    WHEN g.n_verified = 240 THEN 'no'
    ELSE 'unknown'
  END AS reach,
  g.first_seen,
  g.best_gap_score / 256 AS longest_gap,
  CASE
    WHEN g.best_gap_score / 256 > 0 THEN printf(
      '%02d:%02d',
      (255 - (g.best_gap_score % 256)) / 10,
      ((255 - (g.best_gap_score % 256)) % 10) * 6
    )
  END AS gap_start
FROM daily_with_gap g
LEFT JOIN peak_agg p
  ON p.sid = g.sid AND p.day = g.day;