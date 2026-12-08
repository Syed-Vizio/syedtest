# Databricks notebook source
# SAVED 2026-12-08 by Genie. Part of: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md
# PURPOSE: re-run daily revenue v3 and the token-level popup table for activity days 2026-11-04..2026-12-07.
#          About 96 percent of live+pluto revenue in prod.agg.agg_sctv_wfp_revenue_daily_v3 has no dl_channel_category on those days
#          (names are fine). Snowflake wfp_revenue_v3 is NOT affected (it reads the v2 mirror). Run this only if a Databricks reader
#          needs the category (finance table prod.agg.sctv_wfp_revenue_daily_finance_v1, revenue_operations queries). Re-running is safe.
# JOBS: 02_agg_sctv_ss_wfp_revenue_reporting_daily_v3 [prod] id 662423159133712 ; 03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1 id 827638598192325
#       Both rebuild ONE activity_date per run with replaceWhere; process_date = activity_date + 1.
#       Per day the order is fixed: daily v3 first, then token-level (it reads daily v3 for the same day).
# ALTERNATIVE without this script: the orchestrator notebooks in the repo
#       dbx_etl/wfp_revenue_report/orchestrator_02_agg_sctv_ss_wfp_revenue_reporting_daily_v3.py
#       dbx_etl/wfp_revenue_report/orchestrator_03_token_level_ad_revenue_data.py
#       widgets start_date, end_date, environment (set prod). start_date = first activity day + 1, end_date = last activity day + 1.
# AVOID the scheduled runs: about 16:15-17:30 UTC and 03:30-04:15 UTC.
# SIDE EFFECTS: AVOD part is recomputed from today's Snowflake data (small shifts on old days possible); the token-level job also
#       rewrites prod.agg.agg_sctv_wfp_revenue_daily_token_level_v1 for the day (table names are fixed to prod in its code).
# NOT VALIDATED: the job trigger (one-day test first). 12-03 revenue (708,698) is a separate unexplained issue and may change on rerun.
from datetime import date, timedelta
import time
from databricks.sdk import WorkspaceClient

# ---------------- SETTINGS (only edit this block) ----------------
APPLY = False                  # False = show current numbers only. True = run the jobs.
START = date(2026, 11, 20)     # test: START = END. full run: START = date(2026, 11, 4), END = date(2026, 12, 7)
END   = date(2026, 11, 20)
# -----------------------------------------------------------------
DAILY_JOB_NAME = "02_agg_sctv_ss_wfp_revenue_reporting_daily_v3 [prod]"
TOKEN_JOB_NAME = "03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1"
DAILY = "prod.agg.agg_sctv_wfp_revenue_daily_v3"
POPUP = "prod.agg.agg_sctv_wfp_revenue_daily_token_level_popup_v1"
assert date(2026, 11, 4) <= START <= END <= date(2026, 12, 7)

w = WorkspaceClient()

def job_id_by_name(name):
    found = [j for j in w.jobs.list(name=name) if j.settings and j.settings.name == name]
    assert len(found) == 1, f"expected exactly one job named {name}, found {len(found)}"
    return found[0].job_id

def run_job(job_id, activity_date):
    params = {"environment": "prod", "process_date": str(activity_date + timedelta(days=1))}
    for attempt in range(6):
        try:
            try:
                waiter = w.jobs.run_now(job_id=job_id, notebook_params=params)
            except Exception as e:
                if "concurrent" in str(e).lower():
                    raise
                print("notebook_params not accepted, trying job_parameters:", str(e)[:300])
                waiter = w.jobs.run_now(job_id=job_id, job_parameters=params)
            run = waiter.result()
            state = run.state.result_state.value if run.state and run.state.result_state else str(run.state)
            assert state == "SUCCESS", f"job {job_id} for activity_date {activity_date} ended with {state}"
            return
        except Exception as e:
            if "concurrent" in str(e).lower() and attempt < 5:
                print("job is busy (maybe its scheduled run), waiting 5 minutes"); time.sleep(300); continue
            raise

def daily_metrics(d):
    return spark.sql(f"""
        SELECT count(*) AS rows_, coalesce(sum(revenue), 0) AS revenue,
               100.0 * coalesce(sum(CASE WHEN backend IN ('live','pluto') AND dl_channel_category IS NULL THEN revenue END), 0)
                     / nullif(sum(CASE WHEN backend IN ('live','pluto') THEN revenue END), 0) AS pct_no_category,
               100.0 * coalesce(sum(CASE WHEN backend IN ('live','pluto') AND dl_channel_name = 'unknown_channel_name' THEN revenue END), 0)
                     / nullif(sum(CASE WHEN backend IN ('live','pluto') THEN revenue END), 0) AS pct_unknown_name
        FROM {DAILY} WHERE activity_date = DATE'{d}'""").first()

def popup_metrics(d):
    return spark.sql(f"SELECT count(*) AS rows_, coalesce(sum(revenue), 0) AS revenue FROM {POPUP} WHERE activity_date = DATE'{d}'").first()

def f(x): return "n/a" if x is None else f"{x:.2f}"

days = [START + timedelta(days=i) for i in range((END - START).days + 1)]
print(f"APPLY={APPLY} window={START}..{END}")
before = {}
for d in days:
    m, p = daily_metrics(d), popup_metrics(d)
    before[d] = (m, p)
    print(f"{d} daily_v3: rows={m.rows_:,} revenue={m.revenue:,.0f} no_category={f(m.pct_no_category)}% unknown_name={f(m.pct_unknown_name)}% | popup rows={p.rows_:,}")

if APPLY:
    # the v1 EPG category must be filled first, otherwise a re-run gives the same missing categories
    share = spark.sql("SELECT avg(CASE WHEN category IS NULL OR size(category) = 0 THEN 1.0 ELSE 0.0 END) AS s "
                      "FROM prod.agg.watchfreeplus_current_channels_tbl WHERE is_current = true").first().s
    assert share < 0.05, f"{share:.0%} of current channels still have no category - finish the v1 category fix first"
    daily_id, token_id = job_id_by_name(DAILY_JOB_NAME), job_id_by_name(TOKEN_JOB_NAME)
    for d in days:
        run_job(daily_id, d)
        m = daily_metrics(d)
        b = before[d][0]
        assert m.rows_ > 0, f"{d}: daily v3 has no rows after the run"
        assert m.revenue >= 0.8 * b.revenue, f"{d}: revenue fell from {b.revenue:,.0f} to {m.revenue:,.0f}"
        assert m.pct_no_category is None or m.pct_no_category < 5, f"{d}: {f(m.pct_no_category)}% of live revenue still has no category"
        run_job(token_id, d)
        p = popup_metrics(d)
        print(f"{d} done | daily_v3 revenue {b.revenue:,.0f} -> {m.revenue:,.0f} | no_category {f(b.pct_no_category)}% -> {f(m.pct_no_category)}% | "
              f"unknown_name {f(b.pct_unknown_name)}% -> {f(m.pct_unknown_name)}% | popup rows {before[d][1].rows_:,} -> {p.rows_:,}")
    print("ALL DAYS DONE")
