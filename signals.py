"""Signals from a company's own public surfaces, for Reo.Dev's ICP: what GTM and intent tools its site loads, whether it is hiring developer-relations / community / go-to-market people (its public
job board), and how real its GitHub presence is. Everything here is public data the company chose to publish, read politely, and stored as a sourced fact.

    scan(domain, github_org=None) -> {"stack": [...], "stack_url", "jobs": {...} | None, "github": {...} | None}
Job boards: the public JSON of Greenhouse, Lever and Ashby (the companies' own career-site feeds). GitHub: the public API (set GITHUB_TOKEN for more than 60 calls an hour).
Nothing is sent to any company; a failed or missing source is recorded as not found, never as a negative signal.
"""
import os
import re

import requests

from scrapers import own_scraper

UA = {"User-Agent": "Mozilla/5.0 (compatible; student-research/1.0)"}
STACK = {"HubSpot": r"js\.hs-scripts\.com|hs-analytics\.net|js\.hsforms\.net", "Salesforce / Pardot": r"pi\.pardot\.com", "Marketo": r"munchkin\.marketo|marketo\.net", "Segment": r"cdn\.segment\.com",
         "6sense": r"j\.6sc\.co|6sense\.com", "Demandbase": r"demandbase\.com", "Clearbit": r"clearbit(scripts)?\.com", "ZoomInfo": r"zoominfo\.com", "RB2B": r"ddwl4m2hdecbv\.cloudfront\.net|rb2b\.com",
         "Koala": r"getkoala\.com", "Warmly": r"warmly\.ai", "Apollo": r"assets\.apollo\.io", "June": r"june\.so/", "Scarf": r"scarf\.sh", "PostHog": r"posthog", "Mixpanel": r"mixpanel",
         "Amplitude": r"cdn\.amplitude\.com|amplitude\.com/libs", "Heap": r"heapanalytics", "Intercom": r"widget\.intercom\.io|intercomcdn", "Drift": r"js\.driftt\.com", "Gong": r"gong\.io/"}
INTENT = ("6sense", "Demandbase", "Clearbit", "ZoomInfo", "RB2B", "Koala", "Warmly", "Apollo", "June", "Scarf")   # visitor-identification and buying-intent tools
DEVREL = re.compile(r"developer (relations|advocate|advocacy|evangelist|experience|marketing|education)|\bdevrel\b|community (manager|lead|programs?|engineer)|technical (writer|evangelist)|open source (program|community)", re.I)
GTM = re.compile(r"revenue operations|\brevops\b|\bgtm\b|go-to-market|growth (marketing|manager|lead|engineer)|demand gen|sales (development|operations|engineer)|\b(sdr|bdr)\b|marketing operations|business development|account executive|solutions? engineer", re.I)


def stack_in(html):
    return [name for name, rx in STACK.items() if re.search(rx, html, re.I)]


