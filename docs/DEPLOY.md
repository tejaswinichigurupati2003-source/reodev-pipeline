# Hosting Reo GTM Studio (Render)

Why Render: the Studio keeps approvals, logged actions and tasks in a SQLite file, so it needs a disk that survives restarts. Vercel-style hosts cannot do that. The original app and its deployment are not touched.

Cost: Render "Starter" web service (about $7/month) plus a 1 GB disk (about $0.25/month). The free tier sleeps and loses the disk, so the first load is slow and logged actions vanish; not recommended for a demo. Cancel any time. OpenRouter usage is billed to your own key (about a cent per few AI clicks, capped at 60 a day).

## Steps (about 10 minutes, you do these; they need your accounts)
1. Merge PR #2 into `main` (Render deploys from main).
2. Render dashboard > New > Blueprint > connect the GitHub repo > it finds `render.yaml`.
3. Enter the two secrets when asked: `STUDIO_PASSWORD` (the login) and `OPENROUTER_API_KEY` (optional). Never paste them anywhere else.
4. Deploy. The link looks like `https://reo-gtm-studio.onrender.com`. Share the link and the password separately.
5. After a data refresh run `python studio/build.py` locally, commit `studio/out/studio.json`, push; Render redeploys.

## Safe-by-default settings already in place
HTTPS-only cookies, security headers, login lockout (5 tries, 10 minutes, per client IP behind the proxy), CSRF on every POST, AI limits, secrets only in the dashboard.

Not tested on a Linux host yet: the first deploy is the first run under gunicorn. If the health check fails, the Render logs will say why; send them to me.
