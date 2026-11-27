"""Does the company's own home page load Common Room's tracking script?

Common Room's site-visitor snippet loads from cdn.cr-relay.com (.../signals.js). Seeing it in a company's own page HTML is first-hand, dated evidence that the company
runs Common Room's website tracking, the same thing a technographics service like Bloomberry reports. It is not proof of a contract and it only finds sites that put the
script straight in the page (not through a tag manager), so 'not seen' means nothing. Uses the project's polite scraper (robots.txt, public hosts only, one request a second).

    python detect_script.py                  # every domain on Reo.Dev's list (and the other accounts we hold)
    python detect_script.py --domain x.com   # one
The same page fetch also looks for REO.DEV's own tracking script (static.reo.dev): a company that loads it is almost certainly already a Reo.Dev customer (or trialling it),
so it is marked 'potential overlap' for a person to confirm with Reo.Dev before any outreach. Reo.Dev told us some of its listed accounts are also its customers.

Writes data/script_scan.json and adds one evidence row per company where Common Room's script was seen. Nothing is sent anywhere.
"""
import argparse
import json
import re
from datetime import date

import db
import intel
import pipeline_io as io
import reo_list
from scrapers import own_scraper

SCRIPT = re.compile(r"(?:cdn|api)\.cr-relay\.com[\w/.\-]*", re.I)
REO = re.compile(r"static\.reo\.dev[\w/.\-]*", re.I)
OUT = io.DATA_DIR / "script_scan.json"


def scan(domain):
    try:
        doc = own_scraper.fetch_doc("https://" + domain)
    except Exception as e:   # blocked, down, needs JavaScript: recorded as not scanned, never as 'not a customer'
        return {"domain": domain, "scanned": False, "error": str(e)[:120]}
    hits = sorted(set(SCRIPT.findall(doc["raw_html"])))
    reo = sorted(set(REO.findall(doc["raw_html"])))
    return {"domain": domain, "scanned": True, "found": bool(hits), "snippet": hits[0] if hits else "", "reo": bool(reo), "reo_snippet": reo[0] if reo else "", "url": "https://" + domain + "/"}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--domain")
    args = p.parse_args(argv)
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    with db.connect() as conn:
        intel.init(conn)
        accts = {a["domain"]: a for a in conn.rows("SELECT key, domain FROM ra_accounts WHERE domain IS NOT NULL AND domain <> ''")}
    todo = [args.domain] if args.domain else [d for d in sorted(set(reo_list.DOMAINS) | set(accts)) if d not in done or not done[d].get("scanned") or "reo" not in done[d]]
    print(len(todo), "domains to scan", flush=True)
    for i, d in enumerate(todo, 1):
        done[d] = scan(d)
        r = done[d]
        print(f"[{i}/{len(todo)}] {d}: " + ("SCRIPT SEEN" + (" + REO SCRIPT" if r.get("reo") else "") if r.get("found") else "REO SCRIPT SEEN" if r.get("reo") else "not seen" if r["scanned"] else "not scanned: " + r["error"]), flush=True)
        OUT.write_text(json.dumps(done, indent=1), encoding="utf-8")
    today = date.today().isoformat()
    with db.connect() as conn:
        have = {(e["account_key"], e["url"]) for e in conn.rows("SELECT account_key, url FROM ra_verification")}
        n = 0
        for d, r in done.items():
            a = accts.get(d)
            if r.get("found") and a and (a["key"], r["url"]) not in have:
                intel.add_evidence(conn, a["key"], r["url"], "company_site_mention", today, "high", "supports",
                                   f"Common Room's tracking script is loaded on the company's own home page ({r['snippet']}). Seen {today}. Shows the company runs Common Room's website tracking; not a contract.",
                                   origin="scan:script", usage_date=today, retrieved_at=today)
                n += 1
        print("evidence rows added:", n)
        import reo_customers
        reo_customers.init(conn)
        marked = 0
        for d, r in done.items():
            a = accts.get(d)
            if r.get("reo") and a and a["key"] not in reo_customers.manual(conn):
                reo_customers.mark(conn, a["key"], "potential", f"Reo.Dev's own tracking script ({r['reo_snippet']}) is loaded on the company's home page. Seen {today}. Almost certainly already a Reo.Dev customer or trialling it: confirm with Reo.Dev before any outreach.", "", "script scan")
                marked += 1
        print("marked as possible Reo.Dev customers:", marked)


if __name__ == "__main__":
    main()
