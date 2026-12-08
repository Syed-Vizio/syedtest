> **History chain (FIRST file)** | Index: genie-sessions/INDEX.md | Previous: (none) | Next: genie-sessions/2026-12-08-epg-backfill-order.md | **Latest - read this too for where we left off: genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md**

# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (last updated 2026-12-02T16:16 UTC)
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

## CORRECTION LOG (read this — prevents re-making past mistakes)

**2026-12-02T16:16 UTC — H1-5 mischaracterized as "backfill," corrected to "single rerun":**
- Original (wrong) claim: `epg_channels_to_category_history_table` needs a "backfill Oct 27–present" (date-range reruns).
- Root cause of the mistake: pattern-matched H1-5 against H1-6/H1-9 (which ARE genuinely incremental via `replaceWhere`) without reading H1-5's actual code first.
- Verified fix: read `dbx_etl/epg/wfplus_epg_channels_history_v2/channels_to_category_history_table.py` in full. It ends with:
  ```python
  epg_channels_category_history_df.write.format("delta").mode("overwrite").saveAsTable(epg_airings_to_category_historical_mapping)
  ```
  Pure full-table overwrite, no `replaceWhere`, no date filter. It reprocesses the ENTIRE `watchfreeplus_channels_historical_tbl_v2` source table on every run and rebuilds the ENTIRE output table. There is no "backfill window" — one rerun after the source fix (Steps 2-6) fully corrects all history in one shot.
- **H1-5 is corrected to: single rerun, no backfill loop, no date range.**

**2026-12-02T16:16 UTC — H1-8 re-verified, confirmed correct as originally stated:**
- Read `dbx_etl/epg/wfplus_epg_channels_history_v2/category_id_to_name_mapping.py` in full.
- It also does full-table read + full-table SCD2 MERGE (no date filter) for `epg_category_to_name_mapping_tbl`, PLUS a second MERGE at the end that backfills `category_id` directly onto the history table itself (`WHERE a.category_id is null`).
- Does NOT use `created_date` or `is_current` at all — filters only on `category_id is not null`. Independent of both bugs.
- **H1-8 confirmed: single rerun, no code change. Run it AFTER Step 2 (is_current restore) so the 361 restored channels can get their category_id backfilled by this job's second MERGE.**

**2026-12-02T16:01 UTC — Checked the other 5 NULL columns (`channel_set_id`, `channel_configuration_id`, `published_date`, `locked`, `alias_name`):**
- Column lineage + query history confirmed: all 5 flow as pure pass-through into the 4 current-channel tables (H1-1 through H1-4), no filter/join/business-logic usage anywhere.
- Found one external consumer: Delta Share `datalake_ati_datashare.prod.watchfreeplus_current_channels_ota_and_epg_v2` (ati_breck_* catalogs, different team) — but all usage of these 5 specific columns by that team stopped Oct 13, 2026 (before the bug), looks like dead/exploratory dev work, not an active pipeline.
- The one ACTIVE `ati_breck_prod` query (`blend_ds_supply_mapping`, 95 runs, still running) selects `epg_channel_name`, not these 5 columns.
- **Conclusion: no additional downstream backfill/rerun needed because of these 5 columns. They were already an accepted NULL limitation per the original PR design, and nothing consumes them meaningfully.**

---

## VALIDATION METHODOLOGY (completed 2026-12-01T22:58 UTC)

All verification queries were validated using BOTH positive and negative controls, run multiple times:
- **Positive control**: ran verification queries against `dev.agg.watchfreeplus_channels_historical_tbl_v2_clone` (already has MERGE + backfill applied) — confirmed they report success (917 current, 0 closed, 0 null) consistently across 2 separate runs.
- **Negative control**: ran the SAME verification queries against unfixed prod — confirmed they correctly report the problem (556 current, 361 closed, 1267 null), proving the queries have real discriminating power, not hardcoded good values.
- **Idempotency test**: confirmed re-running the Step 2 MERGE source subquery and Step 4 UPDATE filter against the already-fixed clone both return 0 rows — safe to re-run without side effects.
- **Schema compatibility**: confirmed via DESCRIBE TABLE that `is_current` (boolean), `created_date`/`insert_ts`/`update_ts` (timestamp), `airings_key`/`source_api` (string) have IDENTICAL types in v1 and v2 — the same SQL works unmodified on both tables.
- **Cross-check via 2 independent query constructions**: HAVING/subquery method and LEFT JOIN method both returned 361 for both tables, 3 separate times each.
- **Hole-hunting (2026-12-01T22:58 UTC)**: checked for NULL is_current / NULL insert_ts/update_ts (0 found, both tables — not a risk). Checked pipeline run cadence: v2 runs ~2x/day with ~12hr gaps (08:10, 20:10 UTC); v1 runs ~5-6x/day with ~4hr gaps (03:10, 07:08, 11:12, 15:09, 19:08 UTC). Real finding: narrow race-condition risk if manual MERGE/UPDATE collides with a scheduled pipeline run — Delta Lake's optimistic concurrency would cause a transient failure (not data corruption); mitigation is to time execution right after a known run, or just retry on failure (confirmed idempotent).

All numbers below are triple/quadruple validated as of 2026-12-01T22:53 UTC (re-confirm before executing — counts drift daily).

| Metric | v2 | v1 |
|---|---|---|
| Total distinct channels | 917 | 917 |
| Currently active (is_current=true) | 556 | 556 |
| Permanently closed (to restore) | 361 | 361 |
| created_date rows to backfill | 1,267 | 1,276 |
| NULL airings_key anywhere | 0 | 0 |
| Existing duplicate current rows | 0 | 0 |
| Overlap of closed channels between v1 and v2 | 360 of 361 identical |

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

