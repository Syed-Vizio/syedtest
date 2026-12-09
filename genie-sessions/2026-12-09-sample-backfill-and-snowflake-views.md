> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: 1% sample backfill running, Snowflake views investigated
**Saved:** 2026-12-09 ~16:33 UTC.
**Resume prompt:** "Resume from last session"
**Style:** plain numbered steps, no H1-x labels, short and clear, no dancing tables, validate before code.

## WHERE WE ARE
1% sample table backfill is running (job 03_clean_sctv_esn_app_channel_sample_backfill, id 559217638592357). As of ~16:05 UTC, 7 of 40 days done (10-28 to 11-03), each day taking 8-10 min. Expected to finish ~20:00 UTC today. All EPG sources and downstream hop-1 tables are fixed and clean. Brian from the Snowflake team confirmed the channel-name views as the starting point for validating downstream Snowflake.

## 1% SAMPLE TABLE STATUS
- Backfill confirmed running via table commit log. 7 days written so far: 10-28 (47M rows), 10-29 (46M), 10-30 (46M), 10-31 (51M), 11-01 (53M), 11-02 (48M), 11-03 (49M).
- Stale check as of 16:05 UTC: 40 of 40 days still showing as stale in the full window query. This is expected since only 7 of 40 days have been refreshed and the check counts all stale rows.
- After it finishes, run the final check SQL (in scripts/sample_table_refresh.py or the ad-hoc SQL in the previous file). Expect days_still_stale=0, total_stale_rows=0.
- The second run attempt by the user (notebook code with w.jobs.run_now) printed "Done" for all 37 days but wrote nothing - the SDK run.result() returned immediately without waiting for actual execution. The backfill JOB (559217638592357) is the correct tool and is running.

## BACKFILL NOTE: safe to run other things in parallel
Steps 15 and 16 (daily revenue v3 and token-level popup backfill) can run now while the sample backfill is in progress. They write to different tables. The revenue v3 table has about 50K rows without a category (down from millions after the ESN backfill improved it). The check is: ask owners of sctv_wfp_revenue_daily_finance_v1 and "Scenic Mode - Monthly Channels" whether they use the Databricks dl_channel_category. If yes, run the revenue orchestrator.

## SNOWFLAKE VIEWS INVESTIGATION (Brian's message)
Brian pointed at two Snowflake views as the starting point for validating channel names downstream:
- stage.public.agg_wfp_live_channel_summary_with_channel_names
- stage.public.agg_wfp_live_category_summary_with_channel_names

FINDINGS FROM CODE READS AND LINEAGE:

Both views are LIVE Snowflake VIEWS (not tables). They query their sources on every access. No "rerun" is needed for the views themselves. The sources they depend on are:

1. vizio.public.watchfreeplus_current_channels_ota_and_epg_v2 - channel name lookup for all non-popup channels. CURRENT STATUS: 0 empty category, updated 08:09 UTC today. FIXED.
2. vizio.public.WATCHFREEPLUS_EPG_CHANNELS_HISTORICAL_V2 - only for 2 pop-up channels (93VZONO2, 93VIZIO), uses created_date to build name history. CURRENT STATUS: 0 empty created_date on current rows, updated 08:09 UTC today. FIXED. This is what Brian's "created_date sorts weird when null" issue was about.
3. vizio.public.epg_airings_to_category_historical_mapping - category ID -> name mapping used by the category summary view. CURRENT STATUS: rebuilt Dec 8, all 920 channels covered. FIXED.
4. vizio.public.agg_wfp_live_channel_summary - base Snowflake aggregation table (daily/weekly/monthly channel session metrics). Built by a Snowflake DAG, NOT a Databricks job. If this table was built during the broken period, channel names and category IDs in it may be stale. NEEDS VALIDATION BY BRIAN'S TEAM.
5. vizio.public.agg_wfp_live_category_summary - base Snowflake aggregation table for category-level metrics. Same situation. NEEDS VALIDATION BY BRIAN'S TEAM. This is a complex 8-stage bitmap-based pipeline (see dags/watchfreeplus/wfp_live_sessionization/wfp_live_sessionization_aggs_child/scripts/agg_wfp_live_category_summary.sql). It uses epg_airings_to_category_historical_mapping to map airings_key to category_id. Brian noted it also persists epg_content_id.

