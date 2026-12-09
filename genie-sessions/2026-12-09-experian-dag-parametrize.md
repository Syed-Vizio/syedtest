> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md | Next: (none yet - this is the LATEST file)

# Genie Session State - 2026-12-09: Experian DAG parametrization plan + full downstream status
**Saved:** 2026-12-09 ~18:01 UTC.
**Resume prompt:** "Resume from last session"
**Style:** plain numbered steps, no H1-x labels, short and clear, no dancing tables, validate before code.

## WHERE WE ARE (2026-12-09 ~18:00 UTC)
1% sample backfill is still running (job 559217638592357). As of 16:53 UTC, 12 of 40 days done (10-28 to 11-08).
Experian DAG parametrization plan is ready to implement. Asumi's impact list has been reviewed.

## EXPERIAN DAG PARAMETRIZATION (Asumi item 1 - NOT YET BACKFILLED)

### What is impacted
The DAG `wfp_experian_demographics_report_v1.0` runs on cron `0 17 2 * *` (2nd of each month at 5pm Denver). It processed October on Nov 2 (before the EPG repair) and November on Dec 2 (also before the repair). Both runs had wrong or missing channel names for pop-up channels (93VZONO2, 93VIZIO) because `created_date` was NULL in the Snowflake v2 EPG history mirror at the time.

### Why these months need a rerun
Scripts 2, 3, 4 all use `current_date` to filter to the previous calendar month. They have no date parameter. To redo October you must pretend current_date is 2026-11-02, and for November pretend current_date is 2026-12-02. Both scripts use MERGE so reruns are safe (idempotent).

### Scripts NOT affected (do not rerun)
- Databricks task `agg_inscape_experian_demographics [prod]` (step 1 in DAG): loads raw Experian demographics. Not affected by channel names.
- SQL `agg_inscape_experian_demographics_current_v1.sql` (step 2): same data, no channel names. Not affected.

### Scripts that need a backfill (steps 3, 4, 5 in DAG)
- `agg_wfp_live_channel_monthly.sql` - reads `wfp_live_channel_sessions_with_channel_names`; uses `current_date` filter (10 occurrences).
- `wfp_activity_demographics_experian_monthly_v1.sql` - reads from the step above; uses `current_date` filter (2 occurrences).
- `agg_wfp_channel_demographics_experian_summary_v1.sql` - final summary; reads `watchfreeplus_epg_channels_historical_v2` for pop-up channel history (uses created_date to build periods) and `watchfreeplus_current_channels_ota_and_epg_v2`; uses `current_date` filter in `monthly_totals_token` CTE (2 occurrences).

### Proposed code change: parametrize process_date in the DAG and all 3 SQL scripts

#### File 1 (DAG): `dags/watchfreeplus/WF_experian_demographics_report/wfp_experian_demographics_report.py`
Add `params={"process_date": Param(default="", ...)}` to the DAG definition and pass `"process_date": "{{ params.process_date }}"` in the `params=` dict of the three affected SnowflakeOperators. Leave the Databricks task and Script 2 unchanged. When no config is passed (normal scheduled run) the SQL falls back to current_date. Full DAG code saved below.

#### Files 2, 3, 4 (SQL): Replace every `current_date` with Jinja conditional
Every `current_date` in the WHERE clauses becomes:
`{% if params.process_date %}to_date('{{ params.process_date }}'){% else %}current_date{% endif %}`

This is the ONLY change in each SQL file. All column selects, MERGEs etc. are unchanged.

#### How to run manually in Airflow after the PR is merged
1. Open Airflow UI, find `wfp_experian_demographics_report_v1.0`.
2. Click "Trigger DAG w/ config".
3. Enter JSON config: `{"process_date": "2026-11-02"}` for October, then `{"process_date": "2026-12-02"}` for November.
4. The DAG skips the Databricks task (it is not date-aware) and runs steps 2-5 for the given month.
   NOTE: the Databricks task still runs - it does INSERT OVERWRITE on the full Experian current table. That is fine. It is fast and idempotent.

