> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-09-experian-code-review.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: status for Asumi + revenue backfill plan
**Saved:** 2026-12-09 ~22:50 UTC (updated with sessions-table finding). **Resume prompt:** "Resume from last session"

## STATUS GIVEN TO ASUMI (as of ~19:20 UTC)
- DONE: EPG history v1/v2 (0 missing created_date, 921 current), category mapping tables, revenue mapping tables, blend_ds_supply_mapping, main ESN table (backfilled Oct 28-Dec 6).
- NEEDS BACKFILL: revenue daily v3 category Nov 4-Dec 7; token-level popup category Nov 10-Dec 7 (all rows missing, 37,161,075; clean from Dec 8).
- NEEDS RERUN: project_horizon_base_v1 (last written Dec 3).
- IN PROGRESS: 1% sample table backfill (job 559217638592357).
- EXPERIAN: being handled by someone else (process_date PR, then rerun Oct and Nov; clone test of the 3 scripts to check stale rows; DELETE logic was dropped from the PR on purpose - user wants minimal change).
- OPEN CHECK: main ESN table null EPG name share is 2.4% (week Oct 19) vs 4.0-5.5% later weeks; deeper check timed out; confirm remaining nulls are keys with no EPG match.
- Snowflake base summary tables: Brian's team validates.

## FINDINGS FROM LIVE DATA
- v3: from Nov 4 EVERY live-backend row has no category (live rows 50,308, revenue 54,191,720.95 = 100% of live revenue in Nov 4-Dec 7). Pluto and avod are fine (0 missing). Names mostly fine. Starts Nov 4 (process date Nov 5 = v1 redesign). Clean from Dec 8 (10 rows).
- Cause in code: notebook 02 takes category from prod.agg.watchfreeplus_current_channels_tbl (v1 current table), whose category was empty after the v1 redesign; fixed by the Dec 8 repair (PR 2563).
- Token-level popup table has rows only from Nov 10 (popup channels appear then); every row Nov 10-Dec 7 has no category.
- SESSIONS TABLE (prod.agg.agg_wfp_live_channel_sessions_v1): the agent still gets INSUFFICIENT_PERMISSIONS on SELECT (the table must be added as a source to the Genie space, not only granted to the user), so its data was NOT read. Lineage shows it is built by job 02_agg_wfp_live_channel_sessions_v1 [prod] (written daily, last Dec 9) from prod.clean.clean_wfp_live_channel_sessions_v1 + prod.agg.tv_attribute_history_v3; the clean table is built by job 01_clean_wfp_live_channel_sessions_v1 [prod] from prod.raw.raw_sctv_log_data_v1 only, and its sctv_channel_category / sctv_channel_name / airings_key come from raw service_info (column lineage). No EPG history tables and no ESN table in that chain, so it is independent of the EPG breakage; no rebuild needed. Optional manual check for the user: null/empty sctv_channel_category share per day Nov 3, 5, 15, Dec 8.

## CODE FACTS (read from data_lake, dbx_etl/wfp_revenue_report)
- orchestrator_02_agg_sctv_ss_wfp_revenue_reporting_daily_v3.py and orchestrator_03_token_level_ad_revenue_data.py: widgets start_date, end_date (process dates, inclusive loop), environment (default stage, MUST be prod). Runs the child notebook once per process date, sequentially, no timeout; a failure stops the loop.
- Each child run for process_date P rebuilds activity_date P-1. So v3 Nov 4-Dec 7 = start 2026-11-05, end 2026-12-08. Popup Nov 10-Dec 7 = start 2026-11-11, end 2026-12-08.
- Both write with replaceWhere on the day (v3 also by backend), so each day is idempotent and resumable (cancelling mid-run is safe; resume from first day still missing category).
- Popup notebook reads v3 for the same day (check_popup_backend) -> run v3 first.
- v3 rerun also rewrites avod rows from current Snowflake avod summary + current tv attribute (may shift slightly). Popup run also rewrites prod.agg.agg_sctv_wfp_revenue_daily_token_level_v1 for each day (no EPG dependency, extra compute only).
- Category and names come from the CURRENT channels table (as of today). Mapping tables read as-of date_added <= activity day.
- Daily jobs write v3 around 03:50 and 16:40-16:50 UTC, popup around 17:00-17:15 UTC. Avoid those windows.
- Job ids: daily v3 [prod] 662423159133712; token-level 827638598192325; orchestrator_03 job 702714971134447 (job parameter wiring not verified; run the orchestrator notebooks directly like on Dec 8).
