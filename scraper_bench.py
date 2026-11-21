"""A small, polite benchmark of the existing scraper on a fixed sample, so changes can be compared on the same pages.

    python scraper_bench.py            # measure and write files/scraper-benchmark.json
Each page is fetched once through scrapers.own_scraper.fetch_doc (robots.txt respected, one request per second per host). Nothing is crawled deeply.
"""
import json
import statistics
import sys
import time
from pathlib import Path

from scrapers import own_scraper

OUT = Path(__file__).resolve().parent / "files" / "scraper-benchmark.json"
SAMPLE = [  # company homepages and a likely evidence page each: the pages the research actually reads
    "https://supabase.com/", "https://www.pulumi.com/", "https://semgrep.dev/", "https://temporal.io/", "https://vercel.com/", "https://weaviate.io/", "https://incident.io/",
    "https://www.replit.com/", "https://www.docker.com/", "https://atlan.com/", "https://www.commonroom.io/customers/", "https://www.reo.dev/customer-stories",
    "https://www.commonroom.io/pricing/", "https://boards.greenhouse.io/incidentio", "https://jobs.ashbyhq.com/supabase",
]


def run(urls=None, fetch=None):
    fetch = fetch or own_scraper.fetch_doc
    rows = []
    for u in urls or SAMPLE:
        t0 = time.time()
        try:
            d = fetch(u)
            rows.append({"url": u, "ok": True, "seconds": round(time.time() - t0, 2), "chars": len(d.get("markdown") or ""), "links": len(d.get("links") or []), "needs_js": bool(d.get("needs_js")),
                         "useful": len(d.get("markdown") or "") >= own_scraper.THIN_TEXT_CHARS and not d.get("needs_js"), "error": ""})
        except Exception as e:   # a failed page is a result, not a crash
            rows.append({"url": u, "ok": False, "seconds": round(time.time() - t0, 2), "chars": 0, "links": 0, "needs_js": False, "useful": False,
                         "error": f"{type(e).__name__}: {str(e)[:120]}", "status": getattr(e, "status_code", None), "fallback_ok": getattr(e, "fallback_ok", None)})
    secs = sorted(r["seconds"] for r in rows)
    summary = {"pages": len(rows), "fetched": sum(r["ok"] for r in rows), "useful_text": sum(r["useful"] for r in rows), "needs_js": sum(r["needs_js"] for r in rows),
               "failed": sum(not r["ok"] for r in rows), "mean_seconds": round(statistics.mean(secs), 2) if secs else 0,
               "p95_seconds": secs[min(len(secs) - 1, int(0.95 * len(secs)))] if secs else 0, "requests": len(rows), "paid_credits": 0, "scraper": "own_scraper (requests + BeautifulSoup)"}
    return {"measured_at": time.strftime("%Y-%m-%d"), "summary": summary, "rows": rows}


if __name__ == "__main__":
    res = run()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res["summary"], indent=1))
    for r in res["rows"]:
        print(("ok  " if r["ok"] else "FAIL"), r["seconds"], r["chars"], "JS" if r["needs_js"] else "  ", r["url"], r["error"])
    sys.exit(0)