#### process_date meaning
Pass the FIRST DAY of the MONTH AFTER the target month. The SQL uses `date_trunc('month', process_date) - interval '1 month'` and `< date_trunc('month', process_date)` to build the month window.
- October data: pass 2026-11-02 (any date in November works, but Nov 2 matches the original scheduled run)
- November data: pass 2026-12-02

#### Full DAG Python code
```python
#------------------------------------------------------------------------------------------
# Modified: Syed Sharjeelullah
# Date:     12/09/2026
# Reason:   Add process_date param so the DAG can be triggered manually for a specific month.
#           When process_date is not set (normal scheduled run), current_date is used.
#------------------------------------------------------------------------------------------
from airflow import DAG
from airflow.providers.snowflake.operators.snowflake import SnowflakeOperator
from airflow.providers.databricks.operators.databricks import DatabricksRunNowOperator
from airflow.operators.dummy_operator import DummyOperator
from datetime import datetime, timedelta
from airflow.models import Variable, Param
from utilities.helper import get_common_default_args
import pendulum
from airflow.utils.helpers import chain

local_tz = pendulum.timezone("America/Denver")
default_args = get_common_default_args()
snowflake_db = Variable.get("snowflake_db")
runtime_env = Variable.get("runtime_env")

with DAG('wfp_experian_demographics_report_v1.0',
         start_date=datetime(2023, 8, 15, tzinfo=local_tz),
         schedule_interval='0 17 2 * *',
         catchup=False,
         default_args=default_args,
         tags=["wfp", "experian", "monthly"],
         params={
             "process_date": Param(default="", type=["string", "null"],
                                   description="Leave blank for normal run. Set to YYYY-MM-DD (first day of the month after the target month) to rerun a specific month. E.g. 2026-11-02 for October, 2026-12-02 for November.")
         }
         ) as dag:
    start_task = DummyOperator(task_id="start")
    load_experian_history_to_s3 = DatabricksRunNowOperator(
        task_id='dbx_experian',
        notebook_params={"environment": runtime_env},
        databricks_conn_id='databricks_conn',
        job_name=f'agg_inscape_experian_demographics [{runtime_env}]',
    )
    sf_agg_inscape_experian_demographics_current_v1 = SnowflakeOperator(
        task_id="sf_agg_inscape_experian_demographics_current_v1",
        snowflake_conn_id="snowflake_conn",
        params={"snowflake_db": snowflake_db},
        sql="/scripts/agg_inscape_experian_demographics_current_v1.sql",
    )
    sf_agg_wfp_live_channel_monthly = SnowflakeOperator(
        task_id="sf_agg_wfp_live_channel_monthly",
        snowflake_conn_id="snowflake_conn",
        params={"snowflake_db": snowflake_db, "process_date": "{{ params.process_date }}"},
        sql="/scripts/agg_wfp_live_channel_monthly.sql",
    )
    sf_wfp_activity_demographics_experian_monthly_v1 = SnowflakeOperator(
        task_id="sf_wfp_activity_demographics_experian_monthly_v1",
        snowflake_conn_id="snowflake_conn",
        params={"snowflake_db": snowflake_db, "process_date": "{{ params.process_date }}"},
        sql="/scripts/wfp_activity_demographics_experian_monthly_v1.sql",
    )
    sf_agg_wfp_channel_demographics_experian_summary_v1 = SnowflakeOperator(
        task_id="sf_agg_wfp_channel_demographics_experian_summary_v1",
        snowflake_conn_id="snowflake_conn",
        params={"snowflake_db": snowflake_db, "process_date": "{{ params.process_date }}"},
        sql="/scripts/agg_wfp_channel_demographics_experian_summary_v1.sql",
    )
    end_task = DummyOperator(task_id="end")
    (
        start_task
        >> load_experian_history_to_s3
        >> sf_agg_inscape_experian_demographics_current_v1
        >> sf_agg_wfp_live_channel_monthly
        >> sf_wfp_activity_demographics_experian_monthly_v1
        >> sf_agg_wfp_channel_demographics_experian_summary_v1
        >> end_task
    )
```

