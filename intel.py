"""Common Room customer intelligence: the secondary-research layer that sits in front of the outreach tools.

Everything here is stored with its evidence. A value is one of four kinds, and the screens always say which:
  fact              something a public source states (has a source URL)
  ai_interpretation something a model or a person concluded from sources (has a source URL, lower trust)
  hypothesis        a research hypothesis to test in interviews, never a confirmed fact
  unknown           missing information (nothing is stored; the screens show "Unknown")

Nothing is deleted. A correction adds a new row and marks the old one superseded, so the history stays.
"""
import csv
import json
import re
import uuid
from datetime import datetime, timezone

import contacts
import health
import pipeline_io as pio
import tenure
import intros
import network
import usecases
from ra_common import ensure_columns, host, months_ago, parse_ym, today, vendor_hosted

KINDS = ("fact", "ai_interpretation", "hypothesis")
DATED_USE_TYPES = ("case_study", "company_site_mention", "press_or_blog", "job_post", "review_site", "testimonial")
KIND_LABEL = {"fact": "Verified fact", "ai_interpretation": "AI interpretation", "hypothesis": "Research hypothesis", "unknown": "Missing"}
CONFIDENCE = ("high", "medium", "low")
EVIDENCE_TYPES = ("case_study", "customer_page_logo", "company_site_mention", "testimonial", "press_or_blog", "job_post", "review_site", "other")
SIGNAL_CATEGORIES = {"review": "Review or rating", "complaint": "Repeated product complaint", "integration": "Integration limitation",
                     "strategy": "Strategy or team change", "hiring": "Hiring pattern", "announcement": "Announcement or reorganisation",
                     "tenure": "When they started using Common Room", "other": "Other"}
DIRECTIONS = {"toward_switching": "Could favour evaluating alternatives", "against_switching": "Could favour staying",
              "neutral": "Neutral / context"}

FIELDS = [  # (key, label, counts toward "enrichment complete")
    ("website", "Website", False), ("employee_count", "Employee count / size", True), ("headquarters", "Headquarters", True),
    ("geographic_presence", "Geographic presence", False), ("revenue", "Revenue (annual, if public)", False), ("industry", "Industry", True), ("sub_industry", "Sub-industry", False),
    ("business_model", "Business model", True), ("company_stage", "Company stage", True), ("core_product", "Core product", True),
    ("target_customers", "Target customers", True), ("developer_ecosystem", "Developer ecosystem relevance", False),
    ("likely_use_cases", "Likely use cases for Common Room", True), ("cr_teams", "Publicly identifiable teams using customer or community intelligence tools", False),
    ("gtm_stack", "GTM and intent tools on its website", False), ("open_roles", "Open roles (public job board)", False), ("hiring_signals", "Developer-relations and go-to-market hiring", False),
    ("github_presence", "GitHub presence", False),
    ("community_footprint", "Developer community footprint", False), ("reddit_discussion", "Reddit and forum discussion", False), ("developer_product", "Developer product (docs, packages, downloads)", False), ("why_now", "Buying triggers (why now)", False)]
FIELD_LABEL = {k: l for k, l, _ in FIELDS}
CORE = [k for k, _, core in FIELDS if core]
ENRICH_MIN = 5      # of the 8 core fields must be known for a basic understanding of the business
CURRENT, HISTORICAL, UNVERIFIED, CONFLICT = "Confirmed current customer", "Confirmed historical customer", "Unverified", "Conflicting evidence"
STATUS_ORDER = {CURRENT: 0, HISTORICAL: 1, CONFLICT: 2, UNVERIFIED: 3}
CURRENT_MONTHS = 18   # dated evidence of use within this many months counts as current use
STRONG, GAP, HIGH, USEFUL, INSUFF = ("Strong switching opportunity", "Interesting product gap", "High-value research account", "Useful customer to interview", "Insufficient evidence")
PRIORITY_ORDER = {STRONG: 0, GAP: 1, HIGH: 2, USEFUL: 3, INSUFF: 4}
HIGH_SCORE, USEFUL_SCORE, MIN_CONFIDENCE = 60, 48, 40   # initial thresholds, shown to the reader


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id():
    return uuid.uuid4().hex[:16]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:80]


# ---------------------------------------------------------------- tables
def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_accounts (key TEXT PRIMARY KEY, name TEXT, domain TEXT, domain_status TEXT, origin_status TEXT, "
               "origin_evidence TEXT, source_url TEXT, retrieved_at TEXT, looks_like_person INTEGER, health_researched TEXT, notes TEXT, created_at TEXT, "
               "first_seen_at TEXT, last_scraped_at TEXT, last_verified_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_verification (id TEXT PRIMARY KEY, account_key TEXT, url TEXT, evidence_type TEXT, evidence_date TEXT, "
               "confidence TEXT, stance TEXT, note TEXT, origin TEXT, created_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_facts (id TEXT PRIMARY KEY, account_key TEXT, field TEXT, value TEXT, source_url TEXT, source_date TEXT, "
               "confidence TEXT, kind TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_signals (id TEXT PRIMARY KEY, account_key TEXT, category TEXT, summary TEXT, source_url TEXT, "
               "signal_date TEXT, interpretation TEXT, confidence TEXT, direction TEXT, origin TEXT, created_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_compare (id TEXT PRIMARY KEY, dimension TEXT, common_room TEXT, reodev TEXT, cr_source TEXT, "
               "reo_source TEXT, confidence TEXT, kind TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    _ensure_columns(db)
    tenure.init(db)
    health.init(db)
    contacts.init(db)
    usecases.init(db)
    intros.init(db)
    network.init(db)
    _migrate_tenure(db)
    _migrate_v2(db)
    for stmt in ("CREATE INDEX IF NOT EXISTS ra_ver_acct ON ra_verification (account_key)", "CREATE INDEX IF NOT EXISTS ra_fact_acct ON ra_facts (account_key)",
                 "CREATE INDEX IF NOT EXISTS ra_sig_acct ON ra_signals (account_key)"):
        db.execute(stmt)



_MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_ROLLOUT = re.compile(r"rolled out|started with|started in|began using|implemented in|adopted in|went live", re.I)


def _date_in_text(text):
    m = re.search(r"Q([1-4]) (\d{4})", text or "")
    if m:
        return f"{m.group(2)}-Q{m.group(1)}"
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{4})", (text or "").lower())
    return f"{m.group(2)}-{_MONTHS[m.group(1)]:02d}" if m else ""


def _migrate_tenure(db):
    """The first version stored the publication date of a vendor post as a 'start date' (cr_started). That mixes up first public evidence with adoption.
    Each such value becomes a tenure record: an adoption date only where the source's own wording states a rollout or start, otherwise 'usage by' that date.
    Undated tenure signals become indirect evidence. The old values are marked superseded, never deleted."""
    olds = db.rows("SELECT * FROM ra_facts WHERE field = 'cr_started' AND COALESCE(superseded, 0) = 0")
    for f in olds:
        sigs = db.rows("SELECT * FROM ra_signals WHERE account_key = ? AND source_url = ?", [f["account_key"], f["source_url"]])
        texts = sorted((g["summary"] or "" for g in sigs), key=lambda x: not _ROLLOUT.search(x))   # a signal that states the rollout wins
        text = texts[0] if texts else ""
        stated = _date_in_text(text) if _ROLLOUT.search(text) else ""
        if stated:
            tenure.add(db, f["account_key"], "adoption", f["source_url"], adoption_date=stated, source_published=f["source_date"] if f["source_date"] != "unknown" else "",
                       evidence_type="case_study", quote=text[:300], confidence=f["confidence"], origin="migrated from the first tenure field (the source states the rollout)")
        else:
            try:
                tenure.add(db, f["account_key"], "usage_by", f["source_url"], usage_date=f["value"], source_published=f["value"] if re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", f["value"] or "") else "",
                           evidence_type="case_study" if "commonroom.io" in f["source_url"] else "other", quote=text[:300], confidence=f["confidence"],
                           origin="migrated: the date is when the source was published, so it shows usage by then, not when they started")
            except ValueError:   # the source gave no publication date: it cannot establish tenure
                tenure.add(db, f["account_key"], "indirect", f["source_url"], evidence_type="case_study" if "commonroom.io" in f["source_url"] else "other", quote=text[:300],
                           confidence=f["confidence"], origin="migrated: an undated source cannot establish tenure")
        db.execute("UPDATE ra_facts SET superseded = 1 WHERE id = ?", [f["id"]])
    have = {(r["account_key"], r["source_url"]) for r in db.rows("SELECT account_key, source_url FROM ra_tenure")}
    for sg in db.rows("SELECT * FROM ra_signals WHERE category = 'tenure'"):
        if (sg["account_key"], sg["source_url"]) not in have:
            tenure.add(db, sg["account_key"], "indirect", sg["source_url"], evidence_type="case_study" if "commonroom.io" in sg["source_url"] else "other",
                       quote=(sg["summary"] or "")[:300], confidence=sg["confidence"] or "low", origin="migrated from a tenure signal that shows use but no usable date")
            have.add((sg["account_key"], sg["source_url"]))


