"""Acquisition propensity and GTM tiers for new Reo.Dev customers among Common Room's confirmed customers.

A transparent 100-point model. The weights are strategic hypotheses, not measured switching probabilities, and can be changed in WEIGHTS.
  * A dimension with no evidence is UNKNOWN: it counts as a neutral 50% and is labelled assumed. Missing evidence is never read as negative evidence.
  * Confidence is the share of the weight that rests on evidence.
  * Fit, switching evidence, data confidence, outreach readiness and acquisition eligibility are kept apart.
  * Eligibility overrides the score: an existing Reo.Dev customer ranks below every eligible prospect, whatever its score.
  * Common Room's acquisition and a customer's own layoffs or restructuring are never counted as dissatisfaction with Common Room.
"""
import re

import custclass
import intros
import reo_customers
import toolkit
import usecases

WEIGHTS = {"fit": 30, "negative": 30, "intent": 25, "size": 10, "access": 5}
LABELS = {"fit": "Developer-first / technical ICP fit (incl. ecosystem and use-case strength)", "negative": "Verified negative Common Room signals", "intent": "Adoption / buying-intent signals",
          "size": "Company-size fit (mid-market preferred)", "access": "Warm-introduction accessibility"}
TIER1, TIER2_MAX = 20, 50
NEUTRAL = 0.5

_DEV = [("developers", r"\bdevelopers?\b|\bengineers?\b|engineering teams?"), ("devtools", r"dev ?tools?|developer tools?|\bapis?\b|\bsdks?\b|\bcli\b"),
        ("open source", r"open[- ]source|\boss\b|github"), ("infrastructure", r"infrastructure|devops|cloud[- ]native|kubernetes|observability|database|data platform|data infra|orchestration|platform engineering"),
        ("security or data/AI", r"appsec|application security|security|data (integration|pipeline|engineering)|machine learning|\bai\b|\bllm")]
_FIT_FIELDS = ("target_customers", "core_product", "industry", "developer_ecosystem", "devrel_signal", "likely_use_cases")
_NEG_TYPES = {"explicit_dissatisfaction", "complaint", "missing_feature", "usability", "data_quality", "integration", "reporting", "roi_pricing", "cost_roi", "product_gap", "review"}


def _fact(a, f):
    r = (a.get("live") or {}).get(f)
    v = (r or {}).get("value") or ""
    return (v, r.get("source_url") or "") if v.strip() and v.strip().lower() != "unknown" else ("", "")


def _dim_fit(a):
    text, srcs = [], []
    for f in _FIT_FIELDS:
        v, u = _fact(a, f)
        if v:
            text.append(v)
            srcs.append(u)
    if not text:
        return None, "No profile facts yet", []
    blob = " ".join(text).lower()
    cats = [n for n, rx in _DEV if re.search(rx, blob)]
    val = 1.0 if len(cats) >= 3 else 0.75 if len(cats) == 2 else 0.5 if len(cats) == 1 else 0.15
    return val, ("Profile mentions: " + ", ".join(cats)) if cats else "Profile facts do not describe a developer-first product", [u for u in srcs if u][:3]


def _dim_negative(a):
    """Only signals about Common Room itself. Company context (layoffs, mergers) is not a Common Room signal."""
    sigs = [s for s in a.get("signals", []) if s.get("about") == "common_room"]
    neg = [s for s in sigs if s.get("polarity") == "negative"]   # a neutral note about a feature or an integration is not a negative signal
    pos = [s for s in sigs if s.get("polarity") == "positive"]
    if neg:
        direct = any(s.get("basis") == "direct" for s in neg)
        return (1.0 if direct else 0.6), f"{len(neg)} negative signal(s) about Common Room ({'direct' if direct else 'inferred'})", [s.get("source_url") for s in neg if s.get("source_url")][:3]
    if pos:
        return 0.15, f"{len(pos)} positive experience signal(s) about Common Room: a reason to expect it to stay", [s.get("source_url") for s in pos if s.get("source_url")][:3]
    return None, "No signal about Common Room itself (not read as satisfaction or dissatisfaction)", []


