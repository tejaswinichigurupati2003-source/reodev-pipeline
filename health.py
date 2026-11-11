"""Customer health, split into questions that must not be mixed up:

  Product experience   how is Common Room working for people who use it? Reviews, complaints, gaps, usability, data quality, integrations, ROI, active or dropped.
                       Researched at PRODUCT level (many reviewers) as well as company by company.
  Switching readiness  is there evidence a customer may look at an alternative, and could Reo.dev answer it? (weighted, evidence-based)
  Company context      reorganisations, hiring, tooling changes. Useful background, but about the company, not about Common Room, so never counted as product evidence.

Rules that keep it honest:
  * no negative evidence is NOT satisfaction. A company with nothing found stays "insufficient evidence", never "healthy".
  * a complaint about a company in general, or about a product category, is not a complaint about Common Room.
  * things Common Room publishes about its own customers (case studies, quotes) are self-reported and never count as independent health evidence.
  * a long tenure is not dissatisfaction. Tenure is one small, labelled hypothesis (5%).
  * "researched" is earned only by searching every angle and recording what was checked (coverage), never by an agent finishing.
Weights are initial research weights, not a validated model.
"""
from ra_common import need_url, new_id, now, today, vendor_hosted, ensure_columns

PRODUCT_TYPES = {"review": "Review or rating", "complaint": "Recurring complaint", "missing_feature": "Missing feature", "integration": "Integration limitation",
                 "usability": "Usability concern", "data_quality": "Data quality or accuracy", "reporting": "Reporting or attribution", "roi_pricing": "ROI or pricing concern",
                 "usage_status": "Active or discontinued usage", "positive_experience": "Positive experience"}
SWITCH_TYPES = {"explicit_dissatisfaction": "Explicit dissatisfaction", "product_gap": "Product gap Reo.dev can address", "cost_roi": "Cost or ROI concern",
                "evaluating_alternatives": "Alternative evaluation or migration", "org_change": "Organisational change"}
CONTEXT_TYPES = {"hiring": "Hiring pattern", "tooling_change": "Change in tooling or stack", "context": "Other context"}
ALL_TYPES = {**PRODUCT_TYPES, **SWITCH_TYPES, **CONTEXT_TYPES}
# the seven classifications the research uses, in the words the interface shows
CLASS_OF = {"explicit_dissatisfaction": "Explicit dissatisfaction", "product_gap": "Product gap", "missing_feature": "Product gap", "integration": "Product gap",
            "cost_roi": "Pricing or ROI concern", "roi_pricing": "Pricing or ROI concern", "evaluating_alternatives": "Alternative evaluation", "tooling_change": "Alternative evaluation",
            "org_change": "Organisational change", "positive_experience": "Positive experience"}
ABOUT = {"common_room": "About Common Room", "company_context": "About the company (context, not product evidence)", "product_category": "About the product category in general"}
DIMENSIONS = {"product_health": "Product experience", "switching": "Switching readiness", "context": "Context (not scored)"}
WEIGHTS = {"explicit_dissatisfaction": 30, "product_gap": 25, "cost_roi": 15, "evaluating_alternatives": 15, "org_change": 10, "tenure": 5}
WEIGHT_LABEL = {**SWITCH_TYPES, "tenure": "Tenure hypothesis"}
POLARITY = {"positive": "Positive", "negative": "Negative", "neutral": "Neutral"}
BASIS = {"direct": "Direct evidence", "inference": "Inference"}
CONF = {"high": 1.0, "medium": 0.66, "low": 0.33}
COVERAGE_DIMS = {"independent_reviews": "Independent reviews and ratings", "complaints_and_gaps": "Complaints, missing features, integrations, data quality",
                 "pricing_and_roi": "Pricing and ROI discussion", "alternatives_and_migration": "Alternatives, migration and tooling changes",
                 "org_and_tooling_changes": "Organisational and tooling context"}
THEME_AREAS = {"ease_of_use": "Ease of use", "data_quality": "Data quality and accuracy", "integrations": "Integrations and interoperability", "reporting": "Reporting and attribution",
               "workflow": "Workflow limitations", "pricing_roi": "Pricing and ROI", "support": "Support and onboarding", "features": "Features and capabilities", "other": "Other"}


def dimension_of(signal_type):
    return "product_health" if signal_type in PRODUCT_TYPES else ("switching" if signal_type in SWITCH_TYPES else "context")


