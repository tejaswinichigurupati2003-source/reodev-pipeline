"""Scan every listed account's own public surfaces for GTM/intent tools, open roles, DevRel/GTM hiring and GitHub presence (signals.py) and store them as sourced facts.
    python enrich_signals.py [--workers 6]    Resumable: data/signals_scan.json keeps finished domains."""
import argparse, concurrent.futures as cf, json
from datetime import date
from pathlib import Path

import db, intel, reo_list, signals

OUT = Path(__file__).resolve().parent / "data" / "signals_scan.json"


def main():
    p = argparse.ArgumentParser(); p.add_argument("--workers", type=int, default=6); w = p.parse_args().workers
    done = json.loads(OUT.read_text()) if OUT.exists() else {}
    with db.connect() as conn:
        intel.init(conn)
        accts = {a["domain"]: a for a in conn.rows("SELECT key, name, domain FROM ra_accounts") if a["domain"]}
        todo = [d for d in reo_list.DOMAINS if d not in done and d in accts]
        print(len(todo), "to scan")
        with cf.ThreadPoolExecutor(w) as ex:
            for i, (d, r) in enumerate(zip(todo, ex.map(lambda d: signals.scan(d, accts[d]["name"]), todo)), 1):
                done[d] = r; OUT.write_text(json.dumps(done)); print(f"[{i}/{len(todo)}] {d}", flush=True)
        n = 0
        for d, r in done.items():
            if d in accts:
                for f, v, u in signals.facts(r):
                    intel.add_fact(conn, accts[d]["key"], f, v, u, date.today().isoformat(), "medium", "fact", "signals"); n += 1
        print("facts written:", n)


if __name__ == "__main__":
    main()
