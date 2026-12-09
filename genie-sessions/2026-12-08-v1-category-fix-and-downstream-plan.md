> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-backfill-complete-validated.md | Next: genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md | Latest: genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md

> UPDATE 2026-12-09: 1% sample backfill is running (job 559217638592357). Snowflake views investigated (see Next file). The NEXT STEPS in this file are superseded by the Next file.

# Genie Session State - v1 category fix DONE, downstream grid, remaining plan
**Saved:** 2026-12-08 ~20:55 UTC.
(Content unchanged below this line except the history chain header.)

## WHERE WE ARE (one paragraph)
The EPG repair chain is complete and verified as of 2026-12-08 20:50 UTC. Both history tables (v1, v2) have 920 current channels, 0 empty category, 0 empty created_date, no channel with two current rows. The main esn table backfill (40 days) is done and validated (see the previous file). A NEW problem was found and fixed today: every v1 row written by the new API had an EMPTY category. It is fixed in data (top-up, 17:32 UTC) and in code (PR 2563, new notebook file, prod run at 19:04 UTC wrote a row WITH category). Still open: three backfills (1% sample table, daily revenue v3, token-level popup table), one rerun (project_horizon_base_v1), one manual Snowflake rerun (Experian report), and two decisions (mobile sessionization table, parental_control_level).

## The category problem (found today, FIXED)
- Symptom: v1 category (array<string>) was NULL on all 1,509 v1 history rows loaded by the new API since 2026-11-05 (572 of 920 current channels). Daily revenue v3 (Databricks) had about 96 percent of live revenue without category from activity_date 2026-11-04 on (about 0.4 percent before). Names were NOT affected.
- Root cause (from reading the notebook, and a SQL test): notebook 03_wfplus_epg_channels_current_repo_v2.1.py builds `category` as comma-joined text; for the v1 target (category is array<string>, no category_list column) align_to_history_schema runs from_json(text), which returns NULL for plain text. v2 stores category as a string, so v2 was fine. The column TYPE did not change; only the written value did.
- Data fix (17:32 UTC, v1 history table version 2155): top-up MERGE filled 1,509 rows from the v2 history table (as-of version, fallback v2 current), plus the v1 current table. Verified: all values equal the expected v2 category list, old-API rows identical before/after (fingerprints), 0 rows inserted/deleted. 24 of the 572 repaired current channels differ from live data only by FEATURED being present; no real category differs.
- Code fix: PR https://github.com/vizio-data-platform/data_lake/pull/2563 (branch UD-12911-separate-code-for-watchfreeplus-historical-v1, base staging). New file dbx_etl/epg/wfplus_epg_channels_history_v2/03_wfplus_epg_channels_current_repo_v1.1.py = copy of v2.1 with ONLY build_scd_frame changed. v2 job keeps running v2.1.
- v1 OTA+EPG table was rebuilt at 20:10 UTC and now has 0 empty category (was 572).
- OPEN: confirm PR 2563 is merged and promoted to the branch the jobs read, and that the v1 job (id 869929009804462) points at the merged v1.1 path and not at a personal copy.
- The top-up script (idempotent, no hash change) is no longer needed while the v1 job runs v1.1; keep it as a fallback only if the job is pointed back to v2.1.

## parental_control_level (found today, OPEN DECISION, not caused by our change)
- Empty on ALL new-API rows: v1 572 of 920 current, v2 581 of 920. Old rows had -1, 0, 1, 2. The numbers are in parental_control_level_id (filled). No Databricks reader found. Snowflake mirrors and ThoughtSpot connection list it. Ask Snowflake/ThoughtSpot owners before any fix.

## Status grid as of 20:50 UTC
See this file's content above, or see the full numbered list in genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md.

## Key ids and facts worth keeping
- v1 EPG job: 03_epg_watchfreeplus_channels_historical_and_current id 869929009804462. v2 job id 694528883542855.
- Revenue mapping orchestrator (done): 01_agg_sctv_ss_wfp_revenue_reporting_mapping_orchestrator_v2 [prod] id 455824332401593.
- Deletion job uce-dsar-process-delete-request-prod: 19:00 UTC daily.

## NEXT STEPS
See genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md for the current state.
