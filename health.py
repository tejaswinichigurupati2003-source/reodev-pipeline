"""Customer health, split into two questions that must not be mixed up:

  Product health      how is Common Room actually working for them? (reviews, complaints, gaps, usability, ROI, active or dropped)
  Switching readiness is there evidence they might look at an alternative, and could Reo.dev answer it? (weighted, evidence-based)

Rules that keep it honest:
  * no negative evidence is NOT satisfaction. A company with nothing found stays "no evidence", never "healthy".
  * a long tenure is not dissatisfaction. Tenure is one small, labelled hypothesis (5%).
  * things Common Room publishes about its own customers (case studies, quotes) are self-reported and never count as independent health evidence.
  * every signal says whether it is direct evidence or an inference, when it was published, when we read it, and how sure we are.
The weights are initial research weights, not a validated model.
"""
from ra_common import need_url, new_id, now, today, vendor_hosted, ensure_columns

PRODUCT_TYPES = {"review": "Review or rating", "complaint": "Recurring complaint", "missing_feature": "Missing feature", "integration": "Integration limitation",
                 "usability": "Usability concern", "roi_pricing": "ROI or pricing concern", "usage_status": "Active or discontinued usage"}
SWITCH_TYPES = {"explicit_dissatisfaction": "Explicit dissatisfaction", "product_gap": "Product gap Reo.dev can address", "cost_roi": "Cost or ROI concern",
                "evaluating_alternatives": "Evidence of evaluating alternatives", "org_change": "Organisational change"}
CONTEXT_TYPES = {"hiring": "Hiring pattern", "context": "Other context"}
ALL_TYPES = {**PRODUCT_TYPES, **SWITCH_TYPES, **CONTEXT_TYPES}
DIMENSIONS = {"product_health": "Product health", "switching": "Switching readiness", "context": "Context (not scored)"}
WEIGHTS = {"explicit_dissatisfaction": 30, "product_gap": 25, "cost_roi": 15, "evaluating_alternatives": 15, "org_change": 10, "tenure": 5}
WEIGHT_LABEL = {**SWITCH_TYPES, "tenure": "Tenure hypothesis"}
POLARITY = {"positive": "Positive", "negative": "Negative", "neutral": "Neutral"}
BASIS = {"direct": "Direct evidence", "inference": "Inference"}
CONF = {"high": 1.0, "medium": 0.66, "low": 0.33}


def dimension_of(signal_type):
    return "product_health" if signal_type in PRODUCT_TYPES else ("switching" if signal_type in SWITCH_TYPES else "context")


def init(db):
    ensure_columns(db, "ra_signals", {"dimension": "TEXT", "signal_type": "TEXT", "polarity": "TEXT", "basis": "TEXT", "retrieved_at": "TEXT",
                                       "relevance": "TEXT", "vendor_hosted": "INTEGER"})
    # one-time upgrade of signals saved with the first, single-axis model: kept as they were, with the new fields filled in conservatively
    old = db.rows("SELECT id, category, direction, source_url, created_at FROM ra_signals WHERE dimension IS NULL")
    for r in old:
        cat = r["category"]
        stype = {"review": "review", "complaint": "complaint", "integration": "integration", "strategy": "org_change", "announcement": "org_change", "hiring": "hiring"}.get(cat, "context")
        pol = {"toward_switching": "negative", "against_switching": "positive"}.get(r["direction"], "neutral")
        db.execute("UPDATE ra_signals SET dimension = ?, signal_type = ?, polarity = ?, basis = 'inference', retrieved_at = ?, relevance = '', vendor_hosted = ? WHERE id = ?",
                   [dimension_of(stype), stype, pol, (r["created_at"] or "")[:10], 1 if vendor_hosted(r["source_url"]) else 0, r["id"]])


def add_signal(db, key, signal_type, summary, source_url, published="", polarity="neutral", basis="inference", confidence="low", relevance="",
               interpretation="", retrieved_at="", origin="manual"):
    if signal_type not in ALL_TYPES:
        raise ValueError("Choose what kind of signal this is")
    if not (summary or "").strip():
        raise ValueError("Describe the signal")
    source_url = need_url(source_url, "A signal")
    db.execute("INSERT INTO ra_signals (id, account_key, category, summary, source_url, signal_date, interpretation, confidence, direction, origin, created_at, "
               "dimension, signal_type, polarity, basis, retrieved_at, relevance, vendor_hosted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, signal_type, summary.strip()[:600], source_url, (published or "unknown")[:20], (interpretation or "")[:600],
                confidence if confidence in CONF else "low", {"negative": "toward_switching", "positive": "against_switching"}.get(polarity, "neutral"), origin, now(),
                dimension_of(signal_type), signal_type, polarity if polarity in POLARITY else "neutral", basis if basis in BASIS else "inference",
                (retrieved_at or today())[:20], (relevance or "")[:400], 1 if vendor_hosted(source_url) else 0])


def strength(s):
    base = CONF.get(s.get("confidence"), 0.33) * (1.0 if s.get("basis") == "direct" else 0.5)
    if s.get("signal_type") == "product_gap" and not (s.get("relevance") or "").strip():
        base *= 0.5   # a gap only counts fully when we say how Reo.dev could address it
    return base


def switching_readiness(signals, tenure):
    """(components, points, coverage, category). Only negative, non-vendor signals add points. A component with no evidence says so; it is never scored as zero satisfaction."""
    comps = []
    for t, w in WEIGHTS.items():
        if t == "tenure":
            b = tenure.get("bucket")
            if b == "Unknown":
                comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": None, "points": 0, "n": 0, "note": "Unknown: no tenure-based conclusion."})
            else:
                s = {"Above 2 years": 1.0, "1.5 to 2 years": 0.5, "Below 1.5 years": 0.0}[b]
                if tenure.get("stale"):
                    s *= 0.5   # the latest evidence of use is old, so the category rests on an assumption that they still use it
                comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": s, "points": round(w * s, 1), "n": 1,
                              "note": f"{b}. {tenure['hypothesis']} (a hypothesis){' Current use not re-confirmed, so counted at half.' if tenure.get('stale') else ''}"})
            continue
        hits = [s for s in signals if s.get("signal_type") == t and s.get("polarity") == "negative" and not s.get("vendor_hosted")]
        if hits:
            st = max(strength(s) for s in hits)
            comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": round(st, 2), "points": round(w * st, 1), "n": len(hits), "note": hits[0]["summary"][:110]})
        else:
            comps.append({"type": t, "label": WEIGHT_LABEL[t], "weight": w, "strength": None, "points": 0, "n": 0, "note": "No evidence found yet. This is not a sign of satisfaction."})
    points = round(sum(c["points"] for c in comps), 1)
    coverage = sum(c["weight"] for c in comps if c["n"])
    nsig = sum(c["n"] for c in comps if c["type"] != "tenure")
    if nsig == 0:
        category = "Insufficient evidence"
    else:
        category = "High" if points >= 40 else ("Medium" if points >= 20 else "Low")
    return {"components": comps, "points": points, "coverage": coverage, "category": category, "signals_counted": nsig}


def product_health(signals):
    """How the product is working for them, from independent sources only. Vendor-published stories are counted separately and never as proof of satisfaction."""
    mine = [s for s in signals if s.get("dimension") == "product_health"]
    indep = [s for s in mine if not s.get("vendor_hosted")]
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
            "note": "Nothing found is not the same as satisfied." if not neg else ""}
