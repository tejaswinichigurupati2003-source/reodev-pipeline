"""Research each account on Reo.Dev's list with Gemini and Google Search grounding: headquarters, size, industry, funding stage, revenue (only if publicly reported), what it sells and to whom.

    python enrich_search.py                 # every listed account not done yet
    python enrich_search.py --domain x.com  # one (redoes it)
    python enrich_search.py --workers 4

Each fact is stored with the first page the model says it used (a real URL; not checked word for word, so confidence is medium), or, with no URL, as an unsourced interpretation. A fact a person or an earlier sourced
research pass already holds is never overwritten. Resumable: finished domains are listed in data/search_enriched.json. Needs GEMINI_API_KEY. Nothing is sent anywhere.
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
from datetime import date

import requests
from dotenv import load_dotenv

import db
import intel
import llm
import pipeline_io as io
import reo_list

load_dotenv()
DONE = io.DATA_DIR / "search_enriched.json"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
KEYS = ("headquarters", "employee_range", "industry", "sub_industry", "product", "customers", "business_model", "funding_stage", "total_funding", "founded", "annual_revenue", "open_source", "sells_to_developers", "source_urls")


def ask(name, domain):
    model = os.getenv("GEMINI_MODEL") or (os.getenv("OPENROUTER_MODEL") or "").replace("google/", "") or "gemini-2.5-flash"
    q = (f"Research the company {name} ({domain}) with Google Search and answer as one JSON object with exactly these keys: "
         "headquarters (city, country), employee_range (like '51-200', or null), industry, sub_industry, product (one sentence: what it sells), customers (who it sells to), "
         "business_model (for example 'SaaS, open-core'), funding_stage (for example 'Series B', or 'public', or null), total_funding (like '$90M', or null), founded (year or null), "
         "annual_revenue (ONLY if a reliable source reports it, else null), open_source (true/false/null), sells_to_developers (true/false/null), "
         "source_urls (a list of the real page URLs you used, most useful first). Use null for anything you cannot find; never guess.")
    body = {"contents": [{"role": "user", "parts": [{"text": q}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0}}
    r = requests.post(URL.format(model=model), json=body, headers={"x-goog-api-key": os.getenv("GEMINI_API_KEY")}, timeout=150)
    d = r.json()
    if r.status_code != 200:
        raise RuntimeError((d.get("error") or {}).get("message", r.text[:150]))
    text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
    res = llm._parse_json(text)
    return {k: res.get(k) for k in KEYS}


def size_text(rng):
    nums = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", str(rng or ""))]
    if not nums:
        return ""
    return f"About {sum(nums[:2]) // len(nums[:2])} employees (reported range {rng})" if len(nums) > 1 else f"About {nums[0]} employees"


def store(conn, key, domain, res):
    live = intel.current_facts(conn.rows("SELECT * FROM ra_facts WHERE account_key = ?", [key]))
    srcs = [u for u in (res.get("source_urls") or []) if isinstance(u, str) and u.startswith(("http://", "https://"))]
    src = srcs[0] if srcs else ""
    dev = res.get("sells_to_developers")
    values = {"headquarters": res.get("headquarters"), "employee_count": size_text(res.get("employee_range")), "industry": res.get("industry"), "sub_industry": res.get("sub_industry"),
              "core_product": res.get("product"), "target_customers": res.get("customers"), "business_model": res.get("business_model"),
              "company_stage": " ".join(x for x in (res.get("funding_stage"), ("(total " + res["total_funding"] + ")") if res.get("total_funding") else "") if x),
              "revenue": ("About " + str(res["annual_revenue"]) + " a year") if res.get("annual_revenue") else "",
              "developer_ecosystem": (f"Sells to developers: {'yes' if dev else 'no' if dev is False else 'unknown'}; open source: {'yes' if res.get('open_source') else 'no' if res.get('open_source') is False else 'unknown'}.") if dev is not None or res.get("open_source") is not None else ""}
    n = 0
    for field, value in values.items():
        value = (value or "").strip()
        cur = live.get(field)
        if not value or (cur and cur.get("kind") == "fact" and cur.get("confidence") in ("high", "medium") and cur.get("origin") != "scraper:pipeline step2" and cur.get("source_url")):
            continue   # never replace a sourced fact
        intel.add_fact(conn, key, field, value, src, date.today().isoformat(), "medium" if src else "low", "fact" if src else "ai_interpretation", "gemini-search")
        n += 1
    return n


def one(item):
    key, name, domain = item
    try:
        return key, domain, ask(name, domain), None
    except Exception as e:
        return key, domain, None, str(e)[:150]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--domain")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args(argv)
    done = json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else {}
    with db.connect() as conn:
        intel.init(conn)
        rows = [r for r in conn.rows("SELECT key, name, domain FROM ra_accounts WHERE domain IS NOT NULL AND domain <> ''") if reo_list.listed(r["domain"])]
    seen, todo = set(), []
    for r in rows:   # one account per organisation: the first row of each listed domain
        d = reo_list.ALIASES.get(r["domain"], r["domain"])
        if d in seen or (a.domain and d != a.domain) or (not a.domain and d in done):
            continue
        seen.add(d)
        todo.append((r["key"], r["name"], d))
    print(len(todo), "accounts to research", flush=True)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, (key, domain, res, err) in enumerate(ex.map(one, todo), 1):
            if err:
                print(f"[{i}/{len(todo)}] {domain}: failed: {err}", flush=True)
                continue
            try:
                with db.connect() as conn:
                    n = store(conn, key, domain, res)
                done[domain] = date.today().isoformat()
                DONE.write_text(json.dumps(done, indent=1), encoding="utf-8")
                print(f"[{i}/{len(todo)}] {domain}: {n} facts", flush=True)
            except Exception as e:   # a database hiccup must not lose the rest
                print(f"[{i}/{len(todo)}] {domain}: not stored: {str(e)[:120]}", flush=True)


if __name__ == "__main__":
    main()
