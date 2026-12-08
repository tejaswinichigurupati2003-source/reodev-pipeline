"""The one recommendation service: which canonical angle fits which account, and why.

Pure functions, no database. The Messaging page, account page, playbooks, assistant and tests all call this, so the numbers cannot drift.
Weights (25/20/15/15/15/10) are proposed defaults, not validated predictors of response; the page says so.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
K = json.load(open(HERE / "knowledge.json", encoding="utf-8"))
CRX = json.load(open(HERE / "cr_evidence.json", encoding="utf-8"))["accounts"]
PX = json.load(open(HERE / "people_extra.json", encoding="utf-8"))["accounts"]
_SK = json.load(open(HERE / "stakeholders.json", encoding="utf-8"))
SK, SK_DATE = _SK["accounts"], _SK["verified_on"]  # the one canonical store of researched stakeholders
W = K["weights"]
ANGLES = {x["id"]: x for x in K["angles"]}
LEGACY = {k: x["id"] for x in K["angles"] for k in x["legacy"]}
COMP = {"evidence": "Account-specific evidence", "fit": "ICP and business-model fit", "persona": "Persona relevance",
        "timing": "Commercial timing and active need", "diff": "Reo.dev differentiation", "feasible": "Offer and execution feasibility"}

CR_CLASSES = {  # the six evidence classes from the brief, plus Reo's own overlap
    "current_supported": "Current relationship supported by credible evidence",
    "historical": "Historical relationship",
    "tracking_unconfirmed": "Tracking technology detected, current usage unconfirmed",
    "indirect": "Indirect evidence",
    "conflicting": "Conflicting evidence",
    "insufficient": "Insufficient evidence",
}


def cr_class(a):
    """Classify the Common Room relationship. A script is not a subscription; a logo is not a current contract; no evidence is not no relationship."""
    x = CRX.get(a["domain"])
    if a.get("reo_detected"):
        return "conflicting", "Reo's own script is also on the site: possible overlap or an existing Reo account"
    if x and x["status"] == "current":
        return "current_supported", f"Documented current customer (dated {x['date']}); the source is Common Room's own page, so one source"
    if x:
        return "historical", f"Documented customer (dated {x['date']}); current use not established"
    if a["cr_status"] == "script_detected":
        return "tracking_unconfirmed", "Common Room tracking script found on the site; it can outlive a contract"
    if a["cr_status"] == "public_customer_page":
        return "historical", "Named on a Common Room page (undated); current use not established"
    if a["cr_source"]:
        return "indirect", "Mentioned alongside Common Room in a public page; not a customer statement"
    return "insufficient", "On Reo's list of likely Common Room accounts; the basis was not shared with us"


def persona_of(text):
    t = (text or "").lower()
    if re.search(r"devrel|developer (relations|advocate|advocacy)|community|evangel", t):
        return "devrel"
    if re.search(r"founder|ceo|chief exec|cofounder|co-founder", t):
        return "founder"
    if re.search(r"revops|revenue op|sales|gtm|business development|sdr", t):
        return "revops"
    if re.search(r"growth|marketing|demand|mops|operations", t):
        return "growth"
    return None


def stakeholders(a):
    """Researched stakeholders for this account: primary first, then alternatives. A role-search link is never one of them."""
    return [dict(s, persona=persona_of(s["title"]), src=("current role evidenced" if s["status"] == "current" else "role from a dated or secondary source"), role=s["rank"], verified_on=SK_DATE,
                 url=s.get("url") or (s["urls"][0] if s.get("urls") else None)) for s in SK.get(a["domain"], [])]


def primary(a):
    return next((s for s in stakeholders(a) if s["rank"] == "primary"), None)


def people(a, enriched=True):
    """Found contacts plus people named on public pages, each tagged with a persona key and a role in our plan. Nothing here is a verified current role."""
    out = [dict(name=c["name"], title=c["title"], persona=persona_of(c["title"]) or persona_of(c.get("persona")), src="contact found by a data provider", url=c.get("linkedin"), role="contact") for c in a["contacts"]]
    named = [(u["name"], u["title"], u.get("source_url"), "named on Common Room's public customer page: potential champion (knows the category)") for u in a["known_users"]]
    named += [(p["name"], p["title"], p.get("url"), p["src"] + (": potential champion (knows the category)" if "Common Room" in p["src"] else "")) for p in PX.get(a["domain"], [])]
    named = [x for x in named if not x[0].startswith("@")]  # a social handle is not a person's name
    seen = {p["name"].lower() for p in out}
    for n, t, u, src in named:
        if n.lower() not in seen:
            seen.add(n.lower())
            out.append(dict(name=n, title=t, persona=persona_of(t), src=src, url=u, role="potential champion" if "champion" in src else "named person"))
    if enriched:  # researched entries win over older ones with the same name
        sk = stakeholders(a)
        names = {p["name"].lower() for p in sk}
        out = sk + [p for p in out if p["name"].lower() not in names]
    return out


def role_search(a, ang):
    """A LinkedIn people-search link for the target role at this company: a way to find someone, not a claim that anyone was found."""
    from urllib.parse import quote
    role = {"devrel": "developer relations OR community", "growth": "growth OR marketing operations", "revops": "revenue operations OR sales development", "founder": "founder OR CEO"}[ang["personas"][0]]
    return "https://www.linkedin.com/search/results/people/?keywords=" + quote(f"{role} {a['name']}")


INTENT_RX = re.compile(r"common room|zoom|intent data|deanonym|identity resolution|alternative|switch|migrat|replac|evaluat", re.I)


def need(a, fresh=()):
    """COMMERCIAL GROWTH signals (hiring, funding, fresh relevant public activity). These suggest a need may be forming; they are not buying or switching intent."""
    j = a["jobs"] or {}
    sig = []
    if j.get("devrel"):
        sig.append(f"{len(j['devrel'])} DevRel or community role(s) open")
    if j.get("gtm"):
        sig.append(f"{len(j['gtm'])} go-to-market role(s) open")
    if a["recent_round"]:
        sig.append(f"funding round {a['last_round']}")
    if fresh:
        sig.append(f"{len(fresh)} fresh public signal(s) in the last 30 days")
    return sig


def intent(a, fresh=()):
    """Evidence of actual buying or switching intent: a fresh public signal that names Common Room, a competitor or an evaluation. Almost always empty, and that is honest."""
    return [f for f in fresh if INTENT_RX.search(f)]


def warm(a):
    inv = [k for k, v in K["investors"].items() if a["domain"] in v]
    return dict(confirmed=False, potential=[f"Shared investor with Reo: {i} (Reo must confirm and request the introduction)" for i in inv])


def priority_key(a, fresh=()):
    """Muni's order: 1 active need, 2 warm connection, 3 referral, 4 intent signals. Opportunity score only breaks ties."""
    w = warm(a)
    return (-len(need(a, fresh)), -len(w["potential"]), 0, -a["dims"]["intent"]["score"], -a["score"])


