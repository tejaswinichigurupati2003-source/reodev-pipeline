"""Build (or refresh) the sales toolkit of every account on the list: read its public pages, write the multichannel play and the copy for each step, store it.

    python build_sales_toolkits.py                  # every account whose toolkit is missing or older than 7 days
    python build_sales_toolkits.py --workers 6      # parallel, each to a different company
    python build_sales_toolkits.py --key e2b-dev --force
    python build_sales_toolkits.py --limit 20       # the 20 highest-ranked first
Resumable: a fresh toolkit is skipped. One failure never stops the rest. Needs OPENROUTER_API_KEY (and DATABASE_URL for the shared database). Nothing is sent to anyone."""
import argparse
import concurrent.futures as cf
import time

import company_intel
import db
import sales_app
import sales_toolkit as tk


def one(v, force):
    try:
        with db.connect() as conn:
            intel, old = tk.load(conn, v["key"])
        if old and not force and not tk.stale(old["built_at"]):
            return v["name"], "fresh"
        if v["domain"] and (force or not intel or tk.stale(intel.get("scraped_at", ""), 14)):
            try:
                intel = company_intel.scan(v["domain"], v["name"])
                with db.connect() as conn:
                    tk.save_intel(conn, v["key"], intel)
            except Exception as e:   # the site may refuse or have no readable pages: build from the research record alone
                intel = intel or None
                note = f" (no site read: {str(e)[:60]})"
            else:
                note = ""
        else:
            note = ""
        t = tk.build(v, intel, log=lambda s: None)
        with db.connect() as conn:
            tk.save_toolkit(conn, v["key"], t)
        bad = sum(1 for a in t["assets"] if "error" in a)
        return v["name"], f"built, {len(t['assets']) - bad}/{len(t['assets'])} pieces of copy{note}"
    except Exception as e:
        return v["name"], f"failed: {str(e)[:100]}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--skip", type=int, default=0, help="start after the first N accounts (to run a second process on the other half)")
    p.add_argument("--key")
    p.add_argument("--force", action="store_true")
    a = p.parse_args()
    vs, _ = sales_app.load()
    with db.connect() as conn:
        tk.init(conn)
    todo = [v for v in vs if (v["key"] == a.key if a.key else True)]
    todo = todo[a.skip:]
    if a.limit:
        todo = todo[:a.limit]
    print(len(todo), "accounts", flush=True)
    t0 = time.time()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, (name, res) in enumerate(ex.map(lambda v: one(v, a.force), todo), 1):
            print(f"[{i}/{len(todo)}] {name}: {res}", flush=True)
    print(f"done in {round((time.time() - t0) / 60, 1)} min", flush=True)


if __name__ == "__main__":
    main()
