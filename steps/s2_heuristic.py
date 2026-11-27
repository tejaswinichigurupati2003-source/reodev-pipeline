"""Step 2 without an LLM: a profile from the scraped pages alone, for when no model key works.

It reads only what step 1 saved (home page title and description, developer/docs pages, GitHub and community links) and writes the same
step2_extracted.json the LLM step writes, so scoring and the dashboard are unchanged. It states what it is: a keyword reading, not a judgement.
It never invents a headcount or a quote. Weaker than the LLM step on purpose: unknown stays unknown.
"""
import re

import pipeline_io as io

DEV = re.compile(r"\bdevelopers?\b|\bengineers?\b|\bapis?\b|\bsdks?\b|\bcli\b|open[- ]source|\bgithub\b|documentation|\bdocs\b|terraform|kubernetes|\bdevops\b|\bsre\b", re.I)
OSS = re.compile(r"open[- ]source|\bgithub\.com/", re.I)
SIGNUP = re.compile(r"start (for )?free|get started|sign up|free trial|try (it )?(for )?free|create (a )?free account|free tier", re.I)
KIND = [("data_or_ai_platform", re.compile(r"\bai\b|machine learning|\bllm\b|vector|data (platform|pipeline|warehouse|integration|catalog)|analytics|\bml\b", re.I)),
        ("infrastructure_or_cloud", re.compile(r"infrastructure|cloud|kubernetes|observability|monitoring|database|incident|serverless|networking|streaming", re.I)),
        ("devtool", re.compile(r"developer|\bapi\b|\bsdk\b|\bcode\b|testing|deploy|ci/cd|software delivery", re.I))]


GENERIC = {"home", "homepage", "welcome", "official site", "official website", "login", "log in", "sign in", "just a moment", "access denied", "404", "403", "page not found"}


def _name(domain, title):
    """The company name from the page title: the title part that contains the domain's name, else the first plain part, else the domain's name."""
    stem = domain.split(".")[0]
    parts = [x.strip() for x in re.split(r"\s[|:\-–—]\s|:\s", title or "") if x.strip()]
    key = re.sub(r"[^a-z0-9]", "", stem.lower())
    parts = [x for x in parts if re.match(r"[A-Za-z0-9]", x) and "#" not in x]   # a heading fragment is not a name
    for part in parts:
        if key and key in re.sub(r"[^a-z0-9]", "", part.lower()) and len(part) <= 28:
            return part
    for part in parts:
        if 2 <= len(part) <= 28 and len(part.split()) <= 3 and part.lower() not in GENERIC:
            return part
    return stem.replace("-", " ").title()


def run(domain, fresh=False):
    out = "step2_extracted.json"
    if io.exists(domain, out) and not fresh:
        return io.load_json(domain, out)
    raw = io.load_json(domain, "step1_raw.json")
    pages = [(u, p["text"]) for u, p in raw["pages"].items() if p.get("ok") and p.get("text")]
    if not pages:
        res = {"domain": domain, "company_type": "unknown", "sells_to_developers": None, "devrel_signals": [], "missing_info": ["no page could be scraped"], "reasoning": "No readable pages."}
    else:
        home = pages[0][1]
        lines = [x.strip() for x in home.split("\n") if x.strip()]
        title = re.sub(r"^#+\s*", "", lines[0]) if lines else ""
        desc = next((x for x in lines[1:6] if len(x) > 40), "")
        blob = " ".join(t for _, t in pages)
        dev_hits = len(DEV.findall(home)) + 3 * len(DEV.findall(" ".join(t for u, t in pages if re.search(r"/(docs|developers)", u))))
        oss = bool(raw.get("github_org")) or len(OSS.findall(blob)) >= 3
        kind = next((k for k, rx in KIND if len(rx.findall(home)) >= 2), "saas_other")
        if oss and dev_hits >= 6:
            kind = "open_source_company"
        res = {"domain": domain, "company": _name(domain, title), "product_summary": (title + (". " + desc if desc else ""))[:300],
               "company_type": kind, "sells_to_developers": dev_hits >= 6 if dev_hits >= 6 or dev_hits <= 1 else None, "is_open_source": oss,
               "plg_signup": bool(SIGNUP.search(home)), "headcount": None, "use_case_for_intent": None, "devrel_signals": [], "profile_facts": [],
               "missing_info": ["headcount", "headquarters", "customers", "revenue"],
               "reasoning": f"Keyword reading of {len(pages)} scraped page(s): {dev_hits} developer-vocabulary hits on the home and docs pages. No model was used; read it as a first pass."}
    res["github_org"] = raw.get("github_org")
    res["community_links"] = raw.get("community_links", [])
    io.save_json(domain, out, res)
    return res
