"""Scout's reading of a company: its own public pages (home, about or team, blog or changelog, customers, and its feed), turned into a short intelligence profile.

    scan(domain, name) -> {"positioning", "themes", "recent": [{title, date, url}], "people": [{name, title, quote}], "customers", "stack", "sources": [urls], "scraped_at"}

What is stored is checked against the pages: a person is kept only if the name and the quote appear verbatim on the about or team page; a post is kept if its title appears in the feed or the page. Pages are read the way
a polite visitor would (scrapers/own_scraper.py: robots.txt, one request a second per site, public hosts only). Nothing is sent to the company. Saved in sales_intel by sales_toolkit.
"""
import re
import xml.etree.ElementTree as ET
from datetime import date

import sales_ai
from scrapers import own_scraper

PATHS = {"home": [""], "about": ["/about", "/company", "/about-us", "/team", "/people"], "news": ["/blog", "/changelog", "/news", "/updates", "/releases", "/resources"], "customers": ["/customers", "/case-studies"]}
FEEDS = ["/blog/rss.xml", "/blog/feed", "/rss.xml", "/feed", "/feed.xml", "/blog/feed.xml", "/blog/rss", "/atom.xml", "/index.xml", "/changelog/rss.xml"]
INTEL_SCHEMA = {"type": "object", "properties": {"positioning": {"type": "string"}, "themes": {"type": "array", "items": {"type": "string"}},
                "recent": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"}, "date": {"type": "string"}, "url": {"type": "string"}}, "required": ["title", "date", "url"]}},
                "people": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "title": {"type": "string"}, "quote": {"type": "string"}}, "required": ["name", "title", "quote"]}},
                "customers": {"type": "array", "items": {"type": "string"}}, "stack": {"type": "array", "items": {"type": "string"}}},
                "required": ["positioning", "themes", "recent", "people", "customers", "stack"]}


def norm(t):
    return re.sub(r"\W+", " ", (t or "").lower()).strip()


def has(text, s):
    return bool(norm(s)) and norm(s) in norm(text)


def get_page(domain, paths):
    """The first of these paths that returns a readable page: (url, text, html) or None."""
    for p in paths:
        try:
            d = own_scraper.fetch_doc(f"https://{domain}{p}")
        except Exception:   # a missing page or a refusal is normal; try the next
            continue
        if len(d.get("markdown") or "") > 200:
            return f"https://{domain}{p}", d["markdown"], d.get("raw_html") or ""
    return None


def parse_feed(xml):
    """Up to 6 (title, link, date) from an RSS or Atom document; [] when it is not one."""
    try:
        root = ET.fromstring(xml.encode("utf-8", "ignore"))
    except ET.ParseError:
        return []
    out = []
    for it in list(root.iter("item")) + [e for e in root.iter() if e.tag.endswith("}entry")]:
        g = lambda *names: next((c.text.strip() for c in it if c.text and c.tag.split("}")[-1] in names), "")
        link = g("link") or next((c.get("href") for c in it if c.tag.split("}")[-1] == "link" and c.get("href")), "")
        title = g("title")
        if title:
            out.append({"title": title[:160], "url": link[:300], "date": (g("pubDate", "published", "updated", "date") or "")[:24]})
    return out[:6]


def find_feed(domain, html):
    cands = re.findall(r'<link[^>]+type="application/(?:rss|atom)\+xml"[^>]*href="([^"]+)"', html or "", re.I) + re.findall(r'<link[^>]+href="([^"]+)"[^>]+type="application/(?:rss|atom)\+xml"', html or "", re.I)
    urls = [(u if u.startswith("http") else f"https://{domain}{u if u.startswith('/') else '/' + u}") for u in cands[:2]] + [f"https://{domain}{p}" for p in FEEDS]
    for u in urls:
        try:
            items = parse_feed(own_scraper.fetch_text(u))
        except Exception:
            continue
        if items:
            return u, items
    return "", []


def scan(domain, name=""):
    pages, texts, sources = {}, {}, []
    for kind, paths in PATHS.items():
        got = get_page(domain, paths)
        if got:
            pages[kind] = got
            texts[kind] = got[1]
            sources.append(got[0])
    if not pages:
        raise ValueError("No readable public page")
    feed_url, feed = find_feed(domain, pages.get("home", ("", "", ""))[2] or pages.get("news", ("", "", ""))[2])
    if feed_url:
        sources.append(feed_url)
    blob = "\n\n".join(f"[{k.upper()} PAGE {pages[k][0]}]\n{texts[k][:2600 if k != 'home' else 2000]}" for k in texts)
    feed_txt = "\n".join(f"- {i['title']} ({i['date']}) {i['url']}" for i in feed)
    prompt = (f"Company: {name or domain}. Read these public pages and answer about the company only from them.\n{blob}\n\nFEED ITEMS:\n{feed_txt or 'none'}\n\n"
              "TASK: positioning = what it says it does, in under 30 words, in its own terms. themes = up to 4 short product or strategy themes visible in the pages. recent = up to 5 recent posts, launches or releases with their title (exactly as written), date as written and url "
              "(use the feed items first). people = up to 6 named people with a job title that appear on a team, about or leadership page: name, title, and a short quote (under 15 words, copied exactly) that shows it; leave empty if none. "
              "customers = up to 6 customer names shown. stack = up to 5 technologies or platforms it names. Never invent anything not in the text.")
    d = sales_ai._gen(prompt, INTEL_SCHEMA, "You extract facts from web pages precisely and never invent.", 0.0)
    alltext = " ".join(texts.values()) + " " + feed_txt
    people = [p for p in (d.get("people") or []) if isinstance(p, dict) and has(texts.get("about", ""), p.get("name")) and has(texts.get("about", ""), p.get("quote")) and len(str(p.get("name"))) < 60][:6]
    recent = [{"title": r["title"][:160], "date": str(r.get("date", ""))[:24], "url": str(r.get("url", ""))[:300]} for r in (feed + [x for x in (d.get("recent") or []) if isinstance(x, dict) and x.get("title")])
              if has(alltext, r["title"])]
    seen, uniq = set(), []
    for r in recent:
        if norm(r["title"]) not in seen:
            seen.add(norm(r["title"]))
            uniq.append(r)
    return {"positioning": str(d.get("positioning", ""))[:240], "themes": [str(x)[:60] for x in (d.get("themes") or [])][:4], "recent": uniq[:5], "people": [{"name": p["name"], "title": str(p.get("title", ""))[:80], "quote": str(p["quote"])[:140]} for p in people],
            "customers": [str(x)[:40] for x in (d.get("customers") or [])][:6], "stack": [str(x)[:30] for x in (d.get("stack") or [])][:5], "sources": sources, "scraped_at": date.today().isoformat()}
