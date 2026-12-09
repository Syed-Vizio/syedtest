> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-09-resume-checkpoint.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: Experian DAG code review (staging branch) and corrected plan
**Saved:** 2026-12-09 ~18:40 UTC. **Resume prompt:** "Resume from last session"
Source read: vizio-data-platform/data_lake, branch staging, dags/watchfreeplus/WF_experian_demographics_report (DAG + 4 SQL scripts).

## CORRECTIONS TO THE EARLIER DRAFT (2026-12-09-experian-dag-parametrize.md)
1. Do NOT add `"process_date": "{{ params.process_date }}"` to each SnowflakeOperator `params={}`. Operator params are not rendered as templates, so the SQL would receive the literal text and (being non-empty) break to_date(). DAG-level `params` are already visible in the SQL files as `{{ params.process_date }}`. Only add the DAG-level Param. (Check in staging with `airflow tasks render`.)
2. "MERGE is idempotent" is only half true. Rerun is safe, but MERGE never deletes. Keys include channel_type (scripts 3,4) and channel (script 5). If a rerun now yields a different channel_type or channel name than the first run, the old row stays and the new row is added. So backfill mode must delete the target month first.
3. In agg_wfp_channel_demographics_experian_summary_v1.sql do NOT touch `current_date()+5` (open-ended sentinel in pop_up_channels CTE). Only the 2 plain `current_date` in monthly_totals_token change. Counts: script 3 = 10, script 4 = 2, script 5 = 2.

## WHICH PARTS NEED A BACKFILL
- Databricks task dbx_experian and script agg_inscape_experian_demographics_current_v1.sql: no EPG/channel use, no backfill needed (script is INSERT OVERWRITE of a current snapshot; rerun just refreshes to latest Experian match).
- agg_wfp_live_channel_monthly.sql: reads wfp_live_channel_sessions_with_channel_names; channel_type uses sctv_channel_category[0] -> affected indirectly; rerun Oct and Nov AFTER confirming that view is live and its category is repaired for Oct 27+ (cannot be checked from Databricks).
- wfp_activity_demographics_experian_monthly_v1.sql: built from the table above; rerun after it.
- agg_wfp_channel_demographics_experian_summary_v1.sql: channel names from snowflake watchfreeplus_current_channels_ota_and_epg_v2 and pop-up history from watchfreeplus_epg_channels_historical_v2 (uses created_date); rerun. Only the v2 mirror is used, not v1.

## PLAN
DAG: add DAG-level Param process_date (default "", regex ^(\d{4}-\d{2}-\d{2})?$) and max_active_runs=1. No operator params change.
Scripts 3,4,5 top: `{% set run_date = "to_date('" ~ params.process_date ~ "')" if params.process_date else "current_date" %}` then replace the monthly-window current_date with `{{ run_date }}`.
Backfill-only delete at top of scripts 3,4,5 (target tables agg_wfp_live_channel_monthly, wfp_activity_demographics_experian_monthly_v1, agg_wfp_channel_demographics_experian_summary_v1):
`{% if params.process_date %} delete from {{ params.snowflake_db }}.public.<target> where viewing_month = dateadd(month,-1,date_trunc('month',{{ run_date }})); {% endif %}`
Before backfill: zero-copy clone the 3 target tables (backup) and record per-month row counts.
process_date = any date in the month AFTER the target month (2026-11-02 for October, 2026-12-02 for November). Run sequentially.

## CAVEATS TO KEEP
- Demographics are today's Experian snapshot, not the Nov 2 / Dec 2 snapshot.
- Channel names come from the current channel table (as of today).
- Script 5 pop-up filter uses lowercase '93vzono2','93vizio'; Databricks history holds '93VZONO2','93VIZIO'. Snowflake string compare is case-sensitive; verify in Snowflake whether that branch matches anything.
- Pop-up periods are assigned by month start date; a mid-month rename (93VZONO2 and 93VIZIO new names first appear 2026-11-10 in v2 history) is attributed to the name active on the 1st. Existing design.
- created_date for new-API rows is now insert_ts (up to about 12h later than the old API created time): negligible at monthly grain.
- Live check: v2 history has 0 null created_date for 93VZONO2 (32 versions since 2026-11-10) and 93VIZIO (2 versions).
