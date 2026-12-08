# Databricks notebook source
# SAVED 2026-12-08 by Genie. Part of: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md
# PURPOSE (FALLBACK ONLY): fill the empty v1 category without any pipeline code change. It was run once on 2026-12-08 17:32 UTC
#          (1,509 history rows + 572 current rows, verified). Since PR 2563 (notebook 03_wfplus_epg_channels_current_repo_v1.1.py) is
#          running in the v1 job, it is NOT needed. Use it only if the v1 job is pointed back at v2.1 (which writes an empty category for v1).
# SAFE: idempotent (writes nothing when nothing is missing), does not touch scd2_hash, no re-versioning.
# TIMING: the v1 job runs about :09 past 03/07/11/15/19/23 UTC. With manual=true the script refuses to write in the first 35 minutes
#         of those hours. When added as a task AFTER the v1 task inside the job, set manual=false.
# ROLLBACK (valid because all these rows were NULL before):
#   UPDATE prod.agg.watchfreeplus_channels_historical_tbl SET category = NULL WHERE source_api = 'sourcechannels'
#   (the current table is rebuilt from the history table at the next v1 run)
from datetime import datetime, timezone
dbutils.widgets.text("apply", "true")
dbutils.widgets.text("manual", "true")      # set manual=false when this runs as a task inside the v1 job
APPLY  = dbutils.widgets.get("apply").lower() == "true"
MANUAL = dbutils.widgets.get("manual").lower() == "true"

V1         = "prod.agg.watchfreeplus_channels_historical_tbl"
V1_CURRENT = "prod.agg.watchfreeplus_current_channels_tbl"
V2         = "prod.agg.watchfreeplus_channels_historical_tbl_v2"

SOURCE_SQL = f"""
WITH t AS (SELECT airings_key, insert_ts, update_ts FROM {V1} WHERE source_api = 'sourcechannels' AND category IS NULL),
asof AS (SELECT t.airings_key, t.insert_ts, t.update_ts, max_by(v2.category_list, struct(v2.insert_ts, v2.update_ts)) AS asof_cat
         FROM t LEFT JOIN {V2} v2 ON v2.airings_key = t.airings_key AND v2.insert_ts <= t.insert_ts
         GROUP BY t.airings_key, t.insert_ts, t.update_ts),
cur AS (SELECT airings_key, max_by(category_list, struct(insert_ts, update_ts)) AS cur_cat FROM {V2} WHERE is_current GROUP BY airings_key)
SELECT a.airings_key, a.insert_ts, a.update_ts,
       coalesce(CASE WHEN a.asof_cat IS NOT NULL AND size(a.asof_cat) > 0 THEN a.asof_cat END, c.cur_cat) AS new_category
FROM asof a LEFT JOIN cur c ON c.airings_key = a.airings_key"""

if APPLY and MANUAL:
    now = datetime.now(timezone.utc)
    assert not (now.hour in (3, 7, 11, 15, 19, 23) and now.minute < 35), \
        "the v1 job runs at about :09 past 03/07/11/15/19/23 UTC - run this between :35 and :59 of that hour or any other hour"

src = spark.sql(SOURCE_SQL).cache()
rows = src.count()
distinct_keys = src.select("airings_key", "insert_ts", "update_ts").distinct().count()
fixable_df = src.filter("new_category IS NOT NULL AND size(new_category) > 0")
fixable = fixable_df.count()
cur_null_before = spark.sql(f"SELECT count(*) AS n FROM {V1_CURRENT} WHERE is_current = true AND category IS NULL").first().n
print(f"history rows without category={rows:,} | fixable from v2={fixable:,} | not yet in v2={rows - fixable:,} | "
      f"unique keys={distinct_keys:,} | current-table rows without category={cur_null_before:,} | apply={APPLY}")
assert distinct_keys == rows, "merge keys are not unique - stop"
if rows - fixable > 0:
    print(f"NOTE: {rows - fixable} row(s) have no category in v2 yet (brand-new channel); they are left as they are and the next run picks them up")

if APPLY:
    if fixable > 0:
        fixable_df.createOrReplaceTempView("category_repair_src")
        spark.sql(f"""
            MERGE INTO {V1} t
            USING category_repair_src s
            ON t.airings_key = s.airings_key AND t.insert_ts = s.insert_ts AND t.update_ts = s.update_ts
               AND t.source_api = 'sourcechannels' AND t.category IS NULL
            WHEN MATCHED THEN UPDATE SET t.category = s.new_category""")
    spark.sql(f"""
        MERGE INTO {V1_CURRENT} t
        USING (SELECT airings_key, category FROM {V1} WHERE is_current = true AND category IS NOT NULL) s
        ON t.airings_key = s.airings_key
        WHEN MATCHED AND t.category IS NULL THEN UPDATE SET t.category = s.category""")
    hist_left = spark.sql(f"SELECT count(*) AS n FROM {V1} WHERE source_api = 'sourcechannels' AND category IS NULL").first().n
    cur_left = spark.sql(f"SELECT count(*) AS n FROM {V1_CURRENT} WHERE is_current = true AND category IS NULL").first().n
    print(f"DONE | history rows still without category={hist_left:,} | current-table rows still without category={cur_left:,}")