def _migrate_v2(db):
    """Additive upgrade for the quality audit. Nothing is deleted or overwritten:
      evidence rows gain a publication date, a retrieval date and a last-confirmed-usage date. The scraper stored the date it READ a page in
      evidence_date, which is not a publication date, so it is moved to retrieved_at and the publication date stays blank.
      a status-history table records every classification, starting with the one the older rule gave."""
    ensure_columns(db, "ra_verification", {"published_at": "TEXT", "retrieved_at": "TEXT", "usage_date": "TEXT"})
    db.execute("CREATE TABLE IF NOT EXISTS ra_status_history (id TEXT PRIMARY KEY, account_key TEXT, old_status TEXT, new_status TEXT, reason TEXT, basis TEXT, at TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_hist_acct ON ra_status_history (account_key)")
    for e in db.rows("SELECT id, origin, evidence_type, evidence_date, stance FROM ra_verification WHERE published_at IS NULL"):
        scraped = (e["origin"] or "") in ("scraper", "backfill:accounts.csv") or (e["origin"] or "").startswith("scraper")
        pub = "" if scraped or (e["evidence_date"] or "") in ("", "unknown") else e["evidence_date"]
        use = pub if (pub and parse_ym(pub) and e["evidence_type"] in DATED_USE_TYPES and e["stance"] == "supports") else ""
        db.execute("UPDATE ra_verification SET published_at = ?, retrieved_at = ?, usage_date = ? WHERE id = ?",
                   [pub, e["evidence_date"] if scraped else "", use, e["id"]])
    if not db.rows("SELECT id FROM ra_status_history LIMIT 1"):
        ev = _group(db.rows("SELECT * FROM ra_verification"))
        for a in db.rows("SELECT key, name FROM ra_accounts"):
            legacy = verification_status_v1(ev.get(a["key"], []))
            db.execute("INSERT INTO ra_status_history (id, account_key, old_status, new_status, reason, basis, at) VALUES (?,?,?,?,?,?,?)",
                       [new_id(), a["key"], "", legacy, "Classification given by the first rule (before the quality audit)", "legacy rule", now()])


# ---------------------------------------------------------------- verification rules
def _distinct_sources(evidence):
    """Independent sources: pages on one site are one claim, and everything on commonroom.io is Common Room restating itself, so it is one source however many pages it has."""
    return len({"commonroom.io" if vendor_hosted(e.get("url") or "") else host(e.get("url") or "") for e in evidence})


def verification_status_v1(evidence):
    """Verified / Unverified / Conflicting Evidence from the evidence rows. Evidence that contradicts always wins attention:
    a company with both supporting and contradicting evidence is Conflicting until a person resolves it."""
    sup = [e for e in evidence if e.get("stance") == "supports"]
    con = [e for e in evidence if e.get("stance") == "contradicts"]
    if con:
        return "Conflicting Evidence"
    if any(e.get("confidence") == "high" for e in sup):
        return "Verified"                    # a case study or testimonial that names the company
    if _distinct_sources([e for e in sup if e.get("confidence") == "medium"]) >= 2:
        return "Verified"                    # two independent medium sources agree
    return "Unverified"                      # one logo or mention is a claim worth checking, not yet a confirmed customer


def verification_confidence(evidence):
    sup = [e for e in evidence if e.get("stance") == "supports"]
    if any(e.get("confidence") == "high" for e in sup):
        return "high"
    return "medium" if _distinct_sources([e for e in sup if e.get("confidence") == "medium"]) >= 2 else ("low" if sup else "")


def assess_relationship(a):
    """Is it a customer, and is current use established? Two separate questions.
      documented relationship   a case study or named testimonial, or two independent medium sources, says they use or used Common Room
      current use established   a DATED source (publication date or a date its text states) shows use within the last 18 months
    A case study or testimonial documents a relationship; it does not by itself show they use the product today. A logo, an undated page or a search
    snippet is not strong proof. Contradicting evidence makes it Conflicting until a person resolves it."""
    evidence, trecs = a["evidence"], a.get("tenure_records", [])
    sup = [e for e in evidence if e.get("stance") == "supports"]
    con = [e for e in evidence if e.get("stance") == "contradicts"]
    documented = any(e.get("confidence") == "high" for e in sup) or _distinct_sources([e for e in sup if e.get("confidence") == "medium"]) >= 2
    dates = []
    for e in sup:
        if parse_ym(e.get("usage_date")):
            dates.append((parse_ym(e["usage_date"]), e["url"], "evidence"))
    for t in trecs:
        if tenure.usable(t):
            d = parse_ym(t["adoption_date"] or t["usage_date"])
            if d:
                dates.append((d, t["source_url"], "tenure"))
    last = max(dates, key=lambda t: t[0][0] * 12 + t[0][1]) if dates else None
    last_txt = f"{last[0][0]}-{last[0][1]:02d}" if last else ""
    current = bool(last) and months_ago(last_txt) is not None and months_ago(last_txt) <= CURRENT_MONTHS
    independent = [e for e in sup if not vendor_hosted(e["url"])] or [t for t in trecs if tenure.usable(t) and not vendor_hosted(t["source_url"])]
    if con:
        status, why = CONFLICT, "Some evidence says this is a customer and some says it is not or no longer. A person needs to resolve it."
    elif documented and current:
        status, why = CURRENT, f"Relationship documented and use confirmed by a dated source ({last_txt}, within {CURRENT_MONTHS} months)."
    elif documented:
        status = HISTORICAL
        why = ("Relationship documented by a case study, testimonial or two sources, but current use is NOT established: " +
               (f"the latest dated evidence of use is {last_txt}." if last else "no source with a usable date shows when they used it."))
    else:
        status = UNVERIFIED
        if a.get("looks_like_person"):
            why = "The name looks like a person (probably a quoted user on Common Room's customer page), not a company. Identify the company first."
        elif sup:
            why = "Only a weak claim so far (for example a logo on Common Room's page). It needs a case study, a named testimonial, or a second independent source."
        else:
            why = "No supporting public evidence is stored yet."
    return {"status": status, "documented": documented, "current": current, "last_confirmed_usage": last_txt, "independent": bool(independent),
            "confidence": verification_confidence(evidence), "reason": why, "vendor_only": bool(sup) and not [e for e in sup if not vendor_hosted(e["url"])]}


# ---------------------------------------------------------------- loading
def _group(rows, key="account_key"):
    out = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


def current_facts(facts):
    """The live (not superseded) value per field. When two live rows exist for one field the newest wins."""
    live = {}
    for f in sorted((f for f in facts if not f.get("superseded")), key=lambda f: f["created_at"]):
        live[f["field"]] = f
    return live


def completeness(live):
    known = [k for k in CORE if k in live and (live[k].get("value") or "").strip() and live[k]["value"].strip().lower() != "unknown"]
    return len(known), len(CORE), [k for k in CORE if k not in known]


