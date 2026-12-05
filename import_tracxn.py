"""Load the Tracxn list (data/tracxn.psv, copied from the user's Tracxn bookmark) into sales_tracxn, matched to our accounts by website domain.

    python import_tracxn.py        Prints rows that matched nothing so they can be fixed by hand.

Only facts Tracxn shows are stored; nothing is inferred. The sales site shows funding stage, total raised, headcount and the date of the last round.
"""
import csv
import json
import re
from datetime import datetime

import db
import sales_app

DDL = "CREATE TABLE IF NOT EXISTS sales_tracxn (account_key TEXT PRIMARY KEY, body TEXT)"


def dom(s):
    return re.sub(r"^(https?://)?(www\.)?|/.*$", "", (s or "").strip().lower())


def iso(s):
    """'Sep 22, 2026' -> 2026-09-22, 'May 2020' -> 2020-05-01, '2023' -> 2023-01-01, '' -> ''."""
    for fmt, f in (("%b %d, %Y", None), ("%b %Y", None), ("%Y", None)):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return ""


def main():
    vs, _ = sales_app.load()
    by_dom = {dom(v["domain"]): v["key"] for v in vs}
    by_name = {v["name"].lower(): v["key"] for v in vs}
    by_name["cognition ai"] = by_name.get("cognition")   # Tracxn names it differently
    rows = list(csv.DictReader(open("data/tracxn.psv", encoding="utf-8"), delimiter="|"))
    out, miss = {}, []
    for r in rows:
        key = by_dom.get(dom(r["domain"])) or by_name.get(r["name"].lower())
        if not key:
            miss.append(r["name"] + " " + r["domain"])
            continue
        inv = r["investors"] if r["investors"] != "-" else ""
        out[key] = {"stage": r["stage"], "raised": "" if r["funding"] == "-" else "$" + r["funding"], "employees": "" if r["employees"] == "-" else r["employees"],
                    "valuation": "" if r["valuation"] == "-" else "$" + r["valuation"], "last_round": r["last_round"], "last_round_iso": iso(r["last_round"]),
                    "xcorn": {"U": "Unicorn", "S": "Soonicorn", "M": "Minicorn", "D": "Decacorn"}.get(r["xcorn"], ""), "investors": inv, "founded": "" if r["founded"] == "-" else r["founded"], "score": r["score"]}
    with db.connect() as conn:
        conn.execute(DDL)
        conn.execute("DELETE FROM sales_tracxn")
        for k, d in out.items():
            conn.execute("INSERT INTO sales_tracxn (account_key, body) VALUES (?,?)", [k, json.dumps(d, ensure_ascii=False)])
    print(f"matched {len(out)} of {len(rows)} Tracxn rows to {len(vs)} accounts")
    print("no account for:", miss)
    print("accounts with no Tracxn row:", [v["name"] for v in vs if v["key"] not in out])


if __name__ == "__main__":
    main()
