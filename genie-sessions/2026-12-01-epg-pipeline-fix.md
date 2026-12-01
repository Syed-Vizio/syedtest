# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (last updated 2026-12-01T22:58 UTC)
**Author:** Syed Sharjeelullah
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## AGENT INSTRUCTIONS (read this first)

You are resuming an active investigation with Syed. Read this entire file before responding. Check the checklist status at the bottom. Do not re-explain things already established here unless asked.

---

## Background

- `created_date` stopped being populated in `prod.agg.watchfreeplus_channels_historical_tbl_v2` from 2026-10-27 and in v1 from 2026-11-05.
- Root cause: EPG pipeline redesign (PR #2413, merged Oct 26) replaced ChannelSetAlias + ChannelSet APIs with single `sourcechannels` API.
- **CRITICAL: Both v1 job and v2 job run the SAME notebook file**: `dbx_etl/epg/wfplus_epg_channels_history_v2/03_wfplus_epg_channels_current_repo_v2.1.py`. Table names are passed via widgets (`channels_history_tbl`), not hardcoded. One code fix covers both jobs.
- New API has no channel-set metadata — `created_date`, `published_date`, `channel_set_id`, `channel_configuration_id`, `locked`, `alias_name` written as NULL.
- New API rows tagged with `source_api = 'sourcechannels'`.
- Two bugs: (1) 361 channels wrongly closed (is_current=false) in BOTH v1 and v2 (360 of 361 are the same channels), (2) created_date NULL since Oct 27 (v2) / Nov 5 (v1).
- Both bugs independent. Fix Bug 1 first.

---

## VALIDATION METHODOLOGY (completed 2026-12-01T22:58 UTC)

All verification queries were validated using BOTH positive and negative controls, run multiple times:
- **Positive control**: ran verification queries against `dev.agg.watchfreeplus_channels_historical_tbl_v2_clone` (already has MERGE + backfill applied) — confirmed they report success (917 current, 0 closed, 0 null) consistently across 2 separate runs.
- **Negative control**: ran the SAME verification queries against unfixed prod — confirmed they correctly report the problem (556 current, 361 closed, 1267 null), proving the queries have real discriminating power, not hardcoded good values.
- **Idempotency test**: confirmed re-running the Step 2 MERGE source subquery and Step 4 UPDATE filter against the already-fixed clone both return 0 rows — safe to re-run without side effects.
- **Schema compatibility**: confirmed via DESCRIBE TABLE that `is_current` (boolean), `created_date`/`insert_ts`/`update_ts` (timestamp), `airings_key`/`source_api` (string) have IDENTICAL types in v1 and v2 — the same SQL works unmodified on both tables.
- **Cross-check via 2 independent query constructions**: HAVING/subquery method and LEFT JOIN method both returned 361 for both tables, 3 separate times each.

All numbers below are triple/quadruple validated as of 2026-12-01T22:53 UTC.

| Metric | v2 | v1 |
|---|---|---|
| Total distinct channels | 917 | 917 |
| Currently active (is_current=true) | 556 | 556 |
| Permanently closed (to restore) | 361 | 361 |
| created_date rows to backfill | 1,267 | 1,276 |
| NULL airings_key anywhere | 0 | 0 |
| Existing duplicate current rows | 0 | 0 |
| Overlap of closed channels between v1 and v2 | 360 of 361 identical |

**Note:** counts for "channels to restore" and "created_date to backfill" drift slightly over time since the broken pipeline keeps running daily. Always re-run the Step 1 and Step 4 verification queries immediately before executing the actual MERGE/UPDATE — do not rely on cached numbers from this file.

---

## FINAL VALIDATED SOLUTION

### Phase 1 — Code Fix (ONE file fixes both v1 and v2 jobs)

File: `dbx_etl/epg/wfplus_epg_channels_history_v2/03_wfplus_epg_channels_current_repo_v2.1.py`

```python
# Change 1 — stop auto-closing channels not returned by the new API
close_removed_channels = get_param("close_removed_channels", "false").lower() == "true"

# Change 2 — remove created_date from the unavailable-columns list
UNAVAILABLE_COLUMNS = ["channel_set_id", "channel_configuration_id", "published_date", "locked", "alias_name"]

# Change 3 — populate created_date going forward, inside build_scd_frame()
def build_scd_frame(channels_df, target_schema=None):
    df = channels_df
    if target_schema is not None:
        df = align_to_history_schema(df, target_schema)
    ts = F.current_timestamp()
    return (
        df.withColumn("is_current", F.lit(True))
        .withColumn("scd2_hash", F.xxhash64(*[F.col(c) for c in mapping_tbl]))
        .withColumn("update_ts", ts)
        .withColumn("insert_ts", ts)
        .withColumn("created_date", ts)   # ADD — keep OUT of mapping_tbl/SCD2 hash
        .withColumn("channel_set_env", F.lit(channel_set_env))
    )
```
Deploy once. Both v1 job (`03_epg_watchfreeplus_channels_historical_and_current`, job_id 869929009804462) and v2 job (`03_epg_watchfreeplus_channels_historical_and_current_v2`, job_id 694528883542855) pick it up on next run since they share this file.

### Phase 2 — Data Fix on V2

```sql
-- V2 Step 1: Verify (re-run immediately before executing, numbers drift)
SELECT COUNT(*) AS channels_to_restore
FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
      GROUP BY airings_key HAVING MAX(CAST(is_current AS INT)) = 0);

-- V2 Step 2: MERGE restore (idempotent — safe to re-run, returns 0 affected if already applied)
MERGE INTO prod.agg.watchfreeplus_channels_historical_tbl_v2 AS target
USING (
  SELECT airings_key, insert_ts, update_ts
  FROM (
    SELECT airings_key, insert_ts, update_ts,
      ROW_NUMBER() OVER (PARTITION BY airings_key ORDER BY insert_ts DESC, update_ts DESC) AS rn
    FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
    WHERE is_current = false
      AND airings_key NOT IN (SELECT DISTINCT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2 WHERE is_current = true)
  ) ranked WHERE rn = 1
) AS source
ON target.airings_key = source.airings_key AND target.insert_ts = source.insert_ts
   AND target.update_ts = source.update_ts AND target.is_current = false
WHEN MATCHED THEN UPDATE SET is_current = true, update_ts = current_timestamp();

-- V2 Step 3: Verify restore (validated via positive+negative control: reports 917/0 after fix, 556/361 before)
SELECT COUNT(DISTINCT airings_key) AS total_current,
  (SELECT COUNT(*) FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
   GROUP BY airings_key HAVING MAX(CAST(is_current AS INT)) = 0)) AS still_closed
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2 WHERE is_current = true;
-- Expect after fix: total_current = 917, still_closed = 0

-- V2 Step 4: Backfill created_date (idempotent — re-run safe, returns 0 if already applied)
UPDATE prod.agg.watchfreeplus_channels_historical_tbl_v2
SET created_date = insert_ts
WHERE source_api = 'sourcechannels' AND created_date IS NULL;

-- V2 Step 5: Verify backfill (validated via positive+negative control)
SELECT SUM(CASE WHEN created_date IS NULL THEN 1 ELSE 0 END) AS still_null
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2 WHERE source_api = 'sourcechannels';
-- Expect after fix: 0

-- V2 Step 6: Rebuild current table
-- Trigger job 03_epg_watchfreeplus_channels_historical_and_current_v2
```

### Phase 3 — Data Fix on V1 (identical pattern, schema-validated compatible)

```sql
-- V1 Step 1: Verify
SELECT COUNT(*) AS channels_to_restore
FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl
      GROUP BY airings_key HAVING MAX(CAST(is_current AS INT)) = 0);

-- V1 Step 2: MERGE restore
MERGE INTO prod.agg.watchfreeplus_channels_historical_tbl AS target
USING (
  SELECT airings_key, insert_ts, update_ts
  FROM (
    SELECT airings_key, insert_ts, update_ts,
      ROW_NUMBER() OVER (PARTITION BY airings_key ORDER BY insert_ts DESC, update_ts DESC) AS rn
    FROM prod.agg.watchfreeplus_channels_historical_tbl
    WHERE is_current = false
      AND airings_key NOT IN (SELECT DISTINCT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl WHERE is_current = true)
  ) ranked WHERE rn = 1
) AS source
ON target.airings_key = source.airings_key AND target.insert_ts = source.insert_ts
   AND target.update_ts = source.update_ts AND target.is_current = false
WHEN MATCHED THEN UPDATE SET is_current = true, update_ts = current_timestamp();

-- V1 Step 3: Verify restore
SELECT COUNT(DISTINCT airings_key) AS total_current,
  (SELECT COUNT(*) FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl
   GROUP BY airings_key HAVING MAX(CAST(is_current AS INT)) = 0)) AS still_closed
FROM prod.agg.watchfreeplus_channels_historical_tbl WHERE is_current = true;
-- Expect after fix: total_current = 917, still_closed = 0

-- V1 Step 4: Backfill created_date
UPDATE prod.agg.watchfreeplus_channels_historical_tbl
SET created_date = insert_ts
WHERE source_api = 'sourcechannels' AND created_date IS NULL;

-- V1 Step 5: Verify backfill
SELECT SUM(CASE WHEN created_date IS NULL THEN 1 ELSE 0 END) AS still_null
FROM prod.agg.watchfreeplus_channels_historical_tbl WHERE source_api = 'sourcechannels';
-- Expect after fix: 0

-- V1 Step 6: Rebuild current table
-- Trigger job 03_epg_watchfreeplus_channels_historical_and_current
```

### Phase 4 — Downstream reruns (after both v1 and v2 are fixed)

See full hop-1/hop-2 action plan below (unchanged from prior save).

---

## Full Downstream Action Plan (Step 9)

### HOP 1 — Direct downstream of v2 and v1 history tables

| # | Table | Job | Action needed | How |
|---|---|---|---|---|
| H1-1 | `prod.agg.watchfreeplus_current_channels_tbl_v2` | `03_epg_watchfreeplus_channels_historical_and_current_v2` | Rerun once — auto-corrects | Trigger job |
| H1-2 | `prod.agg.watchfreeplus_current_channels_tbl` | `03_epg_watchfreeplus_channels_historical_and_current` | Rerun once — auto-corrects | Trigger job |
| H1-3 | `prod.agg.watchfreeplus_current_channels_ota_and_epg_v2` | `wfplus_current_and_historical_ota_v2` | Rerun once — auto-corrects | Trigger job |
| H1-4 | `prod.agg.watchfreeplus_current_channels_ota_and_epg` | `wfplus_current_and_historical_ota` | Rerun once — auto-corrects | Trigger job |
| H1-5 | `prod.agg.epg_airings_to_category_historical_mapping` | `epg_channels_to_category_history_table` | Backfill Oct 27–present | Rerun job for backfill window |
| H1-6 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2` | `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` | Backfill Nov 6–Dec 2 | Orchestrator notebook: start_date=2026-11-06, end_date=2026-12-02, environment=prod |
| H1-7 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2_popup` | Same job as H1-6 | Same run as H1-6 | — |
| H1-8 | `prod.agg.epg_category_to_name_mapping_tbl` | `epg_category_id_to_name_mapping_job` | Rerun once — auto-corrects | Trigger job |
| H1-9 | `prod.clean.clean_sctv_esn_app_channel_v1` | `02_clean_sctv_esn_app_channel` | Backfill Oct 27–Dec 1 | Rerun per landing_date via process_date parameter |

### HOP 2 — Downstream of hop-1 tables

| # | Hop-1 source | Table | Job | Action | How |
|---|---|---|---|---|---|
| H2-1 | H1-6/H1-7 | `prod.agg.agg_sctv_wfp_revenue_daily_v3` | `02_agg_sctv_ss_wfp_revenue_reporting_daily_v3` | Backfill | Rerun after H1-6 |
| H2-2 | H1-6/H1-7 | `prod.agg.agg_sctv_wfp_revenue_daily_token_level_popup_v1` | `03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1` | Backfill | Rerun after H1-6 |
| H2-3 | H1-6 | `prod.agg.sctv_wfp_revenue_daily_finance_v1` | DBSQL view | Auto-corrects | No action |
| H2-4 | H1-1 | `prod.clean.project_horizon_base_v1` | `01_project_horizon_base_table_v1` | Rerun | After H1-1 |
| H2-5 | H1-5+H1-8 | `prod.agg.wfp_mobile_live_channel_sessions_pip_and_guide` | `03_dbx_wfp_mobile_channel_and_wf+_sessionization_v1` | Backfill | After H1-5 |
| H2-7 | H1-3 | `prod.agg.niffler_session_with_channel_names_v1` | View | Auto-corrects | No action |
| H2-8 | H1-3 | `prod.agg.niffler_session_by_videostate_with_channel_names_v1` | View | Auto-corrects | No action |
| H2-9 | H1-9 | `prod.sample.clean_sctv_esn_app_channel_1pct_token` | `03_clean_sctv_esn_app_channel_sample` | Backfill | After H1-9 |
| H2-10 | H1-9 | `prod.agg.viewing_sessions_attribution_v1` | `02_viewing_sessions_attribution_v1` | No action | Doesn't use epg columns |
| H2-11 | H1-9 | `prod.agg.sctv_activity_daily_v1` | `sctv_daily_table_job` | No action | Uses ESN/token only |
| H2-12 | H1-6 | `ati_breck_prod.dim_prod.blend_ds_supply_mapping` | `blend_dim_dsSupplyMapping_prod` | Rerun | After H1-6 |

### Special case: Experian Demographics (Snowflake)

File: `dags/watchfreeplus/WF_experian_demographics_report/scripts/agg_wfp_channel_demographics_experian_summary_v1.sql`
DAG schedule: `0 17 2 * *` (2nd of month, 5pm MT). Hardcoded 1-month lookback, no date param.

| Month | Action |
|---|---|
| October 2026 | Manually re-run both SQL scripts in Snowflake with Oct date range after fixes |
| November 2026 | Steps 2+6 must complete before Dec 2 5pm MT — DAG runs automatically |

---

## Checklist Status — as of 2026-12-01T22:58 UTC

| # | Action | v2 Clone | v2 Prod | v1 Prod |
|---|---|---|---|---|
| 1 | Verify channels to restore | ✅ 361 | ✅ 361 (live) | ✅ 361 (live) |
| 2 | MERGE restore is_current=true | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 3 | Verify post-restore | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 4 | Rebuild current table | ⬜ Skip | ⬜ TODO | ⬜ TODO |
| 5-8 | Code fix (3 changes, 1 file) | N/A | ⬜ TODO (covers both) | |
| 6 | created_date backfill | ✅ DONE | ⬜ TODO (1,267) | ⬜ TODO (1,276) |
| 7 | Verify 0 NULL created_date | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 9 | Downstream reruns | N/A | ⬜ TODO | ⬜ TODO |

All verification query logic validated 3-4x via positive control (clone), negative control (unfixed prod), idempotency tests, and schema compatibility checks. Ready for prod execution.

---

## How to Resume
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**