def load_all(db):
    """Every account with its evidence, facts, signals, tenure and contacts attached, and the derived status, completeness, readiness and priority."""
    init(db)
    accounts = db.rows("SELECT * FROM ra_accounts")
    ev = _group(db.rows("SELECT * FROM ra_verification ORDER BY created_at"))
    facts = _group(db.rows("SELECT * FROM ra_facts ORDER BY created_at"))
    sigs = _group(db.rows("SELECT * FROM ra_signals ORDER BY created_at"))
    ten = _group(db.rows("SELECT * FROM ra_tenure ORDER BY created_at"))
    cov = _group(db.rows("SELECT * FROM ra_coverage ORDER BY searched_at"))
    cons = _group(db.rows("SELECT * FROM ra_contacts ORDER BY created_at"))
    ucs = usecases.load(db)
    ucn = usecases.load_notes(db)
    ints = intros.load(db)
    out = []
    for a in accounts:
        a = dict(a)
        a["evidence"] = ev.get(a["key"], [])
        a["facts_all"] = facts.get(a["key"], [])
        a["live"] = current_facts(a["facts_all"])
        a["signals"] = sigs.get(a["key"], [])
        a["tenure_records"] = ten.get(a["key"], [])
        a["coverage_rows"] = cov.get(a["key"], [])
        a["intros"] = ints.get(a["key"], [])
        a["usecases"] = ucs.get(a["key"], [])
        a["uc_notes"] = ucn.get(a["key"], [])
        a["contacts"] = [contacts.decorate(dict(c, company=a["name"])) for c in cons.get(a["key"], [])]
        derive(a)
        out.append(a)
    return out


def derive(a):
    a["tenure"] = tenure.summarise(a["tenure_records"])
    rel = assess_relationship(a)
    a["rel"] = rel
    a["status"], a["status_confidence"], a["status_reason"] = rel["status"], rel["confidence"], rel["reason"]
    a["confirmed"] = rel["status"] in (CURRENT, HISTORICAL)
    a["known"], a["of"], a["missing_fields"] = completeness(a["live"])
    a["enriched"] = a["known"] >= ENRICH_MIN
    a["coverage"] = health.coverage_summary(a.get("coverage_rows", []))
    a["legacy_flag"] = a.get("health_researched") == "1"   # set by an agent's claim, not by recorded coverage: shown, never trusted
    a["health_done"] = a["coverage"]["complete"] or a.get("health_researched") == "manual"
    a["product_health"] = health.product_health(a["signals"])
    a["switching"] = health.switching_readiness(a["signals"], a["tenure"])
    a["relevant_contacts"] = [c for c in a["contacts"] if contacts.relevant(c) and c["stage"] != "disqualified"]
    a["mops_contacts"] = [c for c in a["relevant_contacts"] if c["role"]["priority"] == 1]
    a["growth_contacts"] = [c for c in a["relevant_contacts"] if c["role"]["priority"] == 2]
    a["readiness"] = readiness(a)
    a["priority"] = prioritise(a)
    a["score"], a["confidence"] = a["priority"]["score"], a["priority"]["confidence"]
    a["outreach_stage"] = company_stage(a)
    a["interview_readiness"] = ("Ready: marketing operations and growth contacts identified" if a["mops_contacts"] and a["growth_contacts"] else
                                "Ready: a marketing operations contact identified" if a["mops_contacts"] else "Ready: a growth or demand-generation contact identified" if a["growth_contacts"] else
                                "Partly: a target-role contact with evidence of involvement" if a["relevant_contacts"] else "Contact discovery needed")
    a["readiness_rank"] = (2 if a["mops_contacts"] else 0) + (2 if a["growth_contacts"] else 0) + (1 if a["relevant_contacts"] else 0)
    a["category"] = a["priority"]["category"]
    a["questions"] = research_questions(a)
    a["size"] = headcount_number(a["live"].get("employee_count", {}).get("value"))
    a["industry"] = (a["live"].get("industry") or {}).get("value") or ""
    a["geo"] = (a["live"].get("headquarters") or {}).get("value") or ""
    return a


def readiness(a):
    """Primary research opens when the relationship with Common Room is documented, we understand the business well enough, and there is something to
    validate. Relevant people are needed for outreach, but not to start: a plan to find them is enough. Unknown tenure, health or switching evidence is shown
    as unknown, never treated as a failure."""
    checks = [("Relationship with Common Room documented", a["confirmed"], f"status is {a['status']}"),
              ("Basic understanding of the business", a["known"] >= ENRICH_MIN, f"{a['known']} of {a['of']} core profile fields known (needs {ENRICH_MIN})")]
    qualified = all(ok for _, ok, _ in checks)
    people = bool(a["relevant_contacts"])
    plan = "Contact search needed: no marketing operations or growth person identified yet" if not people else ""
    missing = [f"{n}: {why}" for n, ok, why in checks if not ok]
    return {"ready": qualified and people, "qualified": qualified, "missing": missing, "plan": plan, "checks": [(n, ok) for n, ok, _ in checks] + [("Relevant people identified (or a plan to find them)", True)]}


def research_questions(a):
    """What we should validate in interviews, from what is and is not known about this company. Always at least one."""
    q = []
    t, sw = a["tenure"], a["switching"]
    if t["bucket"] == "Unknown":
        q.append("How long have you used Common Room, and what did you use before it?")
    elif t["bucket"] == "Above 2 years":
        q.append("Has the way you use Common Room changed since you adopted it? Is it still meeting your needs after this long?")
    elif t["bucket"] == "Below 1.5 years":
        q.append("How was the rollout, and how hard would it be to change tools this soon after adopting it?")
    for s in a["signals"]:
        if s.get("validate_question"):
            q.append(s["validate_question"])
    if sw["category"] == "No evidence yet":
        q.append("What works well and what frustrates you about Common Room day to day (data quality, integrations, reporting, ROI)?")
    if any(s["signal_type"] == "org_change" for s in a["signals"]):
        q.append("Have recent changes at the company (team or tooling changes, mergers) affected plans for Common Room?")
    q.append("How do you measure the return on Common Room, and who decides whether to renew?")
    seen, out = set(), []
    for x in q:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out[:6]


def headcount_number(text):
    """Best-effort employee count from text like '10,000+ employees' or '201-500'. None when it cannot be read."""
    nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text or "") if n.replace(",", "").isdigit()]
    return max(nums) if nums else None


# ---------------------------------------------------------------- tenure and priority (research hypotheses, never conclusions)
GAP_TYPES = ("product_gap", "missing_feature", "integration", "usability", "data_quality", "reporting")
SWITCH_TYPES_SCORED = ("explicit_dissatisfaction", "cost_roi", "roi_pricing", "evaluating_alternatives", "tooling_change")
RANK_WEIGHTS = [("fit", "ICP and company fit", 15), ("ecosystem", "Developer ecosystem and use-case relevance", 15), ("usage", "Evidence of Common Room usage", 20),
                ("gaps", "Product gaps Reo.dev could address", 15), ("switching", "Switching or alternative evaluation", 15), ("learning", "Value of learning from this company", 10)]
RANK_TOTAL = sum(w for _, _, w in RANK_WEIGHTS)