See full hop-1/hop-2 action plan below (H1-5 and H1-8 CORRECTED this update).

---

## Full Downstream Action Plan (Step 9)

### HOP 1 — Direct downstream of v2 and v1 history tables

| # | Table | Job | Action needed | How | Code-verified? |
|---|---|---|---|---|---|
| H1-1 | `prod.agg.watchfreeplus_current_channels_tbl_v2` | `03_epg_watchfreeplus_channels_historical_and_current_v2` | Single rerun — auto-corrects | Trigger job | Yes (full overwrite) |
| H1-2 | `prod.agg.watchfreeplus_current_channels_tbl` | `03_epg_watchfreeplus_channels_historical_and_current` | Single rerun — auto-corrects | Trigger job | Yes (full overwrite) |
| H1-3 | `prod.agg.watchfreeplus_current_channels_ota_and_epg_v2` | `wfplus_current_and_historical_ota_v2` | Single rerun — auto-corrects | Trigger job | Yes (full overwrite) |
| H1-4 | `prod.agg.watchfreeplus_current_channels_ota_and_epg` | `wfplus_current_and_historical_ota` | Single rerun — auto-corrects | Trigger job | Yes (full overwrite) |
| H1-5 | `prod.agg.epg_airings_to_category_historical_mapping` | `epg_channels_to_category_history_table` | **CORRECTED: Single rerun — NOT a backfill.** Full table overwrite (`mode("overwrite")`, no `replaceWhere`), reprocesses entire source table every run. No code change. | Trigger job once after Steps 2-6 | **Yes — read full source `channels_to_category_history_table.py` 2026-12-02** |
| H1-6 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2` | `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` | Backfill Nov 6–Dec 2 (genuinely incremental via process_date param) | Orchestrator notebook: start_date=2026-11-06, end_date=2026-12-02, environment=prod | Yes (read full notebook source) |
| H1-7 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2_popup` | Same job as H1-6 | Same run as H1-6 | — | Yes |
| H1-8 | `prod.agg.epg_category_to_name_mapping_tbl` | `epg_category_id_to_name_mapping_job` | Single rerun — auto-corrects (full-table MERGE + history table category_id backfill, no date filter, no code change). Run AFTER Step 2 (is_current restore) so restored channels get category_id filled. | Trigger job once after Step 2 | **Yes — read full source `category_id_to_name_mapping.py` 2026-12-02** |
| H1-9 | `prod.clean.clean_sctv_esn_app_channel_v1` | `02_clean_sctv_esn_app_channel` | Backfill Oct 27–Dec 1 (genuinely incremental via replaceWhere landing_date) | Rerun per landing_date via process_date parameter | Yes (read full notebook source, uses `get_channel_mapping_by_process_date` + `replaceWhere`) |

### HOP 2 — Downstream of hop-1 tables

| # | Hop-1 source | Table | Job | Action | How |
|---|---|---|---|---|---|
| H2-1 | H1-6/H1-7 | `prod.agg.agg_sctv_wfp_revenue_daily_v3` | `02_agg_sctv_ss_wfp_revenue_reporting_daily_v3` | Backfill | Rerun after H1-6 |
| H2-2 | H1-6/H1-7 | `prod.agg.agg_sctv_wfp_revenue_daily_token_level_popup_v1` | `03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1` | Backfill | Rerun after H1-6 |
| H2-3 | H1-6 | `prod.agg.sctv_wfp_revenue_daily_finance_v1` | DBSQL view | Auto-corrects | No action |
| H2-4 | H1-1 | `prod.clean.project_horizon_base_v1` | `01_project_horizon_base_table_v1` | Rerun | After H1-1 |
| H2-5 | H1-5+H1-8 | `prod.agg.wfp_mobile_live_channel_sessions_pip_and_guide` | `03_dbx_wfp_mobile_channel_and_wf+_sessionization_v1` | Single rerun (both upstream sources are now full-overwrite, not incremental) | After H1-5 and H1-8 |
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

## Checklist Status — as of 2026-12-02T16:16 UTC

| # | Action | v2 Clone | v2 Prod | v1 Prod |
|---|---|---|---|---|
| 1 | Verify channels to restore | ✅ 361 | ✅ 361 (live) | ✅ 361 (live) |
| 2 | MERGE restore is_current=true | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 3 | Verify post-restore | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 4 | Rebuild current table | ⬜ Skip | ⬜ TODO | ⬜ TODO |
| 5-8 | Code fix (3 changes, 1 file) | N/A | ⬜ TODO (covers both) | |
| 6 | created_date backfill | ✅ DONE | ⬜ TODO (1,267) | ⬜ TODO (1,276) |
| 7 | Verify 0 NULL created_date | ✅ DONE | ⬜ TODO | ⬜ TODO |
| 9 | Downstream reruns (H1-5, H1-8 corrected to single rerun; others unchanged) | N/A | ⬜ TODO | ⬜ TODO |

All verification query logic validated 3-4x via positive control (clone), negative control (unfixed prod), idempotency tests, and schema compatibility checks. Hole-hunting completed (pipeline run cadence / concurrency risk documented). H1-5 and H1-8 downstream characterization code-verified against actual notebook source 2026-12-02. Ready for prod execution.

> NOTE (added 2026-12-08): this checklist is STALE. The restore and created_date backfill on prod v1 and v2 were done on 2026-12-07 (see genie-sessions/2026-12-08-epg-backfill-order.md). Current state is in the LATEST file named in INDEX.md.

---

## How to Resume
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**
