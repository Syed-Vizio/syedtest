> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-h1-9-backfill-method.md | Next: genie-sessions/2026-12-08-h1-9-validated-plan.md | Latest: genie-sessions/2026-12-08-prod-backfill-final-state.md

# Status check 2026-12-08 ~04:45 UTC (all tables readable now)
- History v1/v2: corrected (920/920 current, 0 closed, 0 NULL created_date).
- epg_category_to_name_mapping_tbl (60 rows) and epg_airings_to_category_historical_mapping (920/920 channels): corrected. 3 NULL category_id = old test channels 93VHOME, 98MattTest, 98WurlTest101.
- clean_sctv_esn_app_channel_v1: NOT corrected. key-no-name % : baseline 2.2-2.7, 3.55 on 10-27, 9.40 on 12-04, 11.61 on 12-06, 7.38 on 12-07 (written after repair). ~5B rows/day.
- agg_sctv_wfp_revenue_mapping_v2: max date_last_seen 12-06; 15 current rows have key, no EPG name though history has one; 0 dup current rows.
- agg_sctv_wfp_revenue_daily_v3: 12-03 revenue 708,698 vs ~1.7-1.9M neighbours (all backends ~-55%); 12-06 written 12-07 16:34 (pre repair). Token-level popup 11-16 has 427 rows only.
- Not saved earlier in the session: the status-check turn and previous two. This file closes the gap.
- Focus now: step 4 (clean_sctv_esn_app_channel_v1) backfill method.