def prioritise(a):
    """The secondary-research ranking. Six separate dimensions, each with its own weight, evidence and confidence; nothing is hidden inside one number.
    A dimension with no evidence is UNKNOWN: it counts as a neutral 50% (labelled 'assumed') so that missing information neither raises nor lowers a company, and it
    is listed separately. Confidence is the share of the weight that rests on evidence. Outreach progress and the number of contacts play no part in the score.
    Interview readiness (are there relevant people to talk to?) is shown beside it, never inside it. Weights and thresholds are initial research settings."""
    live, rel, sw, t = a["live"], a["rel"], a["switching"], a["tenure"]
    sigs = a["signals"]
    dims = []

    def put(key, strength, why, source="", note=""):
        label, w = next((l, w) for k, l, w in RANK_WEIGHTS if k == key)
        known = strength is not None
        s_eff = strength if known else 0.5
        dims.append({"key": key, "title": label, "weight": w, "known": known, "strength": round(s_eff, 2), "points": round(w * s_eff, 1), "assumed": not known,
                     "why": why, "source": source, "note": note})

    # fit
    size = headcount_number((live.get("employee_count") or {}).get("value"))
    stage = ((live.get("company_stage") or {}).get("value") or "")
    if size or stage:
        s_ = (1.0 if size >= 1000 else 0.85 if size >= 200 else 0.6 if size >= 50 else 0.3) if size else (0.9 if re.search(r"enterprise|public", stage, re.I) else 0.8 if re.search(r"growth", stage, re.I) else 0.5)
        put("fit", s_, f"Size: {(live.get('employee_count') or {}).get('value') or 'unknown'}. Stage: {stage or 'unknown'}. Industry: {(live.get('industry') or {}).get('value') or 'unknown'}.",
            (live.get("employee_count") or live.get("company_stage") or {}).get("source_url", ""))
    else:
        put("fit", None, "Size and stage are not known yet.")
    # developer ecosystem and use cases
    dev = (live.get("developer_ecosystem") or {}).get("value") or ""
    devsig = [f for f in a["facts_all"] if f["field"] == "devrel_signal" and not f.get("superseded")]
    if dev or devsig:
        low = dev.lower()
        s_ = (0.2 if "sells to developers: no" in low else 0.5 if "sells to developers: yes" in low else 0.3) + (0.2 if "open source: yes" in low else 0) + (0.2 if devsig else 0) + (0.1 if live.get("likely_use_cases") else 0)
        put("ecosystem", min(1.0, s_), (dev or "") + (f" {len(devsig)} public developer-audience signals." if devsig else ""), (live.get("developer_ecosystem") or {}).get("source_url", "") or (devsig[0]["source_url"] if devsig else ""))
    else:
        put("ecosystem", None, "No developer-audience evidence stored yet.")
    # usage
    base = 1.0 if rel["status"] == CURRENT else (0.6 if rel["status"] == HISTORICAL else None)
    if base is None:
        put("usage", None, "Not a confirmed customer.")
    else:
        s_ = min(1.0, base + (0.15 if rel["independent"] else 0) + (0.1 if t["dated"] else 0))
        put("usage", s_, f"{rel['status']}. " + ("Current use is dated" + (f" ({rel['last_confirmed_usage']})" if rel["last_confirmed_usage"] else "") + "." if rel["current"] else "Current use is not established.") +
            (" A source Common Room does not own supports it." if rel["independent"] else " All evidence is published by Common Room."), next((e["url"] for e in a["evidence"] if e["stance"] == "supports"), ""))
    # product gaps: only independent signals that are about Common Room itself
    gap = [s for s in sigs if s.get("signal_type") in GAP_TYPES and s.get("polarity") == "negative" and health.counts(s)]
    if gap:
        put("gaps", min(1.0, max(health.strength(s) for s in gap)), "; ".join(g["summary"][:90] for g in gap[:2]), gap[0]["source_url"])
    else:
        put("gaps", None, "No independent product gap about Common Room recorded for this company. Product-level findings are on the Health page.")
    # switching
    sw_hits = [s for s in sigs if s.get("signal_type") in SWITCH_TYPES_SCORED and s.get("polarity") == "negative" and health.counts(s)]
    org = [s for s in sigs if s.get("signal_type") == "org_change" and not s.get("vendor_hosted")]
    if sw_hits:
        put("switching", min(1.0, max(health.strength(s) for s in sw_hits)), "; ".join(g["summary"][:90] for g in sw_hits[:2]), sw_hits[0]["source_url"])
    elif org:
        put("switching", 0.3, f"Hypothesis only: {org[0]['summary'][:110]}", org[0]["source_url"], "Organisational change about the company, not evidence about Common Room.")
    else:
        put("switching", None, "No switching or alternative-evaluation evidence yet. That is not a sign of satisfaction.")
    # value of learning
    involved = [c for c in a["contacts"] if contacts.involved(c)]
    factors = [("a documented workflow", any(e["evidence_type"] == "case_study" for e in a["evidence"])), ("a named person with evidenced involvement", bool(involved)),
               ("marketing operations or growth hiring evidence", any(s["signal_type"] == "hiring" for s in sigs)), ("a team large enough to have specialists", (size or 0) >= 200)]
    yes = [n for n, ok in factors if ok]
    put("learning", (len(yes) / 4) if yes else None, ("Present: " + ", ".join(yes) + ".") if yes else "No evidence yet of how they use it or who could explain it.")

    known_w = sum(d["weight"] for d in dims if d["known"])
    score = round(100 * sum(d["points"] for d in dims) / RANK_TOTAL)
    confidence = round(100 * known_w / RANK_TOTAL)
    unknown = [d["title"] for d in dims if not d["known"]]
    strong = [s for s in sw_hits if s["signal_type"] != "tooling_change" or health.strength(s) >= 0.33]
    if not a["confirmed"]:
        cat, why = INSUFF, "The relationship with Common Room is not documented, so the company is not ranked."
    elif strong:
        cat, why = STRONG, "Independent evidence about Common Room: " + ", ".join(sorted({health.ALL_TYPES.get(s["signal_type"], s["signal_type"]).lower() for s in strong})) + "."
    elif gap:
        cat, why = GAP, "Independent evidence of a product gap or limitation Reo.dev could address."
    elif score >= HIGH_SCORE and confidence >= MIN_CONFIDENCE:
        cat, why = HIGH, f"Score {score} with {confidence}% of the weight resting on evidence."
    elif score >= USEFUL_SCORE and confidence >= 20:
        cat, why = USEFUL, f"Worth interviewing for how they use the tool (score {score}, confidence {confidence}%). No documented dissatisfaction, which is not a reason to skip them."
    else:
        cat, why = INSUFF, f"Too little known to judge (score {score}, confidence {confidence}%)."
    return {"category": cat, "why": why, "dims": dims, "lines": [], "score": score, "confidence": confidence, "unknown": unknown,
            "assumption": "Unknown dimensions count as a neutral 50% so missing evidence neither raises nor lowers the score."}


def company_stage(a):
    """Where outreach has got to for a company: the furthest stage reached by any of its target contacts. It never feeds the research ranking."""
    if not a["readiness"]["qualified"]:
        return "research"
    live = [c for c in a["contacts"] if contacts.relevant(c) and c["stage"] in contacts.PROGRESS]
    if not live:
        return "contact_discovery"
    return max((c["stage"] for c in live), key=contacts.PROGRESS.index)


# ---------------------------------------------------------------- roles for primary research
def target_role(title):
    """(class, reason) for a job title, from the role priorities in contacts.classify_role. class: target, possible, avoid, other or unknown."""
    r = contacts.classify_role(title)
    p = r["priority"]
    if not (title or "").strip():
        return "unknown", "No job title on file"
    if p in (1, 2):
        return ("possible", r["note"]) if r["seniority"] == "Senior leader" else ("target", "Marketing operations or growth role close to the tool")
    if p == 3:
        return "possible", r["note"]
    if p == 0:
        return "avoid", r["note"]
    return "other", r["note"]


STAGE_OF_LEAD = {"not contacted": "contact_qualification", "queued": "ready", "contacted": "sent", "replied": "replied", "interview booked": "scheduled",
                 "interview done": "completed", "not interested": "disqualified", "no reply": "disqualified"}


def seed_contacts(db, leads):
    """Link the people already on the outreach board to their company's research profile (the board is untouched). Existing outreach history is kept:
    a person already emailed starts at Outreach Sent. Involvement starts Unknown; nobody is called a user without evidence."""
    init(db)
    by_domain = {}
    for r in db.rows("SELECT key, domain FROM ra_accounts WHERE domain <> ''"):
        by_domain[r["domain"]] = r["key"]
    n = 0
    for l in leads:
        key = by_domain.get(l.get("domain"))
        if not key or l.get("archived") or not l.get("contact_name"):
            continue
        if db.rows("SELECT id FROM ra_contacts WHERE lead_key = ?", [l["key"]]):
            continue
        try:
            contacts.add_contact(db, key, l["contact_name"], l.get("contact_title") or "", linkedin=l.get("linkedin") or "", email=l.get("email") or "",
                                 email_source="the outreach board (found by the contact provider)" if l.get("email") else "", stage=STAGE_OF_LEAD.get(l.get("contact_status"), "contact_qualification"),
                                 lead_key=l["key"], origin="outreach board")
            n += 1
        except ValueError:
            continue
    return n


