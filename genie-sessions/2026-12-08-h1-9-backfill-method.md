> **History chain** | Index: genie-sessions/INDEX.md | Previous: genie-sessions/2026-12-08-epg-backfill-order.md | Next: genie-sessions/2026-12-08-status-check.md | Latest: genie-sessions/2026-12-08-prod-backfill-final-state.md

# H1-9 backfill method (updated 2026-12-08 ~04:55 UTC)
Table: prod.clean.clean_sctv_esn_app_channel_v1. Delta, partitioned by landing_date, 267.7 TB, 1.4M files, column mapping on, ~5B rows/day (~1.1-1.3B with airingsKey).
Job 02_clean_sctv_esn_app_channel (269790854804779), Airflow-triggered, notebook dbx_etl/sctv/02_clean_sctv_esn_app_channel_v1.py (process_date -> landing_date = process_date-1, replaceWhere).

## DRY RUN RESULT (validated)
As-of mapping = latest v2 history row per airings_key with created_date <= landing_date, name=channel_name, category=category_list, rows where coalesce(sctv_channel_category,'') <> 'ANTENNA'.
- 2026-10-20 (pre-bug): 1,123,923,380 of 1,123,923,380 rows already match (0 would change) => mapping reproduces the job exactly.
- 2026-11-20: 145,062,089 of 1,167,934,085 would change (46.1M null names filled, 49.8M names replaced).
- 2026-12-06: 227,907,168 of 1,308,560,184 would change (57.8M filled, 103.9M replaced).
- deeplink_override has 0 rows 11-01..11-19 (a full rerun cannot wipe it); bifrost_content_type has data from 11-11.

## RECOMMENDED: targeted MERGE per landing_date (only epg_channel_name, epg_channel_category), landing 2026-10-27..2026-12-07
Fallback: re-run production job per day with process_date = landing_date + 1.
Dependent: H2-6 1pct sample after this.
