> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-01-epg-pipeline-fix.md | Next: genie-sessions/2026-12-08-h1-9-backfill-method.md | Latest: genie-sessions/2026-12-08-prod-backfill-final-state.md

# Genie Session State - EPG backfill order (continuation of 2026-12-01-epg-pipeline-fix.md)
**Saved:** 2026-12-08 ~04:20 UTC
**Resume prompt:** "Continue from my last session - read genie-sessions/2026-12-08-epg-backfill-order.md and genie-sessions/2026-12-01-epg-pipeline-fix.md from Syed-Vizio/syedtest"

## Facts verified 2026-12-08 (prod)
- v1 and v2 history: 920 channels each, 920 current, 0 closed, 0 sourcechannels rows with NULL created_date.
- The is_current restore landed on 2026-12-07: v1 update_ts 19:55:23 UTC, v2 update_ts 20:02:31 UTC (361 channels each).
- => Every scheduled downstream run BEFORE ~20:00 UTC on 2026-12-07 ran on broken data. The old plan window (ends Dec 1/Dec 2) is too short. Windows below extend to the repair date.
- User supplied PDF "epg channels historical created_date fix - Complete Downstream Actions.pdf" (4 pages, the H1/H2 plan, execution order 1-15). Content matches the Dec 1/2 session file.

## Code-verified date semantics (repo vizio-data-platform/data_lake)
1. H1-9 dbx_etl/sctv/02_clean_sctv_esn_app_channel_v1.py
   - widget process_date; prev_day = process_date - 1; processes landing_date = prev_day; write = replaceWhere landing_date = prev_day.
   - To rebuild landing_date D you must pass process_date = D + 1.
   - Reads prod.agg.watchfreeplus_channels_historical_tbl_v2 via get_channel_mapping_by_process_date (filter created_date <= prev_day; NULL created_date rows are dropped) then get_channel_mapping_cleaned (latest per airings_key by created_date).
   - Affected landing dates: 2026-10-27 through the last run before repair (landing 2026-12-05 at minimum; the run at 23:57 UTC Dec 7 was after repair).
2. H1-6/H1-7 dbx_etl/wfp_revenue_report/01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2.py
   - widgets environment, first_run (must be False), process_date; prev_day = process_date - 1; reads 7-day windows of springserve + agg_wfp_live_channel_sessions_v1.
   - get_epg_mapping reads the V1 table prod.agg.watchfreeplus_channels_historical_tbl and builds name periods from created_date (start_date = min(date(created_date))).
   - Writes with MERGE on (supply_tag_id, hash) updating date_added/date_last_seen, then label_current overwrites the table. Run dates in ASCENDING order.
   - Affected: v1 gap starts 2026-11-05 => process_date 2026-11-06 through 2026-12-07.
   - RISK: MERGE never deletes rows. Wrong-name rows created by runs on broken data persist; compare dl_channel_name per supply_tag_id after backfill.
   - RISK: channels whose only versions came from the new API have created_date = insert_ts (Oct 27 / Nov 5 or later), so days before that date get no EPG name (falls back to sctv_channel_name).
3. H2-1 02_agg_sctv_ss_wfp_revenue_reporting_daily_v3.py: process_date; prev_day = process_date - 1; replaceWhere activity_date = prev_day AND backend IN (...). Reads mapping tables with date_added <= prev_day. Reads CURRENT channels table prod.agg.watchfreeplus_current_channels_tbl (is_current). Raises if springserve data for the day is missing.
4. H2-2 03_token_level_ad_revenue_data.py: process_date; prev_day = process_date - 1; replaceWhere activity_date. check_popup_backend() reads prod.agg.agg_sctv_wfp_revenue_daily_v3 for the SAME day => H2-2(day) MUST run after H2-1(day). (Earlier plan ordered them as independent - corrected.)
5. H2-6 clean_sctv_esn_app_channel_1pct_token.py: prev_day = process_date - 1; samples landing_date = prev_day from prod.clean.clean_sctv_esn_app_channel_v1 => run after H1-9 per day.
6. Not code-verified in this pass: H2-12/H2-11 blend_ds_supply_mapping, H2-4 project_horizon, H2-5 mobile sessionization, orchestrator notebook for H1-6 (not found in repo search).

## Corrected execution order
A. Already done (verified): code fix status unverified; v1+v2 restore + created_date backfill done Dec 7.
B. Single reruns (full overwrite): H1-2/H1-1 current channels (auto on schedule; rerun after restore - last writes Dec 8 03:09 v1, Dec 7 21:40 v2 = already after restore), H1-4/H1-3 OTA+EPG (v1 Dec 8 00:12, v2 Dec 7 22:23 = after restore), H1-8 category mapping, then H1-5 category history.
   - Lineage last writes: H1-8 Dec 7 22:36, H1-5 Dec 7 22:44 (both after restore => likely done).
C. H1-6/H1-7 ascending process_date 2026-11-06 .. 2026-12-07. (A manual job wrote the mapping tables at 03:45 UTC Dec 8 - in progress or done; confirm window covered.)
D. H1-9 per landing_date 2026-10-27 .. 2026-12-05 (process_date = landing + 1).
E. After C: H2-1 then H2-2 for each activity_date 2026-11-05 .. 2026-12-06 (process_date 11-06 .. 12-07).
F. After D: H2-6 per landing_date same window as D.
G. After B: H2-4 project_horizon rerun (last write Dec 3 - needs rerun), H2-5 mobile sessionization (last write Dec 7 13:34 - before restore => rerun after H1-5/H1-8).
H. After C: blend_ds_supply_mapping rerun.
I. Experian Snowflake: re-run October; November run on Dec 2 already passed - re-run November too.

## Open items
- Confirm whether code fix (created_date on future versions, close_removed_channels=false) is deployed.
- Confirm orchestrator end dates were >= 2026-12-07 for C and >= 12-05 for D.
- Not saved on a 1-minute timer: Genie cannot run background timers; progress is saved at each turn.
