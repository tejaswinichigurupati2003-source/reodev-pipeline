# Architecture

```
reo_list.csv + data/ (existing research, read-only)
        -> studio/build.py   deterministic: reconcile, score, tier, derive angles, initiatives
        -> studio/out/studio.json   committed snapshot (private repo)
        -> studio/gtm_studio.py     Flask UI + execution state (studio/state.db, SQLite)
```

- **Presentation:** Jinja templates and one token-based stylesheet. No JS framework.
- **Scoring:** `build.score()`, six dimensions, weights in `studio/icp.json`, unknown = 40% prior with confidence penalty.
- **Messaging:** `build.angles()` creates an angle only when evidence for that account triggers it; drafts are rule-written from the evidence.
- **Execution state:** tables `stage`, `draft`, `event`, `feedback`, `task`. A draft cannot be logged as sent before approval (tested).
- **Security:** `STUDIO_PASSWORD` required (503 without it), session login, CSRF on every POST, `X-Frame-Options`, no-store. Secrets are never read by Studio.
- **Not built:** background research job queue (the existing pipeline scripts remain the research layer), live source adapters for Reddit, X, HN, Substack, Discord; LLM critique loop; Postgres. Add them behind `build.py` inputs when approved.

Run: `STUDIO_PASSWORD=... python studio/gtm_studio.py`. Rebuild: `python studio/build.py`. Deploy: any WSGI host with `studio/out/studio.json`; set `STUDIO_PASSWORD`, `SECRET_KEY`, and a writable `STUDIO_STATE_DB` (SQLite is not durable on serverless hosts).
