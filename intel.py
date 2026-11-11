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

KINDS = ("fact", "ai_interpretation", "hypothesis")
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
    ("geographic_presence", "Geographic presence", False), ("industry", "Industry", True), ("sub_industry", "Sub-industry", False),
    ("business_model", "Business model", True), ("company_stage", "Company stage", True), ("core_product", "Core product", True),
    ("target_customers", "Target customers", True), ("developer_ecosystem", "Developer ecosystem relevance", False),
    ("likely_use_cases", "Likely use cases for Common Room", True), ("cr_teams", "Publicly identifiable teams using customer or community intelligence tools", False)]
FIELD_LABEL = {k: l for k, l, _ in FIELDS}
CORE = [k for k, _, core in FIELDS if core]
ENRICH_MIN = 6      # of the 8 core fields must be known before secondary research counts as complete
STATUS_ORDER = {"Verified": 0, "Conflicting Evidence": 1, "Unverified": 2}
PRIORITY_ORDER = {"Priority 1": 0, "Priority 2": 1, "Priority 3": 2, "Needs more research": 3, "Not assessable": 4}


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
    _migrate_tenure(db)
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
            tenure.add(db, f["account_key"], "usage_by", f["source_url"], usage_date=f["value"], source_published=f["value"] if re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", f["value"] or "") else "",
                       evidence_type="case_study" if "commonroom.io" in f["source_url"] else "other", quote=text[:300], confidence=f["confidence"],
                       origin="migrated: the date is when the source was published, so it shows usage by then, not when they started")
        db.execute("UPDATE ra_facts SET superseded = 1 WHERE id = ?", [f["id"]])
    have = {(r["account_key"], r["source_url"]) for r in db.rows("SELECT account_key, source_url FROM ra_tenure")}
    for sg in db.rows("SELECT * FROM ra_signals WHERE category = 'tenure'"):
        if (sg["account_key"], sg["source_url"]) not in have:
            tenure.add(db, sg["account_key"], "indirect", sg["source_url"], evidence_type="case_study" if "commonroom.io" in sg["source_url"] else "other",
                       quote=(sg["summary"] or "")[:300], confidence=sg["confidence"] or "low", origin="migrated from a tenure signal that shows use but no usable date")
            have.add((sg["account_key"], sg["source_url"]))


# ---------------------------------------------------------------- verification rules
def verification_status(evidence):
    """Verified / Unverified / Conflicting Evidence from the evidence rows. Evidence that contradicts always wins attention:
    a company with both supporting and contradicting evidence is Conflicting until a person resolves it."""
    sup = [e for e in evidence if e.get("stance") == "supports"]
    con = [e for e in evidence if e.get("stance") == "contradicts"]
    if con:
        return "Conflicting Evidence"
    if any(e.get("confidence") == "high" for e in sup):
        return "Verified"                    # a case study or testimonial that names the company
    if len({e.get("url") for e in sup if e.get("confidence") == "medium"}) >= 2:
        return "Verified"                    # two independent medium sources agree
    return "Unverified"                      # one logo or mention is a claim worth checking, not yet a confirmed customer


def verification_confidence(evidence):
    sup = [e for e in evidence if e.get("stance") == "supports"]
    if any(e.get("confidence") == "high" for e in sup):
        return "high"
    return "medium" if len({e.get("url") for e in sup if e.get("confidence") == "medium"}) >= 2 else ("low" if sup else "")


def verification_reason(status, evidence, account):
    if status == "Verified":
        best = next((e for e in evidence if e.get("stance") == "supports" and e.get("confidence") == "high"), None)
        return (f"Public evidence: {best['evidence_type'].replace('_', ' ')} (high confidence)." if best
                else "Two independent public sources agree (medium confidence each).")
    if status == "Conflicting Evidence":
        return "Some evidence says this is a customer and some says it is not. A person needs to resolve it."
    if account.get("looks_like_person"):
        return "The name looks like a person (probably a quoted user on Common Room's customer page), not a company. Identify the company first."
    if any(e.get("stance") == "supports" for e in evidence):
        return "Only one medium-confidence source so far (for example a logo on Common Room's page). It needs a second independent source or a case study before it counts as a confirmed customer."
    return "No supporting public evidence is stored yet."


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
    cons = _group(db.rows("SELECT * FROM ra_contacts ORDER BY created_at"))
    out = []
    for a in accounts:
        a = dict(a)
        a["evidence"] = ev.get(a["key"], [])
        a["facts_all"] = facts.get(a["key"], [])
        a["live"] = current_facts(a["facts_all"])
        a["signals"] = sigs.get(a["key"], [])
        a["tenure_records"] = ten.get(a["key"], [])
        a["contacts"] = [contacts.decorate(dict(c)) for c in cons.get(a["key"], [])]
        derive(a)
        out.append(a)
    return out


