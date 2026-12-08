# Databricks notebook source
# SAVED 2026-12-08 by Genie. Part of: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md
# PURPOSE: refresh prod.sample.clean_sctv_esn_app_channel_1pct_token for landing days 2026-10-28..2026-12-06
#          (40 of 41 days were stale: old epg_channel_name / epg_channel_category, 58,590,275 stale rows at 20:50 UTC 12-08).
# HOW: the sample job (03_clean_sctv_esn_app_channel_sample, id 209980428357061) rebuilds ONE landing_date per run:
#      params environment=prod, process_date = landing_date + 1. It overwrites that day only (replaceWhere), then OPTIMIZE + VACUUM.
#      This notebook triggers the job once per day and checks the result against the as-of channel mapping.
# STEPS: 1) run with APPLY=False and read the numbers (11-20 should show 1,439,878 stale rows)
#        2) APPLY=True with START=END=2026-11-20, must end "stale ... -> 0"
#        3) START=2026-10-28, END=2026-12-06, APPLY=True
# NOT VALIDATED (cannot be run by the author tool): the job trigger itself. Step 2 is the one-day test.
from datetime import date, datetime, timedelta, timezone
import time
from databricks.sdk import WorkspaceClient

# ---------------- SETTINGS (only edit this block) ----------------
APPLY = False                 # False = checks only. True = trigger the sample job runs.
START = date(2026, 11, 20)    # step 2: test one day (START = END). step 3: START = date(2026, 10, 28), END = date(2026, 12, 6)
END   = date(2026, 11, 20)
# -----------------------------------------------------------------
JOB_ID  = 209980428357061     # 03_clean_sctv_esn_app_channel_sample (prod)
SAMPLE  = "prod.sample.clean_sctv_esn_app_channel_1pct_token"
MAIN    = "prod.clean.clean_sctv_esn_app_channel_v1"
HISTORY = "prod.agg.watchfreeplus_channels_historical_tbl_v2"
assert date(2026, 10, 28) <= START <= END <= date(2026, 12, 6)

def mapping_sql(d):
    return f"""SELECT airings_key, channel_name, category_list AS cat FROM (
        SELECT airings_key, channel_name, category_list,
               row_number() OVER (PARTITION BY airings_key
                                  ORDER BY created_date DESC, insert_ts DESC, update_ts DESC) AS rn
        FROM {HISTORY} WHERE created_date <= TIMESTAMP'{d} 00:00:00') WHERE rn = 1"""

def check(d):
    return spark.sql(f"""
        WITH m AS ({mapping_sql(d)}),
        g AS (SELECT airingsKey, epg_channel_name, epg_channel_category, count(*) AS n
              FROM {SAMPLE}
              WHERE landing_date = DATE'{d}' AND airingsKey IS NOT NULL
                AND coalesce(sctv_channel_category, '') <> 'ANTENNA'
              GROUP BY airingsKey, epg_channel_name, epg_channel_category)
        SELECT (SELECT count(*) FROM {SAMPLE} WHERE landing_date = DATE'{d}') AS rows_,
               coalesce(sum(n), 0) AS key_rows,
               coalesce(sum(CASE WHEN m.airings_key IS NOT NULL
                    AND NOT (g.epg_channel_name <=> m.channel_name AND g.epg_channel_category <=> m.cat)
                    THEN n ELSE 0 END), 0) AS pending,
               coalesce(sum(CASE WHEN m.airings_key IS NULL AND g.epg_channel_name IS NOT NULL
                    THEN n ELSE 0 END), 0) AS orphan_named
        FROM g LEFT JOIN m ON g.airingsKey = m.airings_key""").first()

def main_bucket0_rows(d):      # what the sample job should produce: token hash bucket 0 of the main table
    return spark.sql(f"""SELECT count(*) AS n FROM {MAIN}
                         WHERE landing_date = DATE'{d}' AND abs(xxhash64(token)) % 100 = 0""").first().n

w = WorkspaceClient()

def run_sample_job(landing_date):
    params = {"environment": "prod", "process_date": str(landing_date + timedelta(days=1))}
    for attempt in range(4):
        try:
            try:
                waiter = w.jobs.run_now(job_id=JOB_ID, notebook_params=params)
            except Exception as e:
                if "concurrent" in str(e).lower():
                    raise
                print("notebook_params not accepted, trying job_parameters:", str(e)[:300])
                waiter = w.jobs.run_now(job_id=JOB_ID, job_parameters=params)
            run = waiter.result()                       # waits until the run finishes
            state = run.state.result_state.value if run.state and run.state.result_state else str(run.state)
            assert state == "SUCCESS", f"sample job run for landing_date {landing_date} ended with {state}"
            return
        except Exception as e:
            if "concurrent" in str(e).lower() and attempt < 3:
                print("job is busy, waiting 5 minutes"); time.sleep(300); continue
            raise

days = [START + timedelta(days=i) for i in range((END - START).days + 1)]
print(f"SAMPLE={SAMPLE} APPLY={APPLY} window={START}..{END}")
plan = {}
for d in days:
    c = check(d); plan[d] = c
    print(f"{d} sample_rows={c.rows_:,} key_rows={c.key_rows:,} stale_rows={c.pending:,} orphan_named={c.orphan_named:,}")

if APPLY:
    for d in days:
        c = plan[d]
        if c.pending == 0 and c.rows_ > 0:
            print(f"{d} already correct"); continue
        run_sample_job(d)
        a = check(d)
        expected = main_bucket0_rows(d)
        assert a.pending == 0 and a.orphan_named == 0, f"{d}: still stale after rerun: {a}"
        assert abs(a.rows_ - expected) <= 0.0001 * expected, f"{d}: sample rows {a.rows_:,} differ from main bucket 0 rows {expected:,}"
        print(f"{d} refreshed | sample_rows {c.rows_:,} -> {a.rows_:,} (main bucket 0 = {expected:,}) | stale {c.pending:,} -> 0 | OK")
    left = {str(d): check(d).pending for d in days}
    print("ALL DAYS CORRECT" if all(v == 0 for v in left.values()) else f"STILL STALE: {left}")
