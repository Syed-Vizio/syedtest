> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-09-resume-checkpoint.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: Experian DAG code review (staging branch) and corrected plan
**Saved:** 2026-12-09 ~18:30 UTC (updated: delete step REMOVED from code plan at user's request). **Resume prompt:** "Resume from last session"
Source read: vizio-data-platform/data_lake, branch staging, dags/watchfreeplus/WF_experian_demographics_report (DAG + 4 SQL scripts).
**User preference: keep the change minimal. No delete logic in the DAG/SQL.**

## MINIMAL CODE CHANGE (this is the whole PR)
1. DAG: add DAG-level Param process_date (default "", regex ^(\d{4}-\d{2}-\d{2})?$) and max_active_runs=1. Do NOT add process_date to the operators' params={} (operator params are not rendered as templates; SQL would get the literal text).
2. Scripts 3 (agg_wfp_live_channel_monthly), 4 (wfp_activity_demographics_experian_monthly_v1), 5 (agg_wfp_channel_demographics_experian_summary_v1): add at top `{% set run_date = "to_date('" ~ params.process_date ~ "')" if params.process_date else "current_date" %}` and replace the month-window `current_date` with `{{ run_date }}` (10 places in script 3, 2 in script 4, 2 in script 5). In script 5 leave `current_date()+5` (open-ended sentinel in pop_up_channels) untouched.
3. Scripts 1-2 and the Databricks task: no change.

## STALE ROWS (handled outside the code, only if needed)
MERGE never deletes. If a rerun gives a different channel_type (scripts 3,4) or channel name (script 5), the old row stays. All three scripts set date_added = current_timestamp() on every row they touch, so after each rerun, stale rows are those for the target month with date_added older than the rerun start. Check with a count first; only if there are some, a one-off manual delete of those rows (not part of the DAG code). Optional: clone the 3 target tables before the rerun as backup.

## WHICH PARTS NEED A BACKFILL
- Databricks task dbx_experian and script agg_inscape_experian_demographics_current_v1.sql: no EPG/channel use, no backfill needed.
- Scripts 3, 4, 5: rerun Oct and Nov. Script 3 channel_type depends on sctv_channel_category from wfp_live_channel_sessions_with_channel_names (confirm in Snowflake it is a live view with category filled from Oct 27). Script 5 uses current channel names + pop-up history from the v2 mirror (created_date). Only the v2 mirror is used, not v1.

## HOW TO RUN
process_date = any date in the month AFTER the target month: {"process_date":"2026-11-02"} for October, then {"process_date":"2026-12-02"} for November. Sequentially.

## CAVEATS TO KEEP
- Demographics are today's Experian snapshot, not the Nov 2 / Dec 2 snapshot.
- Channel names come from the current channel table (as of today).
- Script 5 pop-up filter uses lowercase '93vzono2','93vizio'; Databricks history holds '93VZONO2','93VIZIO'. Snowflake compare is case-sensitive; verify in Snowflake whether that branch matches anything.
- Pop-up periods are assigned by month start date; the new names for 93VZONO2 and 93VIZIO first appear 2026-11-10 in v2 history, so November uses the name active on the 1st. Existing design.
- Live check: v2 history has 0 null created_date for 93VZONO2 (32 versions since 2026-11-10) and 93VIZIO (2 versions).