def _key(line):
    """(independent-fact key, weight). Lines that restate the same fact share a key, so they count once."""
    t = line.lower()
    if "download" in t:
        return "pkg", 1.0  # one package statistic counts once, however many angles or sources repeat it
    if "open-source" in t or "open source" in t:
        return "oss", 0.5
    if "common room" in t:
        return "cr", 1.0
    if "devrel" in t or "developer advocate" in t or "developer relations" in t or "open role" in t:
        return "jobs:devrel", 1.0
    if "go-to-market role" in t or "sales role" in t:
        return "jobs:gtm", 1.0
    if "funding" in t or "round" in t or "series" in t:
        return "funding", 0.7
    if "named in a public" in t or "named on" in t:
        return "person:" + t[:30], 0.7
    if "community" in t:
        return "community", 0.5
    return re.sub(r"[\d,.]+", "#", t)[:60], 0.5


def dedupe(ev):
    seen, out = set(), []
    for e in ev:
        k = _key(e)[0]
        if k not in seen:
            seen.add(k); out.append(e)
    return out


def evidence_for(a, ang):
    """Evidence lines for this account and canonical angle, each already sourced in the account record."""
    ev = [e for x in a["angles"] if LEGACY.get(x["key"]) == ang["id"] for e in x["evidence"] if e]
    cls, why = cr_class(a)
    j = a["jobs"] or {}
    i = ang["id"]
    if i in ("signal_quality", "parallel_pilot") and cls != "insufficient":
        ev.append(f"Common Room: {CR_CLASSES[cls].lower()}. {why}")
    if i in ("oss_revenue", "plg_handoff"):
        for k, v in (a["packages"] or {}).items():
            n = v.get("weekly")
            if n:
                ev.append(f"{k} package about {n:,} weekly downloads (registry stats)")
        if a["open_source"]:
            ev.append("Open-source product (company site)")
    if i == "devrel_proof":
        if j.get("devrel"):
            ev.append(f"Open DevRel role(s): {', '.join(j['devrel'][:2])}")
        if a["community"]:
            ev.append("Public community linked from its own site")
    if i == "budget_window":
        if a["recent_round"]:
            ev.append(f"Funding round {a['last_round']} ({a['stage'] or 'stage unknown'})")
        if j.get("gtm"):
            ev.append(f"{len(j['gtm'])} open go-to-market role(s)")
    if i == "champion_route":
        ev += [f"{u['name']}, {u['title']}: named in a public customer story (current role unverified)" for u in a["known_users"][:2]]
    return dedupe(ev)


