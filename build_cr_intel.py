"""Common Room intelligence for every account: how the company uses Common Room today, who uses it, and who could be a champion for Reo.Dev. Researched with live web search, stored in sales_cr.

    python build_cr_intel.py [--workers 4] [--limit N] [--key KEY] [--force]      Skips accounts already done unless --force.

Every person must come with a public page that names them. We fetch that page and mark the person verified only when the name appears on it
(LinkedIn blocks fetching, so a linkedin.com/in/ link is kept as unverified). Nothing is guessed; an empty list is a valid answer.
"""
import argparse
import concurrent.futures as cf
import json
import re
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

import db
import llm
import sales_app

load_dotenv()

DDL = "CREATE TABLE IF NOT EXISTS sales_cr (account_key TEXT PRIMARY KEY, body TEXT, built_at TEXT)"
TEAMS = "Developer Relations, Community, Growth, Marketing Operations, Revenue Operations, Sales, Sales Development, Customer Success, Product, Engineering, Leadership"


def ask(name, domain, does):
    q = (f"{name} ({domain}) is a customer of Common Room, the community and buyer-signal platform (acquired by Zoom). Company: {does[:300]}. Use web search to research, as of today:\n"
         "1. How does this company use Common Room today, and for what use case? Look for their own pages, case studies on commonroom.io, job posts that list Common Room, talks, blog posts, community pages.\n"
         "2. Which people at this company work in Common Room day to day (community, developer relations, growth, marketing or revenue operations, sales development)? Look for job posts, bios, talks and posts that mention Common Room.\n"
         "3. Who could be a champion for a competing developer-signal tool: someone with a stake in seeing which companies and engineers sit behind developer activity, who owns the Common Room relationship or budget.\n"
         "Answer as ONE JSON object: {\"uses_common_room\": \"confirmed\" | \"likely\" | \"unknown\", \"use_case\": one sentence on what they use it for, or \"\", "
         "\"how\": one sentence on how they use it (which signals, which team), or \"\", \"evidence\": [{\"text\": what the page says, \"url\": real page}], "
         f"\"users\": [{{\"name\": full name, \"title\": current title, \"team\": one of {TEAMS}, \"url\": a public page naming this person at this company, \"why\": how they relate to Common Room}}], "
         "\"champions\": [{\"name\": ..., \"title\": ..., \"url\": ..., \"why\": why this person would care and could sponsor a trial}], "
         "\"angle\": one sentence a Reo.Dev salesperson can open with, based only on what you found}. "
         "Rules: only real people found on a citable page who appear to still work at the company; never guess names, titles or URLs; up to 4 users and 3 champions; "
         "state \"unknown\" and leave lists empty when you cannot find it. 'confirmed' needs a page that names Common Room as used by this company.")
    return llm.search_json(q, timeout=120)


def verify(p):
    """True when the cited page names the person, False when it does not, None when it could not be checked."""
    url = (p.get("url") or "").strip()
    if not url.startswith("http"):
        return False
    if "linkedin.com" in url:
        return None
    try:
        r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0 (research; student project)"})
        text = re.sub(r"\s+", " ", r.text).lower()
    except requests.RequestException:
        return None
    parts = (p.get("name") or "").lower().split()
    return bool(parts) and parts[0] in text and parts[-1] in text


def clean(d):
    s = lambda x, n=300: str(x or "").strip()[:n]
    out = {"uses": d.get("uses_common_room") if d.get("uses_common_room") in ("confirmed", "likely", "unknown") else "unknown", "use_case": s(d.get("use_case")), "how": s(d.get("how")), "angle": s(d.get("angle")),
           "evidence": [{"text": s(e.get("text")), "url": s(e.get("url"), 400)} for e in (d.get("evidence") or [])[:4] if isinstance(e, dict) and str(e.get("url") or "").startswith("http")]}
    for key, cap in (("users", 4), ("champions", 3)):
        people = []
        for p in (d.get(key) or [])[:cap]:
            if not isinstance(p, dict) or not s(p.get("name"), 80) or not str(p.get("url") or "").startswith("http"):
                continue
            people.append({"name": s(p.get("name"), 80), "title": s(p.get("title"), 120), "team": s(p.get("team"), 40), "url": s(p.get("url"), 400), "why": s(p.get("why"), 240), "verified": verify(p)})
        out[key] = people
    return out


def one(v, force=False):
    d = clean(ask(v["name"], v["domain"], v.get("does") or ""))
    d["built_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--key", default="")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    vs, _ = sales_app.load()
    with db.connect() as conn:
        conn.execute(DDL)
        done = {r["account_key"] for r in conn.rows("SELECT account_key FROM sales_cr")}
    todo = [v for v in vs if (v["key"] == a.key if a.key else (a.force or v["key"] not in done))]
    todo = todo[:a.limit] if a.limit else todo
    print(len(todo), "accounts", flush=True)
    ok = bad = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one, v): v for v in todo}
        for f in cf.as_completed(futs):
            v = futs[f]
            try:
                d = f.result()
            except Exception as e:
                bad += 1
                print("FAIL", v["key"], str(e)[:100], flush=True)
                continue
            with db.connect() as conn:
                conn.execute("DELETE FROM sales_cr WHERE account_key = ?", [v["key"]])
                conn.execute("INSERT INTO sales_cr (account_key, body, built_at) VALUES (?,?,?)", [v["key"], json.dumps(d, ensure_ascii=False), d["built_at"]])
            ok += 1
            print(f"{ok + bad}/{len(todo)} {v['name']}: {d['uses']}, {len(d['users'])} users, {len(d['champions'])} champions", flush=True)
    print("done", ok, "failed", bad)


if __name__ == "__main__":
    main()
