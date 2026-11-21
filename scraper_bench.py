"""A small, polite benchmark of the scrapers on a fixed sample, so changes can be compared on the same pages.

    python scraper_bench.py            # baseline (own scraper only) if none is saved, then own vs Firecrawl vs the combined rule; writes files/scraper-benchmark.json
Each page is fetched once per method (robots.txt respected, one request per second per host for the own scraper). Firecrawl is skipped for sites that block readers on purpose and
when no FIRECRAWL_API_KEY is set. Nothing is crawled deeply.
"""
import json
import statistics
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from scrapers import own_scraper, smart

load_dotenv(Path(__file__).resolve().parent / ".env")
OUT = Path(__file__).resolve().parent / "files" / "scraper-benchmark.json"
SAMPLE = [  # company homepages and a likely evidence page each: the pages the research actually reads
    "https://supabase.com/", "https://www.pulumi.com/", "https://semgrep.dev/", "https://temporal.io/", "https://vercel.com/", "https://weaviate.io/", "https://incident.io/",
    "https://www.replit.com/", "https://www.docker.com/", "https://atlan.com/", "https://www.commonroom.io/customers/", "https://www.reo.dev/customer-stories",
    "https://www.commonroom.io/pricing/", "https://boards.greenhouse.io/incidentio", "https://jobs.ashbyhq.com/supabase",
]
USEFUL = 1000   # characters of main text that count as a useful page


def _try(fn, url):
    t0 = time.time()
    try:
        d = fn(url)
        return {"ok": True, "seconds": round(time.time() - t0, 2), "chars": len(d.get("markdown") or ""), "needs_js": bool(d.get("needs_js")), "via": d.get("via", "own"), "error": ""}
    except Exception as e:   # a failed page is a result, not a crash
        return {"ok": False, "seconds": round(time.time() - t0, 2), "chars": 0, "needs_js": False, "via": "", "error": f"{type(e).__name__}: {str(e)[:100]}"}


def summarise(rows, credits=0):
    secs = sorted(r["seconds"] for r in rows)
    return {"pages": len(rows), "fetched": sum(r["ok"] for r in rows), "useful_text": sum(r["ok"] and r["chars"] >= USEFUL and not r["needs_js"] for r in rows), "needs_js": sum(r["needs_js"] for r in rows),
            "failed": sum(not r["ok"] for r in rows), "mean_seconds": round(statistics.mean(secs), 2) if secs else 0, "p95_seconds": secs[min(len(secs) - 1, int(0.95 * len(secs)))] if secs else 0,
            "mean_chars": round(statistics.mean(r["chars"] for r in rows)) if rows else 0, "requests": len(rows), "paid_credits": credits}


def run(urls=None):
    urls = urls or SAMPLE
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    own_rows, fc_rows, best_rows = [], [], []
    for u in urls:
        o = _try(own_scraper.fetch_doc, u)
        own_rows.append(dict(o, url=u))
        old = next((x.get("firecrawl") for x in prev.get("rows", []) if x.get("url") == u and x.get("firecrawl") and x["firecrawl"].get("ok")), None)
        if old and "--fresh" not in sys.argv:   # a Firecrawl page that already succeeded is not paid for twice
            f = old
            fc_rows.append(dict(f, url=u, via="firecrawl"))
        elif smart._key() and not smart._never(u):
            f = _try(smart._firecrawl, u)
            fc_rows.append(dict(f, url=u, via="firecrawl"))
        else:
            f = None
        # the combined rule on the numbers already measured: Firecrawl replaces the own result only when it returned 20% more text
        pick = f if f and f["ok"] and f["chars"] > 1.2 * o["chars"] and (o["needs_js"] or o["chars"] < smart._thin() or not o["ok"]) else o
        best_rows.append(dict(pick, url=u, via=pick["via"] or "own"))
    credits = sum(1 for f in fc_rows if f["ok"])
    return {"measured_at": time.strftime("%Y-%m-%d"), "baseline": prev.get("baseline") or prev.get("summary"), "baseline_rows": prev.get("baseline_rows") or prev.get("rows"),
            "own": summarise(own_rows), "firecrawl": summarise(fc_rows, credits) if fc_rows else None, "combined": summarise(best_rows, sum(r["via"] == "firecrawl" for r in best_rows)),
            "rows": [{"url": u, "own": o, "firecrawl": next((f for f in fc_rows if f["url"] == u), None), "combined": b} for u, o, b in zip(urls, own_rows, best_rows)]}


if __name__ == "__main__":
    res = run()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k in ("baseline", "own", "firecrawl", "combined"):
        print(k, json.dumps(res.get(k)))
    for r in res["rows"]:
        print(r["url"][:55].ljust(56), "own", r["own"]["chars"], "| fc", (r["firecrawl"] or {}).get("chars", "-"), "| pick", r["combined"]["via"], r["combined"]["chars"])
    sys.exit(0)
