> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-09-experian-code-review.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: status for Asumi + revenue backfill plan
**Saved:** 2026-12-09 ~22:55 UTC (sessions table now read directly and confirmed fine). **Resume prompt:** "Resume from last session"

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
- SESSIONS TABLE (prod.agg.agg_wfp_live_channel_sessions_v1) - READ DIRECTLY NOW (access fixed ~22:47 UTC): channel sessions with no category are 0.43% on Oct 20, 0.43% Oct 26, 0.35% Oct 28, 0.36% Nov 3, 0.31% Nov 5, 0.39% Nov 15, 0.31% Nov 30, 0.26% Dec 4, 0.24% Dec 7, 0.21% Dec 8; ANTENNA sessions steady at roughly 45-50% of sessions. No step change at Oct 27 or Nov 5, so it is NOT affected and needs no rebuild. Consistent with lineage: built by job 02_agg_wfp_live_channel_sessions_v1 [prod] from prod.clean.clean_wfp_live_channel_sessions_v1 (job 01_clean_wfp_live_channel_sessions_v1 [prod], from prod.raw.raw_sctv_log_data_v1 only; category/name/airings key come from raw service_info). Pluto category and hour splits in the v3 notebook are therefore unaffected.

## CODE FACTS (read from data_lake, dbx_etl/wfp_revenue_report)
- orchestrator_02_agg_sctv_ss_wfp_revenue_reporting_daily_v3.py and orchestrator_03_token_level_ad_revenue_data.py: widgets start_date, end_date (process dates, inclusive loop), environment (default stage, MUST be prod). Runs the child notebook once per process date, sequentially, no timeout; a failure stops the loop.
- Each child run for process_date P rebuilds activity_date P-1. So v3 Nov 4-Dec 7 = start 2026-11-05, end 2026-12-08. Popup Nov 10-Dec 7 = start 2026-11-11, end 2026-12-08.
- Both write with replaceWhere on the day (v3 also by backend), so each day is idempotent and resumable (cancelling mid-run is safe; resume from first day still missing category).
- Popup notebook reads v3 for the same day (check_popup_backend) -> run v3 first.
- v3 rerun also rewrites avod rows from current Snowflake avod summary + current tv attribute (may shift slightly). Popup run also rewrites prod.agg.agg_sctv_wfp_revenue_daily_token_level_v1 for each day (no EPG dependency, extra compute only).
- Category and names come from the CURRENT channels table (as of today). Mapping tables read as-of date_added <= activity day.
- Daily jobs write v3 around 03:50 and 16:40-16:50 UTC, popup around 17:00-17:15 UTC. Avoid those windows.
- Job ids: daily v3 [prod] 662423159133712; token-level 827638598192325; orchestrator_03 job 702714971134447 (job parameter wiring not verified; run the orchestrator notebooks directly like on Dec 8).
- FINAL STEPS given to user (unchanged by the sessions check): 1 pick window; 2 DESCRIBE HISTORY both tables; 3 open orchestrator_02 from repo folder; 4 test one day (2026-11-05..2026-11-05, prod); 5 full v3 (2026-11-05..2026-12-08, prod); 6 resume via missing-category query; 7 popup (2026-11-11..2026-12-08, prod) after v3; 8 validate (missing per day, revenue before/after via VERSION AS OF, popup missing = 0); 9 tell finance view + Scenic Mode owners.
