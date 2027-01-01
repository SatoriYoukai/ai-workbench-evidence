WITH const AS MATERIALIZED (
  SELECT
    hex(zeroblob(832)) AS zero_pix,
    'FFFF0000FFFF' || hex(zeroblob(826)) AS sent_pix,
    '0123456789ABCDEF' AS hx
),
decoded AS (
  SELECT
    t.frame,
    t.base_das,
    t.offset_b,
    t.offset_b / 969 - 1 AS row_no,
    (((instr(c.hx, substr(t.raw_hex, 1715, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1716, 1)) - 1)) & 63) AS b26,
    (((instr(c.hx, substr(t.raw_hex, 1717, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1718, 1)) - 1)) & 63) AS b27,
    (((instr(c.hx, substr(t.raw_hex, 1719, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1720, 1)) - 1)) & 63) AS b28,
    (((instr(c.hx, substr(t.raw_hex, 1721, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1722, 1)) - 1)) & 63) AS b29,
    (((instr(c.hx, substr(t.raw_hex, 1723, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1724, 1)) - 1)) & 63) AS b30,
    (((instr(c.hx, substr(t.raw_hex, 1791, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1792, 1)) - 1)) & 63) AS b64,
    (((instr(c.hx, substr(t.raw_hex, 1793, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1794, 1)) - 1)) & 63) AS b65,
    (((instr(c.hx, substr(t.raw_hex, 1795, 1)) - 1) * 16 + (instr(c.hx, substr(t.raw_hex, 1796, 1)) - 1)) & 63) AS b66,
    CASE WHEN substr(t.raw_hex, 1665, 4) = '1321' THEN 1 ELSE 0 END AS header_ok,
    CASE
      WHEN substr(t.raw_hex, 1, 1664) = c.zero_pix THEN 'zero'
      WHEN substr(t.raw_hex, 1, 1664) = c.sent_pix THEN 'sentinel'
      ELSE 'signal'
    END AS pixels
  FROM tape AS t
  CROSS JOIN const AS c
),
fields AS (
  SELECT
    frame,
    base_das,
    offset_b,
    row_no,
    ((b26 << 19) + (b27 << 13) + (b28 << 7) + (b29 << 1) + (b30 >> 5)) AS das,
    (b30 & 31) AS sub,
    ((b64 << 12) + (b65 << 6) + b66) AS line_word,
    header_ok,
    pixels
  FROM decoded
),
checked AS (
  SELECT
    frame,
    offset_b,
    row_no,
    das,
    sub,
    line_word,
    header_ok,
    CASE WHEN sub < 20 AND 20 * das + sub = 20 * base_das + row_no - 1 THEN 1 ELSE 0 END AS clock_ok,
    CASE WHEN line_word = 131072 + row_no THEN 1 ELSE 0 END AS line_ok,
    pixels
  FROM fields
)
SELECT
  frame,
  offset_b,
  row_no,
  das,
  sub,
  line_word,
  header_ok,
  clock_ok,
  line_ok,
  pixels,
  CASE WHEN header_ok = 1 AND clock_ok = 1 AND line_ok = 1 AND pixels = 'signal' THEN 1 ELSE 0 END AS accepted
FROM checked
ORDER BY frame, offset_b;