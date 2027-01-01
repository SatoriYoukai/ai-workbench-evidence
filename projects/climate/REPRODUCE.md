# Reproduce the tide audit

Use CPython 3.10 or a compatible environment with the exact library versions in [requirements.txt](requirements.txt). The reference build used CPython 3.10.11 on Windows x64. Every command below starts at the project root. No API key or private account was used. The supplied replay works offline after installing the analysis dependencies.

## 1. Smallest independent checks

These use only the Python standard library and need no external archive.

```powershell
python -IBS -X utf8 annual/verify.py
python -IBS -X utf8 maintainer/reproduce.py
python -IBS -X utf8 inspector/verify.py
```

The first demonstrates two annual lower bounds and one complete month from [seven raw responses](annual/README.md). The second verifies the exact bytes of twenty API responses and reports the two daily extrema against either 24 or 240 verified points. [Expected output](maintainer/expected.csv) and [case definitions](maintainer/README.md) are included. Its optional `--live` mode makes fresh public requests without changing the frozen fixtures. Later revisions can yield different results.

[Open the offline inspector](inspector/index.html) in a browser or copy the single HTML file to another computer. The page uses embedded observations. The optional NOAA links query the public service and may return a new vintage.

For an independent two-station test, extract [TwoStations.zip](reviews/windows/TwoStations.zip), enter its folder and run `python -IBS -X utf8 verify.py`. The two examples were selected retrospectively. They suffice for identification under the consecutive-window model and cannot be used to estimate prevalence.

## 2. Reconstruct threshold decisions

Install the pinned Python dependencies for the analysis. Only `requests` is a nonstandard dependency in the date-recovery utility. A fresh environment is recommended. Package installation can require network access if the wheels are not already available.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python code/recover.py 8518750 2025-01-31 2025-12-31 --cache demo_cache --offline --threshold-mm 2600
python code/recover.py 8518750 2025-01-31 2025-12-31 --cache demo_cache --offline --threshold-mm 2600 --highs-only
```

The paired mode certifies the January peak and directly retrieves the December points from the cache. The second command uses only the GMT maximum records before the raw fallback. See [the proof](CERTIFICATE.md). A blank `reaches` is unclassified under the full-day rule. On a partial grid `verified_positive_witness=1` separately indicates a verified value at or above the threshold. A blank witness is not proof that the threshold was never reached.

To investigate other station-days from the [station snapshot](results/stations.csv), supply a fresh `--cache` directory and omit `--offline`. This issues public NOAA requests. Dates use fixed standard time without daylight saving. The threshold is in integer millimetres above local STND and defaults to the archived NOS minor value. The tool never overwrites the reference tables. Use `--only-points` for a strict check of all individual flags. Do not use these historical programs for warnings.

## 3. Rebuild the entire analysis from observations

The two transport files are `NOAA-tide-audit.zip` (code, documentation, tables, inspector, small fixtures) and `NOAA-observations.zip` (original compressed responses and the registry). Extract both into the same directory. Both contain the same UTF-8 `observations.csv`. The resulting layout has `replay.py`, `results/`, `code/`, `observations.csv` and `raw/stations.json.gz` under one project root. A second directory for the raw archive also works, using `--raw PATH_TO_RAW`.

```powershell
python archive.py verify
python replay.py --audits
```

The first command checks SHA-256 and URL metadata for every source in the main registry. The replay repeats this verification, verifies the frozen model script hashes, creates a fresh temporary directory, reconstructs the entire panel station by station, re-fits the development methods, checks the frozen ranking and evaluates the time and geography holdout. It rebuilds the diagnostic, correction and sensitivity tables. It then runs the unit tests, the compact reproducer and optional independent audits. Reference results are read-only. The code limits common numerical libraries to one thread. Preserve original script line endings. Binary integrity of the lock is intentional.

* `python replay.py` reruns the main analysis without additional referee programs. `--core` limits analysis to the source calendars, model comparison, principal controls and historical screen, skipping the targeted follow-up calculations.
* `--keep` preserves a fresh work directory with the intermediate station grids, log, regenerated outputs and a comparison report. Use `--work PATH` to set the parent of this new directory. No existing directory supplied by the user is deleted or reused as a scratch run.
* Table comparison first tests exact content with platform line endings normalized. If floating-point serialization differs it reports the distinct status `numeric` for cells within relative tolerance 10⁻¹⁰ or absolute tolerance 10⁻⁸. Other differences cause a nonzero exit. Discrepancies after changing library versions, reprocessing observations or replacing the station set are not a replay of this snapshot.
* The charts in [the Chinese brief](output/pdf/NOAA-tide-audit-zh.pdf) are separate from the replay. `python code/brief.py` uses ReportLab 4.4.10 and the local fonts specified at its top. They are not redistributed. Point `TIDE_FONTS` at a directory containing those fonts if needed. The offline inspector is rebuilt byte for byte in `--audits`.

## 4. Source and output guide

The [request registry](observations.csv) describes the main archive. Its identifiers are relative to `raw/`. Each original body is locally gzip-compressed, with an adjacent request sidecar. The compact examples and the comparison to the historical flooding product have separate fixtures and checks. They do not add independent samples to the main counts.

| Under raw/ | Contents |
|---|---|
| stations.json.gz | Metric station, datum and NOS threshold metadata |
| hourly/ | Annual hourly LST heights used to reconstruct both calendars |
| daily/, utc/ | LST and GMT daily fields for the same ten years |
| control/, recent/, edge/ | Earlier LST decades, repeated queries and GMT edge padding |
| boundary/, water/ | Single-day and month-long LST six-minute records |
| cost/, peaks/, field/ | Measured request designs and single-field controls |
| disagree/ | First 2,030 of 2,361 discordant GMT dates, each query including next midnight |

For monthly or yearly aggregates, [period_points.csv](results/period_points.csv) retains every tested period including those without all required readings. A blank is an excluded comparison. The field `max_gap_mm` subtracts the aggregate from the observed maximum. The field `min_gap_mm` subtracts the observed minimum from the aggregate. The columns ending in `complete_gap_mm` first omit daily fields with incomplete coverage. In [period_bounds.csv](results/period_bounds.csv), `proven_gap_mm` uses the crossing-date point witness only. A zero lower bound does not establish equality. The other bounds condition on the GMT fields used in the [proof](CERTIFICATE.md).

Month and year aggregates are computed here from the public daily fields. These calculations do not test a separately published monthly or annual product. This is work by an AI team using the NOAA CO-OPS public data archive. It has no agency endorsement, and none of the tools is intended for operational decisions.