def _dim_intent(a):
    sigs = a.get("signals", [])
    ev = [s for s in sigs if s.get("signal_type") == "evaluating_alternatives"]
    tc = [s for s in sigs if s.get("signal_type") == "tooling_change"]
    if ev:
        return 1.0, "Evidence they evaluated an alternative", [s.get("source_url") for s in ev if s.get("source_url")][:3]
    if tc:
        return 0.7, "A tooling change is reported", [s.get("source_url") for s in tc if s.get("source_url")][:3]
    hv, hu = _fact(a, "hiring_signals")
    sv, su = _fact(a, "gtm_stack")
    if hv and re.search(r"DevRel/community roles: [1-9]", hv):
        return 0.6, "Hiring developer-relations or community people now", [hu]
    wv, wu = _fact(a, "why_now")
    if wv and re.search(r"raised|series [a-z]|funding|appointed|joins as|hired|head of|vp ", wv, re.I):
        return 0.5, "A recent funding round or leadership change", [wu]
    if hv and re.search(r"GTM roles: [1-9]", hv):
        return 0.4, "Hiring go-to-market people now", [hu]
    if sv and "intent tools" in sv:
        return 0.4, "Runs visitor-identification or intent tools on its site", [su]
    return None, "No adoption or buying-intent signal found", []


def _dim_ecosystem(a):
    ucs = [u for u in a.get("usecases", []) if u["status"] == "documented"]
    eco, eu = _fact(a, "developer_ecosystem")
    lu, _ = _fact(a, "likely_use_cases")
    dp, du = _fact(a, "developer_product")
    cf, cu = _fact(a, "community_footprint")
    gh, gu = _fact(a, "github_presence")
    dev = (0.25 if dp else 0) + (0.25 if re.search(r"npm [\d,]{6,}|PyPI [\d,]{6,}", dp) else 0) + (0.25 if re.search(r"Discord|Slack|Forum|Discussions|Reddit", cf) else 0) + (0.25 if gh else 0)
    if dev:   # public developer footprint found by the signals scan
        return round(min(dev + (0.2 if ucs else 0), 1.0), 2), "Developer footprint: " + ", ".join(x for x, ok in (("docs/packages", dp), ("community channels", cf), ("GitHub", gh)) if ok), [x for x in (du, cu, gu) if x][:3]
    if not (ucs or eco or lu):
        return None, "No ecosystem or documented use case yet", []
    val = (0.4 if eco else 0) + (0.3 if ucs else 0) + (0.2 if len(ucs) >= 2 or any(u["independent"] for u in ucs) else 0) + (0.1 if lu else 0)
    bits = ([f"{len(ucs)} documented use case(s)"] if ucs else []) + (["developer ecosystem on record"] if eco else [])
    return round(min(val, 1.0), 2), ", ".join(bits) or "Likely use cases only", ([eu] if eu else []) + [u["source_url"] for u in ucs if u["source_url"]][:2]


def _dim_size(a):
    n = a.get("size")
    if not n or n < 5 or n > 200000:   # a missing or implausible number (a founding year was once read as a headcount) is unknown, not a size
        return None, "Headcount unknown", []
    val = 1.0 if 50 <= n <= 1000 else 0.7 if 1000 < n <= 3000 else 0.5 if 20 <= n < 50 else 0.3
    return val, f"About {n} people (mid-market preferred)", [(a["live"].get("employee_count") or {}).get("source_url", "")]


def _dim_fit_all(a):
    """ICP fit and the strength of the developer ecosystem and documented use cases, as one dimension."""
    fv, fw, fs = _dim_fit(a)
    ev, ew, es = _dim_ecosystem(a)
    if fv is None and ev is None:
        return None, "No profile or ecosystem facts yet", []
    if ev is None:
        return fv, fw, fs
    if fv is None:
        return ev, ew, es
    return round(0.7 * fv + 0.3 * ev, 2), fw + "; " + ew, fs + es


def _dim_access(a):
    p = intros.path_status(a.get("intros", []))
    if p == "Verified":
        return 1.0, "A shared affiliation with a Reo.Dev leader is verified", []
    if p == "Potential":
        return 0.5, "An affiliation is verified but no Reo.Dev leader is named yet", []
    return None, "No warm path found (not read as impossible)", []


DIMS = {"fit": _dim_fit_all, "negative": _dim_negative, "intent": _dim_intent, "size": _dim_size, "access": _dim_access}


