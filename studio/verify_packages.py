"""Check that each package the scan matched to a company is actually that company's (free PyPI / npm metadata APIs).

    python studio/verify_packages.py

Name matches are unreliable (PyPI 'flower' is Celery Flower, not Flower Labs). A package is 'verified' only if its own metadata
(homepage, project URLs, author/maintainer email, repository) contains the company's domain name. Conservative: false negatives are
possible, so an unverified package simply produces no package-based angle. Writes studio/out/package_check.json.
"""
import json, re, sys, time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

UA = {"User-Agent": "gtm-research/0.1"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def blob(meta):
    return json.dumps(meta).lower()


def check(kind, pkg, domain):
    stem = domain.split(".")[0]
    try:
        if kind == "pypi":
            j = requests.get(f"https://pypi.org/pypi/{pkg}/json", headers=UA, timeout=20).json()["info"]
            m = [j.get("home_page"), j.get("project_urls"), j.get("author_email"), j.get("maintainer_email"), j.get("author")]
        else:
            j = requests.get(f"https://registry.npmjs.org/{pkg}", headers=UA, timeout=20).json()
            m = [j.get("homepage"), j.get("repository"), j.get("author"), j.get("maintainers")]
        b = blob(m)  # the company's domain, or its GitHub org (a bare name in a path proves nothing: flower.ai vs Celery Flower)
        return domain in b or f"github.com/{stem}/" in b or f"github.com/{stem}\"" in b
    except Exception:
        return None  # lookup failed: treated as unverified


def main():
    D = build.data_dir()
    scan = build.jload(D / "signals_scan.json", {})
    out = {}
    for d in build.build_domains():
        pk = (scan.get(d) or {}).get("packages") or {}
        for kind, v in pk.items():
            name = v.get("package") or (v.get("packages") or [None])[0]
            if name:
                out[f"{d}::{kind}"] = dict(package=name, verified=check(kind, name, d))
                time.sleep(0.2)
    json.dump(out, open(HERE / "out" / "package_check.json", "w", encoding="utf-8"), indent=1)
    ok = sum(bool(v["verified"]) for v in out.values())
    print(f"{ok} of {len(out)} package matches verified as the company's own")


if __name__ == "__main__":
    main()