# ---------------------------------------------------------------- the scraper feeds these tables (backfill, rerun and update are the same function)
def retrieved_date():
    p = pio.DATA_DIR / "accounts.csv"
    return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).date().isoformat() if p.exists() else ""


def looks_like_person(name):
    """Two or three capitalised words with no company-style word, e.g. 'Khaled AlSaleh'. Only used when the scrape found no website."""
    words = (name or "").replace("’", "'").split()
    if not 2 <= len(words) <= 3 or any(w.lower() in ("ai", "labs", "inc", "technologies", "software", "cloud", "systems", "data", "security", "io") for w in words):
        return False
    return all(re.fullmatch(r"[A-Z][a-zA-Z'\-]+", w) for w in words)


def _ensure_columns(db):
    for col in ("first_seen_at", "last_scraped_at", "last_verified_at"):
        if db.pg:
            db.execute(f"ALTER TABLE ra_accounts ADD COLUMN IF NOT EXISTS {col} TEXT")
        elif col not in [r["name"] for r in db.rows("PRAGMA table_info(ra_accounts)")]:
            db.execute(f"ALTER TABLE ra_accounts ADD COLUMN {col} TEXT")


def _evidence_exists(db, key, url):
    return bool(db.rows("SELECT id FROM ra_verification WHERE account_key = ? AND url = ?", [key, url]))


def sync_accounts(db, rows, scraped_at=None, origin="scraper"):
    """Feed the scraped accounts (the rows of data/accounts.csv) into the research tables. Safe to run again and again:
      new company      -> added, with its evidence and the profile facts the pipeline found
      known company    -> the last-scraped date moves forward; a website that was missing is filled in; evidence not seen before is added
      never            -> deletes anything, adds a duplicate, or overwrites something a person typed
    A person's name on the customer page is stored but not treated as evidence that a company is a customer."""
    init(db)
    _ensure_columns(db)
    day = scraped_at or retrieved_date() or now()[:10]
    existing = {r["key"]: r for r in db.rows("SELECT * FROM ra_accounts")}
    by_stem = {}
    for r in existing.values():
        by_stem.setdefault(re.sub(r"[^a-z0-9]", "", (r["name"] or "").lower().split(".")[0]), r["key"])
    counts = {"new": 0, "updated": 0, "evidence_added": 0, "facts_added": 0}
    for row in rows:
        name, domain = (row.get("name") or "").strip(), (row.get("domain") or "").strip().lower()
        if not name:
            continue
        key = slug(domain or name)
        if key not in existing and not domain:  # a name-only row for a company we already hold under its website
            key = by_stem.get(re.sub(r"[^a-z0-9]", "", name.lower().split(".")[0]), key)
        person = 1 if (not domain and looks_like_person(name)) else 0
        scraped = row.get("last_scraped") or day
        if key not in existing:
            db.execute("INSERT INTO ra_accounts (key, name, domain, domain_status, origin_status, origin_evidence, source_url, retrieved_at, looks_like_person, "
                       "health_researched, notes, created_at, first_seen_at, last_scraped_at, last_verified_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       [key, name, domain, row.get("status"), row.get("how_identified"), row.get("evidence"), row.get("source_url"), scraped, person, "", "", now(),
                        row.get("first_seen") or scraped, scraped, ""])
            existing[key] = {"key": key, "name": name, "domain": domain}
            counts["new"] += 1
        else:
            cur = existing[key]
            fill_domain = domain and not cur.get("domain")
            db.execute("UPDATE ra_accounts SET last_scraped_at = ?, domain = CASE WHEN ? = 1 THEN ? ELSE domain END, "
                       "domain_status = CASE WHEN ? = 1 THEN ? ELSE domain_status END WHERE key = ?",
                       [scraped, 1 if fill_domain else 0, domain, 1 if fill_domain else 0, row.get("status"), key])
            if not cur.get("first_seen_at"):
                db.execute("UPDATE ra_accounts SET first_seen_at = ? WHERE key = ?", [row.get("first_seen") or scraped, key])
            counts["updated"] += 1
        url = row.get("source_url") or ""
        if url and not person:  # a person's name is not evidence that a company is a customer
            case_study = bool(re.search(r"commonroom\.io/(customers|case-studies?)/[^/]+", url))
            if not _evidence_exists(db, key, url):
                db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at, published_at, retrieved_at, usage_date) "
                           "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           [new_id(), key, url, "case_study" if case_study else "customer_page_logo", scraped, "high" if case_study else "medium", "supports",
                            (row.get("evidence") or "") + f". Retrieved {scraped}; the page's own publication date is not recorded.", origin, now(), "", scraped, ""])
                counts["evidence_added"] += 1
            db.execute("UPDATE ra_accounts SET last_verified_at = ? WHERE key = ?", [scraped, key])  # the page naming them was read again today
        if domain and not person:
            counts["evidence_added"] += _company_site_mentions(db, key, domain, scraped)
            counts["facts_added"] += sync_profile(db, key, domain, row.get("status"), scraped)
    return counts


def _company_site_mentions(db, key, domain, day):
    """A second, independent source: does the company's own site (already scraped by the pipeline) mention Common Room?"""
    if not pio.exists(domain, "step1_raw.json"):
        return 0
    n = 0
    for url, page in (pio.load_json(domain, "step1_raw.json").get("pages") or {}).items():
        text = page.get("text") or ""
        m = re.search(r".{0,80}\bcommon ?room\b.{0,80}", text, re.I)
        if m and not _evidence_exists(db, key, url):
            db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at, published_at, retrieved_at, usage_date) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       [new_id(), key, url, "company_site_mention", day, "medium", "supports", "The company's own page says: " + m.group(0).strip(), "scraper", now(), "", day, ""])
            n += 1
    return n


def sync_profile(db, key, domain, domain_status, got):
    """Turn what the pipeline found on the company's own pages into profile facts. Run again after a fresh scrape: a changed value
    supersedes the old one (which stays in the history). A value a person typed is never replaced. Where the website itself was not
    confirmed, values are marked low confidence."""
    if not domain or not pio.exists(domain, "step2_extracted.json"):
        return 0
    ex = pio.load_json(domain, "step2_extracted.json")
    conf_site = "medium" if domain_status == "verified_public" else "low"
    site = "https://" + domain
    rows = [("website", domain, "fact" if domain_status == "verified_public" else "ai_interpretation", conf_site, site),
            ("core_product", ex.get("product_summary"), "ai_interpretation", conf_site, site),
            ("target_customers", "Developers" if ex.get("sells_to_developers") else ("Not primarily developers" if ex.get("sells_to_developers") is False else ""),
             "ai_interpretation", conf_site, site),
            ("likely_use_cases", ex.get("use_case_for_intent"), "hypothesis", "low", site),
            ("developer_ecosystem",
             f"Sells to developers: {'yes' if ex.get('sells_to_developers') else 'no'}; open source: {'yes' if ex.get('is_open_source') else 'no'}; "
             f"self-serve signup: {'yes' if ex.get('plg_signup') else 'no'}.", "ai_interpretation", conf_site, site)]
    quoted = {p["field"] for p in ex.get("profile_facts") or []}
    for p in ex.get("profile_facts") or []:  # a quote copied from the page and checked against it: a sourced fact
        rows.append((p["field"], p["value"], "fact", "medium", p.get("source_url") or site))
    if "employee_count" not in quoted and ex.get("headcount"):
        rows.append(("employee_count", ex["headcount"], "ai_interpretation", "low", site))
    if "industry" not in quoted and ex.get("company_type"):
        rows.append(("industry", ex["company_type"].replace("_", " "), "ai_interpretation", "low", site))
    live = current_facts(db.rows("SELECT * FROM ra_facts WHERE account_key = ?", [key]))
    n = 0
    for field, value, kind, conf, src in rows:
        value = (str(value).strip() if value else "")
        cur = live.get(field)
        if not value or (cur and (cur["value"] == value or cur["origin"] == "manual")):
            continue
        add_fact(db, key, field, value, src, got, conf, kind, "scraper:pipeline step2")
        n += 1
    existing_signals = {f["value"] for f in db.rows("SELECT value FROM ra_facts WHERE account_key = ? AND field = 'devrel_signal'", [key])}
    for s in ex.get("devrel_signals") or []:
        v = f"{s.get('signal')}: \"{s.get('evidence_quote')}\""
        if v not in existing_signals:
            db.execute("INSERT INTO ra_facts (id, account_key, field, value, source_url, source_date, confidence, kind, origin, created_at, superseded) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?,0)", [new_id(), key, "devrel_signal", v, s.get("source_url") or site, got, "medium", "fact", "scraper:pipeline step2", now()])
            n += 1
    return n


