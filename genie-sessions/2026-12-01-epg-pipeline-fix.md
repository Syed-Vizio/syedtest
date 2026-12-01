# Genie Session State — EPG Pipeline Fix
**Saved:** 2026-12-01T06:10 UTC (last updated 2026-12-01T19:25 UTC)
**Author:** Syed Sharjeelullah
**To resume:** Start a new Genie conversation and say: _"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"_

---

## AGENT INSTRUCTIONS (read this first)

You are resuming an active investigation with Syed. Read this entire file before responding. Check the checklist status at the bottom — some steps are DONE on clone, prod still needs the writes. Pick up at the first TODO step. Do not re-explain things already established here unless asked.

---

## Background

- `created_date` stopped being populated in `prod.agg.watchfreeplus_channels_historical_tbl_v2` from 2026-10-27 and in v1 from 2026-11-05.
- Root cause: EPG pipeline redesign replaced ChannelSetAlias + ChannelSet APIs with single `sourcechannels` API. New API has no channel-set metadata — `created_date`, `published_date`, `channel_set_id`, `channel_configuration_id`, `locked`, `alias_name` written as NULL.
- Redesign branch: `UD-12161-epg-channels-pipeline-redesign-secret-name-fix`, notebook `03_wfplus_epg_channels_current_repo_v2.1`.
- New API rows tagged with `source_api = 'sourcechannels'`.

---

## Investigation Trail

### A — Code diff (old v2 vs new v2.1)
| Area | Old (v2) | New (v2.1) | Impact |
|---|---|---|---|
| API | ChannelSetAlias → ChannelSet loop | Single `sourcechannels` | No channel-set metadata |
| `created_date` | From `CreatedDate` API field | `UNAVAILABLE_COLUMNS` → NULL | Root cause of NULL gap |
| Channel closing | No closing mechanism | `WHEN NOT MATCHED BY SOURCE` (default true) | **Closed 361 channels incorrectly** |
| SCD2 hash | Included `created_date` | Removed `created_date` | Correct — avoids phantom re-versioning |

### B — Channel closure investigation
- 2026-10-27: 356+ channels closed in single run (smoking gun)
- Total permanently closed (no is_current=true): **361**
- Three groups: 339 never seen by new API, 22 seen then closed again
- Syed confirmed: ALL 361 should be restored — every channel must always have is_current=true on its most recent row

### C — created_date is INDEPENDENT of is_current
- 361 channels to restore: zero NULL created_date (old API rows have valid dates)
- 559 current channels: 100% NULL created_date (new API rows)
- created_date not in SCD2 hash — NULLs don't trigger re-versioning
- Fix Bug 1 first, Bug 2 second

### D — MERGE approach (not simple UPDATE)
Simple UPDATE would flip ALL historical rows to is_current=true. Must use MERGE targeting exact row by `airings_key + insert_ts + update_ts`. Verified update_ts breaks all insert_ts ties — no true duplicates.

### E — Clone testing (all validated)
Created `dev.agg.watchfreeplus_channels_historical_tbl_v2_clone` as DEEP CLONE of prod.
MERGE result: `num_affected_rows=361, num_updated_rows=361, num_deleted_rows=0, num_inserted_rows=0` ✅
Post-MERGE clone state:
- total_current_channels=917, old_api_current=339, new_api_current=578 ✅
- channels_with_no_current_version=0 ✅
- airings_keys_with_duplicate_current=0 ✅
- restored_but_not_most_recent_row=0 ✅

created_date backfill on clone: 1,249 rows updated, 0 NULLs remain ✅

### F — Downstream impact of created_date backfill (SAFE)
Setting `created_date = insert_ts` only improves downstream behavior:
- `prod.agg.watchfreeplus_current_channels_ota_and_epg_v2` — pass-through, now has value ✅
- `prod.agg.watchfreeplus_current_channels_tbl_v2` — pass-through ✅
- `prod.agg.epg_airings_to_category_historical_mapping` — category_start/end_timestamp now populated for new-API channels ✅
- `prod.clean.clean_sctv_esn_app_channel_v1` — rows no longer excluded from channel mapping ✅
- `agg_sctv_wfp_revenue_mapping_v2` — gaps in dl_channel_name filled ✅
- Snowflake views — self-correct ✅
Known limitation: created_date = insert_ts (pipeline load time), not original channel creation date. Accepted tradeoff — new API doesn't provide original date.

---

## Summary

