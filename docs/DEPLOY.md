# Hosting Reo GTM Studio on Vercel

Live: https://reo-gtm-studio.vercel.app (a separate Vercel project; `reodev-leads` and `reodev-sales` are untouched).

## How it works
- `python studio/deploy_vercel.py` builds a clean `.deploy/` folder (git-ignored); `cd .deploy && vercel deploy --prod --yes` publishes it.
- Vercel cannot keep files between visits, so approvals, logged actions and tasks live in a separate Neon Postgres database (six `studio_` tables, created automatically). Locally the app still uses a SQLite file.
- Function region is `iad1` (US East) to sit next to the database.

## Environment variables (set on the Vercel project, never in git)
`STUDIO_PASSWORD`, `SECRET_KEY` (random, generated for this project only), `STUDIO_DATABASE_URL` (stored locally as `HOSTED_DATABASE_URL`, so local runs never touch the hosted data), `CRON_SECRET`, optional `FIRECRAWL_API_KEY`, `STUDIO_HTTPS=1`, optional `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`.
Change one with: `cd .deploy && vercel env add NAME production --force`, then redeploy.

## Refreshing data
Run `python studio/build.py`, commit `studio/out/studio.json`, then rebuild and redeploy as above.

## Known limits
- The login lockout (5 tries, 10 minutes) is kept in memory per serverless instance, so it is a speed bump, not a guarantee. Use a long password for a public link.
- Each page opens a new database connection; expect roughly half a second to two seconds per page.
