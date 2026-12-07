"""Free public-source research for Tier 1 accounts: Hacker News (Algolia API) and Dev.to (public API). No keys, no spend.

    python studio/research_free.py

Writes studio/out/signals_live.json. Reddit is NOT used: its unauthenticated endpoint returns 403 and we do not bypass that.
Only title, url, date and points are stored (no personal data). An item counts as account-specific only if the company
name appears in its title; it counts as a Common Room signal only if the title or text mentions Common Room.
"""
import json, re, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests

HERE = Path(__file__).resolve().parent
UA = {"User-Agent": "gtm-research/0.1"}
SINCE = int((datetime.now(timezone.utc) - timedelta(days=365)).timestamp())
TOPIC = re.compile(r"common room|devrel|developer relations|developer[- ]led|community[- ]led|product[- ]led|attribution|buying intent|pipeline|open[- ]source (?:business|monetiz)|plg|go[- ]to[- ]market|gtm", re.I)
GLOBAL_Q = ["common room alternative", "common room zoom", "developer attribution", "developer-led growth pipeline", "community-led growth", "reo.dev"]
log = []


def get(url, **kw):
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=20, **kw)
            if r.status_code == 429:
                time.sleep(2 ** (i + 1)); continue
            r.raise_for_status()
            return r.json()
        except Exception as e:
            log.append(f"{url[:80]} {type(e).__name__}")
            time.sleep(1.5 * (i + 1))
    return None


def hn(q, tags="(story,comment)", n=15):
    d = get(f"https://hn.algolia.com/api/v1/search_by_date?query={quote(q)}&tags={tags}&numericFilters=created_at_i>{SINCE}&hitsPerPage={n}")
    out = []
    for h in (d or {}).get("hits", []):
        text = h.get("title") or h.get("story_title") or ""
        body = re.sub(r"<[^>]+>", " ", h.get("comment_text") or "")
        out.append(dict(source="Hacker News", url=f"https://news.ycombinator.com/item?id={h['objectID']}", title=text, date=h["created_at"][:10], points=h.get("points"),
                        excerpt=" ".join(body.split())[:220], _text=f"{text} {body}"))
    return out


def devto(q):
    d = get(f"https://dev.to/api/articles?per_page=10&tag={quote(re.sub('[^a-z0-9]', '', q.lower()))}")
    return [dict(source="Dev.to", url=a["url"], title=a["title"], date=a["published_at"][:10], points=a.get("positive_reactions_count"), excerpt=(a.get("description") or "")[:220],
                 _text=f"{a['title']} {a.get('description') or ''}") for a in (d or []) if a.get("published_at", "")[:4] >= str(datetime.now().year - 1)]


def main():
    acc = json.load(open(HERE / "out" / "studio.json", encoding="utf-8"))["accounts"]
    t1 = [a for a in acc if a["tier"] == 1]
    out = {"run": datetime.now(timezone.utc).date().isoformat(), "sources": ["Hacker News (Algolia)", "Dev.to"], "reddit": "not accessible without authenticated API (403); not bypassed",
           "global": [], "accounts": {}, "errors": log}
    for q in GLOBAL_Q:
        for h in hn(q, n=10):
            if re.search(r"common room|reo\.dev|developer attribution|developer[- ]led|community[- ]led", h["_text"], re.I):  # Algolia matches loosely; keep real topical hits only
                h.pop("_text"); h["query"] = q; out["global"].append(h)
        time.sleep(0.4)
    for a in t1:
        nm, hits = a["name"], []
        pat = re.compile(r"\b" + re.escape(nm) + r"\b", re.I)
        for h in hn(f'"{nm}"', n=25):
            named = bool(pat.search(h["title"]))
            cr = bool(re.search(r"common room", h["_text"], re.I))
            if (named or pat.search(h["_text"])) and (TOPIC.search(h["_text"]) or named):
                h["named_in_title"], h["mentions_common_room"] = named, cr
                h["topic"] = bool(TOPIC.search(h["_text"]))
                hits.append(h)
        for h in devto(nm.split()[0]):
            if pat.search(h["_text"]) and TOPIC.search(h["_text"]):
                h["named_in_title"], h["mentions_common_room"], h["topic"] = bool(pat.search(h["title"])), bool(re.search("common room", h["_text"], re.I)), True
                hits.append(h)
        seen, keep = set(), []
        for h in hits:  # context only: the company must be named in the title; drop hiring threads and duplicates
            h.pop("_text")
            k = (h["title"], h["date"])
            if h["named_in_title"] and k not in seen and not re.match(r"ask hn: who (is hiring|wants)", h["title"], re.I):
                seen.add(k); keep.append(h)
        hits = keep
        out["accounts"][a["domain"]] = hits
        time.sleep(0.4)
    json.dump(out, open(HERE / "out" / "signals_live.json", "w", encoding="utf-8"), indent=1)
    n = sum(len(v) for v in out["accounts"].values())
    print(f"{len(t1)} accounts, {n} account items, {len(out['global'])} global items, {len(log)} errors")


if __name__ == "__main__":
    main()
