> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-status-check.md | Next: genie-sessions/2026-12-08-prod-backfill-final-state.md | Latest: genie-sessions/2026-12-08-prod-backfill-final-state.md

# H1-9 validated plan (saved 2026-12-08 ~05:10 UTC)
## Source check
- created_date NULL count = 0 in v1 and v2; new loads after repair (v2 21:39 UTC 12-07, v1 23:10 UTC 12-07 and 03:08 UTC 12-08) have created_date = insert_ts. Pipeline fix works for new rows.
- Version ties with different values since 2026-10-01: 0. new-API rows 1,429; 535 channels re-versioned 10-27; 49 channels first seen after 10-27.
## Validation of the as-of mapping (read-only)
- 0 diffs vs stored on 2026-08-15, 09-20, 10-10, 10-20, 10-26, 10-27 (about 1.1B key rows each).
- 12-07 partition, written by the real job AFTER the repair (23:01 UTC): 0 diffs on 1,151,993,644 rows => mapping == job output.
- Damaged days: 11-05 122.7M rows to update, 11-20 145.1M, 12-05 227.7M, 12-06 ~227.9M. Rows with stored name but no mapping: 0 => NOT MATCHED BY SOURCE clause is not needed.
- Correction: earlier pct metric included ANTENNA rows. Non-antenna key rows with no name: baseline 27.5-30M/day; 54.3M on 11-05; 73.6M on 11-20; 91.8M on 12-05; 27.1M on 12-07 (post-repair).
- Separate issue: ANTENNA rows with no name 12.5% (10-20) -> 14.8% (10-27) -> 21.9% (12-07). Not touched by this fix.
## Decision
Targeted per-day MERGE of epg_channel_name + epg_channel_category (non-ANTENNA, airingsKey not null), landing 2026-10-27..2026-12-06. 12-07 already clean. Test first on SHALLOW CLONE. Daily job observed running ~11:2x, ~12:1x, ~23:0x, ~00:xx UTC: avoid those windows for recent partitions.
## Update (2026-12-08 ~07:15 UTC): shallow clone is NOT possible (prod table is external). The test was done on a 1% sample table instead and passed. Details and final script: genie-sessions/2026-12-08-prod-backfill-final-state.md
