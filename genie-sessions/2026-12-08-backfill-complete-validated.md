> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-prod-backfill-final-state.md | Next: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md | Latest: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md

> UPDATE 2026-12-08 ~20:55 UTC: the NEXT STEPS below are partly outdated. A newer file covers the v1 category fix, the full downstream grid and the remaining plan. Corrections: the sample job parameters (environment, process_date = landing_date + 1) are now code-verified; the revenue mapping orchestrator was found (job id 455824332401593) and the user already ran it; blend_ds_supply_mapping, the category mapping tables and the mobile table were refreshed by their daily jobs after the repair.

# Genie Session State - clean_sctv_esn_app_channel_v1 backfill COMPLETE and validated
**Saved:** 2026-12-08 ~10:58 UTC.
**Resume prompt:** "Resume from last session" (reads INDEX.md, then this file, then the 2026-12-01 root file).
**Style the user wants:** plain numbered steps (no H1-x / H2-x labels when talking to the user), short, no markdown tables in answers, everything validated with read-only queries before giving code, be explicit about what cannot be tested (writes).

## WHERE WE ARE
The per-day MERGE backfill of epg_channel_name and epg_channel_category in prod.clean.clean_sctv_esn_app_channel_v1 is DONE for landing_date 2026-10-28 .. 2026-12-06 (10-27 needed nothing, 12-07 was already clean). It ran as job 02_clean_sctv_esn_app_channel_backfill_merge [prod] (job_id 1124186803679768, no timeout) on 2026-12-08 from 07:20 to 09:46 UTC: 40 MERGE commits, table versions 5330..5369, one per day. Rollback version for a day D = 5329 + (number of days since 2026-10-28), e.g. 10-28 -> 5329, 11-06 -> 5338, 12-06 -> 5368 (the "before" version printed by the script). 0 rows inserted, 0 deleted.

## Validation done after the run (all read-only, all passed)
- Commit log: only our job wrote to the table between 07:00 and 10:48 UTC (no daily job, no deletion job).
- Independent correctness check using a different mapping construction (max_by on struct instead of row_number): for ALL 41 days 10-27..12-06, wrong_rows = 0 and stored_name_no_mapping = 0.
- Before vs after (version 5329 and per-day pre-merge versions): row counts identical, core-column fingerprint identical, epg values on rows that must not change (ANTENNA rows and rows without airingsKey) identical, on the 10 batch-1 days, control days 11-06, 11-20, 12-06, 12-07, and the days 11-08 and 12-03.
- Source confirmed: job code reads prod.agg.watchfreeplus_channels_historical_tbl_v2 via get_channel_mapping_by_process_date; the job output on 10-20 and 12-07 matches that table 100% for name and category, and matches the epg category mapping table only about 94% (names) and 96% (categories). The MERGE uses channel_name and category_list from the history v2 table.
- Observation 1 (not an error): the commit-log counter numTargetRowsUpdated was higher than the number of rows that really changed on two days: 11-08 (log 144,551,628 vs real change 134,946,144) and 12-03 (log 214,758,758 vs real 210,988,898). I measured the real change by comparing the partition to its pre-merge version: exactly the predicted counts. Most likely a Spark metric over-count from task retries; data is correct.
- Observation 2 (not an error): 11-18 has about 39M rows with no mapping versus roughly 27-35M on other days; cause is a few keys 93amg01888c55..c58 that appear only in events on 11-18 and are not in the channel history (plus the usual junk keys "entrypoint.html" and empty string). Not related to our change.

## Writers on the prod table (checked 30 days of commit log and lineage)
1. Daily job 02_clean_sctv_esn_app_channel (job_id 269790854804779, triggered outside Databricks): writes and optimizes only partitions D-1 and D, at about 11:20-11:35 UTC (D-1), 12:10-12:30 UTC (D), 23:00 UTC (D), sometimes 00:xx UTC.
2. Deletion job uce-dsar-process-delete-request-prod (job_id 951240248334636): cron 0 0 12 * * ? America/Denver = 19:00 UTC daily; its DELETEs are not partition-scoped; commits land about 21:00-23:00 UTC. Do not run table writes around then. It changes row counts, so row-count based checks must be re-verified after it runs.
3. Our backfill job (above). Dev jobs, the July backfill job and the sample job do not write to this table.
- Sample job 03_clean_sctv_esn_app_channel_sample (job_id 209980428357061): cron 18 15 6 * * ? America/Boise (about 13:15 UTC daily); it reads this table. Its parameter name process_date is NOT verified.
- Prod table is an external (upgraded) Delta table, so SHALLOW CLONE is not possible; tests were done on a 1% sample table (dev.clean.sctv_backfill_test, dropped after the test passed).

## NEXT STEPS (plain order, nothing below has been started) - SUPERSEDED, see the Next file
1. Re-run the 1% sample table (prod.sample.clean_sctv_esn_app_channel_1pct_token) for landing_date 2026-10-28..2026-12-06: job 209980428357061, process_date = landing_date + 1. First verify in the Jobs UI that it accepts a process_date parameter and that it overwrites per day (replaceWhere).
2. Revenue chain, in this order: (a) revenue mapping tables agg_sctv_wfp_revenue_mapping_v2 and its popup table: process_date ascending 2026-11-06..2026-12-07 (job 01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2; first_run must be False; note it reads the V1 history table; the orchestrator notebook was not found in the repo; the mapping MERGE never deletes rows so compare dl_channel_name per supply_tag_id afterwards); (b) then for each activity_date 2026-11-05..2026-12-06: agg_sctv_wfp_revenue_daily_v3 first, then the token-level popup table (it reads daily v3 for the same day); (c) then blend_ds_supply_mapping rerun.
3. Other single reruns: project_horizon_base_v1 (last write Dec 3), mobile sessionization (last write Dec 7 13:34, before the repair).
4. Snowflake Experian demographics: re-run October and November.
5. Open items: confirm the code fix (created_date on new versions, close_removed_channels=false) is deployed; ANTENNA rows with no name (12.5% on 10-20, 14.8% on 10-27, 21.9% on 12-07) are a separate issue not touched; 12-07 partition is rewritten by the daily job today (already clean).
6. After each step: validate with read-only queries and save here.

## Rollback (if ever needed for one day)
INSERT INTO prod.clean.clean_sctv_esn_app_channel_v1 REPLACE WHERE landing_date = DATE'YYYY-MM-DD' SELECT * FROM prod.clean.clean_sctv_esn_app_channel_v1 VERSION AS OF <before version for that day> WHERE landing_date = DATE'YYYY-MM-DD'. Never use whole-table RESTORE (it would wipe the daily job's newer writes).