WHAT BRIAN SHOULD DO:
- Run his two SELECT queries (see his message) against stage first, then prod.
- If channel names and categories look correct for recent dates (Nov 1 - Dec 6), the Snowflake DAG has already picked up the fix and no action is needed.
- If names or categories are wrong for that window, the Snowflake DAG (Brian's side) needs a backfill for the broken date range.

DOWNSTREAM OF THE VIEWS (from Databricks lineage):
- snowflake_prod.public.agg_wfp_live_channel_summary_with_channel_names feeds:
  - stage.agg.agg_wfp_metrics_excl_ota_daily_fin_collated (via job agg_wfp_metrics_excl_ota_daily_fin_collated [stage], seen 2026-12-09)
  - prod.agg.agg_wfp_metrics_excl_ota_daily_fin_collated (same job, prod version)
  - stage.forecasts.wfp_live_forecast_history_tableau (via anomaly_wfp_live_v1, seen 2026-12-04)
  - data_science.sandbox.okr3_wfp_live_hours_per_mad
  - platform_insights.prod.promotional_viewership_epg_banners

WHAT IS NOT STEPS 15/16:
Steps 15 and 16 in the plan are about Databricks ad revenue tables (agg_sctv_wfp_revenue_daily_v3 and token-level popup), which are completely separate from Brian's session-viewership views. The revenue tables do NOT feed into Brian's views.

## REMAINING WORK AFTER SAMPLE BACKFILL FINISHES
In priority order:
1. Final check SQL on the sample table: expect 0 days stale.
2. Tell Brian to run his two SELECT queries and validate. If his DAG ran since Dec 8 it should be fine.
3. Decide steps 15/16 (revenue rerun): only needed if Databricks category users exist. Ask finance/Scenic Mode owners. If yes: orchestrator dbx_etl/wfp_revenue_report/orchestrator_02_..._daily_v3.py start_date=2026-11-05, end_date=2026-12-08, environment=prod. Then orchestrator_03_token_level... same dates.
4. project_horizon_base_v1: one rerun of job 01_project_horizon_base_table_v1 (id 871057654196976). No write since Dec 3.
5. Experian: rerun October and November manually in Snowflake.
6. Decisions: parental_control_level (ask Snowflake/ThoughtSpot owners), mobile sessionization (marked out of scope).
7. Clean up dev tables: drop wfp_hist_v1_test, wfp_cur_v1_test, wfp_forced_keys in dev.agg.
8. PR 2563: confirm merged and promoted, v1 job path confirmed pointing at the merged v1.1 file.

## KEY JOB IDS QUICK REFERENCE
- Sample backfill job running: 559217638592357 (03_clean_sctv_esn_app_channel_sample_backfill)
- Sample daily job: 209980428357061 (03_clean_sctv_esn_app_channel_sample, cron 13:15 UTC)
- Daily revenue v3: 662423159133712 (02_agg_sctv_ss_wfp_revenue_reporting_daily_v3 [prod])
- Token-level popup: 827638598192325 (03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1)
- project_horizon: 871057654196976 (01_project_horizon_base_table_v1)
- v1 EPG job: 869929009804462 (now on v1.1 file per PR 2563)
- v2 EPG job: 694528883542855 (stays on v2.1)

## SCRIPTS SAVED IN REPO
- genie-sessions/scripts/sample_table_refresh.py - SDK-based, triggers job 209980428357061
- genie-sessions/scripts/revenue_rerun_daily_v3_and_token_popup.py - orchestrates revenue reruns
- genie-sessions/scripts/v1_category_topup.py - fallback only if v1 job is ever pointed back at v2.1
