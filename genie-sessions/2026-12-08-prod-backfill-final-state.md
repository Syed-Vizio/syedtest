> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-h1-9-validated-plan.md | Next: genie-sessions/2026-12-08-backfill-complete-validated.md | Latest: genie-sessions/2026-12-08-backfill-complete-validated.md

> UPDATE 2026-12-08 ~10:58 UTC: the prod backfill described below has been RUN and VALIDATED (see the Next file). Statements below such as "nothing has been written to prod" are historical (as of ~07:15 UTC).

# Genie Session State - FINAL prod backfill of clean_sctv_esn_app_channel_v1 (continuation)
**Saved:** 2026-12-08 ~07:15 UTC. Continues: genie-sessions/2026-12-01-epg-pipeline-fix.md, 2026-12-08-epg-backfill-order.md, 2026-12-08-h1-9-backfill-method.md, 2026-12-08-h1-9-validated-plan.md, 2026-12-08-status-check.md
**Resume prompt:** "Continue from my last session - read genie-sessions/2026-12-08-prod-backfill-final-state.md and genie-sessions/2026-12-01-epg-pipeline-fix.md from Syed-Vizio/syedtest"
**Style the user wants:** talk in plain numbered steps (no H1-x labels), short, no markdown tables, every claim validated before giving code.

## WHERE WE ARE (one paragraph)
The EPG history tables are repaired (920 channels current, 0 closed, 0 NULL created_date; restore landed 2026-12-07). The step being worked now is backfilling epg_channel_name and epg_channel_category in prod.clean.clean_sctv_esn_app_channel_v1 for landing_date 2026-10-27..2026-12-06 with a per-day targeted MERGE. The sample apply test PASSED (user confirmed; evidence: test table dev.clean.sctv_backfill_test was dropped, which the script only does after SAMPLE TEST PASSED). The prod pre-check (APPLY=False, all 41 days) was run by the user and matched my validated numbers exactly. NEXT ACTION = run the final prod script below with APPLY=True in two batches. As of this save, NOTHING HAS BEEN WRITTEN TO PROD for this backfill.

## Facts established today (2026-12-08)
- Prod target table is an EXTERNAL (upgraded, path-based) Delta table: column mapping mode name, no deletion vectors. SHALLOW CLONE is NOT possible (error CANNOT_SHALLOW_CLONE_NON_UC_MANAGED_TABLE_AS_SOURCE_OR_TARGET). Test instead on a 1% sample table (dev.clean.sctv_backfill_test).
- The user's original test notebook issues: (1) its 11-27 MERGE targeted a partition that did not exist in the dev test table (only 11-20 existed), so it was a no-op; (2) dev test table's 11-20 data was already corrected by an earlier MERGE; (3) its fingerprint excluded the two updated columns; (4) first two cells (mobile S3 reads) and last cell (10-27 sample) are unrelated.
- Logic validated: as-of mapping = latest v2 history row per airings_key with created_date <= landing_date 00:00:00 (tie-break insert_ts DESC, update_ts DESC); updates only epg_channel_name and epg_channel_category for rows with airingsKey not null and coalesce(sctv_channel_category,'') <> 'ANTENNA'. 0 diffs vs real job output on pre-bug days (2026-08-15, 09-20, 10-10, 10-20, 10-26, 10-27) and on post-repair 12-07. Read-only simulation of the MERGE on the prod 11-20 1% sample matched the corrected dev sample on all 16,441 groups (0 mismatches). Prod 1% sample numbers: 50,617,169 rows, 6-col fingerprint 25,310,388,112,445, all-other-columns fingerprint 25,309,272,856,005,170, key_rows 11,749,222, pending 1,506,597.
- 673 created_date ties with different values exist in the history table (6 Vevo keys: 96Station_9993038/62/65/66/67/68, category MUSIC VIDEOS vs MUSIC). These keys have 0 rows in the prod table in the window, so no effect; the script still uses a deterministic tie-breaker.
- The daily job rewrites partition D-1 at about 11:2x UTC and day D at about 12:2x and 23:xx. Last write to 12-06 was 2026-12-07 11:28 (before the repair); nothing rewrites 12-06 or earlier any more, so the window 10-27..12-06 does not overlap the job. A daily DELETE with a non-partition timestamp predicate runs about 21:40-22:40 UTC: do not run MERGEs then. The script stops starting new days from 20:00 UTC.
- 10-27 needs no change (0 pending). 12-07 is already clean (written after the repair). ANTENNA rows with no name (12.5% on 10-20, 14.8% on 10-27, 21.9% on 12-07) are a separate issue, not touched.
- Jobs: 02_clean_sctv_esn_app_channel (269790854804779, prod, Airflow-triggered); 03_clean_sctv_esn_app_channel_sample (prod) job_id 209980428357061 - its parameter name process_date is NOT verified.

