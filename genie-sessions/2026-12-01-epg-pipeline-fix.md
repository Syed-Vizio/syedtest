# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (last updated 2026-12-01T22:18 UTC)
**Author:** Syed Sharjeelullah
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## AGENT INSTRUCTIONS (read this first)

You are resuming an active investigation with Syed. Read this entire file before responding. Check the checklist status at the bottom. Do not re-explain things already established here unless asked.

---

## Background

- `created_date` stopped being populated in `prod.agg.watchfreeplus_channels_historical_tbl_v2` from 2026-10-27 and in v1 from 2026-11-05.
- Root cause: EPG pipeline redesign replaced ChannelSetAlias + ChannelSet APIs with single `sourcechannels` API. New API has no channel-set metadata — `created_date`, `published_date`, `channel_set_id`, `channel_configuration_id`, `locked`, `alias_name` written as NULL.
- Redesign branch: `UD-12161-epg-channels-pipeline-redesign-secret-name-fix`, notebook `03_wfplus_epg_channels_current_repo_v2.1`.
- New API rows tagged with `source_api = 'sourcechannels'`.
- Two bugs: (1) 361 channels wrongly closed (is_current=false), (2) created_date NULL for 1,249 rows since Oct 27.
- Both bugs independent. Fix Bug 1 first.
- All fixes validated on clone `dev.agg.watchfreeplus_channels_historical_tbl_v2_clone`. Prod writes pending.

---

## Source Table Fix (v2) — 9-Step Checklist

| # | Action | Clone | Prod |
|---|---|---|---|
| 1 | Verify 361 channels to restore | ✅ DONE | ✅ DONE |
| 2 | MERGE to restore is_current=true | ✅ DONE | ⬜ TODO |
| 3 | Verify post-restore (917, 0 closed, 0 dupes) | ✅ DONE | ⬜ TODO |
| 4 | Rebuild `*_current` table | ⬜ Skip | ⬜ TODO |
| 5 | `close_removed_channels=false` code fix | N/A | ⬜ TODO |
| 6 | `created_date` backfill (1,249 rows) | ✅ DONE | ⬜ TODO |
| 7 | Verify 0 NULL `created_date` | ✅ DONE | ⬜ TODO |
| 8 | Code fix: UNAVAILABLE_COLUMNS + build_scd_frame | N/A | ⬜ TODO |
| 9 | Rerun downstream jobs (see full plan below) | N/A | ⬜ TODO |

**v1 table:** NOT STARTED. Same fix applies after v2 prod is complete.
**DEADLINE:** Steps 2 + 6 must be done before Dec 2 at 5pm MT (before the Experian demographics DAG runs).

---

## Step 2 MERGE SQL (prod)
```sql
MERGE INTO prod.agg.watchfreeplus_channels_historical_tbl_v2 AS target
USING (
  SELECT airings_key, insert_ts, update_ts
  FROM (
    SELECT airings_key, insert_ts, update_ts,
      ROW_NUMBER() OVER (PARTITION BY airings_key ORDER BY insert_ts DESC, update_ts DESC) AS rn
    FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
    WHERE is_current = false
      AND airings_key NOT IN (
          SELECT DISTINCT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2 WHERE is_current = true
      )
  ) ranked WHERE rn = 1
) AS source
ON target.airings_key = source.airings_key AND target.insert_ts = source.insert_ts
   AND target.update_ts = source.update_ts AND target.is_current = false
WHEN MATCHED THEN UPDATE SET is_current = true, update_ts = current_timestamp();
-- Expected: num_affected_rows=361
```

## Step 6 UPDATE SQL (prod)
```sql
UPDATE prod.agg.watchfreeplus_channels_historical_tbl_v2
SET created_date = insert_ts
WHERE source_api = 'sourcechannels' AND created_date IS NULL;
-- Affects ~1,249 rows; idempotent
```

## Step 8 Code fixes (v2.1 notebook)
```python
# Change 1: remove created_date from UNAVAILABLE_COLUMNS
UNAVAILABLE_COLUMNS = ["channel_set_id", "channel_configuration_id", "published_date", "locked", "alias_name"]
# Change 2: add to build_scd_frame()
.withColumn("created_date", ts)   # keep OUT of mapping_tbl/SCD2 hash
# Change 3: close_removed_channels default
close_removed_channels = get_param("close_removed_channels", "false").lower() == "true"
```