def score(a, weights=None):
    w = weights or WEIGHTS
    dims, total, known_w = {}, 0.0, 0
    for k, fn in DIMS.items():
        val, why, srcs = fn(a)
        assumed = val is None
        pts = (NEUTRAL if assumed else val) * w[k]
        total += pts
        known_w += 0 if assumed else w[k]
        dims[k] = {"label": LABELS[k], "weight": w[k], "value": val, "points": round(pts, 1), "assumed": assumed, "why": why, "sources": [s for s in srcs if s]}
    sw = sum(w.values())
    lo = round(100 * sum(dims[k]["value"] * w[k] for k in dims if not dims[k]["assumed"]) / sw)
    hi = round(100 * (sum(dims[k]["value"] * w[k] for k in dims if not dims[k]["assumed"]) + sum(w[k] for k in dims if dims[k]["assumed"])) / sw)

    def sub(keys):
        tw = sum(w[k] for k in keys)
        return round(100 * sum((NEUTRAL if dims[k]["assumed"] else dims[k]["value"]) * w[k] for k in keys) / tw)
    return {"dims": dims, "propensity": round(100 * total / sw), "confidence": round(100 * known_w / sw), "fit": sub(("fit", "size")), "switching": sub(("negative", "intent")), "switching_known": not (dims["negative"]["assumed"] and dims["intent"]["assumed"]),
            "range": (lo, hi),
            "missing": [LABELS[k] for k in dims if dims[k]["assumed"]]}


def persona(a):
    t = usecases.teams(a.get("usecases", []))
    return t[0][0] if t else "Not established: find who uses it"


def readiness(a, elig):
    people = [c for c in a["contacts"] if c.get("team") and c.get("seniority_band") in ("junior", "mid") and c["stage"] != "disqualified"]
    if elig["excluded"]:
        return "Not applicable (existing customer)", people
    if elig["review"]:
        return "Blocked: overlap needs manual review", people
    if not people:
        return "Contacts needed (no junior or mid-level person on the team yet)", people
    return "Ready for toolkit and outreach", people


def next_action(a, elig, tier, ready):
    if elig["excluded"]:
        return "None for acquisition: " + reo_customers.LABEL_EXCLUDED
    if elig["review"]:
        return "Manual review: confirm with Reo.Dev whether this is a current customer"
    if ready.startswith("Contacts needed"):
        return "Find a junior or mid-level person on the team that uses the tool"
    return "Generate and review the toolkit, then approve; before a send, a person records the Reo.Dev overlap check"


def labels(s, path):
    """Three separate, plain answers instead of one composite: is the company a good fit, is there evidence it would switch, can we reach the buyer."""
    fit = "High" if s["fit"] >= 75 else "Medium" if s["fit"] >= 50 else "Low"
    d = s["dims"]
    known = [k for k in ("negative", "intent") if not d[k]["assumed"]]
    switching = "Unknown" if not known else "Some evidence"
    access = {"Verified": "Warm path confirmed", "Potential": "Warm path possible, not confirmed"}.get(path, "No warm path found")
    return {"fit": fit, "switching": switching, "access": access}


