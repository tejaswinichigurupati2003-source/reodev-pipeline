"""Live signal engine: re-checks public sources for an account and stores only what is NEW.

Sources (all public, no logins, no bypassing):
  Hacker News (Algolia API), PyPI / npm download counts, the company's own job board (Ashby, Greenhouse, Lever public APIs),
  and, only when asked and under a daily cap, Firecrawl web search for recent news.
Rules: a signal needs a source URL or a named public API; the first run for an account stores jobs as a baseline (not "new");
duplicates are ignored; nothing here writes messages. Signals feed the Signals page and the timely-note AI, which still needs a human.
"""
import os, re, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

UA = {"User-Agent": "reo-gtm-studio/1.0 (public-source research)"}
DEVREL = re.compile(r"developer (advocate|relations|experience|evangelist)|devrel|community|evangelist|ecosystem", re.I)
NOT_DEVREL = re.compile(r"technical writer|technical staff|recruit|engineering manager", re.I)
GTM = re.compile(r"sales|account executive|business development|\bsdr\b|\bbdr\b|revenue|marketing|growth|partnership|go[- ]to[- ]market|\bgtm\b|customer success|solutions engineer", re.I)
BLOCK = re.compile(r"instagram|facebook|tiktok|linkedin|twitter|x\.com|youtube|reddit|tracxn|crunchbase|pitchbook|nasdaqprivatemarket|axevil|forge|stockanalysis|cbinsights|owler|zoominfo|rocketreach|glassdoor|indeed|g2\.com|capterra|preipo|pre-ipo|/stocks?/|docs?\.|/docs?/|\bdocs\b|/jobs?\b|/careers?|\bjobs?\b|(?:executive|engineer|manager|designer|recruiter|specialist|developer|director) at ", re.I)  # profile, stock-price and social pages are not news
NEWS_KIND = [("Funding news", r"\b(raises?|raised|funding|series [a-e]|valuation|seed round)\b"), ("Leadership change", r"\b(appoints?|names?|hires?|joins as|new (cro|cmo|cto|ceo|vp|chief))\b"),
             ("Product launch", r"\b(launch(?:es|ed)?|announces?|introduc\w+|releas\w+|unveils?|ships?)\b"), ("Partnership", r"\b(partner(?:s|ship)?|integrat\w+|acquir\w+|acquisition)\b")]
# which standing angle a live signal strengthens
KIND_ANGLE = {"Hiring (DevRel)": "devrel_roi", "Hiring (sales)": "plg_handoff", "Funding news": "new_budget", "Adoption": "oss_identity", "Community mention": "community_revenue", "Community post": "community_revenue", "Reddit discussion": "community_revenue"}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(url, **kw):
    try:
        r = requests.get(url, headers=UA, **{"timeout": 12, **kw})
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None


def _sig(domain, kind, skey, fact, url, source, when=None, base=0):
    return dict(domain=domain, kind=kind, skey=skey, fact=fact[:300], url=url or "", source=source, event_at=when or "", baseline=base)


def fetch_hn(a):
    name, out = a["name"], []
    if name.lower() in GENERIC_NAMES:
        return [], {}
    since = int((datetime.now(timezone.utc) - timedelta(days=30)).timestamp())
    d = _get(f"https://hn.algolia.com/api/v1/search_by_date?query=%22{requests.utils.quote(name)}%22&tags=story&numericFilters=created_at_i>{since}&hitsPerPage=10")
    pat = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
    for h in (d or {}).get("hits", []):
        t = h.get("title") or ""
        if pat.search(t) and (h.get("points") or 0) >= 3 and not re.match(r"ask hn: who (is hiring|wants)", t, re.I):  # 1-point hobby posts are noise
            out.append(_sig(a["domain"], "Community mention", f"hn:{h['objectID']}", f'"{t}" on Hacker News ({h.get("points") or 0} points)',
                            f"https://news.ycombinator.com/item?id={h['objectID']}", "Hacker News", h["created_at"][:10]))
    return out, {}


