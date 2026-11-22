"""Common Room customer classification from public evidence: Confirmed, Inferred (high confidence), Possible, Unsupported.

Likelihood of USING Common Room is a different question from likelihood of SWITCHING to Reo.Dev, so this score is kept apart from the acquisition propensity.

Points are heuristics, not calibrated probabilities. Each distinct source host counts once (many pages on one site are one claim) and Common Room's own pages are one source
however many it has, because they are the vendor restating itself.
  vendor page (a logo or quote on commonroom.io)                        30   vendor self-report
  independent page that names Common Room as a tool they use           35   a job post, an integration or technical document
  independent reference linking the company to actual use               25   news, a talk, a post
  older than 18 months, or an indirect association                      10
Generic fit (industry, size, technology, developer community) is worth 0: it shows Reo.Dev suitability, never Common Room use.

Confirmed needs DIRECT evidence (a case study, a named testimonial, or two independent sources, the existing documented-relationship rule), whatever the score.
Inferred needs a score of 60 or more, at least two distinct sources, and at least one that is not Common Room's own.
"""
from ra_common import host, months_ago, parse_ym, vendor_hosted

CONFIRMED, INFERRED, POSSIBLE, UNSUPPORTED = "Confirmed", "Inferred", "Possible", "Unsupported"
LABEL = {CONFIRMED: "Confirmed customer", INFERRED: "High-confidence inferred", POSSIBLE: "Possible customer", UNSUPPORTED: "No supporting evidence"}
DIRECT_STATUSES = ("Confirmed current customer", "Confirmed historical customer", "Conflicting evidence")
OLD_MONTHS = 18


def _points(e):
    if vendor_hosted(e["url"]):
        return 30, "Common Room's own page (vendor self-report)"
    dt = e.get("usage_date") or e.get("published_at") or e.get("evidence_date") or ""
    age = months_ago(dt) if parse_ym(dt) else None
    if age is not None and age > OLD_MONTHS:
        return 10, f"older than {OLD_MONTHS} months"
    if e.get("evidence_type") in ("job_post", "company_site_mention", "case_study", "testimonial"):
        return 35, {"job_post": "a job post naming Common Room as a tool", "company_site_mention": "the company's own page", "case_study": "a case study", "testimonial": "a testimonial"}[e["evidence_type"]]
    return 25, "an independent reference"


def classify(a):
    """{'class', 'label', 'score', 'sources': [(host, points, why, url)], 'why'}. Only evidence that supports counts; contradicting evidence is handled by the existing Conflicting status."""
    best = {}
    for e in a.get("evidence", []):
        if e.get("stance") != "supports":
            continue
        pts, why = _points(e)
        h = "commonroom.io" if vendor_hosted(e["url"]) else host(e["url"])
        if h not in best or pts > best[h][0]:
            best[h] = (pts, why, e["url"])
    score = min(sum(v[0] for v in best.values()), 100)
    sources = [(h, v[0], v[1], v[2]) for h, v in sorted(best.items(), key=lambda kv: -kv[1][0])]
    independent = [s for s in sources if s[0] != "commonroom.io"]
    status = a.get("status", "")
    if status in DIRECT_STATUSES:
        cls, why = CONFIRMED, f"Direct evidence: {status.lower()}."
        score = max(score, 80)
    elif score >= 60 and len(sources) >= 2 and independent:
        cls, why = INFERRED, "At least two distinct sources, one independent of Common Room. Inferred, not verified: do not state it as fact."
    elif score >= 30:
        cls, why = POSSIBLE, "Some Common Room-specific evidence, not enough to establish likely use." + (" Only Common Room's own page so far." if not independent else "")
    else:
        cls, why = UNSUPPORTED, "No Common Room-specific evidence."
    return {"class": cls, "label": LABEL[cls], "score": score, "sources": sources, "why": why, "independent_sources": len(independent)}