def backfill(db):
    """Load the saved data/accounts.csv into the research tables (the same upsert the scraper uses on every run)."""
    path = pio.DATA_DIR / "accounts.csv"
    if not path.exists():
        return {"new": 0}
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return sync_accounts(db, rows, retrieved_date(), origin="backfill:accounts.csv")


# ---------------------------------------------------------------- changes (everything is additive)
def add_fact(db, key, field, value, source_url="", source_date="", confidence="low", kind="fact", origin="manual"):
    """Store a value. A new value for the same field supersedes (never deletes) the old one."""
    if field not in FIELD_LABEL and field != "devrel_signal":
        raise ValueError("Unknown field")
    kind = kind if kind in KINDS else "fact"
    confidence = confidence if confidence in CONFIDENCE else "low"
    value = (value or "").strip()[:1500]
    if not value:
        raise ValueError("Enter a value (or leave the field as Unknown by not saving it).")
    source_url = (source_url or "").strip()[:500]
    if source_url and not source_url.lower().startswith(("http://", "https://")):
        raise ValueError("The source must be a web link starting with http:// or https://")
    if not source_url and kind == "fact":
        kind, confidence = "ai_interpretation", "low"   # a fact needs a source; without one it is only a team member's note
    db.execute("UPDATE ra_facts SET superseded = 1 WHERE account_key = ? AND field = ? AND field <> 'devrel_signal'", [key, field])
    db.execute("INSERT INTO ra_facts (id, account_key, field, value, source_url, source_date, confidence, kind, origin, created_at, superseded) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,0)", [new_id(), key, field, value, source_url, (source_date or "")[:20], confidence, kind, origin, now()])


def add_evidence(db, key, url, evidence_type, evidence_date, confidence, stance, note="", origin="manual", usage_date=None, retrieved_at=""):
    """Evidence that a company uses (or used) Common Room. evidence_date is the source's PUBLICATION date, not the day we read it (that is retrieved_at).
    usage_date is the date the source shows them using the product; it defaults to the publication date for a source that describes their use."""
    url = (url or "").strip()[:500]
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("Evidence needs a web link starting with http:// or https://")
    if stance not in ("supports", "contradicts"):
        raise ValueError("Choose whether the evidence supports or contradicts customer status")
    evidence_type = {"company_blog": "company_site_mention", "webinar_or_podcast": "press_or_blog", "conference_talk": "press_or_blog", "job_description": "job_post",
                     "linkedin_post": "company_site_mention"}.get(evidence_type, evidence_type)   # the tenure vocabulary, mapped
    etype = evidence_type if evidence_type in EVIDENCE_TYPES else "other"
    pub = "" if (evidence_date or "") in ("unknown",) else (evidence_date or "")[:20]
    use = usage_date if usage_date is not None else (pub if (pub and parse_ym(pub) and etype in DATED_USE_TYPES and stance == "supports") else "")
    db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at, published_at, retrieved_at, usage_date) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, url, etype, pub, confidence if confidence in CONFIDENCE else "low", stance, (note or "")[:500], origin, now(), pub, (retrieved_at or today())[:20], (use or "")[:20]])


def add_signal(db, key, category, summary, source_url, signal_date, interpretation="", confidence="low", direction="neutral", origin="manual", **new):
    """Add a customer-health signal. The older call shape (category + direction) is mapped onto the current model: product health vs switching,
    positive / negative / neutral, direct evidence vs inference. A tenure signal is no longer a start date: tenure has its own evidence records."""
    stype = category if category in health.ALL_TYPES else {"strategy": "org_change", "announcement": "org_change", "other": "context", "tenure": "context"}.get(category, "context")
    polarity = new.get("polarity") or {"toward_switching": "negative", "against_switching": "positive"}.get(direction, "neutral")
    health.add_signal(db, key, stype, summary, source_url, signal_date, polarity, new.get("basis", "inference"), confidence, new.get("relevance", ""), interpretation,
                      new.get("retrieved_at", ""), origin, new.get("about", ""), new.get("workflow", ""), new.get("validate_question", ""))


def set_health_researched(db, key, done):
    db.execute("UPDATE ra_accounts SET health_researched = ? WHERE key = ?", ["manual" if done else "", key])   # set by a person; recorded coverage also counts


def add_compare(db, dimension, common_room, reodev, cr_source, reo_source, confidence, kind, origin="manual"):
    for u in (cr_source, reo_source):
        if (u or "").strip() and not u.strip().lower().startswith(("http://", "https://")):
            raise ValueError("Sources must be web links")
    if not (dimension or "").strip():
        raise ValueError("Name the dimension being compared")
    db.execute("UPDATE ra_compare SET superseded = 1 WHERE dimension = ?", [dimension.strip()])
    db.execute("INSERT INTO ra_compare (id, dimension, common_room, reodev, cr_source, reo_source, confidence, kind, origin, created_at, superseded) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,0)", [new_id(), dimension.strip()[:120], (common_room or "").strip()[:1500] or "Unknown", (reodev or "").strip()[:1500] or "Unknown",
                                                    (cr_source or "").strip()[:500], (reo_source or "").strip()[:500],
                                                    confidence if confidence in CONFIDENCE else "low", kind if kind in KINDS else "fact", origin, now()])


# ---------------------------------------------------------------- views of the whole set
def funnel(accounts):
    conf = [a for a in accounts if a["confirmed"]]
    return [("Imported from the scraped list", len(accounts)),
            ("Confirmed current customers", sum(1 for a in accounts if a["status"] == CURRENT)),
            ("Confirmed historical (current use not established)", sum(1 for a in accounts if a["status"] == HISTORICAL)),
            ("Profile understood (5+ core fields)", sum(1 for a in conf if a["enriched"])),
            ("Dated tenure evidence", sum(1 for a in conf if a["tenure"]["dated"])),
            ("All research angles searched", sum(1 for a in conf if a["coverage"]["complete"])),
            ("Research qualified", sum(1 for a in accounts if a["readiness"]["qualified"])),
            ("With relevant contacts", sum(1 for a in accounts if a["readiness"]["ready"]))]


def csv_rows(accounts):
    for a in accounts:
        t, sw, ph, rel = a["tenure"], a["switching"], a["product_health"], a["rel"]
        dims = {d["key"]: ("unknown" if d["assumed"] else f"{round(d['strength'] * 100)}%") for d in a["priority"]["dims"]}
        row = {"company": a["name"], "website": a["domain"], "status": a["status"], "status_confidence": a["status_confidence"], "status_reason": a["status_reason"],
               "relationship_documented": "yes" if rel["documented"] else "no", "current_use_established": "yes" if rel["current"] else "no",
               "last_confirmed_usage": rel["last_confirmed_usage"] or "Unknown", "independently_corroborated": "yes" if rel["independent"] else "no",
               "verification_source": next((e["url"] for e in a["evidence"] if e["stance"] == "supports"), ""),
               "evidence_retrieved": a["retrieved_at"], "first_seen": a.get("first_seen_at"), "last_scraped": a.get("last_scraped_at"), "last_verified": a.get("last_verified_at"),
               "category": a["category"], "category_reason": a["priority"]["why"], "research_score": a["score"], "research_confidence_pct": a["confidence"],
               "unknown_dimensions": "; ".join(a["priority"]["unknown"]), "rank_fit": dims["fit"], "rank_ecosystem": dims["ecosystem"], "rank_usage": dims["usage"],
               "rank_gaps": dims["gaps"], "rank_switching": dims["switching"], "rank_learning": dims["learning"], "outreach_stage": a["outreach_stage"],
               "interview_readiness": a["interview_readiness"],
               "profile_fields_known": f"{a['known']}/{a['of']}", "research_angles_searched": f"{a['coverage']['searched']}/{a['coverage']['of']}",
               "tenure_classification": t["classification"], "tenure_explicit_adoption": t["explicit_adoption"] or "Unknown", "tenure_earliest_usage": t["earliest_usage"] or "Unknown",
               "tenure_latest_usage": t["latest_usage"] or "Unknown", "tenure_min_known_years": t["min_known_years"] if t["min_known_years"] is not None else "Unknown",
               "tenure_estimate": t["estimate"] or "Unknown", "tenure_category": t["bucket"], "tenure_confidence": t["confidence"], "tenure_source": t["source_url"],
               "product_experience": ph["label"], "switching_evidence": sw["category"], "signals": len(a["signals"]),
               "contacts": len(a["contacts"]), "relevant_contacts": len(a["relevant_contacts"]),
               "research_qualified": "yes" if a["readiness"]["qualified"] else "no", "ready_for_primary_research": "yes" if a["readiness"]["ready"] else "no",
               "questions_to_validate": " | ".join(a["questions"])}
        for k, label, _ in FIELDS:
            f = a["live"].get(k)
            row[label] = f["value"] if f else "Unknown"
            row[label + " (source)"] = f["source_url"] if f else ""
            row[label + " (confidence/kind)"] = f"{f['confidence']} / {KIND_LABEL[f['kind']]}" if f else ""
        yield row


