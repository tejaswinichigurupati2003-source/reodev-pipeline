"""Assemble a clean, separate Vercel project folder (.deploy/) for the Studio, so the original app's Vercel project is never touched.

    python studio/deploy_vercel.py            # builds .deploy/
    cd .deploy && vercel deploy --prod        # first run: choose NEW project "reo-gtm-studio"

Needs STUDIO_PASSWORD, SECRET_KEY, STUDIO_DATABASE_URL (Postgres) and optionally OPENROUTER_API_KEY / OPENROUTER_MODEL set as Vercel environment variables.
"""
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".deploy"
for keep in OUT.glob("*") if OUT.exists() else []:
    if keep.name != ".vercel":
        shutil.rmtree(keep) if keep.is_dir() else keep.unlink()
shutil.copytree(ROOT / "studio", OUT / "studio", ignore=shutil.ignore_patterns("__pycache__", "state.db", "deploy_vercel.py", "*.pyc"))
(OUT / "app.py").write_text('import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parent / "studio"))\nfrom gtm_studio import app  # noqa: E402,F401\n')
(OUT / "requirements.txt").write_text("flask\nrequests\npsycopg[binary]\n")
(OUT / "vercel.json").write_text(json.dumps({"regions": ["iad1"], "functions": {"app.py": {"includeFiles": "studio/**", "maxDuration": 60}}, "crons": [{"path": "/cron/refresh", "schedule": "0 7 * * *"}, {"path": "/cron/reddit", "schedule": "30 7 * * *"}]}, indent=1))  # Hobby plan: daily only
print("built", OUT)