**Bug 1:** 361 channels wrongly closed (is_current=false, no current version). MERGE validated on clone. Needs to run on prod.
**Bug 2:** created_date NULL for 1,249 rows since Oct 27. Backfill validated on clone. Needs to run on prod.
**Both bugs independent.** Fix Bug 1 first.

---

## Tables Affected
- `prod.agg.watchfreeplus_channels_historical_tbl_v2` (v2) ← IN PROGRESS — clone done, prod pending
- `prod.agg.watchfreeplus_channels_historical_tbl` (v1, same bugs from 2026-11-05) ← NOT STARTED
- Snowflake mirrors: `snowflake_prod.public.watchfreeplus_epg_channels_historical_v2` and `watchfreeplus_epg_channels_historical`

---

## 9-Step Checklist (v2 table)

### Bug 1 Fix — Steps 1–5

**Step 1 ✅ DONE** — 361 channels to restore confirmed.

**Step 2 — Run MERGE on prod ← NEXT ACTION FOR PROD**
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
-- Expected: num_affected_rows=361, num_updated_rows=361, num_deleted_rows=0, num_inserted_rows=0
```

**Step 3 — Verify post-restore on prod (agent runs after Step 2):**
```sql
SELECT
  COUNT(DISTINCT airings_key) AS total_current_channels,
  COUNT(DISTINCT airings_key) FILTER (WHERE source_api IS NULL) AS old_api_current,
  COUNT(DISTINCT airings_key) FILTER (WHERE source_api = 'sourcechannels') AS new_api_current,
  (SELECT COUNT(*) FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
   GROUP BY airings_key HAVING MAX(CAST(is_current AS INT)) = 0)) AS permanently_closed,
  (SELECT COUNT(*) FROM (SELECT airings_key FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
   WHERE is_current = true GROUP BY airings_key HAVING COUNT(*) > 1)) AS duplicate_current
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
WHERE is_current = true;
-- Expected: ~917 total | 339 old | 578 new | 0 permanently_closed | 0 duplicate_current
```

**Step 4 — Rebuild current table:**
Trigger `epg_channels_current_table()` or re-run the job.

**Step 5 — Code fix (1-line):**
```python
# File: dbx_etl/epg/wfplus_epg_channels_history_v2/03_wfplus_epg_channels_current_repo_v2.1.py
close_removed_channels = get_param("close_removed_channels", "false").lower() == "true"
```

### Bug 2 Fix — Steps 6–9

**Step 6 — Backfill created_date on prod:**
```sql
UPDATE prod.agg.watchfreeplus_channels_historical_tbl_v2
SET created_date = insert_ts
WHERE source_api = 'sourcechannels'
  AND created_date IS NULL;
-- Affects ~1,249 rows; idempotent
```

**Step 7 — Verify 0 NULLs remain:**
```sql
SELECT SUM(CASE WHEN created_date IS NULL THEN 1 ELSE 0 END) AS null_created_date
FROM prod.agg.watchfreeplus_channels_historical_tbl_v2
WHERE source_api = 'sourcechannels';
-- Must return: 0
```

**Step 8 — Code fix (2 changes in v2.1 notebook):**

Change 1 — Remove `created_date` from `UNAVAILABLE_COLUMNS`:
```python
UNAVAILABLE_COLUMNS = [
    "channel_set_id", "channel_configuration_id", "published_date", "locked", "alias_name",
]
```

Change 2 — Add to `build_scd_frame()`:
```python
.withColumn("created_date", ts)   # synthesize from pipeline run time — keep OUT of mapping_tbl
```

**Step 9 — Rerun downstream jobs:**
- `02_clean_sctv_esn_app_channel` → `prod.clean.clean_sctv_esn_app_channel_v1`
- `01_agg_sctv_ss_wfp_revenue_reporting_mapping_v2` → `agg_sctv_wfp_revenue_mapping_v2`
- `epg_channels_to_category_history_table` → `prod.agg.epg_airings_to_category_historical_mapping`
- Snowflake views self-correct

---

## Checklist Status — as of 2026-12-01T19:25 UTC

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
| 9 | Rerun downstream jobs | N/A | ⬜ TODO |

**v1 table:** NOT STARTED. Same fix applies. Start after v2 prod is complete.

---

## Session Note (2026-12-01T19:25 UTC)
Syed is switching gears. All clone validation is complete. Prod writes (Steps 2, 6) are pending — Syed does not have direct write access to prod and needs to arrange that separately. When resuming, confirm prod write status and proceed from Step 2.

---

## How to Resume
> **"Continue from my last session — read genie-sessions/2026-12-01-epg-pipeline-fix.md from my GitHub repo Syed-Vizio/syedtest"**
