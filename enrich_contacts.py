"""Find the people to approach at the top accounts (Tier 1 and 2) from public pages, with Gemini + Google Search: the head of developer relations / community, growth or developer marketing, marketing or
revenue operations, demand generation. A person is stored only with a real page that names them and their role (a company team page, a talk, a post, a public LinkedIn profile); no emails are guessed.
Stored as contacts with origin 'gemini-search', involvement Unknown, and a note to confirm the role before outreach.

    python enrich_contacts.py [--tiers 1 2] [--workers 4]      Skips accounts that already have a relevant contact. Needs GEMINI_API_KEY."""
import argparse, concurrent.futures as cf, os, re

import requests
from dotenv import load_dotenv

import contacts, db, intel_views, llm
from enrich_search import URL

load_dotenv()


def ask(name, domain):
    model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
    q = (f"Find up to 3 people who currently work at {name} ({domain}) in these roles, in this order of preference: head or lead of developer relations / community / developer marketing; growth or demand generation; "
         "marketing operations or revenue operations; VP or head of marketing. Use Google Search. Answer as ONE JSON object: {\"people\": [{\"name\": full name, \"title\": current title, \"url\": a real public page that names this person at this company "
         "(team page, conference talk, blog author page, or linkedin.com/in/ profile), \"team\": one of 'Developer Relations','Community','Growth','Marketing Operations','Revenue Operations','Marketing'}]}. "
         "Only include people you found on a page you can cite and who appear to still work there. Return an empty list if unsure. Never guess names or URLs.")
    body = {"contents": [{"role": "user", "parts": [{"text": q}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0}}
    r = requests.post(URL.format(model=model), json=body, headers={"x-goog-api-key": os.getenv("GEMINI_API_KEY")}, timeout=150)
    d = r.json()
    if r.status_code != 200:
        raise RuntimeError((d.get("error") or {}).get("message", r.text[:150]))
    return llm._parse_json("".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])).get("people") or []


def main():
    p = argparse.ArgumentParser(); p.add_argument("--tiers", type=int, nargs="+", default=[1, 2]); p.add_argument("--workers", type=int, default=4); a = p.parse_args()
    g = intel_views._gtm_fresh()
    todo = [r for r in g["all"] if r["tier"] in a.tiers and not r["a"].get("relevant_contacts") and r["a"].get("domain")]
    print(len(todo), "accounts without a relevant contact")

    def one(r):
        try:
            return r, ask(r["name"], r["a"]["domain"]), None
        except Exception as e:
            return r, [], str(e)[:100]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, (r, people, err) in enumerate(ex.map(one, todo), 1):
            n = 0
            with db.connect() as conn:   # a fresh connection per account: Neon drops idle ones during the model wait
                for x in people[:3]:
                    url = x.get("url") or ""
                    if not (x.get("name") and x.get("title") and url.startswith("http") and re.fullmatch(r"[\w.'’ -]{3,60}", x["name"])):
                        continue
                    try:
                        contacts.add_contact(conn, r["key"], x["name"], x["title"], linkedin=url if "linkedin.com/in/" in url else "", evidence_url=url, team=x.get("team") or "", origin="gemini-search",
                                             notes="Found by web search from a public page; confirm the person still holds this role before any outreach.")
                        n += 1
                    except ValueError:
                        pass
            print(f"[{i}/{len(todo)}] {r['name']}: {n} contacts" + (f" ({err})" if err else ""), flush=True)


if __name__ == "__main__":
    main()
