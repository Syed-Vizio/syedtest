# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (last updated 2026-12-01T15:52 UTC)
**Author:** Syed Sharjeelullah
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## AGENT INSTRUCTIONS (read this first)

You are resuming an active investigation with Syed. Read this entire file before responding. Check the checklist status at the bottom — some steps are now DONE. Pick up at the first TODO step. Do not re-explain things already established here unless asked.

---

## Background: What Was Already Known Before This Session

This Genie agent was already configured with context about the EPG pipeline issue:
- The `created_date` field stopped being populated in `prod.agg.watchfreeplus_channels_historical_tbl_v2` from 2026-10-27 and in `prod.agg.watchfreeplus_channels_historical_tbl` (v1) from 2026-11-05.
- Root cause was confirmed as an intentional code change: the EPG pipeline redesign replaced the ChannelSetAlias + ChannelSet APIs with a single `sourcechannels` API. The new API has no channel-set metadata, so `created_date`, `published_date`, `channel_set_id`, `channel_configuration_id`, `locked`, and `alias_name` were listed as unavailable and written as NULL.
- The redesign was on branch `UD-12161-epg-channels-pipeline-redesign-secret-name-fix`, notebook `03_wfplus_epg_channels_current_repo_v2.1`.
- Rows from the new API are tagged with `source_api = 'sourcechannels'`.

---

## Investigation Trail: How We Got to the 9 Steps

### Step A — User asked about the data mess from Oct 27
Syed confirmed the code change broke things from Oct 27 and wanted a fix for the history table with minimal changes, plus a plan for downstream tables. He pasted both the old code (`v2`, ChannelSet API loop) and new code (`v2.1`, sourcechannels API) for comparison.

### Step B — Code diff analysis
We compared the two notebooks side by side. Key differences found:

| Area | Old code (v2) | New code (v2.1) | Impact |
|---|---|---|---|
| API source | Two APIs: ChannelSetAlias → ChannelSet loop per ID | Single `sourcechannels` API | New API has no channel-set metadata |
| `created_date` | Read from `CreatedDate` field in ChannelSet API response | Listed in `UNAVAILABLE_COLUMNS` → written as `F.lit(None)` | Root cause of NULL gap |
| `alias_name`, `locked`, `published_date`, `channel_set_id`, `channel_configuration_id` | Read from ChannelSet API | `UNAVAILABLE_COLUMNS` → NULL | Side effects |
| SCD2 hash | Included `created_date` in `mapping_tbl` | Removed `created_date` from `mapping_tbl` | Correct — avoids phantom re-versioning |
| Channel closing | No mechanism to close channels absent from API | Added `WHEN NOT MATCHED BY SOURCE` clause (default `close_removed_channels=true`) | **Closed 361 channels incorrectly** |

### Step C — Validated channel closure numbers
```
total_distinct_airings_keys: 917
keys_with_current_true:      559
permanently_closed:          361 (no is_current=true ever)
```

### Step D — Investigated closure dates
- Small trickle of closures throughout 2023–2026 — legitimate, from old pipeline
- **2026-10-27: 356+ channels closed in a single run** — the smoking gun
- Additional closures after Oct 27 from new API churn

### Step E — Confirmed all 361 should be restored
Syed confirmed: every channel should always have its most recent version as `is_current = true`, regardless of whether the new API returns it. All 361 permanently closed channels should be restored.

Three groups within the 361:
- **339 channels**: never seen by new API (`source_api = NULL` on all rows) — restore old API row
- **22 channels**: seen by new API at some point, then closed again — restore most recent `sourcechannels` row

### Step F — created_date is INDEPENDENT of is_current
- The 361 channels to restore all have valid `created_date` (zero nulls)
- The 559 current channels are 100% NULL on `created_date`
- `created_date` not in SCD2 hash — NULL values do not trigger re-versioning
- Fix Bug 1 (is_current) first, Bug 2 (created_date) second

### Step G — Refined the MERGE approach
Simple UPDATE would flip ALL historical rows to is_current=true (wrong). Must use MERGE targeting exact row by `airings_key + insert_ts + update_ts` (most recent row per channel). Verified `update_ts` breaks all insert_ts ties — no true duplicates.

### Step H — Tested on clone, all checks passed
Created `dev.agg.watchfreeplus_channels_historical_tbl_v2_clone` as DEEP CLONE of prod.
Ran MERGE on clone: `num_affected_rows=361, num_updated_rows=361, num_deleted_rows=0, num_inserted_rows=0` ✅