#### SQL change (same pattern for all 3 files)
In each of the 3 SQL files, find every occurrence of `current_date` inside a WHERE clause and replace with:
`{% if params.process_date %}to_date('{{ params.process_date }}'){% else %}current_date{% endif %}`

agg_wfp_live_channel_monthly.sql: 10 occurrences
wfp_activity_demographics_experian_monthly_v1.sql: 2 occurrences
agg_wfp_channel_demographics_experian_summary_v1.sql: 2 occurrences (in the monthly_totals_token CTE only)

No other lines in any SQL file change.

## FULL DOWNSTREAM STATUS (as of ~18:00 UTC 2026-12-09)

### DONE - no action needed
1. EPG history v1 and v2 (920 channels, 0 empty category, 0 empty created_date)
2. All 4 current-channel and OTA+EPG tables (rebuilt after the fix)
3. Category mapping tables (2) - rebuilt Dec 8
4. Revenue mapping tables (2) - orchestrator ran Dec 8
5. Main esn table clean_sctv_esn_app_channel_v1 - 40-day MERGE done and validated
6. Snowflake mirrors of EPG history (0 empty)
7. blend_ds_supply_mapping - daily job refreshed after the mapping fix
8. Snowflake wfp_revenue_v3 view - reads v2 mirror; 0 missing category on every day

### IN PROGRESS
9. 1% sample table - backfill job 559217638592357 running; 12 of 40 days done as of 16:53 UTC

### NEEDS WORK (Databricks)
10. Daily revenue v3 (optional): only if Databricks category users exist. Ask finance/Scenic Mode owners. Orchestrator: orchestrator_02_agg_sctv_ss_wfp_revenue_reporting_daily_v3.py, start_date=2026-11-05, end_date=2026-12-08, environment=prod. Run before 16:15 and after 17:30 UTC.
11. Token-level popup (optional, after 10 for each day): orchestrator_03_token_level_ad_revenue_data.py, same dates.
12. project_horizon_base_v1: one rerun of job 01_project_horizon_base_table_v1 (id 871057654196976). Last written Dec 3.

### NEEDS WORK (Snowflake)
13. Experian demographics DAG: parametrize and rerun for October (process_date=2026-11-02) then November (process_date=2026-12-02). PR needed first.
14. Brian's category summary DAG (agg_wfp_live_category_summary): Brian's team needs to reprocess Oct 27 to Dec 8 using process_date param. The Databricks source epg_airings_to_category_historical_mapping was fixed Dec 8.
15. Brian's channel summary DAG (agg_wfp_live_channel_summary): same, Brian's team validates and reruns if needed.

### DECISIONS PENDING
16. parental_control_level: empty on all new-API rows. No Databricks reader found. Ask Snowflake/ThoughtSpot owners.
17. Mobile sessionization (marked out of scope earlier).

### CLEAN UP
18. Drop dev tables: wfp_hist_v1_test, wfp_cur_v1_test, wfp_forced_keys in dev.agg.
19. Confirm PR 2563 merged and v1 job path confirmed pointing at merged v1.1 file.

## ASUMI'S IMPACT LIST - STATUS
1. Experian demographics SQL: NOT YET BACKFILLED. Plan above.
2. 02_clean_sctv_esn_app_channel_v1.py (esn table): BACKFILLED (40 days).
3. 02_clean_sctv_esn_app_channel_v1_stage.py: stage env, not prod, not rerun.
4. mapping_functions.py: utility helper, sources fixed, no separate action.
5. 01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2.py (revenue mapping): BACKFILLED (orchestrator ran Dec 8).
