# Existing system audit (2026-12-07)

Worktree `.claude/worktrees/reo-gtm-studio-mvp-4d3ab1`, branch `claude/reo-gtm-studio-mvp-4d3ab1`, cut from `main` at ca9bfa2. Original app untouched; Studio has its own state DB (`studio/state.db`).

| Asset | Where | Status | Used by Studio |
|---|---|---|---|
| Authoritative list | `reo_list.csv`, `reo_list.py` (219 domains, 5 aliases) | Reliable | Yes (+1 alias, see DECISIONS) |
| Per-account extraction | `data/<domain>/step2_extracted.json` (214) | Reliable; quotes verified | Yes |
| Site signals (jobs, community, packages, docs, signup) | `data/signals_scan.json` (214) | Reliable | Yes |
| Common Room script / Reo script detection | `data/script_scan.json` | Strongest CR-usage evidence; 15 listed accounts positive, 2 Reo | Yes |
| Tracxn funding and size | `data/tracxn.psv` (213) | Third-party | Yes |
| Contacts (Hunter) | `data/*/step4_contacts.json` (17 of the list) | Sparse | Yes |
| CR customer-story names | `known_users.json` (12) | Historical | Yes |
| Stakeholder call notes | `files/reo-call-2026-12-02.md` | Verbal, not documents | ICP basis |
| Old Flask apps | `app.py`, `sales_app.py`, `intel*.py` | Large, overlapping dashboards | Not reused (complexity) |
| LLM client | `llm.py` | Needs paid key | Not used (no spend approved) |
| Credentials | `.env` (untracked) | Not read or copied | n/a |

`data/` is gitignored, so `studio/build.py` reads it from the main checkout (override with `REO_DATA_DIR`) and writes a committed snapshot `studio/out/studio.json`. The ra_* database tables hold little (106 accounts, 381 facts, 0 signals) and were not used.

Gaps: no social or community search results exist in the data; no Common Room dissatisfaction evidence; no relationship graph.