def csv_columns():
    cols = ["company", "website", "status", "status_confidence", "status_reason", "relationship_documented", "current_use_established", "last_confirmed_usage",
            "independently_corroborated", "verification_source", "evidence_retrieved", "first_seen", "last_scraped", "last_verified", "category", "category_reason",
            "research_score", "research_confidence_pct", "unknown_dimensions", "rank_fit", "rank_ecosystem", "rank_usage", "rank_gaps", "rank_switching", "rank_learning",
            "outreach_stage", "interview_readiness", "profile_fields_known", "research_angles_searched", "tenure_classification", "tenure_explicit_adoption",
            "tenure_earliest_usage", "tenure_latest_usage", "tenure_min_known_years", "tenure_estimate", "tenure_category", "tenure_confidence", "tenure_source",
            "product_experience", "switching_evidence", "signals", "contacts", "relevant_contacts", "research_qualified", "ready_for_primary_research", "questions_to_validate"]
    for _, label, _ in FIELDS:
        cols += [label, label + " (source)", label + " (confidence/kind)"]
    return cols


def import_research(db, payload, origin="agent"):
    """Load researched facts, evidence, signals and comparison rows from a JSON file. Every item must carry its own source link: an item
    without one is rejected, so nothing unsourced can enter through an import. Returns counts and the list of rejected items."""
    init(db)
    done, rejected = {"facts": 0, "evidence": 0, "signals": 0, "compare": 0, "health": 0}, []
    keys = {r["key"] for r in db.rows("SELECT key FROM ra_accounts")}
    for it in payload.get("evidence", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            add_evidence(db, it["account_key"], it.get("url"), it.get("evidence_type"), it.get("evidence_date") or it.get("published"), it.get("confidence"), it.get("stance"), it.get("note", ""), origin,
                         it.get("usage_date"), it.get("retrieved_at", ""))
            done["evidence"] += 1
        except (ValueError, KeyError) as e:
            rejected.append(("evidence", str(it)[:120], str(e)))
    for it in payload.get("facts", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            if not (it.get("source_url") or "").strip():
                raise ValueError("no source link")
            if it.get("field") == "cr_started":
                raise ValueError("start dates go in tenure records (adoption date or usage-by date), not profile facts")
            add_fact(db, it["account_key"], it["field"], it.get("value"), it.get("source_url"), it.get("source_date", ""), it.get("confidence", "low"), it.get("kind", "fact"), origin)
            done["facts"] += 1
        except (ValueError, KeyError) as e:
            rejected.append(("fact", str(it)[:120], str(e)))
    for it in payload.get("signals", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            if it.get("signal_type"):   # the current shape
                health.add_signal(db, it["account_key"], it["signal_type"], it.get("summary"), it.get("source_url"), it.get("published", ""), it.get("polarity", "neutral"),
                                  it.get("basis", "inference"), it.get("confidence", "low"), it.get("relevance", ""), it.get("interpretation", ""), it.get("retrieved_at", ""), origin,
                                  it.get("about", ""), it.get("workflow", ""), it.get("validate_question", ""))
            else:
                add_signal(db, it["account_key"], it.get("category"), it.get("summary"), it.get("source_url"), it.get("signal_date", ""), it.get("interpretation", ""),
                           it.get("confidence", "low"), it.get("direction", "neutral"), origin)
            done["signals"] += 1
        except (ValueError, KeyError) as e:
            rejected.append(("signal", str(it)[:120], str(e)))
    for it in payload.get("tenure", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            tenure.add(db, it["account_key"], it.get("classification"), it.get("source_url"), it.get("adoption_date", ""), it.get("usage_date", ""), it.get("source_published", ""),
                       it.get("stated_duration_months"), it.get("evidence_type", "other"), it.get("quote", ""), it.get("confidence", "low"), it.get("retrieved_at", ""), origin)
            done["tenure"] = done.get("tenure", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("tenure", str(it)[:120], str(e)))
    for it in payload.get("contacts", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            contacts.add_contact(db, it["account_key"], it.get("name"), it.get("title"), it.get("linkedin", ""), it.get("email", ""), it.get("email_source", ""),
                                 it.get("employment_verification", ""), it.get("involvement", "unknown"), it.get("involvement_evidence", ""), it.get("evidence_url", ""),
                                 it.get("workflows", ""), it.get("interview_relevance", ""), origin=origin)
            done["contacts"] = done.get("contacts", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("contact", str(it)[:120], str(e)))
    for it in payload.get("compare", []):
        try:
            add_compare(db, it.get("dimension"), it.get("common_room"), it.get("reodev"), it.get("cr_source"), it.get("reo_source"), it.get("confidence", "low"), it.get("kind", "fact"), origin)
            done["compare"] += 1
        except ValueError as e:
            rejected.append(("compare", str(it)[:120], str(e)))
    for it in payload.get("usage", []):   # dated usage evidence: stored as verification evidence AND as tenure evidence, each under its own rules
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            _import_usage(db, it, origin)
            done["usage"] = done.get("usage", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("usage", str(it)[:120], str(e)))
    for it in payload.get("stopped", []):
        try:
            add_evidence(db, it["account_key"], it.get("source_url"), "press_or_blog", it.get("published", ""), "medium", "contradicts", (it.get("quote") or "")[:300], origin)
            done["stopped"] = done.get("stopped", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("stopped", str(it)[:120], str(e)))
    for it in payload.get("coverage", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            health.log_coverage(db, it["account_key"], it.get("dimension"), it.get("outcome"), it.get("sources", ""), it.get("note", ""), origin)
            done["coverage"] = done.get("coverage", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("coverage", str(it)[:120], str(e)))
    for it in payload.get("themes", []):
        try:
            health.add_theme(db, it.get("area"), it.get("theme"), it.get("polarity", "neutral"), it.get("summary"), it.get("source_url"), it.get("source_type", "review_site"),
                             it.get("published", ""), it.get("confidence", "low"), it.get("basis", "inference"), it.get("workflow", ""), it.get("relevance", ""),
                             it.get("validate_question", ""), it.get("evidence_count", 1), it.get("retrieved_at", ""), origin)
            done["themes"] = done.get("themes", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("theme", str(it)[:120], str(e)))
    for it in payload.get("usecases", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            usecases.add(db, it["account_key"], it.get("use_case"), it.get("source_url"), it.get("status"), it.get("team", ""), it.get("team_basis", ""), it.get("team_evidence", ""),
                         it.get("workflow", ""), it.get("owner_titles", ""), it.get("source_type", "other"), it.get("published", ""), it.get("quote", ""), it.get("independent"),
                         it.get("confidence", "low"), it.get("retrieved_at", ""), it.get("validate_question", ""), origin)
            done["usecases"] = done.get("usecases", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("usecase", str(it)[:120], str(e)))
    for it in payload.get("people", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            band = it.get("seniority_band") or usecases.band(it.get("title"))
            contacts.add_contact(db, it["account_key"], it.get("name"), it.get("title"), it.get("linkedin", ""), it.get("email", ""), it.get("email_source", ""),
                                 it.get("employment_verification", ""), it.get("involvement", "unknown"), it.get("involvement_evidence", ""), it.get("evidence_url", ""),
                                 it.get("workflows", ""), it.get("interview_relevance", ""), department=it.get("team", ""), origin=origin,
                                 team=it.get("team", ""), seniority_band=band, why_this_person=it.get("why_this_person", ""),
                                 location=it.get("location_stated", ""), location_source=it.get("location_source_url", ""))
            done["people"] = done.get("people", 0) + 1
        except ValueError as e:
            if "already on this company" in str(e) and contacts.tag_team(db, it["account_key"], it.get("name"), it.get("team", ""), it.get("seniority_band") or usecases.band(it.get("title")),
                                                                      it.get("why_this_person", ""), it.get("workflows", ""), it.get("involvement", ""),
                                                                      it.get("involvement_evidence", ""), it.get("evidence_url", ""),
                                                                      it.get("location_stated", ""), it.get("location_source_url", "")):
                done["people_tagged"] = done.get("people_tagged", 0) + 1
            else:
                rejected.append(("person", str(it)[:120], str(e)))
        except KeyError as e:
            rejected.append(("person", str(it)[:120], str(e)))
    for it in payload.get("affiliations", []) + [dict(x, kind="other_path", affiliation="", detail=x.get("path", "")) for x in payload.get("other_paths", [])]:
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            intros.add(db, it["account_key"], it.get("person"), it.get("title"), it.get("kind", "affiliation"), it.get("affiliation", ""), it.get("detail", ""), it.get("source_url"),
                       it.get("quote"), it.get("published", ""), it.get("confidence", "low"), origin)
            done["intros"] = done.get("intros", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("introduction", str(it)[:120], str(e)))
    for it in payload.get("leader_facts", []):
        try:
            lid = network.add_leader(db, it.get("leader"))
            network.add_fact(db, lid, it.get("kind"), it.get("org"), it.get("detail", ""), it.get("start", ""), it.get("end", ""), it.get("source_url", ""), it.get("quote", ""),
                             it.get("status", "unverified"), it.get("note", ""), origin)
            done["leader_facts"] = done.get("leader_facts", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("leader_fact", str(it)[:120], str(e)))
    for it in payload.get("leader_roles", []):
        try:
            network.add_leader(db, it.get("name"), it.get("role_now", ""), it.get("role_source_url", ""), it.get("role_quote", ""))
            done["leaders"] = done.get("leaders", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("leader", str(it)[:120], str(e)))
    for it in payload.get("committee", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            network.add_committee(db, it["account_key"], it.get("name"), it.get("title"), it.get("role_in_buying"), it.get("why", ""), it.get("source_url"), it.get("quote"), it.get("published", ""), it.get("current", "unknown"), origin)
            done["committee"] = done.get("committee", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("committee", str(it)[:120], str(e)))
    for it in payload.get("backgrounds", []):
        try:
            if it["account_key"] not in keys:
                raise ValueError("unknown account " + it["account_key"])
            network.add_person_fact(db, it["account_key"], it.get("person"), it.get("kind"), it.get("org"), it.get("detail", ""), it.get("start", ""), it.get("end", ""), it.get("source_url"), it.get("quote"), origin)
            done["backgrounds"] = done.get("backgrounds", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("background", str(it)[:120], str(e)))
    for it in payload.get("none_found", []):
        try:
            usecases.add_note(db, it["account_key"], "none_found", "Nothing found for " + str(it.get("what") or "warm-introduction affiliations") + ". Checked: " + str(it.get("sources_checked", "")), origin)
            done["notes"] = done.get("notes", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("none_found", str(it)[:120], str(e)))
    for it in payload.get("company_notes", []):
        try:
            usecases.add_note(db, it["account_key"], "note", it.get("note"), origin)
            done["notes"] = done.get("notes", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("company_note", str(it)[:120], str(e)))
    for it in payload.get("also_stopped_or_switched", []):   # a switch is a note to check, not proof they stopped: it may have gone back (Northflank did)
        try:
            usecases.add_note(db, it["account_key"], "note", "Source mentions a tool change, check what happened: " + str(it.get("quote") or "")[:300] + " " + str(it.get("source_url") or ""), origin)
            done["notes"] = done.get("notes", 0) + 1
        except (ValueError, KeyError) as e:
            rejected.append(("stopped", str(it)[:120], str(e)))
    if payload.get("health_researched"):
        rejected.append(("health_researched", str(payload["health_researched"])[:120], "an agent's own 'researched' claim is not accepted: record coverage per angle instead"))
    return done, rejected


_EV_TYPE = {"job_post": "job_post", "company_blog": "company_site_mention", "conference_talk": "press_or_blog", "podcast": "press_or_blog", "archived_page": "company_site_mention",
            "press": "press_or_blog", "forum": "other", "review": "review_site", "case_study": "case_study", "partner_page": "company_site_mention"}
_TEN_TYPE = {"job_post": "job_description", "company_blog": "company_blog", "conference_talk": "conference_talk", "podcast": "webinar_or_podcast", "archived_page": "archived_page",
             "press": "other", "forum": "review_or_discussion", "review": "review_or_discussion", "case_study": "case_study", "partner_page": "other"}


def _import_usage(db, it, origin):
    """One piece of dated usage evidence becomes (a) verification evidence with its usage date and (b) a tenure record. A date counts only if the source published it
    or its own text states it; otherwise the record is saved as indirect evidence."""
    st = it.get("source_type", "other")
    pub, use, adopt = (it.get("published") or "").strip(), (it.get("usage_date") or "").strip(), (it.get("adoption_date") or "").strip()
    quote = (it.get("quote") or "").strip()
    if not quote:
        raise ValueError("no quote from the source")
    conf = it.get("confidence", "low")
    if not parse_ym(pub) and not parse_ym(adopt) and not (parse_ym(use) and re.search(r"\b20\d{2}\b", quote)):
        use = ""   # nothing in the source fixes the date: it cannot establish when
    add_evidence(db, it["account_key"], it.get("source_url"), _EV_TYPE.get(st, "other"), pub, conf, "supports", quote[:300], origin, use or "")
    if adopt and parse_ym(adopt):
        tenure.add(db, it["account_key"], "adoption", it["source_url"], adoption_date=adopt, source_published=pub, stated_duration_months=it.get("stated_duration_months"),
                   evidence_type=_TEN_TYPE.get(st, "other"), quote=quote, confidence=conf, origin=origin, date_basis="stated_in_text")
    elif use and parse_ym(use):
        tenure.add(db, it["account_key"], "usage_by", it["source_url"], usage_date=use, source_published=pub, stated_duration_months=it.get("stated_duration_months") if pub else None,
                   evidence_type=_TEN_TYPE.get(st, "other"), quote=quote, confidence=conf, origin=origin, date_basis="publication" if parse_ym(pub) else "stated_in_text")
    else:
        tenure.add(db, it["account_key"], "indirect", it["source_url"], evidence_type=_TEN_TYPE.get(st, "other"), quote=quote, confidence=conf, origin=origin)


def log_status_changes(db, accounts, reason="Reclassified under the current rules"):
    """Append a history row whenever an account's classification differs from the last one recorded. Never edits or deletes earlier rows."""
    init(db)
    last = {}
    for r in db.rows("SELECT account_key, new_status, at FROM ra_status_history ORDER BY at"):
        last[r["account_key"]] = r["new_status"]
    n = 0
    for a in accounts:
        if last.get(a["key"]) != a["status"]:
            db.execute("INSERT INTO ra_status_history (id, account_key, old_status, new_status, reason, basis, at) VALUES (?,?,?,?,?,?,?)",
                       [new_id(), a["key"], last.get(a["key"], ""), a["status"], f"{reason}: {a['status_reason']}"[:400], "current rules", now()])
            n += 1
    return n