def init(db):
    ensure_columns(db, "ra_signals", {"dimension": "TEXT", "signal_type": "TEXT", "polarity": "TEXT", "basis": "TEXT", "retrieved_at": "TEXT",
                                       "relevance": "TEXT", "vendor_hosted": "INTEGER", "about": "TEXT", "workflow": "TEXT", "validate_question": "TEXT"})
    db.execute("CREATE TABLE IF NOT EXISTS ra_coverage (id TEXT PRIMARY KEY, account_key TEXT, dimension TEXT, outcome TEXT, sources TEXT, note TEXT, searched_at TEXT, origin TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_cov_acct ON ra_coverage (account_key)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_themes (id TEXT PRIMARY KEY, area TEXT, theme TEXT, polarity TEXT, summary TEXT, source_url TEXT, source_type TEXT, published TEXT, "
               "retrieved_at TEXT, independent INTEGER, confidence TEXT, basis TEXT, workflow TEXT, relevance TEXT, validate_question TEXT, evidence_count INTEGER, origin TEXT, created_at TEXT)")
    # one-time upgrade of signals saved with the earlier models: kept as they were, with the new fields filled in conservatively
    for r in db.rows("SELECT id, category, direction, source_url, created_at FROM ra_signals WHERE dimension IS NULL"):
        cat = r["category"]
        stype = {"review": "review", "complaint": "complaint", "integration": "integration", "strategy": "org_change", "announcement": "org_change", "hiring": "hiring"}.get(cat, "context")
        pol = {"toward_switching": "negative", "against_switching": "positive"}.get(r["direction"], "neutral")
        db.execute("UPDATE ra_signals SET dimension = ?, signal_type = ?, polarity = ?, basis = 'inference', retrieved_at = ?, relevance = '', vendor_hosted = ? WHERE id = ?",
                   [dimension_of(stype), stype, pol, (r["created_at"] or "")[:10], 1 if vendor_hosted(r["source_url"]) else 0, r["id"]])
    for r in db.rows("SELECT id, signal_type FROM ra_signals WHERE about IS NULL"):
        db.execute("UPDATE ra_signals SET about = ?, workflow = COALESCE(workflow, ''), validate_question = COALESCE(validate_question, '') WHERE id = ?",
                   ["company_context" if r["signal_type"] in ("org_change", "hiring", "context", "tooling_change") else "common_room", r["id"]])


def add_signal(db, key, signal_type, summary, source_url, published="", polarity="neutral", basis="inference", confidence="low", relevance="",
               interpretation="", retrieved_at="", origin="manual", about="", workflow="", validate_question=""):
    if signal_type not in ALL_TYPES:
        raise ValueError("Choose what kind of signal this is")
    if not (summary or "").strip():
        raise ValueError("Describe the signal")
    source_url = need_url(source_url, "A signal")
    if not about:
        about = "company_context" if signal_type in ("org_change", "hiring", "context", "tooling_change") else "common_room"
    if about not in ABOUT:
        raise ValueError("Say whether the signal is about Common Room, the company in general, or the product category")
    db.execute("INSERT INTO ra_signals (id, account_key, category, summary, source_url, signal_date, interpretation, confidence, direction, origin, created_at, "
               "dimension, signal_type, polarity, basis, retrieved_at, relevance, vendor_hosted, about, workflow, validate_question) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, signal_type, summary.strip()[:600], source_url, (published or "unknown")[:20], (interpretation or "")[:600],
                confidence if confidence in CONF else "low", {"negative": "toward_switching", "positive": "against_switching"}.get(polarity, "neutral"), origin, now(),
                dimension_of(signal_type), signal_type, polarity if polarity in POLARITY else "neutral", basis if basis in BASIS else "inference",
                (retrieved_at or today())[:20], (relevance or "")[:400], 1 if vendor_hosted(source_url) else 0, about, (workflow or "")[:200], (validate_question or "")[:300]])


def log_coverage(db, key, dimension, outcome, sources, note="", origin="manual"):
    """Record that an angle was searched, where, and what came of it. 'Researched' is earned from these rows, not from an agent finishing."""
    if dimension not in COVERAGE_DIMS:
        raise ValueError("Unknown research angle")
    if outcome not in ("found", "none_found", "blocked"):
        raise ValueError("Outcome must be found, none_found or blocked")
    sources = (sources or "").strip()
    if outcome != "blocked" and not sources:
        raise ValueError("Say which sources were checked. Without them it does not count as searched.")
    db.execute("INSERT INTO ra_coverage (id, account_key, dimension, outcome, sources, note, searched_at, origin) VALUES (?,?,?,?,?,?,?,?)",
               [new_id(), key, dimension, outcome, sources[:500], (note or "")[:300], today(), origin])


def coverage_summary(rows):
    """Per angle, the latest record. complete = every angle was searched (found or none_found, with sources). Blocked angles are visible and do not count."""
    latest = {}
    for r in sorted(rows, key=lambda r: r["searched_at"] or ""):
        latest[r["dimension"]] = r
    angles = [{"dimension": d, "label": l, "outcome": (latest.get(d) or {}).get("outcome", "not_searched"), "sources": (latest.get(d) or {}).get("sources", ""),
               "note": (latest.get(d) or {}).get("note", ""), "searched_at": (latest.get(d) or {}).get("searched_at", "")} for d, l in COVERAGE_DIMS.items()]
    done = sum(1 for a in angles if a["outcome"] in ("found", "none_found"))
    return {"angles": angles, "searched": done, "of": len(angles), "complete": done == len(angles)}