def eligible(a, ang):
    """(ok, reason). Hard rules first, so a high score can never hide a missing prerequisite."""
    i, cls = ang["id"], cr_class(a)[0]
    if a.get("reo_detected"):
        return False, "Already a Reo account (Reo script detected)"
    j = a["jobs"] or {}
    if i == "oss_revenue" and not (a["open_source"] or a["packages"]):
        return False, "No open-source project or public package found"
    if i == "plg_handoff" and not (a["packages"] or "self-serve" in a["dims"]["icp"]["why"]):
        return False, "No self-serve sign-up or package usage found"
    if i == "parallel_pilot":
        if cls in ("insufficient",):
            return False, "No evidence of any Common Room tracking or customer relationship"
        if (a["headcount"] or 0) > 1000:
            return False, "Enterprise (over 1,000 staff): hard to displace; use only with a confirmed warm route"
    if i == "signal_quality" and cls == "insufficient" and not a["known_users"]:
        return False, "No Common Room evidence to anchor a data-quality conversation"
    if i == "devrel_proof" and not (j.get("devrel") or a["community"] or any(p["persona"] == "devrel" for p in people(a, False))):
        return False, "No DevRel role, community or DevRel contact found"
    if i == "budget_window" and not (a["recent_round"] or j.get("gtm")):
        return False, "No recent funding and no open go-to-market roles"
    if i == "champion_route" and not (a["known_users"] or a["contacts"]):
        return False, "No named person to follow"
    return True, ""


def score_angle(a, ang, fresh=()):
    ev = evidence_for(a, ang)
    ppl = [p for p in people(a, False) if p["persona"] in ang["personas"]]  # scoring keeps its original inputs; enrichment does not move scores
    legacy = next((x for x in a["angles"] if LEGACY.get(x["key"]) == ang["id"]), None)
    comp = {
        "evidence": min(1, sum(_key(e)[1] for e in ev) / 3),  # independent facts, weighted by how direct they are; repeats count once
        "fit": a["dims"]["icp"]["score"] / a["dims"]["icp"]["max"],
        "persona": 1.0 if ppl else (0.6 if legacy else 0.3),
        # half the timing points can come from growth signals (hiring, funding); the other half need actual buying or switching intent. Renewal timing is unknown and earns nothing.
        "timing": 0.5 * min(1, len(need(a, fresh)) / 2) + 0.5 * min(1, len(intent(a, fresh))),
        "diff": ang["diff"] * (0.8 if (a["headcount"] or 0) > 1000 else 1),
        "feasible": 0.5 + (0.3 if ppl else 0) + (0.2 if legacy else 0),
    }
    total = round(sum(W[k] * v for k, v in comp.items()), 1)
    missing = ["Renewal date unknown (only a general January to March window was reported)"]
    if not intent(a, fresh):
        missing.append("No verified buying or switching intent; timing credit comes from growth signals only")
    if not ppl:
        missing.append("No named person in the target persona yet")
    if len(ev) < 2:
        missing.append("Only thin account-specific evidence")
    contra = []
    cls, why = cr_class(a)
    if cls in ("insufficient", "indirect") and ang["id"] in ("signal_quality", "parallel_pilot"):
        contra.append("Common Room use is not evidenced; frame as a question, not a claim")
    if (a["headcount"] or 0) > 1000:
        contra.append("Enterprise: switching is harder and cycles are long")
    if a["parent"]:
        contra.append(f"Possibly acquired by {a['parent']} (unverified)")
    conf = "high" if len(ev) >= 3 and ppl and (a["confidence"] or 0) >= 70 else ("medium" if len(ev) >= 2 or (ev and ppl) else "low")
    return dict(angle=ang["id"], title=ang["title"], score=total, label="Strong fit" if total >= 75 else ("Plausible" if total >= 55 else "Weak"),
                comp={k: round(v * W[k], 1) for k, v in comp.items()}, evidence=ev, persona=(primary(a) or (ppl[0] if ppl else None)), search=role_search(a, ang), confidence=conf, missing=missing, contradictions=contra,
                offer=K["offers"][ang["offer"]], objections=[o for o in K["objections"] if ang["id"] in o["angles"]], legacy=legacy)


def recommend(a, fresh=()):
    """Ranked recommendation: eligible angles by score, then the ones ruled out with the reason. Priority is separate (see priority_key)."""
    ok, no = [], []
    for ang in K["angles"]:
        e, why = eligible(a, ang)
        (ok if e else no).append(score_angle(a, ang, fresh) if e else dict(angle=ang["id"], title=ang["title"], why_not=why))
    ok.sort(key=lambda r: -r["score"])
    for r in ok[1:]:
        weakest = min(r["comp"], key=lambda k: r["comp"][k] / W[k] - ok[0]["comp"][k] / W[k])
        r["why_not"] = f"Ranks {round(ok[0]['score'] - r['score'], 1)} points below the top angle, mainly on {COMP[weakest].lower()}"
    return dict(best=ok[0] if ok else None, alternatives=ok[1:3], others=ok[3:], ineligible=no)


def readiness(a, rec):
    if a.get("reo_detected"):
        return "Hold", "Already a Reo account"
    b = rec["best"]
    if not b or b["score"] < 55:
        return "Needs evidence", "No angle is supported well enough"
    if not b["persona"]:
        return "Needs contact research", "No named person in the target persona"
    return "Ready to draft", "Evidence, an eligible angle and a named person exist"