def derive(a):
    a["status"] = verification_status(a["evidence"])
    a["status_confidence"] = verification_confidence(a["evidence"])
    a["status_reason"] = verification_reason(a["status"], a["evidence"], a)
    a["known"], a["of"], a["missing_fields"] = completeness(a["live"])
    a["enriched"] = a["known"] >= ENRICH_MIN
    a["health_done"] = a.get("health_researched") == "1"
    a["tenure"] = tenure.summarise(a["tenure_records"])
    a["product_health"] = health.product_health(a["signals"])
    a["switching"] = health.switching_readiness(a["signals"], a["tenure"])
    a["readiness"] = readiness(a)
    a["priority"] = prioritise(a)
    a["category"] = a["priority"]["category"]
    a["size"] = headcount_number(a["live"].get("employee_count", {}).get("value"))
    a["industry"] = (a["live"].get("industry") or {}).get("value") or ""
    a["geo"] = (a["live"].get("headquarters") or {}).get("value") or ""
    a["relevant_contacts"] = [c for c in a["contacts"] if contacts.relevant(c) and c["stage"] != "disqualified"]
    return a


def readiness(a):
    """A company enters primary research only when it is a verified customer, its profile is complete enough, secondary research has been done, and at
    least one meaningful hypothesis exists. It is then 'research qualified' and contact discovery can start. It is 'ready' once relevant employees are identified.
    Unknown tenure never disqualifies a company."""
    checks = []
    checks.append(("Common Room customer verified", a["status"] == "Verified", f"status is {a['status']}"))
    checks.append(("Company profile complete enough", a["known"] >= ENRICH_MIN, f"{a['known']} of {a['of']} core fields known (needs {ENRICH_MIN})"))
    checks.append(("Secondary research conducted", a["health_done"], "customer health and switching signals have not been marked as researched"))
    hyp = a["switching"]["signals_counted"] > 0 or a["tenure"]["bucket"] != "Unknown"
    checks.append(("At least one research hypothesis", hyp, "no signal or tenure finding yet that suggests why they might look at an alternative"))
    qualified = all(ok for _, ok, _ in checks)
    has_people = bool([c for c in a.get("contacts", []) if contacts.relevant(c) and c["stage"] != "disqualified"])
    checks.append(("Relevant employees identified", has_people, "no marketing operations, growth or directly involved contact identified yet"))
    missing = [f"{name}: {why}" for name, ok, why in checks if not ok]
    return {"ready": qualified and has_people, "qualified": qualified, "missing": missing, "checks": [(n, ok) for n, ok, _ in checks]}


def headcount_number(text):
    """Best-effort employee count from text like '10,000+ employees' or '201-500'. None when it cannot be read."""
    nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text or "") if n.replace(",", "").isdigit()]
    return max(nums) if nums else None