## Validated per-day numbers (landing_date: key_rows / pending_updates), identical in my query and the user's own prod pre-check
10-27: 1,145,709,783 / 0 | 10-28: 1,139,548,882 / 73,717,169 | 10-29: 1,135,042,660 / 75,694,452 | 10-30: 1,127,710,014 / 74,187,724 | 10-31: 1,179,559,075 / 82,719,023 | 11-01: 1,211,850,816 / 87,531,439 | 11-02: 1,177,824,219 / 86,558,959 | 11-03: 1,213,535,008 / 120,163,427 | 11-04: 1,273,961,438 / 139,351,902 | 11-05: 1,173,499,375 / 122,698,693 | 11-06: 1,167,747,848 / 122,582,765 | 11-07: 1,195,802,181 / 130,986,786 | 11-08: 1,204,725,301 / 134,946,144 | 11-09: 1,154,939,406 / 120,884,588 | 11-10: 1,159,108,042 / 101,898,122 | 11-11: 1,164,904,766 / 109,988,139 | 11-12: 1,169,437,132 / 117,228,773 | 11-13: 1,175,487,171 / 120,440,350 | 11-14: 1,264,355,628 / 133,258,618 | 11-15: 1,238,962,667 / 136,514,924 | 11-16: 1,170,961,869 / 123,010,229 | 11-17: 1,222,576,075 / 127,774,044 | 11-18: 1,186,144,656 / 126,024,062 | 11-19: 1,186,336,736 / 140,747,446 | 11-20: 1,167,934,085 / 145,062,089 | 11-21: 1,225,995,744 / 153,534,817 | 11-22: 1,258,668,964 / 176,757,471 | 11-23: 1,191,021,763 / 163,442,916 | 11-24: 1,219,611,612 / 183,741,375 | 11-25: 1,237,612,428 / 195,025,932 | 11-26: 1,280,056,060 / 206,019,182 | 11-27: 1,207,696,985 / 195,745,746 | 11-28: 1,263,921,774 / 209,412,905 | 11-29: 1,270,287,307 / 210,882,688 | 11-30: 1,215,929,815 / 195,078,892 | 12-01: 1,270,355,352 / 206,635,547 | 12-02: 1,271,357,892 / 209,411,941 | 12-03: 1,270,966,923 / 210,988,898 | 12-04: 1,265,136,874 / 214,268,952 | 12-05: 1,311,960,307 / 227,715,693 | 12-06: 1,308,560,184 / 227,907,168. orphan_named (stored name with no mapping) = 0 on all 41 days.

## What was NOT tested (be honest about this in every session)
The read-only tools cannot execute writes. The real MERGE on the prod table (about 5B rows/day, external table, column mapping) has not run: runtime unknown; possible conflict with the daily DELETE around 21:40-22:40 UTC is untested. The MERGE logic itself was proven by the sample apply test, the read-only simulation, and the EXPLAIN.

## NEXT STEPS (plain order)
1. Run the final prod script below with APPLY=True and END=date(2026,11,5) (batch 1, ~00:30-11:00 UTC window). Note total minutes. Send output.
2. Widen END to date(2026,12,6) and run again (finished days are skipped). If it will not fit before 20:00 UTC, split across days; the script stops by itself from 20:00 UTC.
3. After all days show 0 pending: re-run the 1% sample table job per landing_date (job 209980428357061, process_date = landing_date + 1) - FIRST verify in the Jobs UI that it accepts process_date.
4. Then the remaining downstream items from the earlier plan (revenue mapping Nov 6-Dec 7, daily revenue v3 then token-level popup per day, project_horizon rerun, mobile sessionization rerun, blend_ds_supply_mapping, Snowflake Experian Oct and Nov re-runs). Open item: confirm the code fix (created_date on new versions, close_removed_channels=false) is deployed.
5. Rollback for one day (if ever needed): INSERT INTO prod.clean.clean_sctv_esn_app_channel_v1 REPLACE WHERE landing_date = DATE'YYYY-MM-DD' SELECT * FROM prod.clean.clean_sctv_esn_app_channel_v1 VERSION AS OF <version printed by the script> WHERE landing_date = DATE'YYYY-MM-DD'. Never use whole-table RESTORE.

