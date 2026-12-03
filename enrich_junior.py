"""Find junior, hands-on people at every listed account who likely use customer/community/buyer-signal tools day to day (community or DevRel associates, marketing/revenue-operations analysts,
growth and demand-gen coordinators, SDRs), from public pages only, so they can be interviewed about use cases and troubles. Stored as contacts with seniority 'junior', origin 'gemini-search',
a cited page, and a note to confirm the role. No emails are guessed.

    python enrich_junior.py [--workers 3] [--limit N]     Skips accounts that already have a junior contact."""
import argparse, concurrent.futures as cf, re

from dotenv import load_dotenv

import contacts, db, intel_views, llm

load_dotenv()


def ask(name, domain):
    q = (f"Find up to 3 junior or mid-level, hands-on employees currently at {name} ({domain}) who would use customer, community or buyer-signal tools day to day: community or developer-relations associates/managers, "
         "marketing-operations or revenue-operations analysts/specialists, growth or demand-generation coordinators/managers, SDRs/BDRs. Not executives or heads. Use web search. Answer as ONE JSON object: "
         "{\"people\": [{\"name\": full name, \"title\": current title, \"url\": a real public page naming this person at this company (team page, talk, blog author page or linkedin.com/in/ profile), "
         "\"team\": one of 'Developer Relations','Community','Growth','Marketing Operations','Revenue Operations','Sales Development'}]}. Only people you found on a citable page who appear to still work there. "
         "Empty list if unsure. Never guess names or URLs.")
    return llm.search_json(q).get("people") or []


def main():
    p = argparse.ArgumentParser(); p.add_argument("--workers", type=int, default=3); p.add_argument("--limit", type=int, default=0); a = p.parse_args()
    g = intel_views._gtm_fresh()
    todo = [r for r in g["all"] if r["a"].get("domain") and not any(c.get("seniority_band") == "junior" for c in r["a"]["contacts"])]
    todo = todo[:a.limit] if a.limit else todo
    print(len(todo), "accounts to search", flush=True)

    def one(r):
        try:
            return r, ask(r["name"], r["a"]["domain"]), None
        except Exception as e:
            return r, [], str(e)[:100]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, (r, people, err) in enumerate(ex.map(one, todo), 1):
            n = 0
            for attempt in range(4):   # a DNS blip must not stop the run
              try:
               with db.connect() as conn:
                for x in people[:3]:
                    url = x.get("url") or ""
                    if not (x.get("name") and x.get("title") and url.startswith("http") and re.fullmatch(r"[\w.'’ -]{3,60}", x["name"])):
                        continue
                    try:
                        contacts.add_contact(conn, r["key"], x["name"], x["title"], linkedin=url if "linkedin.com/in/" in url else "", evidence_url=url, team=x.get("team") or "", seniority_band="junior",
                                             origin="gemini-search", why_this_person="Hands-on role: likely uses the tooling daily, so can describe real use cases and problems.",
                                             notes="Found by web search from a public page; confirm the role before any outreach.")
                        n += 1
                    except ValueError:
                        pass
               break
              except Exception:
               n = 0
               import time; time.sleep(5)
            print(f"[{i}/{len(todo)}] {r['name']}: {n}" + (f" ({err})" if err else ""), flush=True)


if __name__ == "__main__":
    main()
