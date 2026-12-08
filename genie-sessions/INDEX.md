# Genie session history - INDEX
**Created:** 2026-12-08 ~07:20 UTC (updated 2026-12-08 ~11:00 UTC). **Topic:** WatchFree+ EPG created_date repair and downstream backfills.
**Read this file first in every new session, then read the LATEST file below.**

## LATEST file (read this for "where we left off")
genie-sessions/2026-12-08-backfill-complete-validated.md

## Chain, oldest to newest (each file starts with a "History chain" line pointing to its Previous and Next file)
1. genie-sessions/2026-12-01-epg-pipeline-fix.md - root cause, code fix, repair of history tables, full downstream action plan (H1/H2 numbering is used only inside this file). Saved 2026-12-01, last updated 2026-12-02.
2. genie-sessions/2026-12-08-epg-backfill-order.md - verified status on Dec 8, code-verified date semantics per job, corrected execution order. Saved ~04:20 UTC.
3. genie-sessions/2026-12-08-h1-9-backfill-method.md - backfill method for clean_sctv_esn_app_channel_v1 and dry-run results. Updated ~04:55 UTC.
4. genie-sessions/2026-12-08-status-check.md - status of all tables at ~04:45 UTC.
5. genie-sessions/2026-12-08-h1-9-validated-plan.md - validated as-of mapping and decision (targeted per-day MERGE). Saved ~05:10 UTC.
6. genie-sessions/2026-12-08-prod-backfill-final-state.md - sample test passed, final prod script, per-day validated numbers, next steps (written before the prod backfill ran). Saved ~07:15 UTC.
7. genie-sessions/2026-12-08-backfill-complete-validated.md - LATEST: prod backfill of clean_sctv_esn_app_channel_v1 DONE (10-28..12-06, 40 MERGEs) and validated; list of writers on the table; next downstream steps. Saved ~10:58 UTC.

## Convention for every new save (moving forward)
1. Create the new file genie-sessions/YYYY-MM-DD-<topic>.md.
2. First line of the new file: "> **History chain** | Index: genie-sessions/INDEX.md | Previous: <previous latest file> | Next: (none yet - this is the latest)".
3. Edit the previous latest file: change its "Next:" to the new file.
4. Update this INDEX: add the new file to the chain and change "LATEST file" above.
5. Update the "Latest:" pointer in the header of genie-sessions/2026-12-01-epg-pipeline-fix.md (that file is read first by default).

## Resume prompt
"Resume from last session" (or: "Continue from my last session - read genie-sessions/INDEX.md, then the LATEST file it names, and genie-sessions/2026-12-01-epg-pipeline-fix.md from Syed-Vizio/syedtest")

## User preferences (apply in every session)
- Plain numbered steps; do not use the H1-x / H2-x labels when talking to the user.
- No markdown tables in answers; short and clear.
- Everything validated with read-only queries before giving code; be explicit about what cannot be tested (writes).
