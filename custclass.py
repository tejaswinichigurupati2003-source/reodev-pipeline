"""Common Room customer confidence: does this company use (or did it use) Common Room, and how strong is the public evidence?

This is a different question from Reo.Dev acquisition propensity (would it make a good prospect), and the two scores are never combined. Generic fit (industry, size, technology,
developer community) is worth ZERO here: it shows Reo.Dev suitability, never Common Room use.

Score (0 to 100) is an evidence-strength heuristic, not a probability. Points per distinct source, then summed and capped at 100:
  Common Room's own page (logo, quote, case study, blog; every commonroom.io page is ONE vendor source)       30   vendor self-report, evaluated in context
  independent page that names Common Room as a tool they use (a job post, an own page, a talk)             35
  Common Room's script detected on their own site (Bloomberry-type technographics; Reo.Dev's own method)    35
  independent reference linking the company to actual use (news, third-party write-up)                      25
  any source whose dated evidence is older than 18 months, or is only an indirect association               10
Each site counts once (many pages on one host are one claim; a syndicated copy is not corroboration). Contradicting evidence is listed and sets the class to Conflicting.

Classes
  Confirmed current / historical   DIRECT evidence (a case study, a named testimonial, or two independent sources: the documented-relationship rule) and a dated source
                                   inside 18 months for current. Score floor 90 (current) or 80 (historical). Historical is never presented as current use.
  High-confidence inferred         score 60 or more, at least two distinct sources, at least one independent of Common Room. Inferred, not verified: never stated as fact.
  Possible                         score 30 to 59: some Common Room-specific evidence, not enough to establish likely use.
  Insufficient evidence            under 30.
  Conflicting evidence             some sources say they use it and some say they do not or no longer do; resolved by a person.
"""
from ra_common import host, months_ago, parse_ym, vendor_hosted

CONFIRMED, INFERRED, POSSIBLE, INSUFFICIENT, CONFLICTING = "Confirmed", "Inferred", "Possible", "Insufficient", "Conflicting"
UNSUPPORTED = INSUFFICIENT   # the earlier name
LABEL = {INFERRED: "High-confidence inferred customer", POSSIBLE: "Possible customer", INSUFFICIENT: "Insufficient evidence", CONFLICTING: "Conflicting evidence"}
DIRECT_STATUSES = ("Confirmed current customer", "Confirmed historical customer")
OLD_MONTHS = 18
ELIGIBLE = (CONFIRMED, INFERRED)


def _when(e):
    return e.get("usage_date") or e.get("published_at") or ""   # never the day we read the page: that is when we retrieved it, not when they used the product


TECH_DETECTION = ("bloomberry.com",)   # a tracking-script detection: someone saw Common Room's script on the company's own site. Reo.Dev uses this method itself to find its high-probability accounts.
AGGREGATORS = ("sumble.com", "remotive.com", "tealhq.com", "jobgether.com", "casestudies.com", "bestpitchdeck.com", "research.contrary.com", "contrary.com")


def is_aggregator(url):
    h = host(url)
    return any(h == a or h.endswith("." + a) for a in AGGREGATORS)


def _points(e):
    if any(host(e["url"]) == h or host(e["url"]).endswith("." + h) for h in TECH_DETECTION):
        return 35, "technographic detection of Common Room's script on their own site (data can lag by about a month)"
    if vendor_hosted(e["url"]):
        return 30, "Common Room's own page (vendor self-report)"
    dt = _when(e)
    age = months_ago(dt) if parse_ym(dt) else None
    if age is not None and age > OLD_MONTHS:
        return 10, f"older than {OLD_MONTHS} months"
    if e.get("evidence_type") in ("job_post", "company_site_mention", "case_study", "testimonial"):
        return 35, {"job_post": "a job post naming Common Room as a tool", "company_site_mention": "the company's own page", "case_study": "a case study", "testimonial": "a testimonial"}[e["evidence_type"]]
    return 25, "an independent reference"


def _usage(a, sup):
    dated = [(parse_ym(_when(e)), _when(e)) for e in sup if parse_ym(_when(e))]
    if not dated:
        return "Not established: no source with a usable date"
    ym, txt = max(dated, key=lambda t: t[0][0] * 12 + t[0][1])
    age = months_ago(txt)
    if age is not None and age <= OLD_MONTHS:
        return f"Current: dated evidence {txt} (within {OLD_MONTHS} months)"
    return f"Historical: latest dated evidence {txt} (older than {OLD_MONTHS} months); current use not established"


def classify(a):
    """{'class', 'label', 'score', 'usage', 'sources': [(host, points, why, url, date)], 'against': [urls], 'why', 'independent_sources'}."""
    ev = a.get("evidence", [])
    sup = [e for e in ev if e.get("stance") == "supports"]
    against = [e["url"] for e in ev if e.get("stance") == "contradicts"]
    best, agg = {}, {}
    for e in sup:
        pts, why = _points(e)
        h = "commonroom.io" if vendor_hosted(e["url"]) else host(e["url"])
        store = agg if is_aggregator(e["url"]) else best
        if h not in store or pts > store[h][0]:
            store[h] = (pts, why, e["url"], _when(e))
    for h, v in agg.items():   # an aggregator restates job posts or vendor claims: it corroborates (10) when another source exists, and stands alone (25) otherwise; it is never a distinct source
        best[h] = (10, "an aggregator restating other sources (corroboration only)", v[2], v[3]) if any(k not in agg for k in best) else (v[0], "an aggregator listing (secondary, not independent)", v[2], v[3])
    score = min(sum(v[0] for v in best.values()), 100)
    sources = [(h, v[0], v[1], v[2], v[3]) for h, v in sorted(best.items(), key=lambda kv: -kv[1][0])]
    counted = [s for s in sources if s[0] not in agg]
    independent = [s for s in counted if s[0] != "commonroom.io"]
    status = a.get("status", "")
    usage = _usage(a, sup)
    if against or status == "Conflicting evidence":
        cls, label, why = CONFLICTING, LABEL[CONFLICTING], "Some evidence says they use Common Room and some says they do not or no longer do. Not ranked until a person resolves it."
    elif status in DIRECT_STATUSES:
        cur = status == "Confirmed current customer"
        cls, label = CONFIRMED, "Confirmed current customer" if cur else "Confirmed historical customer"
        score = max(score, 90 if cur else 80)
        if cur:
            usage = usage if usage.startswith("Current") else "Current: confirmed by a dated source within 18 months"
        else:
            usage = "Not established as current: documented relationship; " + ("latest dated evidence " + usage.split("dated evidence ")[1].split(" ")[0] if "dated evidence " in usage else "no dated source inside 18 months")
        why = "Direct evidence." + ("" if cur else " Historical: do not present as current use.")
    elif score >= 60 and len(counted) >= 2 and independent:
        cls, label, why = INFERRED, LABEL[INFERRED], "At least two distinct sources, one independent of Common Room. Inferred, not verified: do not state it as fact."
    elif score >= 30:
        cls, label = POSSIBLE, LABEL[POSSIBLE]
        why = "Some Common Room-specific evidence, not enough to establish likely use." + (" Only Common Room's own page so far." if not independent else "")
    else:
        cls, label, why = INSUFFICIENT, LABEL[INSUFFICIENT], "No Common Room-specific evidence."
    if cls in (POSSIBLE, INSUFFICIENT):
        usage = "Not established (evidence too weak)" + ("" if usage.startswith("Not established") else ": " + usage[0].lower() + usage[1:])
    return {"class": cls, "label": label, "score": score, "usage": usage, "sources": sources, "against": against, "why": why, "independent_sources": len(independent)}
