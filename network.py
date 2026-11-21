"""Founder-led introduction network (Phase 3A): Reo.Dev leaders' verified backgrounds, target-company stakeholders, connection paths and their ranking.

What is stored is only what a source states, with the page and the words. A shared school, employer or investor is NEVER a warm connection by itself: it makes a
'shared-affiliation outreach' route at most. A path is a 'confirmed warm path' only when a Reo.Dev leader has recorded that introduction access is confirmed.
Weights in ROUTE_WEIGHTS are initial assumptions, not measured conversion probabilities. Nothing here sends a message.
"""
import re

from ra_common import new_id, now, stem

LEADER_KINDS = ("education", "employer", "investor", "adviser", "board", "venture", "community")
REL_TYPES = {"alumni": "Same institution", "former_employer": "Shared former employer", "investor": "Shared investor or accelerator", "community": "Shared event or community",
             "second_degree": "Introduction through a named intermediary", "direct": "Direct outbound"}
LABELS = ("Confirmed warm path", "Potential introduction requiring confirmation", "Shared-affiliation outreach", "Cold outreach fallback")
ROUTE_WEIGHTS = {"credibility": 30, "access": 25, "relevance": 20, "likelihood": 15, "speed": 10}
ROUTE_LABELS = {"credibility": "Relationship credibility", "access": "Access to the buying committee", "relevance": "Commercial relevance", "likelihood": "Likelihood of obtaining an introduction", "speed": "Speed and effort"}
ACTIVITY = ["introduction_requested", "introduction_confirmed", "introduction_declined", "message_sent", "request_accepted", "replied", "meeting_booked", "opportunity_created"]
ACTIVITY_LABEL = {a: a.replace("_", " ").capitalize() for a in ACTIVITY}


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_leaders (id TEXT PRIMARY KEY, name TEXT, role_now TEXT, role_source TEXT, role_quote TEXT, active INTEGER DEFAULT 1, created_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_leader_facts (id TEXT PRIMARY KEY, leader_id TEXT, kind TEXT, org TEXT, detail TEXT, start_year TEXT, end_year TEXT, source_url TEXT, quote TEXT, "
               "status TEXT, note TEXT, verified_at TEXT, entered_by TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_committee (id TEXT PRIMARY KEY, account_key TEXT, name TEXT, title TEXT, role_in_buying TEXT, why TEXT, source_url TEXT, quote TEXT, published TEXT, "
               "current TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_person_facts (id TEXT PRIMARY KEY, account_key TEXT, person TEXT, kind TEXT, org TEXT, detail TEXT, start_year TEXT, end_year TEXT, source_url TEXT, quote TEXT, "
               "origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_network_edges (id TEXT PRIMARY KEY, account_key TEXT, leader_id TEXT, target_person TEXT, relationship_type TEXT, via_person TEXT, via_org TEXT, "
               "source_url TEXT, evidence TEXT, dates TEXT, status TEXT, confidence TEXT, access_confirmed INTEGER DEFAULT 0, access_note TEXT, last_verified TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_playbook_activity (id TEXT PRIMARY KEY, account_key TEXT, step TEXT, person TEXT, note TEXT, owner TEXT, at TEXT)")
    for t, c in (("ra_leader_facts", "leader_id"), ("ra_committee", "account_key"), ("ra_person_facts", "account_key"), ("ra_network_edges", "account_key"), ("ra_playbook_activity", "account_key")):
        db.execute(f"CREATE INDEX IF NOT EXISTS {t}_{c} ON {t} ({c})")


# ---------------------------------------------------------------- leaders
def add_leader(db, name, role_now="", role_source="", role_quote=""):
    init(db)
    name = (name or "").strip()
    if not name:
        raise ValueError("A leader needs a name")
    ex = db.rows("SELECT id FROM ra_leaders WHERE lower(name) = ?", [name.lower()])
    if ex:
        if role_now or role_source:
            db.execute("UPDATE ra_leaders SET role_now = ?, role_source = ?, role_quote = ? WHERE id = ?", [role_now[:160], role_source[:400], role_quote[:300], ex[0]["id"]])
        return ex[0]["id"]
    lid = new_id()
    db.execute("INSERT INTO ra_leaders (id, name, role_now, role_source, role_quote, active, created_at) VALUES (?,?,?,?,?,1,?)", [lid, name[:120], role_now[:160], role_source[:400], role_quote[:300], now()])
    return lid


def add_fact(db, leader_id, kind, org, detail="", start="", end="", source_url="", quote="", status="unverified", note="", entered_by="manual"):
    """A verified fact needs the page and the words. A fact supplied by a person without a source is stored as 'unverified' and never shown as verified."""
    init(db)
    if kind not in LEADER_KINDS:
        raise ValueError("Unknown kind of fact")
    if not (org or "").strip():
        raise ValueError("Name the school, employer or organisation")
    if status == "verified" and not ((source_url or "").lower().startswith(("http://", "https://")) and (quote or "").strip()):
        raise ValueError("A verified fact needs the page and the words from it")
    if "linkedin.com" in (source_url or "").lower():
        raise ValueError("LinkedIn pages are not read, so a LinkedIn page cannot be the source")
    if status not in ("verified", "unverified", "contradicted", "not_found"):
        raise ValueError("Unknown status")
    db.execute("UPDATE ra_leader_facts SET superseded = 1 WHERE leader_id = ? AND kind = ? AND lower(org) = ? AND source_url = '' AND status IN ('unverified', 'not_found') AND ? <> ''", [leader_id, kind, org.strip().lower(), source_url or ""])   # a sourced fact replaces the unsourced supplied claim
    if db.rows("SELECT id FROM ra_leader_facts WHERE leader_id = ? AND kind = ? AND lower(org) = ? AND source_url = ? AND status = ? AND superseded = 0", [leader_id, kind, org.strip().lower(), source_url or "", status]):
        return
    db.execute("INSERT INTO ra_leader_facts (id, leader_id, kind, org, detail, start_year, end_year, source_url, quote, status, note, verified_at, entered_by, created_at, superseded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
               [new_id(), leader_id, kind, org.strip()[:160], (detail or "")[:300], (start or "")[:12], (end or "")[:12], (source_url or "")[:400], (quote or "")[:300], status, (note or "")[:300],
                now() if status == "verified" else "", entered_by, now()])


def leaders(db):
    init(db)
    out = []
    for l in db.rows("SELECT * FROM ra_leaders WHERE active = 1 ORDER BY created_at"):
        l = dict(l)
        l["facts"] = [dict(f) for f in db.rows("SELECT * FROM ra_leader_facts WHERE leader_id = ? AND superseded = 0 ORDER BY kind, created_at", [l["id"]])]
        out.append(l)
    return out


# supplied to us by the Reo.Dev team; every one starts UNVERIFIED and becomes verified only when a source is found
SUPPLIED = {"Piyush Agarwal": [("education", "IIT Kharagpur", "2008"), ("education", "ISB", "2013"), ("venture", "Scholr", "")],
            "Achintya Gupta": [("education", "IIT Delhi", "2009"), ("education", "ISB", "2013"), ("venture", "Phyllo", "")],
            "Gaurav Jain": [("education", "IIIT Allahabad", "2006"), ("employer", "Ninjacart", ""), ("employer", "Kuliza", "")]}


def seed_supplied(db):
    for name, facts in SUPPLIED.items():
        lid = add_leader(db, name)
        for kind, org, year in facts:
            if not db.rows("SELECT id FROM ra_leader_facts WHERE leader_id = ? AND kind = ? AND lower(org) = ? AND superseded = 0", [lid, kind, org.lower()]):
                add_fact(db, lid, kind, org, "supplied by the Reo.Dev team", year, "", "", "", "unverified", "Not yet checked against a public source", "supplied")


# ---------------------------------------------------------------- target-company people
def add_committee(db, key, name, title, role_in_buying, why, source_url, quote, published="", current="unknown", origin="manual"):
    init(db)
    if not (name or "").strip():
        raise ValueError("A stakeholder needs a name")
    if not ((source_url or "").lower().startswith(("http://", "https://")) and (quote or "").strip()):
        raise ValueError("A named stakeholder needs the page and the words that state their title")
    if "linkedin.com" in source_url.lower():
        raise ValueError("LinkedIn pages are not read, so a LinkedIn page cannot be the source")
    role = role_in_buying if role_in_buying in ("economic_buyer", "champion", "user", "influencer", "blocker", "unknown") else "unknown"
    if db.rows("SELECT id FROM ra_committee WHERE account_key = ? AND lower(name) = ? AND superseded = 0", [key, name.strip().lower()]):
        return
    db.execute("INSERT INTO ra_committee (id, account_key, name, title, role_in_buying, why, source_url, quote, published, current, origin, created_at, superseded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)",
               [new_id(), key, name.strip()[:120], (title or "")[:160], role, (why or "")[:300], source_url[:400], quote[:300], (published or "")[:20], current if current in ("yes", "left", "unknown") else "unknown", origin, now()])


def add_person_fact(db, key, person, kind, org, detail, start, end, source_url, quote, origin="manual"):
    init(db)
    if not ((source_url or "").lower().startswith(("http://", "https://")) and (quote or "").strip() and (org or "").strip() and (person or "").strip()):
        raise ValueError("A background fact needs the person, the organisation, the page and the words")
    if "linkedin.com" in source_url.lower():
        raise ValueError("LinkedIn pages are not read, so a LinkedIn page cannot be the source")
    if db.rows("SELECT id FROM ra_person_facts WHERE account_key = ? AND lower(person) = ? AND lower(org) = ? AND kind = ? AND superseded = 0", [key, person.lower(), org.lower(), kind]):
        return
    db.execute("INSERT INTO ra_person_facts (id, account_key, person, kind, org, detail, start_year, end_year, source_url, quote, origin, created_at, superseded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)",
               [new_id(), key, person[:120], kind, org[:160], (detail or "")[:300], (start or "")[:12], (end or "")[:12], source_url[:400], quote[:300], origin, now()])


def committee(db, key):
    init(db)
    return [dict(r) for r in db.rows("SELECT * FROM ra_committee WHERE account_key = ? AND superseded = 0 ORDER BY created_at", [key])]


def person_facts(db, key):
    init(db)
    return [dict(r) for r in db.rows("SELECT * FROM ra_person_facts WHERE account_key = ? AND superseded = 0", [key])]


# ---------------------------------------------------------------- the graph
_ALIASES = {"iitkharagpur": "iitkharagpur", "indianinstituteoftechnologykharagpur": "iitkharagpur", "iitkgp": "iitkharagpur", "indianinstituteoftechnologydelhi": "iitdelhi", "iitdelhi": "iitdelhi",
            "indianschoolofbusiness": "isb", "isb": "isb", "iiitallahabad": "iiitallahabad", "indianinstituteofinformationtechnologyallahabad": "iiitallahabad", "oyo": "oyo", "oyorooms": "oyo"}


def norm(org):
    s = re.sub(r"[^a-z0-9]", "", (org or "").lower())
    return _ALIASES.get(s) or stem(org)


def _overlap(a_start, a_end, b_start, b_end):
    """True when both date ranges are known and overlap, False when known and apart, None when a range is missing (we do not guess)."""
    def y(v):
        m = re.search(r"(19|20)\d\d", v or "")
        return int(m.group(0)) if m else None
    s1, e1, s2, e2 = y(a_start), y(a_end) or 9999, y(b_start), y(b_end) or 9999
    if None in (s1, s2):
        return None
    return s1 <= e2 and s2 <= e1


def find_edges(leaders_, pfacts, committee_):
    """Candidate connection paths: a verified fact of a Reo.Dev leader matching a stated background of a person at the target. These are SHARED AFFILIATIONS only."""
    edges = []
    for l in leaders_:
        for lf in l["facts"]:
            if lf["status"] != "verified":
                continue
            for pf in pfacts:
                if pf["kind"] in ("education", "employer", "investor", "adviser", "board", "venture") and norm(pf["org"]) == norm(lf["org"]) and norm(lf["org"]):
                    rel = "alumni" if lf["kind"] == "education" else "former_employer" if lf["kind"] in ("employer", "venture") else "investor"
                    ov = _overlap(lf["start_year"], lf["end_year"], pf["start_year"], pf["end_year"])
                    edges.append({"leader": l["name"], "leader_id": l["id"], "person": pf["person"], "relationship_type": rel, "org": pf["org"], "overlap": ov, "source_url": pf["source_url"],
                                  "leader_source": lf["source_url"], "evidence": f"{l['name']}: {lf['detail'] or lf['kind']} at {lf['org']} ({lf['start_year'] or '?'}-{lf['end_year'] or '?'}); {pf['person']}: {pf['detail'] or pf['kind']} at {pf['org']} ({pf['start_year'] or '?'}-{pf['end_year'] or '?'})",
                                  "dates": ("overlapping years" if ov else "years do not overlap" if ov is False else "years not both stated")})
    return edges


def add_edge(db, key, leader_id, target_person, relationship_type, via_person="", via_org="", source_url="", evidence="", dates="", status="potential", confidence="low", origin="manual"):
    init(db)
    if relationship_type not in REL_TYPES:
        raise ValueError("Unknown relationship type")
    if relationship_type != "direct" and not (source_url or "").lower().startswith(("http://", "https://")):
        raise ValueError("A connection path needs the page that states the relationship")
    if "linkedin.com" in (source_url or "").lower():
        raise ValueError("LinkedIn pages are not read, so a LinkedIn page cannot be the source")
    db.execute("INSERT INTO ra_network_edges (id, account_key, leader_id, target_person, relationship_type, via_person, via_org, source_url, evidence, dates, status, confidence, access_confirmed, access_note, last_verified, origin, created_at, superseded) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,'',?,?,?,0)", [new_id(), key, leader_id, target_person[:120], relationship_type, (via_person or "")[:120], (via_org or "")[:160], (source_url or "")[:400], (evidence or "")[:400],
                                                                  (dates or "")[:120], status, confidence if confidence in ("high", "medium", "low") else "low", now()[:10], origin, now()])


def confirm_access(db, edge_id, who, note):
    """A Reo.Dev leader confirms they can make this introduction. Only this makes a path a confirmed warm path."""
    if not (who or "").strip() or not (note or "").strip():
        raise ValueError("Say who confirmed it and how")
    db.execute("UPDATE ra_network_edges SET access_confirmed = 1, access_note = ?, last_verified = ? WHERE id = ?", [f"{who.strip()}: {note.strip()}"[:400], now()[:10], edge_id])


def label_for(edge):
    """The four path labels. A shared school or employer alone is never labelled a warm path."""
    if edge.get("access_confirmed"):
        return LABELS[0]
    if edge["relationship_type"] == "second_degree" and edge.get("via_person"):
        return LABELS[1]
    if edge["relationship_type"] == "direct":
        return LABELS[3]
    return LABELS[2]


# ---------------------------------------------------------------- route ranking
_OWNER = re.compile(r"marketing|growth|demand|gtm|go-to-market|community|developer relations|devrel|operations|\bcmo\b", re.I)
_FUNC = re.compile(r"revenue|sales|partnership|business development|\bcro\b", re.I)
_EXEC = re.compile(r"\bceo\b|founder|president|chief executive", re.I)


def _relevance(title):
    """How directly the role owns go-to-market tooling or the developer audience. A CEO can buy but rarely owns the tooling, so is lower than a marketing or revenue owner; owners of marketing, growth, operations and community rank just above sales."""
    t = title or ""
    return 1.0 if _OWNER.search(t) else 0.9 if _FUNC.search(t) else 0.6 if _EXEC.search(t) else 0.4


def _access(role):
    return {"economic_buyer": 1.0, "champion": 0.8, "influencer": 0.6, "user": 0.5, "blocker": 0.2}.get(role, 0.3)


def rank_routes(account_key, committee_, edges_candidates, stored_edges, leaders_names):
    """Top three credible routes, always including a direct-outbound fallback. Weights are assumptions, not conversion probabilities."""
    routes = []
    byname = {c["name"].lower(): c for c in committee_}
    for e in stored_edges + edges_candidates:
        tgt = byname.get(e.get("target_person", e.get("person", "")).lower())
        role = tgt["role_in_buying"] if tgt else "unknown"
        title = tgt["title"] if tgt else ""
        label = label_for(e) if "access_confirmed" in e else LABELS[2]
        if label == LABELS[0]:
            cred, lik, speed = 1.0, 1.0, 0.9
        elif label == LABELS[1]:
            cred, lik, speed = 0.6, 0.5, 0.4
        else:
            ov = e.get("overlap")
            cred, lik, speed = (0.45 if ov else 0.3 if ov is None else 0.15), 0.25, 0.6
        routes.append({"label": label, "leader": e.get("leader") or leaders_names.get(e.get("leader_id"), ""), "target": e.get("target_person") or e.get("person"), "title": title, "type": e["relationship_type"],
                       "evidence": e.get("evidence", ""), "source": e.get("source_url", ""), "dates": e.get("dates", ""),
                       "dims": {"credibility": cred, "access": _access(role), "relevance": _relevance(title), "likelihood": lik, "speed": speed}})
    directs = sorted(committee_, key=lambda c: (-(_access(c["role_in_buying"]) * 0.4 + _relevance(c["title"]) * 0.6), c["name"]))[:3] or [None]
    for best in directs:   # the direct-outbound fallback, to the stakeholders who most directly own the tooling
        routes.append({"label": LABELS[3], "leader": "Founder-led direct outreach (any Reo.Dev leader)", "target": best["name"] if best else "", "title": best["title"] if best else "", "type": "direct",
                       "evidence": "No relationship claimed", "source": best["source_url"] if best else "", "dates": "",
                       "dims": {"credibility": 0.15, "access": _access(best["role_in_buying"]) if best else 0.3, "relevance": _relevance(best["title"]) if best else 0.4, "likelihood": 0.15, "speed": 0.8}})
    for r in routes:
        r["score"] = round(100 * sum(r["dims"][k] * w for k, w in ROUTE_WEIGHTS.items()) / sum(ROUTE_WEIGHTS.values()))
    routes.sort(key=lambda r: -r["score"])
    top, seen = [], set()
    for r in routes:
        k = (r["leader"], r["target"], r["type"])
        if k not in seen:
            top.append(r)
            seen.add(k)
    out = top[:3]
    if not any(r["type"] == "direct" for r in out):   # the fallback is always shown
        out = out[:2] + [next(r for r in top if r["type"] == "direct")]
    return out


def log(db, key, step, person="", note="", owner=""):
    init(db)
    if step not in ACTIVITY:
        raise ValueError("Unknown step")
    if step == "introduction_confirmed" and not (note or "").strip():
        raise ValueError("An introduction counts as confirmed only when you record who confirmed it and how")
    db.execute("INSERT INTO ra_playbook_activity (id, account_key, step, person, note, owner, at) VALUES (?,?,?,?,?,?,?)", [new_id(), key, step, (person or "")[:120], (note or "")[:300], (owner or "")[:80], now()])


def activity(db, key):
    init(db)
    return [dict(r) for r in db.rows("SELECT * FROM ra_playbook_activity WHERE account_key = ? ORDER BY at", [key])]