def fetch_reddit(a):
    """Recent posts in the company's own subreddit, from the public Arctic Shift archive (free, read-only, no login)."""
    m = re.search(r"/r/([A-Za-z0-9_]+)", (a.get("community") or {}).get("Reddit") or "")
    if not m:
        return [], {}
    sub, cutoff = m.group(1), datetime.now(timezone.utc).timestamp() - 30 * 86400
    d = _get(f"https://arctic-shift.photon-reddit.com/api/posts/search?subreddit={sub}&limit=8&sort=desc", timeout=20)
    out = []
    for p in ((d or {}).get("data") or []):
        if p.get("created_utc", 0) >= cutoff and not p.get("stickied") and p.get("selftext") not in ("[removed]", "[deleted]") and len(out) < 3:
            out.append(_sig(a["domain"], "Community post", f"rd:{p['id']}", f'"{p["title"].strip()}" in r/{sub} ({p.get("score", 0)} points, {p.get("num_comments", 0)} comments)',
                            "https://www.reddit.com" + p["permalink"], "Reddit (public archive)", datetime.fromtimestamp(p["created_utc"], timezone.utc).date().isoformat()))
    return out, {}


SCAN_SUBS = ("dataengineering", "devops", "MachineLearning", "selfhosted", "opensource", "LocalLLaMA", "programming", "kubernetes", "webdev", "Python", "cybersecurity", "aws")
# names that are also ordinary words: matching them in titles would mostly find unrelated posts
GENERIC_NAMES = {"circle", "coda", "dust", "port", "orb", "plane", "safety", "scout", "selector", "shaped", "tiny", "unit", "onyx", "nominal", "reflex", "glide", "exa", "kong", "runway",
                 "ditto", "lookout", "pathway", "solace", "sieve", "collate", "jit", "elastic", "embrace", "oso", "orkes", "kevel", "yuno", "agno", "atlan", "ably", "docker", "imply", "coiled", "jellyfish", "modulate", "cognition"}


def _bulk(sub):
    """Newest 100 posts of one community from the public archive. Returns (posts, status); it can time out (422) or hit its minute limit (429)."""
    try:
        r = requests.get(f"https://arctic-shift.photon-reddit.com/api/posts/search?subreddit={sub}&limit=100&sort=desc", headers=UA, timeout=12)
        return ((r.json().get("data") or []) if r.status_code == 200 else []), r.status_code
    except Exception:
        return [], 0


def reddit_scan(accounts, subs=SCAN_SUBS, budget=25):  # worst case 25 + 12 + 2.5 + 12 s, inside the 60 s function limit
    """One pass over relevant communities: fetch each community's newest posts once and match every account name in the titles.
    Cheap for the archive (about 12 requests for all accounts). Best effort: a busy archive skips some communities, and a busy community only shows its newest 100 posts.
    Returns (signals_by_domain, communities_checked)."""
    pats = [(a, re.compile(r"\b" + re.escape(a["name"]) + r"\b", re.I)) for a in accounts if len(a["name"]) >= 4 and a["name"].lower() not in GENERIC_NAMES]
    cutoff, found, checked, start = datetime.now(timezone.utc).timestamp() - 30 * 86400, {}, 0, time.time()
    for sub in subs:
        if time.time() - start > budget:
            break
        posts, code = _bulk(sub)
        if code == 422:  # timeout: one retry after a pause
            time.sleep(2.5)
            posts, code = _bulk(sub)
        if code == 429:
            break
        if code != 200:
            continue
        checked += 1
        for p in posts:
            if p.get("created_utc", 0) < cutoff or p.get("selftext") in ("[removed]", "[deleted]"):
                continue
            for a, pat in pats:
                if pat.search(p.get("title") or ""):
                    found.setdefault(a["domain"], []).append(_sig(a["domain"], "Reddit discussion", f"rd:{p['id']}", f'"{p["title"].strip()}" in r/{p.get("subreddit", sub)} ({p.get("score", 0)} points, {p.get("num_comments", 0)} comments)',
                                                                    "https://www.reddit.com" + p["permalink"], "Reddit (public archive)", datetime.fromtimestamp(p["created_utc"], timezone.utc).date().isoformat()))
        time.sleep(1.0)
    return found, checked


