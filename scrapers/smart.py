"""fetch_doc with an optional Firecrawl step for pages that need JavaScript.

Behaviour with no FIRECRAWL_API_KEY is identical to scrapers.own_scraper.fetch_doc (nothing is sent anywhere). With a key:
  * the lightweight own scraper always goes first (free, polite, robots.txt respected);
  * Firecrawl is used only when the page needs JavaScript to show its content, or the site answered 429/503 (rate limiting): never for a 401/403 bot block;
  * sites that block automated readers on purpose (review sites, LinkedIn, analyst sites) are never sent to Firecrawl: that would be getting around the block;
  * every Firecrawl call is counted, so credits per useful page can be reported; a monthly cap (FIRECRAWL_MAX_CALLS, default 100) stops runaway use.
"""
import os
import time
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

from scrapers import own_scraper

load_dotenv()   # finds the project's .env, so the key is read however this module is started

NEVER = ("g2.com", "capterra.com", "trustradius.com", "gartner.com", "linkedin.com", "softwareadvice.com", "getapp.com", "trustpilot.com")
API = "https://api.firecrawl.dev/v1/scrape"
STATS = {"own": 0, "firecrawl": 0, "firecrawl_failed": 0, "skipped_blocked_site": 0}
_post = requests.post   # tests replace this


def _key():
    return os.getenv("FIRECRAWL_API_KEY", "").strip()


def _never(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in NEVER)


def _firecrawl(url):
    r = _post(API, headers={"Authorization": "Bearer " + _key(), "Content-Type": "application/json"}, json={"url": url, "formats": ["markdown", "links"], "onlyMainContent": True}, timeout=60)
    r.raise_for_status()
    d = (r.json() or {}).get("data") or {}
    md = d.get("markdown") or ""
    if not md.strip():
        raise own_scraper.OwnScrapeError("Firecrawl returned no content", 502)
    return {"markdown": md[:own_scraper.MAX_TEXT_CHARS], "raw_html": "", "links": list(d.get("links") or [])[:own_scraper.MAX_LINKS], "via": "firecrawl", "needs_js": False}


def fetch_doc(url):
    """Own scraper first; Firecrawl only for JavaScript-only pages or rate limiting, and only when a key is set."""
    try:
        doc = own_scraper.fetch_doc(url)
        STATS["own"] += 1
        if not (doc.get("needs_js") and _key()):
            return doc
        if _never(url):
            STATS["skipped_blocked_site"] += 1
            return doc
        cause = doc
    except own_scraper.OwnScrapeError as e:
        if not (_key() and getattr(e, "status_code", None) in (429, 503)) or _never(url):
            if _never(url):
                STATS["skipped_blocked_site"] += 1
            raise
        cause = e
    if STATS["firecrawl"] >= int(os.getenv("FIRECRAWL_MAX_CALLS", "100")):
        if isinstance(cause, Exception):
            raise cause
        return cause
    try:
        STATS["firecrawl"] += 1
        return _firecrawl(url)
    except Exception:
        STATS["firecrawl_failed"] += 1
        if isinstance(cause, Exception):
            raise cause
        return cause