def add_theme(db, area, theme, polarity, summary, source_url, source_type="review_site", published="", confidence="low", basis="inference", workflow="",
              relevance="", validate_question="", evidence_count=1, retrieved_at="", origin="manual"):
    """A product-level finding about Common Room (what many users say), with its independent source."""
    source_url = need_url(source_url, "A product finding")
    if not (theme or "").strip() or not (summary or "").strip():
        raise ValueError("Give the finding a title and describe what the source says")
    db.execute("INSERT INTO ra_themes (id, area, theme, polarity, summary, source_url, source_type, published, retrieved_at, independent, confidence, basis, workflow, relevance, "
               "validate_question, evidence_count, origin, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), area if area in THEME_AREAS else "other", theme.strip()[:160], polarity if polarity in POLARITY else "neutral", summary.strip()[:700], source_url,
                source_type[:40], (published or "")[:20], (retrieved_at or today())[:20], 0 if (vendor_hosted(source_url) or source_type in ("vendor", "comparison_page", "partner_page", "competitor")) else 1, confidence if confidence in CONF else "low",
                basis if basis in BASIS else "inference", (workflow or "")[:200], (relevance or "")[:400], (validate_question or "")[:300], int(evidence_count or 1), origin, now()])


def strength(s):
    base = CONF.get(s.get("confidence"), 0.33) * (1.0 if s.get("basis") == "direct" else 0.5)
    if s.get("signal_type") == "product_gap" and not (s.get("relevance") or "").strip():
        base *= 0.5   # a gap only counts fully when we say how Reo.dev could address it
    return base


def counts(s):
    """A signal feeds the scores only if it is about Common Room itself and was not published by Common Room."""
    return s.get("about", "common_room") == "common_room" and not s.get("vendor_hosted")


def switching_readiness(signals, tenure):
    """Components, points and an evidence category. Only negative, independent signals ABOUT COMMON ROOM add points. A component with no evidence says so; it is
    never scored as satisfaction. Org changes about the company count only for the organisational-change component, at their own (low) weight."""
    comps = []
    for t, w in WEIGHTS.items():
        if t == "tenure":
            b = tenure.get("bucket")
            if b == "Unknown":
                comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": None, "points": 0, "n": 0, "note": "Unknown: no tenure-based conclusion."})
            else:
                s = {"Above 2 years": 1.0, "1.5 to 2 years": 0.5, "Below 1.5 years": 0.0}[b]
                if tenure.get("stale"):
                    s *= 0.5
                comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": s, "points": round(w * s, 1), "n": 1,
                              "note": f"{b}. {tenure['hypothesis']} (a hypothesis){' Current use not re-confirmed, so counted at half.' if tenure.get('stale') else ''}"})
            continue
        if t == "org_change":
            hits = [s for s in signals if s.get("signal_type") == t and s.get("polarity") in ("negative", "neutral") and not s.get("vendor_hosted")]
        else:
            hits = [s for s in signals if s.get("signal_type") == t and s.get("polarity") == "negative" and counts(s)]
        if hits:
            st = max(strength(s) for s in hits)
            comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": round(st, 2), "points": round(w * st, 1), "n": len(hits), "note": hits[0]["summary"][:110]})
        else:
            comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": None, "points": 0, "n": 0, "note": "No evidence found yet. This is not a sign of satisfaction."})
    points = round(sum(c["points"] for c in comps), 1)
    coverage = sum(c["weight"] for c in comps if c["n"])
    direct = [c for c in comps if c["type"] in ("explicit_dissatisfaction", "product_gap", "cost_roi", "evaluating_alternatives") and c["n"]]
    nsig = sum(c["n"] for c in comps if c["type"] != "tenure")
    if direct:
        category = "Credible evidence"
    elif nsig:
        category = "Hypothesis only"
    else:
        category = "No evidence yet"
    return {"components": comps, "points": points, "coverage": coverage, "category": category, "signals_counted": nsig, "direct": [c["label"] for c in direct]}


def product_health(signals):
    """How the product is working for them, from independent sources about Common Room only. Vendor-published stories are counted separately and never as satisfaction."""
    mine = [s for s in signals if s.get("dimension") == "product_health"]
    indep = [s for s in mine if counts(s)]
    pos = [s for s in indep if s.get("polarity") == "positive"]
    neg = [s for s in indep if s.get("polarity") == "negative"]
    vendor = [s for s in signals if s.get("vendor_hosted")]
    if not indep:
        label = "Insufficient independent evidence"
    elif neg and not pos:
        label = "Negative evidence"
    elif pos and not neg:
        label = "Positive evidence"
    else:
        label = "Mixed evidence"
    latest = max([s["signal_date"] for s in indep if s.get("signal_date") and s["signal_date"] != "unknown"] or [""])
    return {"label": label, "positive": len(pos), "negative": len(neg), "neutral": len(indep) - len(pos) - len(neg), "vendor_published": len(vendor), "latest": latest,
            "context": sum(1 for s in signals if s.get("about") == "company_context"),
            "note": "Nothing found is not the same as satisfied." if not neg else ""}
