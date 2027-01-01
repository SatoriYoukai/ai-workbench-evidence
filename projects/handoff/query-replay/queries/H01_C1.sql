WITH classified AS MATERIALIZED (
  SELECT
    r.sid,
    r.day,
    CAST(ROUND(r.minor_m * 1000.0) AS INTEGER) AS minor_mm,
    substr(o.stamp, 12, 5) AS hhmm,
    CAST(substr(o.stamp, 12, 2) AS INTEGER) * 10
      + CAST(substr(o.stamp, 15, 2) AS INTEGER) / 6 AS slot,
    CASE
      WHEN trim(COALESCE(o.reading, '')) IN ('', '-') THEN 0
      ELSE 1
    END AS has_num,
    CASE
      WHEN trim(COALESCE(o.reading, '')) IN ('', '-') THEN NULL
      ELSE CAST(ROUND(CAST(trim(o.reading) AS REAL) * 1000.0) AS INTEGER)
    END AS val_mm,
    CASE
      WHEN trim(COALESCE(o.quality, '')) = 'v' THEN 1
      ELSE 0
    END AS is_q_v,
    CASE
      WHEN trim(COALESCE(o.flag_i, '')) <> '0'
        OR trim(COALESCE(o.flag_f, '')) <> '0'
        OR trim(COALESCE(o.flag_r, '')) <> '0'
        OR trim(COALESCE(o.flag_l, '')) <> '0'
      THEN 1
      ELSE 0
    END AS has_flag
  FROM requested r
  JOIN obs o
    ON o.sid = r.sid AND o.day = r.day
),
day_stats AS MATERIALIZED (
  SELECT
    sid,
    day,
    COUNT(*) AS n_present,
    SUM(CASE WHEN has_num = 0 THEN 1 ELSE 0 END) AS n_blank,
    SUM(CASE WHEN has_num = 1 AND is_q_v = 0 THEN 1 ELSE 0 END) AS n_unverified,
    SUM(CASE WHEN has_num = 1 AND is_q_v = 1 THEN 1 ELSE 0 END) AS n_verified,
    SUM(CASE WHEN has_num = 1 AND is_q_v = 1 AND has_flag = 1 THEN 1 ELSE 0 END) AS n_flagged,
    MAX(CASE WHEN has_num = 1 AND is_q_v = 1 THEN val_mm END) AS peak_mm,
    MIN(CASE WHEN has_num = 1 AND is_q_v = 1 THEN val_mm END) AS trough_mm,
    MIN(CASE WHEN has_num = 1 AND is_q_v = 1 AND val_mm >= minor_mm THEN hhmm END) AS first_seen
  FROM classified
  GROUP BY sid, day
),
verified_with_lag AS (
  SELECT
    sid,
    day,
    slot,
    LAG(slot, 1, -1) OVER (PARTITION BY sid, day ORDER BY slot) AS prev_slot
  FROM classified
  WHERE has_num = 1 AND is_q_v = 1
),
gap_stats AS (
  SELECT
    sid,
    day,
    max(
      MAX((slot - prev_slot - 1) * 1000 + (998 - prev_slot)),
      (239 - MAX(slot)) * 1000 + (998 - MAX(slot))
    ) AS best_gap_score
  FROM verified_with_lag
  GROUP BY sid, day
),
peak_rows AS (
  SELECT
    c.sid,
    c.day,
    c.slot,
    c.hhmm,
    GROUP_CONCAT(c.hhmm, '|') OVER (
      PARTITION BY c.sid, c.day
      ORDER BY c.slot
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS peak_times,
    LEAD(c.slot) OVER (PARTITION BY c.sid, c.day ORDER BY c.slot) AS next_peak_slot
  FROM day_stats d
  JOIN classified c
    ON c.sid = d.sid
   AND c.day = d.day
   AND c.has_num = 1
   AND c.is_q_v = 1
   AND c.val_mm = d.peak_mm
  WHERE d.n_verified = 240
),
peak_agg AS (
  SELECT
    sid,
    day,
    peak_times
  FROM peak_rows
  WHERE next_peak_slot IS NULL
)
SELECT
  r.sid,
  r.day,
  240 - COALESCE(d.n_present, 0) AS n_absent,
  COALESCE(d.n_blank, 0) AS n_blank,
  COALESCE(d.n_unverified, 0) AS n_unverified,
  COALESCE(d.n_verified, 0) AS n_verified,
  COALESCE(d.n_flagged, 0) AS n_flagged,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN d.peak_mm ELSE NULL END AS peak_mm,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN d.trough_mm ELSE NULL END AS trough_mm,
  CASE WHEN COALESCE(d.n_verified, 0) = 240 THEN p.peak_times ELSE NULL END AS peak_times,
  CASE
    WHEN d.first_seen IS NOT NULL THEN 'yes'
    WHEN COALESCE(d.n_verified, 0) = 240 THEN 'no'
    ELSE 'unknown'
  END AS reach,
  d.first_seen,
  CASE
    WHEN COALESCE(d.n_verified, 0) = 0 THEN 240
    ELSE g.best_gap_score / 1000
  END AS longest_gap,
  CASE
    WHEN COALESCE(d.n_verified, 0) = 0 THEN '00:00'
    WHEN g.best_gap_score / 1000 = 0 THEN NULL
    ELSE printf(
      '%02d:%02d',
      (999 - (g.best_gap_score % 1000)) / 10,
      ((999 - (g.best_gap_score % 1000)) % 10) * 6
    )
  END AS gap_start
FROM requested r
LEFT JOIN day_stats d
  ON d.sid = r.sid AND d.day = r.day
LEFT JOIN gap_stats g
  ON g.sid = r.sid AND g.day = r.day
LEFT JOIN peak_agg p
  ON p.sid = r.sid AND p.day = r.day;