Validation results on clone:
- Check 1: total_current_channels=917, old_api_current=339, new_api_current=578 ✅
- Check 2: channels_with_no_current_version=0 ✅
- Check 3: airings_keys_with_duplicate_current=0 ✅
- Check 4: total_restored=361, restored_old_api=339, restored_new_api=22, restored_but_not_most_recent_row=0 ✅

**MERGE is validated and ready to run on prod.**

### Step I — Downstream impact of NULL created_date (code-verified)
- **CRITICAL BREAK**: `prod.clean.clean_sctv_esn_app_channel_v1` — NULL rows excluded from channel mapping
- **BREAK**: `agg_sctv_wfp_revenue_mapping_v2` — gaps in `dl_channel_name`
- **BREAK**: `prod.agg.epg_airings_to_category_historical_mapping` — category periods
- **BREAK**: Snowflake views `wfp_revenue_v3`, `wfp_revenue_v2_view`, `wfp_live_channel_sessions_with_channel_names`, `wfp_live_program_sessions_with_channel_names`
- **PASS-THROUGH**: `wfplus_current_and_historical_ota` v1 & v2
- **INHERITS**: `agg_sctv_wfp_revenue_daily_v3`, `agg_sctv_wfp_revenue_daily_token_level_popup_v1`, `project_horizon_base_v1`

### Step J — created_date fix approach agreed
Synthesize `created_date` from `insert_ts` in `build_scd_frame()`. Keep it OUT of the SCD2 hash.

---

## What We Diagnosed (Summary)

Two independent bugs introduced by deploying `v2.1` on **2026-10-26**, first bad data **2026-10-27**.

### Bug 1: 361 Channels Wrongly Closed (is_current = false, no current version)
**Root cause:** New `WHEN NOT MATCHED BY SOURCE` clause closed all channels not returned by `sourcechannels` API.
**Status:** MERGE validated on clone ✅ — ready to run on prod.

### Bug 2: created_date is NULL for all 1,237 rows since Oct 27
**Root cause:** New API has no `CreatedDate` field. v2.1 writes `created_date = NULL` via `UNAVAILABLE_COLUMNS`.
**Status:** Not yet started. Fix after Bug 1 is complete on prod.

---

## Tables Affected
- `prod.agg.watchfreeplus_channels_historical_tbl_v2` (primary — v2 job) ← IN PROGRESS
- `prod.agg.watchfreeplus_channels_historical_tbl` (v1 — same issues from 2026-11-05) ← NOT STARTED YET
- Snowflake mirrors: `snowflake_prod.public.watchfreeplus_epg_channels_historical_v2` and `watchfreeplus_epg_channels_historical`

---

## Complete 9-Step Fix Checklist (v2 table)

---

### Bug 1 Fix — Steps 1–5

**Step 1 — Verify count ✅ DONE**
Result: 361 channels to restore (count evolved from 356 → 359 → 361 as daily pipeline kept closing more channels).
Key insight: original date-based filter was too narrow. Correct approach targets all permanently closed channels regardless of closure date.

**Step 2 — Run MERGE on prod ← NEXT ACTION**

Run this in a Databricks notebook against prod:
```sql
MERGE INTO prod.agg.watchfreeplus_channels_historical_tbl_v2 AS target
USING (
  SELECT airings_key, insert_ts, update_ts
  FROM (
    SELECT
      airings_key, insert_ts, update_ts,
      ROW_NUMBER() OVER (
        PARTITION BY airings_key
        ORDER BY insert_ts DESC, update_ts DESC
      ) AS rn
    FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
    WHERE is_current = false
      AND airings_key NOT IN (
          SELECT DISTINCT airings_key
          FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
          WHERE is_current = true
      )
  ) ranked
  WHERE rn = 1
) AS source
ON target.airings_key = source.airings_key
   AND target.insert_ts = source.insert_ts
   AND target.update_ts = source.update_ts
   AND target.is_current = false
WHEN MATCHED THEN
  UPDATE SET is_current = true, update_ts = current_timestamp();
```
Expected result: `num_affected_rows=361, num_updated_rows=361, num_deleted_rows=0, num_inserted_rows=0`

