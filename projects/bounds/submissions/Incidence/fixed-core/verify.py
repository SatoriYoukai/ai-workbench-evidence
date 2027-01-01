"""Standalone verifier for the seven plain 0/1 lower-bound matrices (stdlib only)."""
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPECS = (
    ("50x40.txt", 50, 40, 290),
    ("51x40.txt", 51, 40, 293),
    ("52x40.txt", 52, 40, 296),
    ("53x40.txt", 53, 40, 299),
    ("54x40.txt", 54, 40, 302),
    ("55x40.txt", 55, 40, 305),
    ("56x40.txt", 56, 40, 307),
)


def load_matrix(name, exp_rows, exp_cols):
    raw = (HERE / name).read_text(encoding="ascii")
    assert raw.endswith("\n"), f"{name}: missing trailing newline"
    lines = raw.splitlines()
    assert len(lines) == exp_rows, f"{name}: expected {exp_rows} rows, got {len(lines)}"
    for line in lines:
        assert len(line) == exp_cols and set(line) <= {"0", "1"}, f"{name}: invalid row"
    return lines


def find_c4(rows):
    masks = [int(r, 2) for r in rows]
    n_cols = len(rows[0])
    for i in range(len(masks)):
        mi = masks[i]
        for j in range(i + 1, len(masks)):
            if (mi & masks[j]).bit_count() >= 2:
                cols = [c for c in range(n_cols) if rows[i][c] == "1" and rows[j][c] == "1"]
                return (i, j, cols[0], cols[1])
    return None


def inject_c4_control(rows):
    for i, row_i in enumerate(rows):
        ones = [c for c, ch in enumerate(row_i) if ch == "1"]
        for c1 in ones:
            for c2 in ones:
                if c1 >= c2:
                    continue
                for j, row_j in enumerate(rows):
                    if j != i and row_j[c1] == "1" and row_j[c2] == "0":
                        bad = list(rows)
                        bad[j] = row_j[:c2] + "1" + row_j[c2 + 1:]
                        return bad
    raise RuntimeError("failed to construct 4-cycle negative control")


def main():
    core = None
    first = None
    for name, exp_r, exp_c, exp_sum in SPECS:
        rows = load_matrix(name, exp_r, exp_c)
        ones = sum(r.count("1") for r in rows)
        assert ones == exp_sum, f"{name}: expected sum {exp_sum}, got {ones}"
        assert find_c4(rows) is None, f"{name}: found forbidden 4-cycle"
        if core is None:
            core, first = rows[:25], rows
            assert sum(r.count("1") for r in core) == 175, "core sum must be 175"
            assert Counter(r.count("1") for r in core) == {7: 25}, "core row weights"
            col_w = Counter(sum(r[c] == "1" for r in core) for c in range(40))
            assert col_w == {4: 25, 5: 15}, "core col weights"
        else:
            assert rows[:25] == core, f"{name}: common 25x40 core mismatch"
        print(f"OK {name}: {exp_r}x{exp_c}, ones={ones}, common_core=25x40(175), c4=none")
    bad = inject_c4_control(first)
    hit = find_c4(bad)
    assert hit is not None, "negative control failed to detect injected 4-cycle"
    r1, r2, c1, c2 = hit
    assert r1 < r2 and c1 < c2
    assert bad[r1][c1] == bad[r1][c2] == bad[r2][c1] == bad[r2][c2] == "1"
    print(f"OK negative control: injected 4-cycle caught at rows=({r1},{r2}), cols=({c1},{c2})")


if __name__ == "__main__":
    main()
