WITH raw_fields AS (
  SELECT
    frame,
    base_das,
    offset_b,
    offset_b / 968 - 1 AS row_no,
    substr(raw_hex, 1, 1664) AS pix_hex,
    upper(substr(raw_hex, 1665, 4)) AS hdr_hex,
    upper(substr(raw_hex, 1715, 10)) AS clk_hex,
    upper(substr(raw_hex, 1791, 6)) AS line_hex
  FROM tape
),
syms AS (
  SELECT
    frame,
    base_das,
    offset_b,
    row_no,
    pix_hex,
    hdr_hex,
    ((instr('0123456789ABCDEF', substr(clk_hex, 1, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(clk_hex, 2, 1)) - 1)) & 63 AS s26,
    ((instr('0123456789ABCDEF', substr(clk_hex, 3, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(clk_hex, 4, 1)) - 1)) & 63 AS s27,
    ((instr('0123456789ABCDEF', substr(clk_hex, 5, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(clk_hex, 6, 1)) - 1)) & 63 AS s28,
    ((instr('0123456789ABCDEF', substr(clk_hex, 7, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(clk_hex, 8, 1)) - 1)) & 63 AS s29,
    ((instr('0123456789ABCDEF', substr(clk_hex, 9, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(clk_hex, 10, 1)) - 1)) & 63 AS s30,
    ((instr('0123456789ABCDEF', substr(line_hex, 1, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(line_hex, 2, 1)) - 1)) & 63 AS s64,
    ((instr('0123456789ABCDEF', substr(line_hex, 3, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(line_hex, 4, 1)) - 1)) & 63 AS s65,
    ((instr('0123456789ABCDEF', substr(line_hex, 5, 1)) - 1) * 16 + (instr('0123456789ABCDEF', substr(line_hex, 6, 1)) - 1)) & 63 AS s66
  FROM raw_fields
),
decoded AS (
  SELECT
    frame,
    base_das,
    offset_b,
    row_no,
    s26 * 524288 + s27 * 8192 + s28 * 128 + s29 * 2 + s30 / 32 AS das,
    s30 % 32 AS sub,
    s64 * 4096 + s65 * 64 + s66 AS line_word,
    CASE WHEN hdr_hex = '1321' THEN 1 ELSE 0 END AS header_ok,
    CASE
      WHEN ltrim(pix_hex, '0') = '' THEN 'zero'
      WHEN upper(substr(pix_hex, 1, 12)) = 'FFFF0000FFFF'
           AND ltrim(substr(pix_hex, 13), '0') = '' THEN 'sentinel'
      ELSE 'signal'
    END AS pixels
  FROM syms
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
FROM checked;