**Step 3 — Verify post-restore on prod (agent runs this after Step 2):**
```sql
SELECT
  COUNT(DISTINCT airings_key) AS total_current_channels,
  COUNT(DISTINCT airings_key) FILTER (WHERE source_api IS NULL) AS old_api_current,
  COUNT(DISTINCT airings_key) FILTER (WHERE source_api = 'sourcechannels') AS new_api_current,
  COUNT(*) FILTER (WHERE is_current = true) AS total_current_rows
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2;
-- Expected: ~917 total | 339 old API | 578 new API | 917 rows (no dupes)
```

**Step 4 — Rebuild the current table:**
Trigger `epg_channels_current_table()` or re-run the job so `*_current` picks up all ~917 channels.

**Step 5 — Code fix in v2.1 notebook (1-line change):**
```python
# File: dbx_etl/epg/wfplus_epg_channels_history_v2/03_wfplus_epg_channels_current_repo_v2.1.py
# BEFORE:
close_removed_channels = get_param("close_removed_channels", "true").lower() == "true"
# AFTER:
close_removed_channels = get_param("close_removed_channels", "false").lower() == "true"
```

---

### Bug 2 Fix — Steps 6–9

**Step 6 — Backfill NULL created_date rows (set = insert_ts):**
```sql
UPDATE prod.agg.watchfreeplus_channels_historical_tbl_v2
SET created_date = insert_ts
WHERE source_api = 'sourcechannels'
  AND created_date IS NULL;
-- Affects ~1,237 rows (may be slightly higher now); idempotent
```

**Step 7 — Verify backfill:**
```sql
SELECT COUNT(*) AS still_null
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
WHERE source_api = 'sourcechannels' AND created_date IS NULL;
-- Must return: 0
```

**Step 8 — Code fix in v2.1 notebook (2 changes):**

Change 1 — Remove `created_date` from `UNAVAILABLE_COLUMNS`:
```python
# BEFORE:
UNAVAILABLE_COLUMNS = [
    "channel_set_id", "channel_configuration_id", "created_date", "published_date", "locked", "alias_name",
]
# AFTER:
UNAVAILABLE_COLUMNS = [
    "channel_set_id", "channel_configuration_id", "published_date", "locked", "alias_name",
]
```

Change 2 — Populate `created_date` in `build_scd_frame()`:
```python
def build_scd_frame(channels_df, target_schema=None):
    ...
    ts = F.current_timestamp()
    return (
        df.withColumn("is_current", F.lit(True))
        .withColumn("scd2_hash", F.xxhash64(*[F.col(c) for c in mapping_tbl]))
        .withColumn("update_ts", ts)
        .withColumn("insert_ts", ts)
        .withColumn("created_date", ts)   # ADD THIS LINE
        .withColumn("channel_set_env", F.lit(channel_set_env))
    )
```
WARNING: Do NOT add `created_date` back to `mapping_tbl`. It must stay out of the SCD2 hash.

**Step 9 — Rerun downstream jobs after Steps 6–8:**
- `02_clean_sctv_esn_app_channel` → `prod.clean.clean_sctv_esn_app_channel_v1`
- `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` → `agg_sctv_wfp_revenue_mapping_v2`
- `epg_channels_to_category_history_table` → `prod.agg.epg_airings_to_category_historical_mapping`
- Snowflake views self-correct after upstream tables are repaired

---

## Checklist Status (v2 table) — as of 2026-12-01T15:52 UTC

| # | Action | Type | Status |
|---|---|---|---|
| 1 | Verify count of channels to restore | SQL validation | ✅ DONE — 361 channels |
| 2 | Run MERGE on prod to restore is_current=true | SQL one-time | ⬜ TODO — NEXT ACTION |
| 3 | Verify post-restore count on prod | SQL validation | ⬜ TODO |
| 4 | Rebuild `*_current` table | Job trigger | ⬜ TODO |
| 5 | Change `close_removed_channels` default to `false` in v2.1 | Code 1-line | ⬜ TODO |
| 6 | Run `created_date` backfill UPDATE (~1,237 rows) | SQL one-time | ⬜ TODO |
| 7 | Verify 0 NULL `created_date` rows remain | SQL validation | ⬜ TODO |
| 8 | Remove `created_date` from `UNAVAILABLE_COLUMNS` + add to `build_scd_frame()` | Code 2-lines | ⬜ TODO |
| 9 | Rerun downstream jobs | Operational | ⬜ TODO |

## v1 Table Status
NOT STARTED. Apply same fix after v2 is fully complete (all 9 steps). v1 table: `prod.agg.watchfreeplus_channels_historical_tbl`, same bugs from 2026-11-05.

---

## How to Resume

Start a new Genie conversation and say exactly:
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**
