WITH consts(hex_digits, zero_pix, sentinel_pix) AS MATERIALIZED (
  SELECT
    '0123456789ABCDEF',
    hex(zeroblob(832)),
    'FFFF0000FFFF' || hex(zeroblob(826))
),
sliced AS (
  SELECT
    t.frame,
    t.base_das,
    t.offset_b,
    t.offset_b / 968 - 1 AS row_no,
    substr(t.raw_hex, 1, 1664) AS pix_hex,
    substr(t.raw_hex, 1665) AS eng_hex,
    c.hex_digits,
    c.zero_pix,
    c.sentinel_pix
  FROM tape AS t
  CROSS JOIN consts AS c
),
bytes AS (
  SELECT
    frame,
    base_das,
    offset_b,
    row_no,
    pix_hex,
    eng_hex,
    zero_pix,
    sentinel_pix,
    ((instr(hex_digits, substr(eng_hex, 51, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 52, 1)) - 1) AS b25,
    ((instr(hex_digits, substr(eng_hex, 53, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 54, 1)) - 1) AS b26,
    ((instr(hex_digits, substr(eng_hex, 55, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 56, 1)) - 1) AS b27,
    ((instr(hex_digits, substr(eng_hex, 57, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 58, 1)) - 1) AS b28,
    ((instr(hex_digits, substr(eng_hex, 59, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 60, 1)) - 1) AS b29,
    ((instr(hex_digits, substr(eng_hex, 127, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 128, 1)) - 1) AS b63,
    ((instr(hex_digits, substr(eng_hex, 129, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 130, 1)) - 1) AS b64,
    ((instr(hex_digits, substr(eng_hex, 131, 1)) - 1) << 4) | (instr(hex_digits, substr(eng_hex, 132, 1)) - 1) AS b65
  FROM sliced
),
decoded AS (
  SELECT
    frame,
    base_das,
    offset_b,
    row_no,
    (((b25 & 63) << 19)
      | ((b26 & 63) << 13)
      | ((b27 & 63) << 7)
      | ((b28 & 63) << 1)
      | ((b29 & 63) >> 5)) AS das,
    (b29 & 31) AS sub,
    (((b63 & 63) << 12)
      | ((b64 & 63) << 6)
      | (b65 & 63)) AS line_word,
    CASE WHEN substr(eng_hex, 1, 4) = '1321' THEN 1 ELSE 0 END AS header_ok,
    CASE
      WHEN pix_hex = zero_pix THEN 'zero'
      WHEN pix_hex = sentinel_pix THEN 'sentinel'
      ELSE 'signal'
    END AS pixels
  FROM bytes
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
    CASE
      WHEN sub < 20 AND 20 * das + sub = 20 * base_das + row_no - 1 THEN 1
      ELSE 0
    END AS clock_ok,
    CASE
      WHEN line_word = 131072 + row_no THEN 1
      ELSE 0
    END AS line_ok,
    pixels
  FROM decoded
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
  CASE
    WHEN header_ok = 1 AND clock_ok = 1 AND line_ok = 1 AND pixels = 'signal' THEN 1
    ELSE 0
  END AS accepted
FROM checked
ORDER BY frame, offset_b;