# What two adjacent UTC summaries can prove

Given the minimum, maximum and occurrence times from each of two full UTC days, we seek the maximum on a fixed local-standard date or its status against a threshold. For zero offset the dates coincide. Otherwise an LST day intersects two UTC dates, A and B, in nonempty parts. Use half-open intervals.

### Assumptions

* Both UTC products describe the same complete observation grid, station and vertical reference. The implementation rejects missing or invalid daily summaries and requires both extrema to be unflagged. This does not check quality flags on the rest of the grid.
* Each reported extreme occurs at its stated time. Any tied occurrence is admissible. We impose no mandatory first or last tie rule.
* There is no waveform model. Sharpness refers to these information constraints, irrespective of physical plausibility.

### Attainable bounds

For each UTC date, pin the two reported slots to their observed values. Each unpinned slot can take a value between the minimum and maximum on its own UTC date. Assign each unpinned slot its UTC minimum to obtain sequence L. Assign each its UTC maximum to obtain H. Both assignments honor all the published extrema and their times, allowing ties. Every admissible sequence X satisfies L ≤ X ≤ H point by point. Both minimum and maximum over a fixed set of slots S are monotone. Consequently,

```
max over S of L  ≤  local maximum  ≤  max over S of H
min over S of L  ≤  local minimum  ≤  min over S of H
```

The two assignments prove attainability simultaneously over all local dates built from the same UTC summaries. Counts of days at or above a fixed threshold are monotone as well, giving sharp endpoints for counts where all required UTC summaries are present.

With six-minute samples and a nonzero whole-hour offset smaller than one day, each part has at least ten slots. The upper bound on the local maximum is the greater of the two daily UTC maxima. For the lower bound use each UTC maximum whose listed time falls inside the local day, substituting that UTC date’s minimum otherwise. Take the greater of those two terms. The dual formula holds for the minimum. A one-hour offset on an hourly grid gives a one-slot part that can be pinned to the opposite extreme. The implementation handles it explicitly.

If the lower bound of the maximum is at least T the answer is yes. If the upper bound is strictly below T the answer is no. Otherwise the two assignments give conflicting answers, so fetch the point record or abstain. A maximum-only shortcut often decides the same high-threshold cases. Adding minima need not increase the number of decisions.

### Worked example

New York station 8518750. The UTC summaries force the January 31, 2025 maximum to be 2.757 m STND. For December 31 they bound it between 2.487 and 2.801 m. Both days fall below the 3.105 m NOS minor threshold. For an illustrative 2.600 m cutoff, December 31 needs a point check, which returns 2.487 m. The archived example runs offline.

```powershell
python code/recover.py 8518750 2025-01-31 2025-12-31 --cache demo_cache --offline
python code/recover.py 8518750 2025-01-31 2025-12-31 --cache demo_cache --offline --threshold-mm 2600
```

Daylight-saving dates, missing or nonaligned samples, rounded timestamps, incompatible datums and incorrect UTC aggregates require separate treatment. A known mandatory tie convention can tighten the bounds.

[Implementation](code/certify.py) · [2,160 deterministic grid cases](tests/test_certify.py) · [Offline fallback checks](tests/test_recovery.py) · [Source fields](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html)

### If only peaks can be trusted

The optional `--accept-peak-only` rule uses just the unflagged, complete UTC maxima when a minimum is missing or flagged. If both maxima are strictly below T the answer is no. If either reported UTC maximum ≥ T lies inside the target interval the answer is yes. Otherwise it abstains. The default demands the complete pair. Neither setting guarantees the absence of inferred points elsewhere in the day. Use `--only-points` and check `strict_raw_reaches` for the stricter purpose.

Across the 133-station 2016–2025 GMT archive without endpoint padding, each cadence has 485,849 potential LST dates. On the hourly grid, the paired rule decides 468,381 dates and the peak-only rule 470,723. Their union decides 470,847. Each of these has 24 local observations and the empirical discrepancy count is zero. The two rules make complementary decisions. The pair gate loses 2,466 decisions when minima are unavailable or flagged. On the identical admissible set, minima add 124 decisions, 115 of them at Berwick alone.

On the six-minute grid the corresponding totals are 468,397, 470,223 and 470,340. A comparison against complete, peak-unflagged local **summaries** is possible on 466,588 paired-rule and 468,392 peak-only decisions. None disagrees, but a summary check cannot independently establish grid completeness. The raw validation in the main report is a separate, much smaller set. Of 117 additional six-minute decisions based on minima, 108 are at [Berwick](https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/8764044.json?units=metric&expand=floodlevels,datums) on the Atchafalaya River. For LST January 10, 2016, both UTC maximum times (02:42 of January 10 and 23:42 of January 11) are outside the target day. However, both UTC minima (6.897 and 6.904 m STND) exceed 6.640 m. A blanket claim that minima never help with high-water thresholds fails even here.

The coverage difference is descriptive and was examined after independent review raised the competing peak-only rule. See [coverage by station](results/certificate_coverage.csv), [diagnostic script](code/coverage.py) and [real Berwick regression case](tests/test_quality.py).

For a collection of nonoverlapping local dates with complete UTC information, every integer count between the lower and upper bounds is attainable. Each slot belongs to one local date only and fixing both reported extrema on each GMT day removes any dependency among the remaining slots. Switch one ambiguous local date at a time from its low assignment to its high assignment, holding all other slots fixed. This claim is about counts. It does not say every combination of extreme heights is possible on a single date.

### Reproducing the smaller transfer

The `--highs-only` switch requests `max_min_type=max`. It uses the peak-only rule and does not return the paired interval. This differs from `--accept-peak-only`, which asks for both fields, retains an attainable interval when possible and otherwise can use a valid high alone. Every switch that uses summaries falls back to point retrieval when necessary. The same pair of dates is available offline for all modes.

```powershell
python code/recover.py 8518750 2025-01-31 2025-12-31 --highs-only --threshold-mm 2600 --cache demo_cache --offline
```

The January decision relies on an attained GMT peak. December needs the 240-point fallback. For the December example the fallback is triggered by the illustrative threshold, not by the actual NOS minor threshold. Cached objects carry the request URL, uncompressed byte length and SHA-256. A missing response in offline mode yields no summary decision. An unexpected source, corrupt body, duplicate timestamp or station mismatch raises an error. URL and body checks are integrity checks for a known local archive. Point CSV headers do not carry authenticated station or datum metadata.
