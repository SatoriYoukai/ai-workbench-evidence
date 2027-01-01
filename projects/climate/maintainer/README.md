# Replaying local-day extrema at UTC month boundaries

Ten station/date/interval cases, twenty source responses, no third-party packages. Run `python reproduce.py` with Python 3.10 or later. The program checks the archived bytes against [URL and digest records](fixtures/sources.json) and prints a CSV. [Expected output](expected.csv) is included. The optional `--live` switch rereads the same public URLs without changing the archive. Results may change after NOAA reprocessing.

**What the examples show.** A daily high and low can match only the local hours preceding UTC midnight, only those following it, or different portions of the same local day. The point products contain the complete grid in all ten examples. The measurements shown here are in metres above each station’s own datum (STND), never a common national elevation.

| Station and standard date | Cadence | Reported high / low | Full grid high / low | Reported completeness and fit |
|---|---:|---:|---:|---|
| Apra Harbor 1630000, 2000-01-01 | 6 min | 1.018 / 0.781 | 1.195 / 0.555 | 41% for both, before 10:00 |
| Washington 8594900, 2004-12-31 | 6 min | 2.315 / 1.390 | 2.315 / 1.390 | 100% for both, control |
| Washington 8594900, 2009-12-31 | 6 min | 2.412 / 1.344 | 2.430 / 1.344 | 79% for both, before 19:00 |
| St. Petersburg 8726520, 2014-12-31 | 6 min | 1.476 / 0.965 | 1.609 / 0.965 | 79% for both, before 19:00 |
| Annapolis 8575512, 2019-12-31 | 6 min | 2.349 / 1.734 | 2.398 / 1.734 | 79% for both, before 19:00 |
| The Battery 8518750, 2025-01-31 | 6 min | 2.569 / 2.024 | 2.757 / 0.778 | 20% for both, from 19:00 |
| The Battery 8518750, 2025-01-31 | hourly | 2.757 / 2.024 | 2.757 / 0.778 | high 100%, low 20% from 19:00 |
| Apra Harbor 1630000, 2025-04-01 | 6 min | 1.372 / 0.563 | 1.490 / 0.563 | 58% for both, from 10:00 |
| Washington 8594900, 2025-10-31 | hourly | 1.820 / 1.583 | 2.974 / 1.583 | 20% for both, from 19:00 |
| Washington 8594900, 2025-10-31 | 6 min | 1.820 / 1.574 | 2.981 / 1.574 | 20% for both, from 19:00 |

All cases use `time_zone=lst` (fixed local standard time) with `datum=STND` and `units=metric`. A row qualifies as matching a portion when the reported value equals its extremum, its reported timestamp is an attaining point in that portion, and the reported completeness equals the integer part of 100 times the portion’s grid size divided by the full size. A matching value by itself is insufficient. Every raw case has all 240 verified six-minute samples or all 24 hourly samples and no point flags.

## Two checks worth repeating

1. For Guam, compare the [five-day maximum/minimum response](https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station=1630000&datum=STND&units=metric&time_zone=lst&application=calendar_replay&product=daily_max_min&interval=6&format=json&begin_date=19991230&end_date=20000103) with the [one-day verified series](https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station=1630000&datum=STND&units=metric&time_zone=lst&application=calendar_replay&product=water_level&format=csv&begin_date=20000101&end_date=20000101). The discrepancy is inside the query window. It predates 2025.
2. For New York, compare [both hourly extrema](https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station=8518750&datum=STND&units=metric&time_zone=lst&application=calendar_replay&product=daily_max_min&interval=h&format=json&begin_date=20250129&end_date=20250202) with [all 24 heights](https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?station=8518750&datum=STND&units=metric&time_zone=lst&application=calendar_replay&product=hourly_height&format=csv&begin_date=20250131&end_date=20250131). The complete maximum coexists with an incomplete minimum. Inspect the two fields separately.

[Thomas Burgess](https://thomasburgess.dev/dev-log/how-my-dot-found-a-bug-in-noaas-water-level-data/) previously reported local-time boundary discrepancies in 2025–26 and attributed a confirmation about six-minute completeness to NOAA. The older before-midnight cases, the split between high and low fields and the archive-wide impact assessment are the focus here. No access to NOAA internals or original support correspondence was used. No claim about warnings, actual street inundation or all NOAA products follows.

## Suggested regression test

For each station and UTC calendar change, load enough neighboring samples to cover the full fixed-standard local day before computing either extremum or either completeness figure. Verify the converted date grid, uniqueness, time of attainment, the two values and both percentages independently. Include an eastern and a western offset, a genuinely missing segment, a tied maximum, an end-of-year boundary, and an ordinary interior date. A record with an incomplete point grid should retain an incomplete status.

See [CO-OPS API product definitions](https://api.tidesandcurrents.noaa.gov/api/prod/), [response fields and flags](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html) and the [NOAA daily extrema service description](https://repository.library.noaa.gov/view/noaa/70864/noaa_70864_DS1.pdf). This is an independent retrospective audit, with no NOAA endorsement.
