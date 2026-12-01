# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01  
**Author:** Syed Sharjeelullah  
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## What We Diagnosed

Two independent bugs introduced by deploying `v2.1` of the EPG channels notebook (`03_wfplus_epg_channels_current_repo_v2.1.py`) on **2026-10-26**, with first bad data on **2026-10-27**.

### Tables affected
- `prod.agg.watchfreeplus_channels_historical_tbl_v2` (primary)
- `prod.agg.watchfreeplus_channels_historical_tbl` (v1, same issues from 2026-11-05)
- Snowflake mirrors: `snowflake_prod.public.watchfreeplus_epg_channels_historical_v2` and `watchfreeplus_epg_channels_historical`

---

## Bug 1: 356 Channels Wrongly Closed (is_current = false, no current version)

### Root cause
The new `v2.1` notebook replaced two APIs (ChannelSetAlias → ChannelSet loop) with a single `sourcechannels` API. The new merge logic added:
```sql
WHEN NOT MATCHED BY SOURCE AND history_table.is_current = true THEN
    UPDATE SET is_current = false, update_ts = current_timestamp()
```
This clause closes any channel not returned by the new API snapshot. The new API returns ~559 channels; the old pipeline had accumulated ~915 `is_current = true` rows. On Oct 27, **871 rows were closed**, of which **356 never got a new `is_current = true` row** because the new API simply does not know about them.

All 356 have `source_api = NULL` (old ChannelSet API origin). They are real channels that should remain active.

### Validated numbers (queries run 2026-12-01)
- Total distinct airings_keys: 917
- Currently `is_current = true`: 559
- Permanently closed (no current version): 356 ← the problem
- The UPDATE filter returns exactly 356 rows ✅

### Fix — Steps 1–5

**Step 1 — Verify count (must = 356):**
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

**Step 3 — Verify post-restore (must = 915):**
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
# BEFORE:
close_removed_channels = get_param("close_removed_channels", "true").lower() == "true"
# AFTER:
close_removed_channels = get_param("close_removed_channels", "false").lower() == "true"
```

---

## Bug 2: created_date is NULL for all rows since Oct 27

### Root cause
The new `sourcechannels` API has no `CreatedDate` field. The `v2.1` notebook explicitly lists `created_date` in `UNAVAILABLE_COLUMNS` and writes it as `NULL`. It was also removed from the SCD2 hash (`mapping_tbl`).

### Key finding: created_date is INDEPENDENT of is_current
- The 356 channels to be restored all have valid `created_date` (from old API) — zero nulls.
- The 559 current channels are 100% NULL on `created_date`.
- `created_date` is not in the SCD2 hash, so NULL values do not trigger re-versioning.
- Fix Bug 1 first, then fix Bug 2 separately.

### Scope of NULL rows
- 559 `is_current = true` rows — all NULL
- 678 historical `is_current = false` rows — all NULL
- **Total: 1,237 rows** with `source_api = 'sourcechannels'` and `created_date IS NULL`

### Why it matters downstream
`created_date` is used directly in:
- `prod.clean.clean_sctv_esn_app_channel_v1` — NULL rows excluded from channel mapping (breaks `epg_channel_name`, `epg_channel_category`) — CRITICAL
- `agg_sctv_wfp_revenue_mapping_v2` — channel-name periods built from `created_date`; gaps in `dl_channel_name`
- `prod.agg.epg_airings_to_category_historical_mapping` — category periods
- Snowflake views: `wfp_revenue_v3`, `wfp_revenue_v2_view`, `wfp_live_channel_sessions_with_channel_names`, `wfp_live_program_sessions_with_channel_names`

### Fix — Steps 6–9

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
WARNING: Do NOT add `created_date` back to `mapping_tbl` (the SCD2 hash). It must stay out of the hash or every daily run will re-version every channel.

**Step 9 — Rerun downstream jobs after Steps 6–8:**
- `02_clean_sctv_esn_app_channel` → `prod.clean.clean_sctv_esn_app_channel_v1`
- `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` → `agg_sctv_wfp_revenue_mapping_v2`
- `epg_channels_to_category_history_table` → `prod.agg.epg_airings_to_category_historical_mapping`
- Snowflake views self-correct after upstream tables are repaired

---

## Complete 9-Step Checklist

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

The agent will read this file and have full context to pick up at Step 1.