---

## Full Downstream Action Plan (Step 9)

### Prerequisites before any downstream action
1. Step 2 (MERGE) done on prod v2
2. Step 6 (created_date backfill) done on prod v2
3. Snowflake mirrors sync automatically from S3 (no action needed)

---

### HOP 1 — Direct downstream of v2 and v1 history tables

| # | Table | Job | Action needed | How |
|---|---|---|---|---|
| H1-1 | `prod.agg.watchfreeplus_current_channels_tbl_v2` | `03_epg_watchfreeplus_channels_historical_and_current_v2` | **Rerun once** — auto-corrects (full overwrite) | Trigger job |
| H1-2 | `prod.agg.watchfreeplus_current_channels_tbl` | `03_epg_watchfreeplus_channels_historical_and_current` | **Rerun once** — auto-corrects | Trigger job |
| H1-3 | `prod.agg.watchfreeplus_current_channels_ota_and_epg_v2` | `wfplus_current_and_historical_ota_v2` | **Rerun once** — auto-corrects (full overwrite) | Trigger job |
| H1-4 | `prod.agg.watchfreeplus_current_channels_ota_and_epg` | `wfplus_current_and_historical_ota` | **Rerun once** — auto-corrects | Trigger job |
| H1-5 | `prod.agg.epg_airings_to_category_historical_mapping` | `epg_channels_to_category_history_table` | **Backfill** — category periods wrong since Oct 27 | Rerun job for backfill window (Oct 27 – present) |
| H1-6 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2` | `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` | **Backfill** — dl_channel_name NULL for new-API channels since Nov 5 (v1 gap) | Run orchestrator notebook with start_date=2026-11-06, end_date=2026-12-02, environment=prod |
| H1-7 | `prod.agg.agg_sctv_wfp_revenue_mapping_v2_popup` | Same job as H1-6 | **Same run as H1-6** — both tables written in one job execution | Same as H1-6 |
| H1-8 | `prod.agg.epg_category_to_name_mapping_tbl` | `epg_category_id_to_name_mapping_job` | **Rerun once** — auto-corrects (MERGE, no date dependency) | Trigger job |
| H1-9 | `prod.clean.clean_sctv_esn_app_channel_v1` | `02_clean_sctv_esn_app_channel` | **Backfill** — epg_channel_name NULL since Oct 27 | Rerun job for each landing_date Oct 27 – Dec 1 (uses process_date parameter) |

**Notes on H1-6 orchestrator:**
- Notebook: `dbx_etl/wfp_revenue_report/orchestrator_01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2.py`
- Parameters: `start_date=2026-11-06`, `end_date=2026-12-02`, `environment=prod`
- Loops day by day, calls mapping notebook with `process_date` each day
- Reads from v1 history table (not v2) — fix v1 created_date first
- MERGE is safe: new correct rows inserted, label_current() re-ranks, correct row becomes current=true

---

### HOP 2 — Downstream of hop-1 tables (prod only)

| # | Hop-1 source | Table | Job | Action needed | How |
|---|---|---|---|---|---|
| H2-1 | `agg_sctv_wfp_revenue_mapping_v2` + `_popup` | `prod.agg.agg_sctv_wfp_revenue_daily_v3` | `02_agg_sctv_ss_wfp_revenue_reporting_daily_v3` | **Backfill** — dl_channel_name flows through | Rerun after H1-6 for same date range |
| H2-2 | `agg_sctv_wfp_revenue_mapping_v2` + `_popup` | `prod.agg.agg_sctv_wfp_revenue_daily_token_level_popup_v1` | `03_agg_sctv_ss_wfp_token_level_ad_revenue_data_v1` | **Backfill** — dl_channel_name flows through | Rerun after H1-6 |
| H2-3 | `agg_sctv_wfp_revenue_mapping_v2` | `prod.agg.sctv_wfp_revenue_daily_finance_v1` | DBSQL view | **Auto-corrects** — view reads live from mapping table | No action |
| H2-4 | `watchfreeplus_current_channels_tbl_v2` | `prod.clean.project_horizon_base_v1` | `01_project_horizon_base_table_v1` | **Rerun** — uses is_current flag; 361 channels were absent since Oct 27 | Rerun after H1-1 |
| H2-5 | `epg_airings_to_category_historical_mapping` | `prod.agg.wfp_mobile_live_channel_sessions_pip_and_guide` | `03_dbx_wfp_mobile_channel_and_wf+_sessionization_v1` | **Backfill** — category periods flow through | Rerun after H1-5 for backfill window |
| H2-6 | `epg_category_to_name_mapping_tbl` | `prod.agg.wfp_mobile_live_channel_sessions_pip_and_guide` | Same job as H2-5 | **Same run as H2-5** | Same as H2-5 |
| H2-7 | `watchfreeplus_current_channels_ota_and_epg_v2` | `prod.agg.niffler_session_with_channel_names_v1` | View (notebook) | **Auto-corrects** after H1-3 | No action |
| H2-8 | `watchfreeplus_current_channels_ota_and_epg_v2` | `prod.agg.niffler_session_by_videostate_with_channel_names_v1` | View (notebook) | **Auto-corrects** after H1-3 | No action |
| H2-9 | `clean_sctv_esn_app_channel_v1` | `prod.sample.clean_sctv_esn_app_channel_1pct_token` | `03_clean_sctv_esn_app_channel_sample` | **Backfill** — epg_channel_name/category pass-through | Rerun after H1-9 for same date range |
| H2-10 | `clean_sctv_esn_app_channel_v1` | `prod.agg.viewing_sessions_attribution_v1` | `02_viewing_sessions_attribution_v1` | **No action** — does not use epg_channel columns | None |
| H2-11 | `clean_sctv_esn_app_channel_v1` | `prod.agg.sctv_activity_daily_v1` | `sctv_daily_table_job` | **No action** — uses ESN/token/device_id only | None |
| H2-12 | `agg_sctv_wfp_revenue_mapping_v2` | `ati_breck_prod.dim_prod.blend_ds_supply_mapping` | `blend_dim_dsSupplyMapping_prod` | **Rerun** — dl_channel_name/epg_channel_name flow through | Rerun after H1-6 |

---

### Special case: Experian Demographics (Snowflake — outside normal hop-1/hop-2)

**File:** `dags/watchfreeplus/WF_experian_demographics_report/scripts/agg_wfp_channel_demographics_experian_summary_v1.sql`
**DAG:** `wfp_experian_demographics_report_v1.0`, schedule `0 17 2 * *` (2nd of each month, 5pm MT)
**Uses:** `watchfreeplus_current_channels_ota_and_epg_v2` (channel names) + `watchfreeplus_epg_channels_historical_v2` (pop-up channel periods via created_date)
**Hardcoded window:** Always processes only the previous complete month. No date parameter.

| Month | Status | Action |
|---|---|---|
| October 2026 | Already written with broken channel names (ran Nov 2) | Manually re-run both SQL scripts in Snowflake with Oct date range after fixes |
| November 2026 | Not yet written | **Must complete Steps 2+6 before Dec 2 at 5pm MT** — DAG runs automatically |
| December onward | Fine | Normal scheduled runs |

---

## Execution Order

```
[PREREQUISITE] Steps 2 + 6 on prod v2 (+ v1 fix for H1-6)
    ↓
H1-1, H1-2, H1-3, H1-4, H1-8  (auto-correct reruns — trigger once)
H1-5  (epg_airings_to_category — backfill window)
H1-6 + H1-7  (revenue mapping — orchestrator backfill Nov 6 – Dec 2)
H1-9  (clean_sctv_esn_app_channel — backfill Oct 27 – Dec 1)
    ↓
H2-1, H2-2  (revenue daily — backfill after H1-6)
H2-4  (project_horizon_base — rerun after H1-1)
H2-5 + H2-6  (wfp_mobile_live_channel_sessions — backfill after H1-5)
H2-9  (sample table — backfill after H1-9)
H2-12  (blend_ds_supply_mapping — rerun after H1-6)
H2-3, H2-7, H2-8, H2-10, H2-11  (auto-correct — no action)
    ↓
Experian Oct backfill (manual Snowflake SQL)
Experian Nov — handled by Dec 2 scheduled DAG run
```

---

## How to Resume
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**
