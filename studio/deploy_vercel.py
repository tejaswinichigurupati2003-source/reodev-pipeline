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
(OUT / "api").mkdir(parents=True, exist_ok=True)
shutil.copytree(ROOT / "studio", OUT / "studio", ignore=shutil.ignore_patterns("__pycache__", "state.db", "deploy_vercel.py", "*.pyc"))
(OUT / "api" / "index.py").write_text('import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parent.parent / "studio"))\nfrom gtm_studio import app  # noqa: E402,F401\n')
(OUT / "requirements.txt").write_text("flask\nrequests\npsycopg[binary]\n")
(OUT / "vercel.json").write_text(json.dumps({"regions": ["sin1"], "functions": {"api/index.py": {"includeFiles": "studio/**", "maxDuration": 30}},
                                             "rewrites": [{"source": "/(.*)", "destination": "/api/index"}]}, indent=1))
print("built", OUT)
