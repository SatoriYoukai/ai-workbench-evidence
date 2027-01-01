WITH consts AS MATERIALIZED (
    SELECT hex(zeroblob(826)) AS z826
),
decoded AS (
    SELECT
        t.frame,
        t.base_das,
        t.offset_b,
        t.offset_b / 968 - 1 AS row_no,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1715, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1716, 1)) - 1)) & 63) AS s25,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1717, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1718, 1)) - 1)) & 63) AS s26,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1719, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1720, 1)) - 1)) & 63) AS s27,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1721, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1722, 1)) - 1)) & 63) AS s28,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1723, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1724, 1)) - 1)) & 63) AS s29,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1791, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1792, 1)) - 1)) & 63) AS s63,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1793, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1794, 1)) - 1)) & 63) AS s64,
        (((instr('0123456789ABCDEF', substr(t.raw_hex, 1795, 1)) - 1) * 16
          + (instr('0123456789ABCDEF', substr(t.raw_hex, 1796, 1)) - 1)) & 63) AS s65,
        CASE WHEN substr(t.raw_hex, 1665, 4) = '1321' THEN 1 ELSE 0 END AS header_ok,
        CASE
            WHEN substr(t.raw_hex, 1, 12) = '000000000000'
                 AND substr(t.raw_hex, 13, 1652) = c.z826 THEN 'zero'
            WHEN substr(t.raw_hex, 1, 12) = 'FFFF0000FFFF'
                 AND substr(t.raw_hex, 13, 1652) = c.z826 THEN 'sentinel'
            ELSE 'signal'
        END AS pixels
    FROM tape AS t
    CROSS JOIN consts AS c
),
fields AS (
    SELECT
        frame,
        base_das,
        offset_b,
        row_no,
        ((s25 << 19) | (s26 << 13) | (s27 << 7) | (s28 << 1) | (s29 >> 5)) AS das,
        (s29 & 31) AS sub,
        ((s63 << 12) | (s64 << 6) | s65) AS line_word,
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
        CASE
            WHEN sub < 20 AND 20 * das + sub = 20 * base_das + row_no - 1 THEN 1
            ELSE 0
        END AS clock_ok,
        CASE
            WHEN line_word = 131072 + row_no THEN 1
            ELSE 0
        END AS line_ok,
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
    CASE
        WHEN header_ok = 1 AND clock_ok = 1 AND line_ok = 1 AND pixels = 'signal' THEN 1
        ELSE 0
    END AS accepted
FROM checked
ORDER BY frame, offset_b;