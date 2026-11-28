"""Re-scrape each listed account (step 1) and read it with the LLM (step 2), then sync the profile facts.
    python rebuild_profiles.py [--workers 4]"""
import argparse, concurrent.futures as cf
from datetime import date
from pathlib import Path

import db, intel, pipeline_io as io, reo_list
from steps import s1_scrape, s2_extract


def one(d):
    try:
        r1 = s1_scrape.run(d, fresh=True)
        if not any(p.get("ok") for p in r1["pages"].values()):
            return d, "no pages"
        s2_extract.run(d, fresh=True)
        return d, "ok"
    except Exception as e:
        return d, f"failed: {str(e)[:120]}"


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--workers", type=int, default=4); p.add_argument("--sync-only", action="store_true"); a = p.parse_args(); w = a.workers
    res = {}
    with cf.ThreadPoolExecutor(w) as ex:
        for i, (d, r) in enumerate(ex.map(lambda d: (d, "ok") if a.sync_only and io.exists(d, "step2_extracted.json") else one(d), reo_list.DOMAINS), 1):
            res[d] = r; print(f"[{i}/{len(reo_list.DOMAINS)}] {d}: {r}", flush=True)
    with db.connect() as conn:
        intel.init(conn)
        by = {a["domain"]: a for a in conn.rows("SELECT key, domain, domain_status FROM ra_accounts") if a["domain"]}
        n = sum(intel.sync_profile(conn, by[d]["key"], d, by[d]["domain_status"], date.today().isoformat()) for d, r in res.items() if r == "ok" and d in by)
    print("ok:", sum(r == "ok" for r in res.values()), "profile facts:", n)
