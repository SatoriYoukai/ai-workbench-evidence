WITH
req AS (
  SELECT
    sid,
    day,
    CAST(ROUND(minor_m * 1000.0) AS INTEGER) AS minor_mm
  FROM requested
),
obs_classified AS MATERIALIZED (
  SELECT
    o.sid,
    o.day,
    substr(trim(o.stamp), 12, 5) AS hhmm,
    CAST(substr(trim(o.stamp), 12, 2) AS INTEGER) * 10
      + CAST(substr(trim(o.stamp), 15, 2) AS INTEGER) / 6 AS slot,
    CASE
      WHEN COALESCE(trim(o.reading), '') IN ('', '-') THEN 1
      ELSE 0
    END AS is_blank,
    CASE
      WHEN COALESCE(trim(o.reading), '') NOT IN ('', '-')
       AND COALESCE(trim(o.quality), '') <> 'v' THEN 1
      ELSE 0
    END AS is_unverified,
    CASE
      WHEN COALESCE(trim(o.reading), '') NOT IN ('', '-')
       AND COALESCE(trim(o.quality), '') = 'v' THEN 1
      ELSE 0
    END AS is_verified,
    CASE
      WHEN COALESCE(trim(o.reading), '') NOT IN ('', '-')
       AND COALESCE(trim(o.quality), '') = 'v'
       AND (
         COALESCE(trim(o.flag_i), '') <> '0'
         OR COALESCE(trim(o.flag_f), '') <> '0'
         OR COALESCE(trim(o.flag_r), '') <> '0'
         OR COALESCE(trim(o.flag_l), '') <> '0'
       ) THEN 1
      ELSE 0
    END AS is_flagged,
    CASE
      WHEN COALESCE(trim(o.reading), '') NOT IN ('', '-')
       AND COALESCE(trim(o.quality), '') = 'v'
      THEN CAST(ROUND(CAST(trim(o.reading) AS REAL) * 1000.0) AS INTEGER)
    END AS mm,
    r.minor_mm
  FROM obs o
  JOIN req r
    ON o.sid = r.sid AND o.day = r.day
),
day_stats AS MATERIALIZED (
  SELECT
    sid,
    day,
    COUNT(*) AS n_rows,
    SUM(is_blank) AS n_blank,
    SUM(is_unverified) AS n_unverified,
    SUM(is_verified) AS n_verified,
    SUM(is_flagged) AS n_flagged,
    MAX(mm) AS max_mm,
    MIN(mm) AS min_mm,
    MIN(CASE WHEN mm >= minor_mm THEN hhmm END) AS first_seen
  FROM obs_classified
  GROUP BY sid, day
),
peak_rows AS (
  SELECT
    c.sid,
    c.day,
    group_concat(c.hhmm, '|') OVER (
      PARTITION BY c.sid, c.day
      ORDER BY c.hhmm ASC
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS peak_times,
    LEAD(c.hhmm) OVER (
      PARTITION BY c.sid, c.day
      ORDER BY c.hhmm ASC
    ) AS next_hhmm
  FROM obs_classified c
  JOIN day_stats d
    ON c.sid = d.sid AND c.day = d.day
  WHERE d.n_verified = 240
    AND c.is_verified = 1
    AND c.mm = d.max_mm
),
peak_times_agg AS (
  SELECT
    sid,
    day,
    peak_times
  FROM peak_rows
  WHERE next_hhmm IS NULL
),
verified_windows AS (
  SELECT
    c.sid,
    c.day,
    c.slot,
    LAG(c.slot, 1, -1) OVER (
      PARTITION BY c.sid, c.day
      ORDER BY c.slot ASC
    ) AS prev_slot
  FROM obs_classified c
  JOIN day_stats d
    ON c.sid = d.sid AND c.day = d.day
  WHERE c.is_verified = 1
    AND d.n_verified > 0
    AND d.n_verified < 240
),
gap_scores AS (
  SELECT
    sid,
    day,
    MAX(
      CASE
        WHEN slot - prev_slot - 1 > 0
        THEN (slot - prev_slot - 1) * 1000 + (239 - prev_slot)
        ELSE 0
      END
    ) AS best_before,
    (239 - MAX(slot)) * 1001 AS trailing_score
  FROM verified_windows
  GROUP BY sid, day
),
gap_stats AS (
  SELECT
    sid,
    day,
    CASE
      WHEN best_before >= trailing_score THEN best_before
      ELSE trailing_score
    END AS best_score
  FROM gap_scores
)
SELECT
  r.sid AS sid,
  r.day AS day,
  240 - COALESCE(d.n_rows, 0) AS n_absent,
  COALESCE(d.n_blank, 0) AS n_blank,
  COALESCE(d.n_unverified, 0) AS n_unverified,
  COALESCE(d.n_verified, 0) AS n_verified,
  COALESCE(d.n_flagged, 0) AS n_flagged,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN d.max_mm END AS peak_mm,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN d.min_mm END AS trough_mm,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN p.peak_times END AS peak_times,
  CASE
    WHEN d.first_seen IS NOT NULL THEN 'yes'
    WHEN COALESCE(d.n_verified, 0) = 240 THEN 'no'
    ELSE 'unknown'
  END AS reach,
  d.first_seen AS first_seen,
  CASE
    WHEN COALESCE(d.n_verified, 0) = 240 THEN 0
    WHEN COALESCE(d.n_verified, 0) = 0 THEN 240
    ELSE g.best_score / 1000
  END AS longest_gap,
  CASE
    WHEN COALESCE(d.n_verified, 0) = 240 THEN NULL
    WHEN COALESCE(d.n_verified, 0) = 0 THEN '00:00'
    ELSE printf(
      '%02d:%02d',
      (240 - (g.best_score % 1000)) / 10,
      ((240 - (g.best_score % 1000)) % 10) * 6
    )
  END AS gap_start
FROM req r
LEFT JOIN day_stats d
  ON r.sid = d.sid AND r.day = d.day
LEFT JOIN peak_times_agg p
  ON r.sid = p.sid AND r.day = p.day
LEFT JOIN gap_stats g
  ON r.sid = g.sid AND r.day = g.day;