def store_found(db, found):
    """Save scan hits (deduplicated by post). Does not touch the per-account refresh clock. Returns the number of new signals."""
    stamp, new = now_iso(), 0
    for d, sigs in found.items():
        for s in sigs:
            res = db.execute("INSERT INTO studio_signal(domain,kind,skey,fact,url,source,event_at,detected_at,baseline) VALUES(?,?,?,?,?,?,?,?,0) ON CONFLICT(domain,skey) DO NOTHING",
                             (d, s["kind"], s["skey"], s["fact"], s["url"], s["source"], s["event_at"], stamp))
            new += res.rowcount or 0
    db.commit()
    return new


def fetch_packages(a):
    out, metrics = [], {}
    for reg, v in (a.get("packages") or {}).items():
        pkg = (v or {}).get("package") or ((v or {}).get("packages") or [None])[0]
        if not pkg:
            continue
        if reg.lower() == "pypi":
            d = _get(f"https://pypistats.org/api/packages/{pkg}/recent")
            wk = ((d or {}).get("data") or {}).get("last_week")
        else:
            d = _get(f"https://api.npmjs.org/downloads/point/last-week/{pkg}")
            wk = (d or {}).get("downloads")
        if wk:
            metrics[f"{reg.lower()}:{pkg}"] = (float(wk), float((v or {}).get("weekly") or 0))  # (now, value at research time)
    return out, metrics