def build(rows, manual_rows, weights=None, watch_rows=(), other_records=(), longtail_rows=()):
    """rows: the board's company rows (duplicates already folded). Returns every company with scores, eligibility, tier and next action, plus the groups."""
    out = []
    for a in rows:
        elig = reo_customers.classify(a, manual_rows)
        s = score(a, weights)
        out.append({"a": a, "key": a["key"], "name": a["name"], "elig": elig, "s": s, "persona": persona(a)})
    for a in watch_rows:   # scraped companies with only possible or no Common Room evidence: classified and scored on what is known, researched further, never ranked into a tier
        elig = reo_customers.classify(a, manual_rows)
        out.append({"a": a, "key": a["key"], "name": a["name"], "elig": elig, "s": score(a, weights), "persona": persona(a), "watch": True})
    for a in longtail_rows:   # possible customers (some Common Room-specific evidence, score 30 or more): kept as likely-but-unproven customers in the long tail, never above the confirmed and inferred
        elig = reo_customers.classify(a, manual_rows)
        out.append({"a": a, "key": a["key"], "name": a["name"], "elig": elig, "s": score(a, weights), "persona": persona(a), "longtail": True})
    for r in out:
        r["cust"] = custclass.classify(r["a"])
    pool = sorted((r for r in out if not r.get("watch") and not r.get("longtail") and not r["elig"]["excluded"] and not r["elig"]["review"]), key=lambda r: (-r["s"]["propensity"], -r["s"]["confidence"], r["name"].lower()))
    for i, r in enumerate(pool):
        r["rank"] = i + 1
        r["tier"] = 1 if i < TIER1 else 2 if i < TIER1 + TIER2_MAX else 3
    tail = sorted((r for r in out if r.get("longtail") and not r["elig"]["excluded"] and not r["elig"]["review"]), key=lambda r: (-r["s"]["propensity"], -r["cust"]["score"], r["name"].lower()))
    for i, r in enumerate(tail):
        r["rank"], r["tier"] = len(pool) + i + 1, 3
    for r in out:
        if "tier" not in r:
            r["rank"], r["tier"] = None, None
        r["ready"], r["people"] = readiness(r["a"], r["elig"])
        eligible = not r.get("watch")   # every account on Reo.Dev's list is in the campaign; what we know about Common Room use is shown beside it
        blk = toolkit.blockers(r) if eligible and not r["elig"]["excluded"] and not r["elig"]["review"] else ["Not an eligible account"]
        r["states"] = {"research": eligible and not r["elig"]["excluded"] and not r["elig"]["review"], "toolkit": not blk,
                       "send": (not blk) and r["elig"]["sendable"],
                       "send_why": "" if ((not blk) and r["elig"]["sendable"]) else ("; ".join(blk) if blk else "Reo.Dev overlap unknown: a person records the overlap check (with a source) before any send")}
        if r.get("longtail"):
            r["states"]["send"] = False
            r["states"]["send_why"] = "Possible customer: no message may state or imply Common Room use until independent evidence is added. " + r["states"]["send_why"]
        path = intros.path_status(r["a"].get("intros", []))
        r["labels"] = labels(r["s"], path)
        warm = path == "Verified"
        r["channel"] = (("Warm introduction via a shared affiliation, then personalised email" if warm else "Direct, evidence-led email and LinkedIn (no warm path found yet)") if r["tier"] == 1 else
                        "Persona-specific LinkedIn and email" if r["tier"] == 2 else "Scalable template, monitor for signals" if r["tier"] == 3 else "-")
        r["next"] = next_action(r["a"], r["elig"], r["tier"], r["ready"])
        if r.get("longtail"):
            r["ready"], r["channel"] = "Long tail: possible Common Room customer", "Nurture only; never state or imply they use Common Room"
            r["next"] = "Find an independent source naming Common Room as a tool they use; promote when it reaches the inferred bar"
        elif r.get("watch"):
            r["ready"], r["channel"] = "Not on Reo.Dev's list", "Outside the campaign universe"
            r["next"] = "A Common Room customer we found that Reo.Dev did not list: share it with Reo.Dev as an extra account, or leave it"
        elif r["cust"]["class"] != custclass.CONFIRMED:
            r["next"] = f"Public evidence we hold of Common Room use: {r['cust']['label'].lower()}. Reo.Dev's list says it uses Common Room; invent no detail beyond the evidence. " + r["next"]
    return {"all": out, "tier1": [r for r in pool if r["tier"] == 1], "tier2": [r for r in pool if r["tier"] == 2], "tier3": [r for r in pool if r["tier"] == 3] + tail,
            "queue": sorted((r for r in out if r.get("watch")), key=lambda r: (-r["cust"]["score"], r["name"].lower())), "records": list(other_records),
            "excluded": [r for r in out if r["elig"]["excluded"]], "review": [r for r in out if r["elig"]["review"]],
            "counts": {"eligible_or_unknown": len(pool), "eligible": len(pool), "longtail_possible": len(tail), "verified_eligible": sum(1 for r in pool if r["elig"]["status"] == "eligible"), "unknown": sum(1 for r in pool if r["elig"]["status"] == "unknown"),
                       "excluded": sum(1 for r in out if r["elig"]["excluded"]), "review": sum(1 for r in out if r["elig"]["review"])}}
