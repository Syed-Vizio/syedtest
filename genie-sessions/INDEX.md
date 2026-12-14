# Genie session history - INDEX
**Created:** 2026-12-08 ~07:20 UTC (updated 2026-12-14 ~15:45 UTC). **Topic:** WatchFree+ EPG created_date repair, v1 category fix and downstream backfills.
**Read this file first in every new session, then read the LATEST file below.**

## LATEST file (read this for "where we left off")
genie-sessions/2026-12-14-status-recheck-and-revenue-step1.md  (live recheck Dec 14, ordered open-work list, revenue v3 backfill started). Also read 2026-12-09-revenue-backfill-plan.md (orchestrator code facts and date mapping) and 2026-12-09-experian-code-review.md (corrected Experian plan, minimal change, no delete in code).

## Chain, oldest to newest (each file starts with a "History chain" line pointing to its Previous and Next file)
1. genie-sessions/2026-12-01-epg-pipeline-fix.md - root cause, code fix, repair of history tables, full downstream action plan. Saved 2026-12-01, last updated 2026-12-02.
2. genie-sessions/2026-12-08-epg-backfill-order.md - verified status on Dec 8, code-verified date semantics per job. Saved ~04:20 UTC.
3. genie-sessions/2026-12-08-h1-9-backfill-method.md - backfill method for clean_sctv_esn_app_channel_v1 and dry-run results. Updated ~04:55 UTC.
4. genie-sessions/2026-12-08-status-check.md - status of all tables at ~04:45 UTC.
5. genie-sessions/2026-12-08-h1-9-validated-plan.md - validated as-of mapping and decision (targeted per-day MERGE). Saved ~05:10 UTC.
6. genie-sessions/2026-12-08-prod-backfill-final-state.md - sample test passed, final prod script, per-day validated numbers. Saved ~07:15 UTC.
7. genie-sessions/2026-12-08-backfill-complete-validated.md - prod backfill of clean_sctv_esn_app_channel_v1 DONE (10-28..12-06, 40 MERGEs). Saved ~10:58 UTC.
8. genie-sessions/2026-12-08-v1-category-fix-and-downstream-plan.md - v1 empty-category found and FIXED (PR 2563), downstream status grid, remaining work with job ids. Saved ~20:55 UTC.
9. genie-sessions/2026-12-09-sample-backfill-and-snowflake-views.md - 1% sample backfill running (job 559217638592357), Snowflake views investigated per Brian's message. Saved ~16:33 UTC.
10. genie-sessions/2026-12-09-experian-dag-parametrize.md - first Experian DAG process_date plan + full downstream status list (items 1-19) + Asumi's impact list. Saved ~18:01 UTC. (Operator-params part is superseded by file 12.)
11. genie-sessions/2026-12-09-resume-checkpoint.md - live re-check (both history tables 0 missing created_date, 921 current channels), next steps list. Saved ~18:12 UTC.
12. genie-sessions/2026-12-09-experian-code-review.md - DAG + 4 scripts read from staging; corrected minimal plan (no operator params, no delete in code, leave current_date()+5), stale-row check via date_added, caveats. Saved ~18:30 UTC.
13. genie-sessions/2026-12-09-revenue-backfill-plan.md - status for Asumi, live findings (all live revenue Nov 4-Dec 7 has no category in v3; popup table all rows Nov 10-Dec 7), orchestrator code facts and date mapping. Saved ~20:10 UTC (updated 22:55).
14. genie-sessions/2026-12-14-status-recheck-and-revenue-step1.md - LATEST: Dec 14 live recheck (EPG history clean, 921 current; v3 live category still missing Nov 4-Dec 7), ordered open-work list, revenue v3 backfill started. Saved ~15:45 UTC.

## Convention for every new save (moving forward)
1. Create the new file genie-sessions/YYYY-MM-DD-<topic>.md.
2. First line of the new file: "> **History chain** | Index: genie-sessions/INDEX.md | Previous: <previous latest file> | Next: (none yet - this is the latest)".
3. Edit the previous latest file: change its "Next:" to the new file. (Note: the Next pointers in files 10-13 still say "none yet"; the INDEX chain above is authoritative.)
4. Update this INDEX: add the new file to the chain and change "LATEST file" above.
5. Update the "Latest:" pointer in the header of genie-sessions/2026-12-01-epg-pipeline-fix.md (that file is read first by default). (Note: its header still points to file 9; follow this INDEX instead.)
6. Write the repo files one at a time (parallel writes collide on the branch head).

## Resume prompt
"Resume from last session" (or: "Continue from my last session - read genie-sessions/INDEX.md, then the LATEST file it names, and genie-sessions/2026-12-01-epg-pipeline-fix.md from Syed-Vizio/syedtest")

## User preferences (apply in every session)
- Plain numbered steps; do not use the H1-x / H2-x labels when talking to the user.
- Short and clear. A formatted table that "dances" on screen is unreadable for the user: keep table cells a few words, or use a numbered list.
- Keep proposed code changes minimal; do not add extra logic (for example a delete step) unless asked.
- Everything validated with read-only queries before giving code; be explicit about what cannot be tested (writes, running Python, tables the agent cannot read).
- Do not mention "the sample notebook" or "Genie scripts" to the user; just give the code or job name directly.