## FINAL PROD SCRIPT (validated components; write path tested only via sample test)
```python
# Databricks notebook source
# Backfill epg_channel_name / epg_channel_category in prod.clean.clean_sctv_esn_app_channel_v1
# One landing_date per MERGE, each day verified. Safe to re-run: finished days are skipped.
from datetime import date, datetime, timedelta, timezone
import time

# ---------------- SETTINGS (only edit this block) ----------------------------
APPLY = False                 # False = checks only (writes nothing). True = write.
START = date(2026, 10, 27)    # batch 1 suggestion: END = date(2026, 11, 5), then widen to 12-06
END   = date(2026, 12, 6)
# -----------------------------------------------------------------------------
TARGET  = "prod.clean.clean_sctv_esn_app_channel_v1"
HISTORY = "prod.agg.watchfreeplus_channels_historical_tbl_v2"
STOP_NEW_DAYS_FROM_UTC_HOUR = 20   # daily DELETE runs ~21:40-22:40 UTC: do not start new days from 20:00 UTC

# Verified on 2026-12-08: landing_date -> (key_rows, pending_updates)
EXPECTED = {
 "2026-10-27": (1145709783, 0),         "2026-10-28": (1139548882, 73717169),
 "2026-10-29": (1135042660, 75694452),  "2026-10-30": (1127710014, 74187724),
 "2026-10-31": (1179559075, 82719023),  "2026-11-01": (1211850816, 87531439),
 "2026-11-02": (1177824219, 86558959),  "2026-11-03": (1213535008, 120163427),
 "2026-11-04": (1273961438, 139351902), "2026-11-05": (1173499375, 122698693),
 "2026-11-06": (1167747848, 122582765), "2026-11-07": (1195802181, 130986786),
 "2026-11-08": (1204725301, 134946144), "2026-11-09": (1154939406, 120884588),
 "2026-11-10": (1159108042, 101898122), "2026-11-11": (1164904766, 109988139),
 "2026-11-12": (1169437132, 117228773), "2026-11-13": (1175487171, 120440350),
 "2026-11-14": (1264355628, 133258618), "2026-11-15": (1238962667, 136514924),
 "2026-11-16": (1170961869, 123010229), "2026-11-17": (1222576075, 127774044),
 "2026-11-18": (1186144656, 126024062), "2026-11-19": (1186336736, 140747446),
 "2026-11-20": (1167934085, 145062089), "2026-11-21": (1225995744, 153534817),
 "2026-11-22": (1258668964, 176757471), "2026-11-23": (1191021763, 163442916),
 "2026-11-24": (1219611612, 183741375), "2026-11-25": (1237612428, 195025932),
 "2026-11-26": (1280056060, 206019182), "2026-11-27": (1207696985, 195745746),
 "2026-11-28": (1263921774, 209412905), "2026-11-29": (1270287307, 210882688),
 "2026-11-30": (1215929815, 195078892), "2026-12-01": (1270355352, 206635547),
 "2026-12-02": (1271357892, 209411941), "2026-12-03": (1270966923, 210988898),
 "2026-12-04": (1265136874, 214268952), "2026-12-05": (1311960307, 227715693),
 "2026-12-06": (1308560184, 227907168),
}
assert date(2026, 10, 27) <= START <= END <= date(2026, 12, 6), "window must be inside 10-27..12-06"

# ---- Step 1: source health ---------------------------------------------------
pf = spark.sql(f"""SELECT count_if(source_api = 'sourcechannels' AND created_date IS NULL) AS null_created,
                          count(DISTINCT airings_key) AS channels FROM {HISTORY}""").first()
assert pf.null_created == 0 and pf.channels >= 900, f"history table not healthy: {pf}"

# ---- helpers -----------------------------------------------------------------
def mapping_sql(d):
    return f"""SELECT airings_key, channel_name, category_list AS cat FROM (
        SELECT airings_key, channel_name, category_list,
               row_number() OVER (PARTITION BY airings_key
                                  ORDER BY created_date DESC, insert_ts DESC, update_ts DESC) AS rn
        FROM {HISTORY} WHERE created_date <= TIMESTAMP'{d} 00:00:00') WHERE rn = 1"""

def snapshot(d):
    return spark.sql(f"""SELECT count(*) AS rows_,
                  sum(abs(xxhash64(deviceId, timestamp, eventType, esn, token, page)) % 1000000007) AS fp
                  FROM {TARGET} WHERE landing_date = DATE'{d}'""").first()

def pending(d):
    return spark.sql(f"""
        WITH m AS ({mapping_sql(d)}),
        g AS (SELECT airingsKey, epg_channel_name, epg_channel_category, count(*) AS n
              FROM {TARGET}
              WHERE landing_date = DATE'{d}' AND airingsKey IS NOT NULL
                AND coalesce(sctv_channel_category, '') <> 'ANTENNA'
              GROUP BY airingsKey, epg_channel_name, epg_channel_category)
        SELECT coalesce(sum(n), 0) AS key_rows,
               coalesce(sum(CASE WHEN m.airings_key IS NOT NULL
                    AND NOT (g.epg_channel_name <=> m.channel_name AND g.epg_channel_category <=> m.cat)
                    THEN n ELSE 0 END), 0) AS pending,
               coalesce(sum(CASE WHEN m.airings_key IS NULL AND g.epg_channel_name IS NOT NULL
                    THEN n ELSE 0 END), 0) AS orphan_named
        FROM g LEFT JOIN m ON g.airingsKey = m.airings_key""").first()

def merge_day(d):
    for attempt in range(3):
        try:
            spark.sql(f"""
                MERGE INTO {TARGET} t
                USING ({mapping_sql(d)}) m
                ON t.landing_date = DATE'{d}' AND t.airingsKey = m.airings_key
                WHEN MATCHED AND coalesce(t.sctv_channel_category, '') <> 'ANTENNA'
                     AND NOT (t.epg_channel_name <=> m.channel_name AND t.epg_channel_category <=> m.cat)
                THEN UPDATE SET t.epg_channel_name = m.channel_name,
                                t.epg_channel_category = m.cat""")
            return
        except Exception as e:
            if "Concurrent" in str(e) and attempt < 2:
                time.sleep(120); continue
            raise

days = [START + timedelta(days=i) for i in range((END - START).days + 1)]

# ---- Step 2: pre-check ALL days in the batch before writing anything ----------
print(f"TARGET={TARGET} APPLY={APPLY} window={START}..{END}")
plan = {}
for d in days:
    p = pending(d)
    plan[d] = p
    exp_rows, exp_pending = EXPECTED[str(d)]
    print(f"{d} key_rows={p.key_rows:,} pending={p.pending:,} orphan_named={p.orphan_named:,}")
    assert p.orphan_named == 0, f"{d}: stored names without a mapping - stop and investigate"
    assert p.key_rows == exp_rows, f"{d}: key_rows {p.key_rows:,} != verified {exp_rows:,} - stop"
    assert p.pending in (0, exp_pending), f"{d}: pending {p.pending:,} not 0 or verified {exp_pending:,} - stop"
print("PRE-CHECK OK")

# ---- Step 3: apply, one day at a time, each day verified ----------------------
if APPLY:
    for d in days:
        if plan[d].pending == 0:
            print(f"{d} nothing to do"); continue
        if datetime.now(timezone.utc).hour >= STOP_NEW_DAYS_FROM_UTC_HOUR:
            print(f"{d} NOT started: past {STOP_NEW_DAYS_FROM_UTC_HOUR}:00 UTC. Re-run tomorrow (00:30-11:00 UTC)."); break
        ver = spark.sql(f"DESCRIBE HISTORY {TARGET} LIMIT 1").first().version
        before = snapshot(d)
        merge_day(d)
        after, p2 = snapshot(d), pending(d)
        assert (after.rows_, after.fp) == (before.rows_, before.fp), \
            f"{d}: row set changed - roll back to version {ver}"
        assert p2.pending == 0, f"{d}: {p2.pending:,} rows still pending"
        print(f"{d} updated {plan[d].pending:,} rows | rows unchanged ({after.rows_:,}) | "
              f"rollback version (before) = {ver} | post-check OK")
    done = {str(d): pending(d).pending for d in days}
    left = {k: v for k, v in done.items() if v != 0}
    print("BATCH COMPLETE: 0 pending on every day" if not left else f"STILL PENDING (re-run later): {left}")
```

## Housekeeping
- This session's saves happen per turn when the user asks; Genie cannot run background timers (1-minute auto-save is not possible).
- All history files are linked by the chain line at their top and by genie-sessions/INDEX.md (added 2026-12-08 ~07:20 UTC). Convention for new saves is in INDEX.md.
