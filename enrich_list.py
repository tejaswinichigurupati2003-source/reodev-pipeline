"""Profile every account on Reo.Dev's list that has no profile yet: scrape its own pages (step 1), read them without an LLM (heuristic step 2), and push the profile into the research tables.

    python enrich_list.py              # all listed accounts without a profile
    python enrich_list.py --workers 6  # parallel scrapes, each to a different company
Resumable: a domain with a step2 file is skipped. One failure never stops the rest. Nothing is sent anywhere.
"""
import argparse
import concurrent.futures as cf
import logging
from datetime import date

import db
import intel
import pipeline_io as io
import reo_list
from steps import s1_scrape, s2_heuristic

log = logging.getLogger("enrich")


def one(domain):
    try:
        if not io.exists(domain, "step1_raw.json"):
            s1_scrape.run(domain)
        s2_heuristic.run(domain)
        return domain, "ok"
    except Exception as e:   # one company must never stop the others
        return domain, f"failed: {e}"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args(argv)
    todo = [d for d in reo_list.DOMAINS if not io.exists(d, "step2_extracted.json")]
    print(f"{len(todo)} accounts to profile")
    with cf.ThreadPoolExecutor(args.workers) as ex:
        for i, (d, res) in enumerate(ex.map(one, todo), 1):
            print(f"[{i}/{len(todo)}] {d}: {res}", flush=True)
    with db.connect() as conn:
        intel.init(conn)
        by_domain = {a["domain"]: a for a in conn.rows("SELECT key, domain, domain_status FROM ra_accounts") if a["domain"]}
        n = 0
        for d in reo_list.DOMAINS:
            a = by_domain.get(d)
            if a and io.exists(d, "step2_extracted.json"):
                n += intel.sync_profile(conn, a["key"], d, a["domain_status"], date.today().isoformat())
        print("profile facts written:", n)


if __name__ == "__main__":
    main()
