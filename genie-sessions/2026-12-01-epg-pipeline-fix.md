# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (updated 2026-12-01T06:16 UTC)
**Author:** Syed Sharjeelullah
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## AGENT INSTRUCTIONS (read this first)

You are resuming an active investigation with Syed. Read this entire file before responding. The 9-step checklist at the bottom is the current work queue — all steps are still TODO. Start by confirming you have read the file and ask which step to begin with. Do not re-explain things already established here unless asked.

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
| Channel closing | No mechanism to close channels absent from API | Added `WHEN NOT MATCHED BY SOURCE` clause (default `close_removed_channels=true`) | **Closed 356 channels incorrectly** |

### Step C — User challenged: "are you sure about the 300 channels with no is_current=true?"

We ran validation queries. Results confirmed:

```
total_distinct_airings_keys: 917
keys_with_current_true:      559
keys_with_only_false:        881   ← includes channels closed before Oct 27 too
total_current_true_rows:     559
total_current_false_rows:    2,207,682
```

### Step D — Investigated when channels were closed

Queried closure dates for all permanently closed channels (no `is_current=true` ever). Found:
- Small trickle of closures throughout 2023–2026 (1–26 per event) — these were legitimate, from the old pipeline
- **2026-10-27: 356 channels closed in a single run** — the smoking gun
- Small additional closures after Oct 27 (8, 1, 2, etc.) — normal churn from the new API

### Step E — Confirmed the 356 were wrongly closed

Queried: of the 356 channels closed on Oct 27, how many got a new `is_current=true` row after?
- 871 total rows closed on Oct 27
- 515 got a new current row (these transitioned from old API → new API correctly)
- **356 got no new current row** — these are the problem channels

All 356 have `source_api = NULL` — they came exclusively from the old ChannelSet API and the new `sourcechannels` API simply does not return them. They are real channels that should remain active.

### Step F — User confirmed: Option B (restore channels, do not accept closures)

Syed confirmed: channels should NOT be closed just because they don't appear in the API response. The `WHEN NOT MATCHED BY SOURCE` behavior is wrong for this use case.

### Step G — Investigated created_date separately

Key question: does `created_date` being NULL contribute to the `is_current` problem?

**Answer: No — they are completely independent.**

Proof from queries run 2026-12-01:
- The 356 channels to be restored: `null_created_date = 0` — all have valid `created_date` from the old API
- The 559 current channels: `null_created_date = 559` — 100% NULL, all from new API
- `created_date` is not in the SCD2 hash in v2.1, so NULL values do not trigger re-versioning

Scope of NULL `created_date` rows:
- 559 `is_current = true` rows — all NULL
- 678 historical `is_current = false` rows — all NULL
- **Total: 1,237 rows** with `source_api = 'sourcechannels'` and `created_date IS NULL`

### Step H — Validated the UPDATE filter

Ran the exact WHERE clause of the proposed UPDATE as a SELECT COUNT(*):
- **Result: 356** ✅ — the filter is precise and correct

### Step I — Established downstream impact of NULL created_date

From the pre-configured agent knowledge (code-verified):
- **CRITICAL BREAK**: `prod.clean.clean_sctv_esn_app_channel_v1` — rows with NULL `created_date` excluded from channel mapping helper `get_channel_mapping_by_process_date`; breaks `epg_channel_name` and `epg_channel_category`
- **BREAK**: `agg_sctv_wfp_revenue_mapping_v2` — channel-name periods built from `created_date`; NULL rows produce gaps in `dl_channel_name`
- **BREAK**: `prod.agg.epg_airings_to_category_historical_mapping` — category periods built from `created_date`
- **BREAK**: Snowflake views `wfp_revenue_v3`, `wfp_revenue_v2_view`, `wfp_live_channel_sessions_with_channel_names`, `wfp_live_program_sessions_with_channel_names`
- **PASS-THROUGH** (fixed by source repair): `wfplus_current_and_historical_ota` v1 & v2
- **INHERITS** (rerun after upstream backfill): `agg_sctv_wfp_revenue_daily_v3`, `agg_sctv_wfp_revenue_daily_token_level_popup_v1`, `project_horizon_base_v1`

### Step J — Agreed on the created_date fix approach

Best fix: synthesize `created_date` from `insert_ts` (the pipeline run time when the row is first written). This is semantically equivalent to what the old API provided. `created_date` must stay OUT of the SCD2 hash — it already is in v2.1, and adding it back would cause every daily run to re-version every channel.

---

## What We Diagnosed (Summary)

Two independent bugs introduced by deploying `v2.1` on **2026-10-26**, first bad data **2026-10-27**.

### Bug 1: 356 Channels Wrongly Closed (is_current = false, no current version)

