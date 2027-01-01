# Independent review of aggregation over daily fields

**Minor, resolved on recheck.** The revised subsection in Section 4 of [METHODS.md](../../METHODS.md) and [annual examples](../../annual/README.md) support the claims about aggregating daily fields. No separate monthly or annual NOAA product was evaluated. The text now separates the single hourly annual change from the two six-minute annual witnesses and describes the March concentration.

## Evidence

- The [independent replay](check_periods.py) verified 3,633 raw response hashes, rebuilt the LST and GMT hourly calendars from original CSV timestamps, read all five selected months at each of 11 six-minute sites and all 2025 crossing days, and projected whole local periods directly onto GMT dates. Every field in 34,635 direct-comparison rows and 1,729 witness and interval rows matched. [Full log](verification.txt)
- Of 15,760 complete hourly LST station-months, 56 highs and 55 lows differed, with 104 distinct months affected. Omitting incomplete daily fields separately for highs and lows raises 104 to 137. The same eleven station-months change threshold status either way. Nine have no hourly flags. Six survive adverse 20 mm changes on both sides. Eight have their first monthly peak on March 31, 2025. The January and December control cannot assess that cluster.
- The 1,577 six-minute station-months with all daily fields and a complete crossing grid provide 60 witnessed high understatements and 53 low overstatements, with five overlaps. All eight threshold witnesses have 240 verified, unflagged readings. A zero witness gap cannot establish agreement. Of 130 station-years eligible for at least one crossing check, 126 have all twelve full crossings. A single observed point suffices to demonstrate an understatement. Its height supplies only a lower bound on the period maximum. The tighter interval claims require valid GMT extrema from the same grid, timestamp convention, datum and cadence. High endpoints coincide in 1,408 of 1,480 bounded months and 64 of 68 bounded years.
- The [fixture and arithmetic check](check_claims.py) independently recovered the Seattle and Oregon Inlet six-minute annual discrepancies of at least 40 and 19 mm, and the exact Eastport hourly February discrepancy of 248 mm. All seven bundled files and their metadata match the originals byte for byte. The author's offline script matched the 18 expected output lines. Oregon Inlet's margins above threshold are 2 mm hourly and 3 mm at six minutes. These are comparisons of recorded values. [Details](claims.txt)

## Offline replay

Run from this directory with Python 3.10 or later. Both scripts use only the standard library. They read the two result tables, the frozen raw files with adjacent request metadata, and the portable annual fixtures. No study module or prepared station file is used. If moved, use `--raw` and `--results` to specify the input directories, plus `--annual` for the fixture check. A subset can be checked with `check_periods.py --stations 8410140 8652587 9447130`.

```powershell
python -IBS -X utf8 check_periods.py
python -IBS -X utf8 check_claims.py
```