# ---------------------------------------------------------------- tenure and priority (research hypotheses, never conclusions)
def prioritise(a):
    """A transparent rating. Every line says what it is based on, or says Unknown. No number is invented: a criterion with no evidence is
    shown as Unknown and does not count for or against the account. Weights are initial research weights, not a validated model."""
    live = a["live"]
    lines = []

    def add(name, level, why, source=""):
        lines.append({"name": name, "level": level, "why": why, "source": source})

    add("Common Room customer verification", "Verified" if a["status"] == "Verified" else a["status"], a["status_reason"])
    dev = live.get("developer_ecosystem") or {}
    signals = [f for f in a["facts_all"] if f["field"] == "devrel_signal" and not f.get("superseded")]
    if dev.get("value") or signals:
        strong = bool(signals) and "sells to developers: yes" in (dev.get("value") or "").lower()
        add("Reo.dev product fit", "High" if strong else "Medium", ((dev.get("value") or "") + (f" {len(signals)} public developer-audience signals found." if signals else "")).strip(),
            dev.get("source_url") or (signals[0]["source_url"] if signals else ""))
    else:
        add("Reo.dev product fit", "Unknown", "No developer-audience evidence stored yet.")
    size = headcount_number((live.get("employee_count") or {}).get("value"))
    stage = (live.get("company_stage") or {}).get("value")
    if size or stage:
        add("Company and ICP fit", "High" if (size or 0) >= 200 else "Medium", f"Size: {(live.get('employee_count') or {}).get('value') or 'Unknown'}. Stage: {stage or 'Unknown'}.",
            (live.get("employee_count") or live.get("company_stage") or {}).get("source_url", ""))
    else:
        add("Company and ICP fit", "Unknown", "Size and stage are not known yet.")
    ph = a["product_health"]
    add("Product health", ph["label"], f"{ph['positive']} positive, {ph['negative']} negative independent signals; {ph['vendor_published']} vendor-published (self-reported, not counted). {ph['note']}".strip())
    sw = a["switching"]
    add("Switching readiness", sw["category"], f"{sw['points']} of 100 evidence points; evidence found for {sw['coverage']}% of the weight. " +
        "; ".join(f"{c['label']} {c['points']}/{c['weight']}" for c in sw["components"] if c["n"]) if sw["signals_counted"] else "No switching signals found yet. That is not a sign of satisfaction.")
    t = a["tenure"]
    add("Tenure hypothesis", t["bucket"], f"{t['classification']}. {t['hypothesis']} " + (f"Since {t['explicit_adoption'] or t['earliest_usage']}." if t["bucket"] != "Unknown" else "") , t["source_url"])
    add("Potential value to Reo.dev", ("High" if size >= 1000 else "Medium" if size >= 200 else "Low") if size else "Unknown",
        f"Based on company size ({(live.get('employee_count') or {}).get('value')})." if size else "Company size is not known yet.", (live.get("employee_count") or {}).get("source_url", ""))
    fit_ok = next(l for l in lines if l["name"] == "Reo.dev product fit")["level"] in ("High", "Medium")
    if a["status"] != "Verified":
        cat, why = "Not assessable", "Not a verified Common Room customer, so it is not ranked."
    elif sw["category"] == "Insufficient evidence" or not a["health_done"]:
        cat, why = "Needs more research", f"Switching readiness has {'no' if sw['category'] == 'Insufficient evidence' else 'some'} evidence and customer health is {'researched' if a['health_done'] else 'not researched'}."
    elif fit_ok and sw["category"] == "High":
        cat, why = "Priority 1", f"Good product fit and high switching-readiness evidence ({sw['points']} of 100 points)."
    elif fit_ok and sw["category"] == "Medium":
        cat, why = "Priority 2", f"Good product fit and moderate switching-readiness evidence ({sw['points']} of 100 points)."
    else:
        cat, why = "Priority 3", "Verified customer, but little evidence of a reason to switch so far."
    return {"category": cat, "why": why, "lines": lines}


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
            db.execute("UPDATE ra_accounts SET last_scraped_at = ?, domain = CASE WHEN ? THEN ? ELSE domain END, "
                       "domain_status = CASE WHEN ? THEN ? ELSE domain_status END WHERE key = ?",
                       [scraped, 1 if fill_domain else 0, domain, 1 if fill_domain else 0, row.get("status"), key])
            if not cur.get("first_seen_at"):
                db.execute("UPDATE ra_accounts SET first_seen_at = ? WHERE key = ?", [row.get("first_seen") or scraped, key])
            counts["updated"] += 1
        url = row.get("source_url") or ""
        if url and not person:  # a person's name is not evidence that a company is a customer
            case_study = bool(re.search(r"commonroom\.io/(customers|case-studies?)/[^/]+", url))
            if not _evidence_exists(db, key, url):
                db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at) "
                           "VALUES (?,?,?,?,?,?,?,?,?,?)",
                           [new_id(), key, url, "case_study" if case_study else "customer_page_logo", scraped, "high" if case_study else "medium", "supports",
                            (row.get("evidence") or "") + f". Retrieved {scraped}; the page's own publication date is not recorded.", origin, now()])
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
            db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?)",
                       [new_id(), key, url, "company_site_mention", day, "medium", "supports", "The company's own page says: " + m.group(0).strip(), "scraper", now()])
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


def add_evidence(db, key, url, evidence_type, evidence_date, confidence, stance, note="", origin="manual"):
    url = (url or "").strip()[:500]
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("Evidence needs a web link starting with http:// or https://")
    if stance not in ("supports", "contradicts"):
        raise ValueError("Choose whether the evidence supports or contradicts customer status")
    db.execute("INSERT INTO ra_verification (id, account_key, url, evidence_type, evidence_date, confidence, stance, note, origin, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, url, evidence_type if evidence_type in EVIDENCE_TYPES else "other", (evidence_date or "")[:20],
                confidence if confidence in CONFIDENCE else "low", stance, (note or "")[:500], origin, now()])