def _slugs(domain, name):
    stem = domain.split(".")[0]
    out = [stem, re.sub(r"[^a-z0-9]", "", (name or "").lower()), re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-"), stem.replace("-", "")]
    return [s for i, s in enumerate(out) if s and s not in out[:i]]


def _get(url):
    r = requests.get(url, headers=UA, timeout=12)
    return r.json() if r.status_code == 200 else None


def jobs(domain, name=""):
    """Open roles from the company's public Greenhouse, Lever or Ashby feed (first that exists), or None."""
    for slug in _slugs(domain, name):
        for ats, url, board, titles in (
                ("Greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", f"https://boards.greenhouse.io/{slug}", lambda d: [j["title"] for j in (d or {}).get("jobs", [])]),
                ("Lever", f"https://api.lever.co/v0/postings/{slug}?mode=json", f"https://jobs.lever.co/{slug}", lambda d: [j["text"] for j in d] if isinstance(d, list) else []),
                ("Ashby", f"https://api.ashbyhq.com/posting-api/job-board/{slug}", f"https://jobs.ashbyhq.com/{slug}", lambda d: [j["title"] for j in (d or {}).get("jobs", [])])):
            try:
                t = titles(_get(url))
            except Exception:
                continue
            if t:
                return {"ats": ats, "board": board, "count": len(t), "devrel": [x for x in t if DEVREL.search(x)][:5], "gtm": [x for x in t if GTM.search(x)][:6]}
    return None


def github(org):
    """Public stars, followers and top repository of a GitHub organisation, or None (not found or rate-limited)."""
    if not org:
        return None
    h = dict(UA)
    if os.getenv("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.getenv("GITHUB_TOKEN")
    try:
        o = requests.get(f"https://api.github.com/orgs/{org}", headers=h, timeout=12)
        r = requests.get(f"https://api.github.com/orgs/{org}/repos?per_page=100&sort=pushed", headers=h, timeout=12)
        if o.status_code != 200 or r.status_code != 200:
            return None
        repos = r.json()
        top = max(repos, key=lambda x: x["stargazers_count"], default=None)
        return {"org": org, "url": f"https://github.com/{org}", "followers": o.json().get("followers", 0), "public_repos": o.json().get("public_repos", 0),
                "stars": sum(x["stargazers_count"] for x in repos), "top_repo": top["name"] if top else "", "top_stars": top["stargazers_count"] if top else 0}
    except Exception:
        return None


COMMUNITY = {"Discord": r'https?://(?:discord\.gg|discord\.com/invite)/[\w-]+', "Slack community": r'https?://[\w.-]+\.slack\.com/[^"\s]*|https?://slack\.[\w.-]+/[^"\s]*join[^"\s]*',
             "Forum": r'https?://(?:community|discuss|forum|forums)\.[\w.-]+', "GitHub Discussions": r'https?://github\.com/[\w.-]+/[\w.-]+/discussions', "Reddit": r'https?://(?:www\.)?reddit\.com/r/[\w]+'}


def community(html):
    out = {}
    for k, rx in COMMUNITY.items():
        m = re.search(rx, html, re.I)
        if m:
            out[k] = m.group(0).rstrip("\\\"')")
    return out


def packages(domain, name=""):
    """Weekly downloads of the company's npm and PyPI packages (public registries). Names are guessed from the domain, so a miss means 'not found', not 'none'."""
    stem = re.sub(r"[^a-z0-9-]", "", domain.split(".")[0].lower())
    out = {}
    try:
        r = requests.get("https://registry.npmjs.org/-/v1/search", params={"text": stem, "size": 10}, headers=UA, timeout=12).json()
        hits = [o["package"]["name"] for o in r.get("objects", []) if re.match(rf"^(@{stem}/|{stem}$|{stem}-)", o["package"]["name"])][:3]
        tot = 0
        for n in hits:
            d = requests.get(f"https://api.npmjs.org/downloads/point/last-week/{n}", headers=UA, timeout=12).json()
            tot += d.get("downloads", 0)
        if hits:
            out["npm"] = {"packages": hits, "weekly": tot}
    except Exception:
        pass
    try:
        r = requests.get(f"https://pypistats.org/api/packages/{stem}/recent", headers=UA, timeout=12)
        if r.status_code == 200:
            out["pypi"] = {"package": stem, "weekly": r.json()["data"]["last_week"]}
    except Exception:
        pass
    return out


def scan(domain, name="", github_org=None):
    try:
        doc = own_scraper.fetch_doc("https://" + domain)
        st, html = stack_in(doc["raw_html"]), doc["raw_html"]
    except Exception:
        st, html = None, ""
    org = github_org
    if not org and html:
        m = re.search(r'href="https://github\.com/([\w.-]+)/?"', html)
        org = m.group(1) if m and m.group(1).lower() not in ("sponsors", "features", "about", "pricing", "login") else None
    return {"stack": st, "stack_url": "https://" + domain + "/", "jobs": jobs(domain, name), "github": github(org), "community": community(html), "packages": packages(domain, name),
            "docs": bool(re.search(r'href="[^"]*(docs\.|/docs|/developers|/api)', html, re.I)), "signup": bool(re.search(r"sign ?up|get started|start for free|start building|try (it )?free", html, re.I))}


def facts(res):
    """The scan as (field, value, source_url) rows for ra_facts."""
    out = []
    if res.get("stack"):
        intent = [x for x in res["stack"] if x in INTENT]
        out.append(("gtm_stack", ", ".join(res["stack"]) + (f". Visitor-identification or intent tools: {', '.join(intent)}." if intent else ""), res["stack_url"]))
    j = res.get("jobs")
    if j:
        out.append(("open_roles", f"{j['count']} open roles on {j['ats']}", j["board"]))
        if j["devrel"] or j["gtm"]:
            out.append(("hiring_signals", f"DevRel/community roles: {len(j['devrel'])} ({'; '.join(j['devrel'][:3])}). GTM roles: {len(j['gtm'])} ({'; '.join(j['gtm'][:3])}).", j["board"]))
    g = res.get("github")
    if g:
        out.append(("github_presence", f"GitHub organisation {g['org']}: {g['stars']:,} stars across its latest repositories, {g['followers']:,} followers; top repository {g['top_repo']} ({g['top_stars']:,} stars).", g["url"]))
    c, pk = res.get("community") or {}, res.get("packages") or {}
    if c:
        out.append(("community_footprint", "Public community channels linked from its site: " + ", ".join(f"{k} ({v})" for k, v in c.items()) + ".", res["stack_url"]))
    if pk or res.get("docs"):
        bits = (["public docs or developer pages"] if res.get("docs") else []) + (["self-serve sign-up"] if res.get("signup") else []) +                ([f"npm {pk['npm']['weekly']:,} downloads a week ({', '.join(pk['npm']['packages'])})"] if pk.get("npm") else []) + ([f"PyPI {pk['pypi']['weekly']:,} downloads a week ({pk['pypi']['package']})"] if pk.get("pypi") else [])
        out.append(("developer_product", "; ".join(bits) + ".", res["stack_url"]))
    return out
