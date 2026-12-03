"""Scoring, segmentation and sizing for the campaign app, on the problem statement's four factors: ICP fit, value, switching propensity, feasibility.

Every account gets four 0-100 factor scores from the research record; the app combines them with weights the user can change, so the ranking is transparent and re-weightable. Nothing here is a measured
probability of switching: propensity is evidence of timing and need, and unknown evidence counts as a neutral 50 and is flagged as assumed.
Contract values per size band are ASSUMPTIONS anchored on Reo.Dev's two stated price points (startup plan from $1,250 a month; roughly $30K starting contract).
"""
import re

import market_regions
import strategy

SIZE_BANDS = [("Under 50", 0, 49, 15000), ("50 to 199", 50, 199, 30000), ("200 to 999", 200, 999, 45000), ("1,000 or more", 1000, 10 ** 9, 60000)]
DEFAULT_WEIGHTS = {"icp": 30, "value": 15, "propensity": 35, "feasibility": 20}
FACTOR_HELP = {
    "icp": "How well it matches Reo.Dev's customer: sells to developers, developer product and ecosystem, community.",
    "value": "Expected contract size, from company size (assumed bands).",
    "propensity": "Evidence of need and timing: a recent funding round or leadership change, hiring in developer relations or go-to-market, tools on its site. Unknown counts as neutral.",
    "feasibility": "How easy it is to reach and convert: a named contact, a dated trigger, and a company small enough for a fast cycle.",
}


def fact(r, k):
    return (((r["a"].get("live") or {}).get(k)) or {}).get("value") or ""


def headcount(r):
    n = r["a"].get("size")
    return n if isinstance(n, int) and 5 <= n <= 200000 else None


def band(n):
    if n is None:
        return "Size unknown"
    return next(b[0] for b in SIZE_BANDS if b[1] <= n <= b[2])


def acv(n):
    """Assumed first-year contract value for a company of this size (30K when the size is unknown)."""
    return next((b[3] for b in SIZE_BANDS if n is not None and b[1] <= n <= b[2]), 30000)


def segment(r):
    return strategy.segment_of(r)


def region(r):
    return market_regions.region(market_regions.country(fact(r, "headquarters")))


def factors(r):
    """Four 0-100 scores and the list of those resting on an assumption."""
    d = r["s"]["dims"]
    assumed = []

    def v(k):
        x = d[k]["value"]
        if x is None:
            assumed.append(k)
            return 0.5
        return x
    n = headcount(r)
    has_contact = bool(r["a"].get("relevant_contacts") or r["a"].get("contacts"))
    trigger = bool(fact(r, "why_now") or re.search(r"roles: [1-9]", fact(r, "hiring_signals")))
    icp = v("fit")
    val = acv(n) / 60000
    if n is None:
        assumed.append("value")
    # propensity = need and timing, weighted like the underlying model (negative evidence 30, buying signals 25)
    prop = (v("negative") * 30 + v("intent") * 25) / 55
    feas = 0.4 * has_contact + 0.3 * (1 if (n is not None and n <= 1000) else 0.4) + 0.3 * trigger
    return {"icp": round(100 * icp), "value": round(100 * val), "propensity": round(100 * prop), "feasibility": round(100 * feas), "assumed": sorted(set(assumed))}


def score(f, w=None):
    w = w or DEFAULT_WEIGHTS
    return round(sum(f[k] * w[k] for k in w) / sum(w.values()))


def opportunity(rows):
    """Contract value in play across the list, by tier and segment. 'In play' is the sum of assumed first-year values, not a forecast."""
    out = {"total": 0, "tier": {1: 0, 2: 0, 3: 0}, "segment": {}, "band": {}, "accounts": len(rows)}
    for r in rows:
        a = acv(headcount(r))
        out["total"] += a
        out["tier"][r["tier"]] += a
        out["segment"][segment(r)] = out["segment"].get(segment(r), 0) + a
        out["band"][band(headcount(r))] = out["band"].get(band(headcount(r)), 0) + a
    return out