def fetch_jobs(a):
    j = a.get("jobs") or {}
    board, ats = j.get("board") or "", (j.get("ats") or "").lower()
    token = board.rstrip("/").split("/")[-1] if board else ""
    titles = []
    if token and ats == "ashby":
        titles = [x.get("title", "") for x in ((_get(f"https://api.ashbyhq.com/posting-api/job-board/{token}") or {}).get("jobs") or [])]
    elif token and ats == "greenhouse":
        titles = [x.get("title", "") for x in ((_get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs") or {}).get("jobs") or [])]
    elif token and ats == "lever":
        titles = [x.get("text", "") for x in (_get(f"https://api.lever.co/v0/postings/{token}?mode=json") or [])]
    out = []
    for t in dict.fromkeys(titles):
        if DEVREL.search(t) and not NOT_DEVREL.search(t):
            out.append(_sig(a["domain"], "Hiring (DevRel)", "job:" + t.lower(), f"Open DevRel or community role: {t}", board, ats.title() + " job board"))
        elif GTM.search(t):
            out.append(_sig(a["domain"], "Hiring (sales)", "job:" + t.lower(), f"Open sales or go-to-market role: {t}", board, ats.title() + " job board"))
    return out, ({"roles:total": (float(len(titles)), float(j.get("count") or 0))} if titles else {})


GENERIC = {"platform", "company", "developer", "developers", "software", "provides", "building", "business", "customers", "solution", "solutions", "products", "services", "applications", "application", "enterprise"}


def about(a, text):
    """Same-name guard: a result must mention the company's domain or a distinctive word from its own description, so a different company with the same name is dropped."""
    t = text.lower()
    if a["domain"].lower() in t:
        return True
    words = {w for w in re.findall(r"[a-z][a-z-]{6,}", (a.get("summary") or "").lower())} - GENERIC - {a["name"].lower()}
    return any(w in t for w in words)


def fetch_news(a):
    """Firecrawl web search for the past month. Costs credits: only called on request, under a daily cap."""
    key = os.getenv("FIRECRAWL_API_KEY")
    if not key:
        return [], {}
    out, name = [], a["name"]
    try:
        r = requests.post("https://api.firecrawl.dev/v1/search", timeout=40, headers={"Authorization": f"Bearer {key}"},
                          json={"query": f'"{name}" funding OR raises OR launches OR announces OR hires', "limit": 6, "tbs": "qdr:m"})
        data = r.json().get("data") or []
        data = data.get("web", []) if isinstance(data, dict) else data
    except Exception:
        return [], {}
    pat = re.compile(r"\b" + re.escape(name) + r"\b", re.I)
    for x in data:
        title, desc, url = x.get("title") or "", x.get("description") or "", x.get("url") or ""
        if not url or BLOCK.search(url + " " + title) or not pat.search(title) or not about(a, f"{title} {desc} {url}"):  # must be a news-style page with the company named in the title
            continue
        kind = next((k for k, rx in NEWS_KIND if re.search(rx, title, re.I)), "News")  # label from the headline only
        out.append(_sig(a["domain"], kind, "web:" + url.split("#")[0], f"{title.strip()}", url, "Web search (Firecrawl)"))
    return out, {}


def collect(a, deep=False):
    """Network only (safe to run in threads). Returns (signals, metrics)."""
    sigs, metrics = [], {}
    for fn in (fetch_hn, fetch_reddit, fetch_packages, fetch_jobs) + ((fetch_news,) if deep else ()):
        try:
            s, m = fn(a)
            sigs += s; metrics.update(m)
        except Exception:
            pass
    return sigs, metrics


def store(db, a, sigs, metrics):
    """Write what is new. Returns the number of new signals. The first run for an account only sets baselines for jobs."""
    d = a["domain"]
    first = db.execute("SELECT domain FROM studio_refresh WHERE domain=?", (d,)).fetchone() is None
    stamp, new = now_iso(), 0
    for key, (cur, prev0) in metrics.items():
        last = db.execute("SELECT value FROM studio_metric WHERE domain=? AND metric=? ORDER BY id DESC LIMIT 1", (d, key)).fetchone()
        prev = last["value"] if last else prev0
        db.execute("INSERT INTO studio_metric(domain,metric,value,at) VALUES(?,?,?,?)", (d, key, cur, stamp))
        if key.startswith(("pypi", "npm")) and prev and abs(cur - prev) / prev >= 0.05 and abs(cur - prev) >= 1000:
            pct = round((cur - prev) / prev * 100)
            sigs.append(_sig(d, "Adoption", f"dl:{key}:{stamp[:10]}", f"Weekly downloads of {key.split(':')[1]} ({key.split(':')[0]}) {'up' if pct > 0 else 'down'} {abs(pct)}% {'since the last check' if last else 'since the research scan'}: "
                             f"{prev:,.0f} to {cur:,.0f}", "", "Package registry", stamp[:10]))
    for s in sigs:
        base = 1 if first and s["kind"].startswith("Hiring") else s["baseline"]
        res = db.execute("INSERT INTO studio_signal(domain,kind,skey,fact,url,source,event_at,detected_at,baseline) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(domain,skey) DO NOTHING",
                         (d, s["kind"], s["skey"], s["fact"], s["url"], s["source"], s["event_at"], stamp, base))
        new += (res.rowcount or 0) if not base else 0
    db.execute("INSERT INTO studio_refresh(domain,at,new_count) VALUES(?,?,?) ON CONFLICT(domain) DO UPDATE SET at=excluded.at, new_count=excluded.new_count", (d, stamp, new))
    db.commit()
    return new


def refresh_many(db, accounts, deep=False, workers=8):
    """Fetch in parallel threads, write in this thread (one DB connection)."""
    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(lambda a: collect(a, deep), accounts))
    return {a["domain"]: store(db, a, s, m) for a, (s, m) in zip(accounts, results)}


def oldest(db, accounts, n):
    seen = {r["domain"]: r["at"] for r in db.execute("SELECT domain, at FROM studio_refresh")}
    return sorted(accounts, key=lambda a: seen.get(a["domain"], ""))[:n]


KEEP_KINDS = {"Hiring (DevRel)", "Hiring (sales)", "Funding news", "Adoption"}
RELEVANT_RX = re.compile(r"common room|zoom|intent data|deanonym|identity resolution|pricing|alternative|switch|migrat|renew|replac|evaluat|series [a-d]|raises", re.I)


def relevant(r):
    """Commercially relevant: hiring, funding, adoption, or text about the category. Other chatter stays out of the default feed."""
    return r["kind"] in KEEP_KINDS or bool(RELEVANT_RX.search(r["fact"]))


def recent(db, days=30, domain=None, limit=200, only_relevant=True):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    q, p = "SELECT * FROM studio_signal WHERE baseline=0 AND detected_at>=?", [since]
    if domain:
        q += " AND domain=?"; p.append(domain)
    rows = db.execute(q + " ORDER BY detected_at DESC, id DESC LIMIT ?", p + [limit * 4 if only_relevant else limit]).fetchall()
    return ([r for r in rows if relevant(r)] if only_relevant else rows)[:limit]