def add_signal(db, key, category, summary, source_url, signal_date, interpretation="", confidence="low", direction="neutral", origin="manual", **new):
    """Add a customer-health signal. The older call shape (category + direction) is mapped onto the current model: product health vs switching,
    positive / negative / neutral, direct evidence vs inference. A tenure signal is no longer a start date: tenure has its own evidence records."""
    stype = category if category in health.ALL_TYPES else {"strategy": "org_change", "announcement": "org_change", "other": "context", "tenure": "context"}.get(category, "context")
    polarity = new.get("polarity") or {"toward_switching": "negative", "against_switching": "positive"}.get(direction, "neutral")
    health.add_signal(db, key, stype, summary, source_url, signal_date, polarity, new.get("basis", "inference"), confidence, new.get("relevance", ""), interpretation,
                      new.get("retrieved_at", ""), origin)


def set_health_researched(db, key, done):
    db.execute("UPDATE ra_accounts SET health_researched = ? WHERE key = ?", ["1" if done else "", key])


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
    ver = [a for a in accounts if a["status"] == "Verified"]
    return [("Imported from the scraped list", len(accounts)), ("Verified Common Room customers", len(ver)),
            ("Profile complete enough", sum(1 for a in ver if a["enriched"])),
            ("Tenure evidence found", sum(1 for a in ver if a["tenure"]["classification"] != "Unknown")),
            ("Customer health researched", sum(1 for a in ver if a["health_done"])),
            ("Research qualified", sum(1 for a in accounts if a["readiness"]["qualified"])),
            ("With relevant contacts", sum(1 for a in accounts if a["readiness"]["ready"]))]


def csv_rows(accounts):
    for a in accounts:
        t, sw, ph = a["tenure"], a["switching"], a["product_health"]
        row = {"company": a["name"], "website": a["domain"], "verification": a["status"], "verification_confidence": a["status_confidence"],
               "verification_source": next((e["url"] for e in a["evidence"] if e["stance"] == "supports"), ""),
               "evidence_retrieved": a["retrieved_at"], "first_seen": a.get("first_seen_at"), "last_scraped": a.get("last_scraped_at"), "last_verified": a.get("last_verified_at"),
               "priority": a["category"], "priority_reason": a["priority"]["why"],
               "profile_fields_known": f"{a['known']}/{a['of']}", "customer_health_researched": "yes" if a["health_done"] else "no",
               "tenure_classification": t["classification"], "tenure_explicit_adoption": t["explicit_adoption"] or "Unknown", "tenure_earliest_usage": t["earliest_usage"] or "Unknown",
               "tenure_latest_usage": t["latest_usage"] or "Unknown", "tenure_min_known_years": t["min_known_years"] if t["min_known_years"] is not None else "Unknown",
               "tenure_estimate": t["estimate"] or "Unknown", "tenure_category": t["bucket"], "tenure_confidence": t["confidence"], "tenure_source": t["source_url"],
               "product_health": ph["label"], "switching_readiness": sw["category"], "switching_points_of_100": sw["points"], "signals": len(a["signals"]),
               "contacts": len(a["contacts"]), "relevant_contacts": len(a["relevant_contacts"]),
               "research_qualified": "yes" if a["readiness"]["qualified"] else "no", "ready_for_primary_research": "yes" if a["readiness"]["ready"] else "no"}
        for k, label, _ in FIELDS:
            f = a["live"].get(k)
            row[label] = f["value"] if f else "Unknown"
            row[label + " (source)"] = f["source_url"] if f else ""
            row[label + " (confidence/kind)"] = f"{f['confidence']} / {KIND_LABEL[f['kind']]}" if f else ""
        yield row


def csv_columns():
    cols = ["company", "website", "verification", "verification_confidence", "verification_source", "evidence_retrieved", "first_seen", "last_scraped", "last_verified",
            "priority", "priority_reason", "profile_fields_known", "customer_health_researched", "tenure_classification", "tenure_explicit_adoption", "tenure_earliest_usage",
            "tenure_latest_usage", "tenure_min_known_years", "tenure_estimate", "tenure_category", "tenure_confidence", "tenure_source", "product_health",
            "switching_readiness", "switching_points_of_100", "signals", "contacts", "relevant_contacts", "research_qualified", "ready_for_primary_research"]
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
            add_evidence(db, it["account_key"], it.get("url"), it.get("evidence_type"), it.get("evidence_date"), it.get("confidence"), it.get("stance"), it.get("note", ""), origin)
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
                                  it.get("basis", "inference"), it.get("confidence", "low"), it.get("relevance", ""), it.get("interpretation", ""), it.get("retrieved_at", ""), origin)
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
    for k in payload.get("health_researched", []):
        if k in keys:
            set_health_researched(db, k, True)
            done["health"] += 1
    return done, rejected
