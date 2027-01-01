# Can the largest daily field miss an entire year's threshold crossing?

**Yes, on these two selected local-standard calendars in the January 1, 2027 snapshot.** This is a test of a user's aggregation of NOAA CO-OPS daily fields. It does not test a separately published NOAA monthly or annual product. The station-specific NOS minor threshold is held fixed. No inference about damage or warning performance is implied.

Run `python -IBS -X utf8 verify.py` in this directory. Python 3.10+ needs no external packages or internet access. Compare [the expected output](expected.txt). The seven [original response bodies and request metadata](inputs/) are bundled, including all 365 daily highs for both annual examples. The program checks the URLs, uncompressed sizes and SHA-256 values, reconstructs explicit grids and rejects any missing or flagged witness point. The analysis uses integer millimetres above station datum (STND). Local standard time (LST) is fixed all year.

| Station and interval | Largest reported daily high | Fixed threshold | Verified observation | Minimum gap |
|---|---:|---:|---:|---:|
| Seattle, WA 9447130, six-minute, 2025 | 6,502 | 6,521 | 6,542 at 05:18 on March 31 | 40 |
| Oregon Inlet Marina, NC 8652587, six-minute, 2025 | 1,646 | 1,662 | 1,665 at 02:06 on October 31 | 19 |
| Eastport, ME 8410140, hourly, February 2025 | 7,961 | 8,072 | 8,209 at 11:00 on February 28 | 248 |

A single in-period observation above the largest daily field proves a discrepancy even when the remaining observations are not available. Each annual example includes one full 240-sample day. That proof gives a **lower bound** on the discrepancy with the actual annual peak. No assumption about the remaining 364 grids or the time of the split is necessary. At Oregon Inlet Marina the observation is just 3 mm above the threshold. The crossing classification there is sensitive to small perturbations. In the monthly example all 672 hours were checked with both flags clear, so 8,209 mm is the exact grid maximum for the month.

The high field on each witness day has low reported completeness. Filtering those days out leaves all three period maxima unchanged in this snapshot. A responsible alternative is to leave the period unresolved until the relevant points or valid bounds have been checked.

Source products are described in the [NOAA data guide](https://api.tidesandcurrents.noaa.gov/api/prod/) and [response fields](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html). The [prior public account of partial-day summaries](https://thomasburgess.dev/dev-log/how-my-dot-found-a-bug-in-noaas-water-level-data/) motivated the wider audit. These examples were selected retrospectively for a short independent check. Future live responses may differ. This AI-assisted audit has not been endorsed by NOAA.
