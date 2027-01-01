# MBTA LAMP · Missing movement times on two directed station pairs

Local reproducibility note, prepared January 1, 2027. No issue or message has been sent.

In the [public daily performance exports](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/index.csv), the southbound Red Line has a sustained gap in `move_timestamp` on the **Downtown Crossing** row, stop 70077. A common use for that timestamp is to approximate the preceding departure from **Park Street**, stop 70075. A query requiring a non-null departure silently loses this path even when both stop times remain usable. The [data dictionary](https://github.com/mbta/lamp/blob/main/Data_Dictionary.md#subway-performance-data) documents which vehicle-position statuses supply this field. [The Tableau export](https://github.com/mbta/lamp/blob/51c8290c46a5d86b6595fe154f5519fd292162b3/src/lamp_py/tableau/jobs/rt_rail.py#L54-L95) uses the next stop's move to build a departure field.

## Reproduce on a single day

Download [the August 13, 2026 Parquet file](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-08-13-subway-on-time-performance-v1.parquet). The copy used here is 1,057,704 bytes with SHA-256 `0a2064fcd4a35e0e2edf512d300d3c9851540805f21bf064666e3bfaeb443117`. Run [minimal.sql](review/minimal.sql) in DuckDB with the file in the current directory. This query pairs adjacent records within a trip, requires a sequence increment of 10, and keeps two arrival stamps between 1 and 600 seconds apart. The split uses Park Street time, chosen after inspecting the output.

| Park Street stop time | Pairs | Move present | Move null |
| --- | ---: | ---: | ---: |
| Before 13:03:29 EDT | 88 | 88 | 0 |
| At or after 13:03:29 EDT | 123 | 0 | 123 |

| Trip | Park Street stop | Next stop move | Downtown Crossing stop |
| --- | --- | --- | --- |
| 76734386 | 12:56:26 | 12:56:43 | 12:58:23 |
| 76734694 | 13:03:29 | null | 13:04:47 |

The next eligible movement never appears in the remaining sample through December 30. The consecutive gap spans 28,230 eligible pairs in the daily archive, including the latter 123 on August 13. July 16 and September 9 are empty daily files in this snapshot. Restricting to August 14 onward, the reverse direction loses 227 of 28,225. The two adjacent southbound segments lose 5 of 28,198 and 15 of 28,121. [Grouped controls](data/network/red_groups.csv) and [the transition-day trips](data/network/transition_trips.csv) preserve the denominators.

## Cross-check with other public exports

The [Tableau detail archive](https://performancedata.mbta.com/lamp/tableau/rail/LAMP_ALL_RT_fields.parquet) covers the two empty service dates. On the matching adjacent stops, restricting to the same vehicle, `is_revenue=True`, the expected sequence, and 1–600 seconds between stop times, 0 of 28,462 post-break pairs have a Park Street departure. The extra 232 records are from September 9. Requiring a subsequent South Station row with the same ordering and time restrictions gives 28,432 triples. Their Downtown Crossing departure is populated in 28,417 cases. [Tableau counts](sources/tableau-triple-check.csv) and [source ranges](sources/tableau-h2-receipt.json) document that version.

The [public monthly event archive](https://www.arcgis.com/home/item.html?id=a6d2a50d28fc43d8a4f86f73085d17b0) exposes a related pitfall. From the breakpoint to November 30 inclusive, 22,240 of 22,323 Park Street southbound DEP rows have no timestamp. All 83 with a time lack the Downtown Crossing row. Counting DEP rows without testing the time field would substantially overstate availability. These products share an upstream source. Agreement does not establish where the omission arose.

## A second case, including recovery

On [September 18, 2026](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-09-18-subway-on-time-performance-v1.parquet), 83 of 185 eligible westbound Blue Line pairs from Wood Island 70049 to Airport 70047 lack the movement. A run of 81 missing records spans 13:11:40 to 20:25:00 EDT in Airport stop order. The Airport row at 12:28:20 also lacks a movement time. Its upstream Wood Island row exists but has a null stop time. Including that Airport row extends the run to 82. A populated movement reappears on the record arriving at 20:27:11. In the opposite direction, Wood Island stop 70050 has 693 consecutive rows with a movement but no stop time across September 15–18. These patterns merit separate checks. [Blue Line evidence](sources/blue-clock-runs.csv) and [raw run boundaries](review/monitor_audit/raw_boundaries.csv) distinguish the two fields.

## Suggested checks

- Inspect whether the paired status channels were available for the two Red Line trips above. Check the stop assignment and ordered status histories before treating a null as a lost departure.
- Keep counts of absent stop rows, missing stop times, missing movement times and invalid orderings separate. The [per-day checker](src/monitor.py) can run on a single local export. [An offline viewer](Network-audit.html) permits browsing every observed stop and eligible pair.
- Verify whether the pattern is expected, whether a documented source change explains it, or whether a data quality annotation would help users. Do not infer skipped service or reconstruct a precise door-close time from these records.

Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA. Independent historical review. No agency endorsement or operational guarantee.
