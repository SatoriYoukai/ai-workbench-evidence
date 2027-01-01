"""Hand-checked positive and negative controls for the Python checker."""

from pathlib import Path
import tempfile
import unittest

import unicorn

from program import DATA_START
from reference import beats
from run import Mismatch, compare


# One hand-coded short trace, using LH and SH at byte offset 3.
EVENTS = """3 F 00000000 400000b7
3 R 00000000 400000b7 00000004 01 40000000
7 F 00000004 fff00113
7 R 00000004 fff00113 00000008 02 ffffffff
11 F 00000008 002091a3
13 D 40000000 8 ff000000
15 D 40000004 1 000000ff
15 R 00000008 002091a3 0000000c 00 00000000
18 F 0000000c 00309183
19 D 40000000 0 ff223344
23 D 40000004 0 556677ff
23 R 0000000c 00309183 00000010 03 ffffffff
24 F 00000010 00100073
24 T 3
31 END 10 3 2 3 2
""".splitlines()


class CheckerControls(unittest.TestCase):
    def test_crossing_masks(self):
        shadow = bytearray.fromhex("4433221188776655")
        store = (unicorn.UC_MEM_WRITE, DATA_START + 3, 2, 0xffff)
        self.assertEqual(list(beats(store, shadow)),
                         [(DATA_START, 8, 0xff000000), (DATA_START + 4, 1, 0x000000ff)])
        self.assertEqual(shadow.hex(), "443322ffff776655")
        load = (unicorn.UC_MEM_READ, DATA_START + 3, 2, 0)
        self.assertEqual(list(beats(load, shadow)),
                         [(DATA_START, 0, 0xff223344), (DATA_START + 4, 0, 0x556677ff)])
        store = (unicorn.UC_MEM_WRITE, DATA_START + 1, 4, 0x12345678)
        self.assertEqual(list(beats(store, shadow)),
                         [(DATA_START, 14, 0x34567800), (DATA_START + 4, 1, 0x12)])
        self.assertEqual(shadow.hex(), "4478563412776655")
        store = (unicorn.UC_MEM_WRITE, DATA_START + 1, 2, 0x90ab)
        self.assertEqual(list(beats(store, shadow)), [(DATA_START, 6, 0x0090ab00)])
        self.assertEqual(shadow.hex(), "44ab903412776655")

    def test_positive_and_mutations(self):
        def write(path, lines):
            path.write_text("".join(row.replace(" ", "\t") + "\n" for row in lines),
                            encoding="ascii")

        with tempfile.TemporaryDirectory() as directory:
            expected = Path(directory) / "expected.tsv"
            observed = Path(directory) / "observed.tsv"
            write(expected, [line.split(" ", 1)[1] for line in EVENTS[:-1]])
            write(observed, EVENTS)
            self.assertEqual(compare(expected, observed, 3, 4)["accepted"], 9)
            variants = {
                "duplicate transfer": EVENTS[:7] + EVENTS[6:],
                "duplicate retirement": EVENTS[:8] + EVENTS[7:],
                "dropped second beat": EVENTS[:6] + EVENTS[7:],
                "missing retirement": EVENTS[:11] + EVENTS[12:],
                "missing marker": EVENTS[:-1],
                "extra event": EVENTS + [EVENTS[-1]],
                "short trap": EVENTS[:-1] + ["26 END 10 3 2 3 2"],
                "no store waits": EVENTS[:-1] + ["31 END 10 3 0 3 2"],
            }
            for name, (row, field, wrong) in {
                "wrong PC": (1, 2, "00000008"), "wrong instruction": (1, 3, "40000037"),
                "wrong target": (1, 4, "00000008"), "wrong rd": (1, 5, "00"),
                "wrong signed value": (11, 6, "0000ffff"),
                "write on store": (7, 6, "00000001"), "wrong mask": (5, 3, "f"),
                "wrong lane": (6, 4, "0000ff00"), "stale data": (9, 4, "11223344"),
                "wrong cause": (13, 2, "2"), "time reversal": (7, 0, "14"),
                "two transfers in one cycle": (6, 0, "13"),
            }.items():
                bad = EVENTS.copy()
                fields = bad[row].split()
                fields[field] = wrong
                bad[row] = " ".join(fields)
                variants[name] = bad
            for name, rows in variants.items():
                with self.subTest(mutation=name):
                    write(observed, rows)
                    with self.assertRaises(Mismatch):
                        compare(expected, observed, 3, 4)


if __name__ == "__main__":
    unittest.main()
