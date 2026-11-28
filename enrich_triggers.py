"""Buying triggers and community, found with Gemini + Google Search (grounded; real URLs): what happened in the last 12 months that makes now a good moment (funding, a new marketing / growth / RevOps / DevRel
leader, a new CRM or data tool, a launch, layoffs), the size of its developer community (Discord, Slack, forum, GitHub Discussions), and what developers say about it on Reddit and forums (public pages found by search;
Reddit's own API is not used without credentials).

    python enrich_triggers.py [--domain x.com] [--workers 4] [--redo]
Facts: why_now, community_footprint (appended to what the site scan found), reddit_discussion. Each cites the first page the model used (medium confidence, not word-checked); no URL -> an unsourced interpretation.
Resumable: data/triggers_done.json. Needs GEMINI_API_KEY."""
import argparse, concurrent.futures as cf, json, os
from datetime import date

import requests
from dotenv import load_dotenv

import db, intel, llm, pipeline_io as io, reo_list
from enrich_search import URL

load_dotenv()
DONE = io.DATA_DIR / "triggers_done.json"


def ask(name, domain):
    model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
    q = (f"Research {name} ({domain}) with Google Search. Answer as ONE JSON object with exactly these keys: "
         "triggers (list of up to 4 dated events from the last 12 months that change how it buys tools: funding round, new marketing/growth/revenue-operations/developer-relations leader, new CRM or data tool, major launch, layoffs; "
         "each {\"event\": text, \"date\": 'YYYY-MM' or null, \"url\": real page}), "
         "community (one sentence on its developer community: Discord / Slack / forum / GitHub Discussions, with member counts only if a page states them, else null), community_url, "
         "reddit (one or two sentences on what developers say about the company or product on Reddit or forums, neutral wording, or null if nothing found), reddit_url (a real reddit.com or forum thread URL, or null). "
         "Use null or [] for anything you cannot find. Never guess; never invent a URL.")
    body = {"contents": [{"role": "user", "parts": [{"text": q}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0}}
    r = requests.post(URL.format(model=model), json=body, headers={"x-goog-api-key": os.getenv("GEMINI_API_KEY")}, timeout=150)
    d = r.json()
    if r.status_code != 200:
        raise RuntimeError((d.get("error") or {}).get("message", r.text[:150]))
    return llm._parse_json("".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]))


def facts(res):
    ok = lambda u: isinstance(u, str) and u.startswith(("http://", "https://"))
    out = []
    t = [x for x in (res.get("triggers") or []) if isinstance(x, dict) and x.get("event")]
    if t:
        out.append(("why_now", " ".join(f"{x.get('date') or 'recent'}: {x['event']}." for x in t[:4]), next((x["url"] for x in t if ok(x.get("url"))), "")))
    if res.get("community"):
        out.append(("community_footprint", res["community"], res.get("community_url") if ok(res.get("community_url")) else ""))
    if res.get("reddit"):
        out.append(("reddit_discussion", res["reddit"], res.get("reddit_url") if ok(res.get("reddit_url")) else ""))
    return out


def main():
    p = argparse.ArgumentParser(); p.add_argument("--domain"); p.add_argument("--workers", type=int, default=4); p.add_argument("--redo", action="store_true"); a = p.parse_args()
    done = {} if a.redo or not DONE.exists() else json.loads(DONE.read_text(encoding="utf-8"))
    with db.connect() as conn:
        intel.init(conn)
        accts = {x["domain"]: x for x in conn.rows("SELECT key, name, domain FROM ra_accounts") if x["domain"]}
    if True:   # no connection is held while waiting on the model (Neon drops idle ones)
        todo = [a.domain] if a.domain else [d for d in reo_list.DOMAINS if d in accts and d not in done]
        print(len(todo), "to research")

        def one(d):
            try:
                return d, ask(accts[d]["name"], d), None
            except Exception as e:
                return d, None, str(e)[:120]
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for i, (d, res, err) in enumerate(ex.map(one, todo), 1):
                if err:
                    print(f"[{i}/{len(todo)}] {d}: failed {err}", flush=True); continue
                n = 0
                with db.connect() as conn:
                    for f, v, u in facts(res):
                        cur = intel.current_facts(conn.rows("SELECT * FROM ra_facts WHERE account_key = ?", [accts[d]["key"]])).get(f)
                        if f == "community_footprint" and cur and cur.get("origin") == "signals":
                            v = cur["value"] + " " + v    # keep what the site scan found, add what search found
                        intel.add_fact(conn, accts[d]["key"], f, v, u, date.today().isoformat(), "medium" if u else "low", "fact" if u else "ai_interpretation", "gemini-search"); n += 1
                done[d] = date.today().isoformat(); DONE.write_text(json.dumps(done))
                print(f"[{i}/{len(todo)}] {d}: {n} facts", flush=True)


if __name__ == "__main__":
    main()