**Root cause:** New `WHEN NOT MATCHED BY SOURCE` clause in merge logic closed all channels not returned by the new `sourcechannels` API. The new API covers ~559 channels; the old pipeline had ~915 active. 356 channels from the old API are not in the new API and were permanently closed.

**Validated:** UPDATE filter returns exactly 356 rows ✅

### Bug 2: created_date is NULL for all 1,237 rows since Oct 27

**Root cause:** New API has no `CreatedDate` field. v2.1 notebook explicitly writes `created_date = NULL` via `UNAVAILABLE_COLUMNS`.

**Independent of Bug 1:** The 356 channels to restore all have valid `created_date`. Fix Bug 1 first, Bug 2 second.

---

## Tables Affected
- `prod.agg.watchfreeplus_channels_historical_tbl_v2` (primary — v2 job)
- `prod.agg.watchfreeplus_channels_historical_tbl` (v1 — same issues from 2026-11-05)
- Snowflake mirrors: `snowflake_prod.public.watchfreeplus_epg_channels_historical_v2` and `watchfreeplus_epg_channels_historical`

---

## Complete 9-Step Fix Checklist

All steps are **TODO** as of 2026-12-01T06:10 UTC.

---

### Bug 1 Fix — Steps 1–5

**Step 1 — Verify UPDATE count (must = 356):**
```sql
SELECT COUNT(*) AS rows_to_restore
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
WHERE is_current = false
  AND DATE(update_ts) = '2026-10-27'
  AND (source_api IS NULL OR source_api != 'sourcechannels')
  AND airings_key NOT IN (
      SELECT DISTINCT airings_key
      FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
      WHERE is_current = true
  );
-- Must return: 356
```

**Step 2 — Run the restore UPDATE:**
```sql
UPDATE prod.agg.watchfreeplus_channels_historical_tbl_v2
SET
    is_current = true,
    update_ts = current_timestamp()
WHERE is_current = false
  AND DATE(update_ts) = '2026-10-27'
  AND (source_api IS NULL OR source_api != 'sourcechannels')
  AND airings_key NOT IN (
      SELECT DISTINCT airings_key
      FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
      WHERE is_current = true
  );
```

**Step 3 — Verify post-restore (must = 915 total, 356 restored, 559 new API):**
```sql
SELECT
  COUNT(DISTINCT airings_key) FILTER (WHERE is_current = true) AS current_channels,
  COUNT(DISTINCT airings_key) FILTER (WHERE is_current = true AND source_api IS NULL) AS restored_old_api,
  COUNT(DISTINCT airings_key) FILTER (WHERE is_current = true AND source_api = 'sourcechannels') AS new_api
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2;
-- Expected: 915 total | 356 restored | 559 new API
```

**Step 4 — Rebuild the current table:**
Trigger `epg_channels_current_table()` or re-run the job so `*_current` picks up all 915 channels.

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
-- Affects 1,237 rows; idempotent (safe to re-run)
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
        .withColumn("created_date", ts)   # ADD THIS LINE — synthesize from pipeline run time
        .withColumn("channel_set_env", F.lit(channel_set_env))
    )
```
**WARNING:** Do NOT add `created_date` back to `mapping_tbl` (the SCD2 hash). It must stay out or every daily run will re-version every channel.

**Step 9 — Rerun downstream jobs after Steps 6–8:**
- `02_clean_sctv_esn_app_channel` → `prod.clean.clean_sctv_esn_app_channel_v1`
- `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` → `agg_sctv_wfp_revenue_mapping_v2`
- `epg_channels_to_category_history_table` → `prod.agg.epg_airings_to_category_historical_mapping`
- Snowflake views (`wfp_revenue_v3`, `wfp_revenue_v2_view`, `wfp_live_channel_sessions_with_channel_names`, `wfp_live_program_sessions_with_channel_names`) self-correct after upstream tables are repaired

---

## Checklist Status

| # | Action | Type | Status |
|---|---|---|---|
| 1 | Verify UPDATE count = 356 | SQL validation | TODO |
| 2 | Run `is_current` restore UPDATE | SQL one-time | TODO |
| 3 | Verify post-restore count = 915 | SQL validation | TODO |
| 4 | Rebuild `*_current` table | Job trigger | TODO |
| 5 | Change `close_removed_channels` default to `false` in v2.1 | Code 1-line | TODO |
| 6 | Run `created_date` backfill UPDATE (1,237 rows) | SQL one-time | TODO |
| 7 | Verify 0 NULL `created_date` rows remain | SQL validation | TODO |
| 8 | Remove `created_date` from `UNAVAILABLE_COLUMNS` + add to `build_scd_frame()` | Code 2-lines | TODO |
| 9 | Rerun downstream jobs (revenue mapping, channel mapping, category mapping) | Operational | TODO |

---

## How to Resume

Start a new Genie conversation and say exactly:
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**

The agent will read this file and pick up at Step 1 with full context.
