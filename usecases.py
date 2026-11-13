"""How each company uses (or might use) Common Room, and which team does. Every row names its source. A documented use case needs a source that says it;
a hypothesis is only a plausible use to ask about and is never counted as use."""
import re
from urllib.parse import urlparse

from ra_common import new_id, now

STATUS = ("documented", "hypothesis")
SOURCE_TYPES = {"case_study": "Common Room case study (self-reported)", "vendor_page": "Common Room page (self-reported)", "job_post": "Job post", "company_blog": "Company blog or docs",
                "conference_talk": "Conference talk", "podcast": "Podcast", "press": "Press", "forum": "Forum or community", "archived_page": "Archived page",
                "partner_page": "Partner page", "other": "Other"}
_SELF = ("commonroom.io", "commonroom.com")
_BAND = {"junior": "Junior", "mid": "Mid-level", "senior": "Senior"}


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_usecases (id TEXT PRIMARY KEY, account_key TEXT, use_case TEXT, workflow TEXT, team TEXT, team_basis TEXT, team_evidence TEXT, "
               "owner_titles TEXT, source_url TEXT, source_type TEXT, published TEXT, quote TEXT, independent INTEGER, confidence TEXT, status TEXT, retrieved_at TEXT, "
               "validate_question TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_uc_acct ON ra_usecases (account_key)")


def is_self_reported(url):
    host = (urlparse(url or "").hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _SELF)


def add(db, key, use_case, source_url, status, team="", team_basis="", team_evidence="", workflow="", owner_titles="", source_type="other", published="", quote="",
        independent=None, confidence="low", retrieved_at="", validate_question="", origin="manual"):
    use_case = (use_case or "").strip()
    if not use_case:
        raise ValueError("A use case needs a title")
    if status not in STATUS:
        raise ValueError("status must be documented or hypothesis")
    source_url = (source_url or "").strip()
    if status == "documented" and not source_url.lower().startswith(("http://", "https://")):
        raise ValueError("A documented use case needs the source link")
    if status == "documented" and not (quote or "").strip():
        raise ValueError("A documented use case needs a short quote from the source")
    if status == "hypothesis" and not (validate_question or "").strip():
        raise ValueError("A hypothesis needs the question to ask to confirm or refute it")
    self_rep = is_self_reported(source_url)
    if independent is None or self_rep:
        independent = not self_rep
    team = (team or "").strip() or "unknown"
    if team_basis not in ("stated", "inferred"):
        team_basis = "inferred"
    if team_basis == "stated" and not (team_evidence or "").strip():
        team_basis = "inferred"
    dup = db.rows("SELECT id FROM ra_usecases WHERE account_key = ? AND lower(use_case) = ? AND source_url = ? AND superseded = 0", [key, use_case.lower(), source_url])
    if dup:
        return dup[0]["id"]
    uid = new_id()
    db.execute("INSERT INTO ra_usecases (id, account_key, use_case, workflow, team, team_basis, team_evidence, owner_titles, source_url, source_type, published, quote, independent, "
               "confidence, status, retrieved_at, validate_question, origin, created_at, superseded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
               [uid, key, use_case[:200], (workflow or "")[:800], team[:80], team_basis, (team_evidence or "")[:400], (owner_titles or "")[:200], source_url[:400],
                source_type if source_type in SOURCE_TYPES else "other", (published or "")[:20], (quote or "")[:400], 1 if independent else 0,
                confidence if confidence in ("high", "medium", "low") else "low", status, (retrieved_at or "")[:20], (validate_question or "")[:400], origin, now()])
    return uid


def load(db):
    """{account_key: [use cases]}, documented first, independent evidence first."""
    init(db)
    out = {}
    for r in db.rows("SELECT * FROM ra_usecases WHERE superseded = 0 ORDER BY created_at"):
        out.setdefault(r["account_key"], []).append(dict(r))
    for v in out.values():
        v.sort(key=lambda u: (u["status"] != "documented", not u["independent"], {"high": 0, "medium": 1, "low": 2}.get(u["confidence"], 3)))
    return out


def teams(ucs):
    """The teams the documented use cases point to, strongest evidence first: [(team, 'stated'|'inferred', count)]. Unknown teams are left out."""
    seen = {}
    for u in ucs:
        if u["status"] != "documented" or u["team"].lower() in ("", "unknown"):
            continue
        t = seen.setdefault(u["team"], {"stated": 0, "inferred": 0})
        t[u["team_basis"]] += 1
    return sorted(((k, "stated" if v["stated"] else "inferred", v["stated"] + v["inferred"]) for k, v in seen.items()), key=lambda x: (x[1] != "stated", -x[2], x[0]))


def band(title, seniority=""):
    """junior | mid | senior from a job title, for choosing who to talk to."""
    t = (title or "").lower()
    if re.search(r"\b(chief|ceo|cmo|cro|coo|cto|founder|co-?founder|president|svp|evp|vp|vice president|head of|head,|director)\b", t):
        return "senior"
    if re.search(r"\b(manager|lead|principal|staff|senior|sr\.?)\b", t):
        return "mid"
    if re.search(r"\b(associate|coordinator|specialist|analyst|representative|sdr|bdr|executive|intern|junior|jr\.?|engineer|advocate)\b", t):
        return "junior"
    return "mid"


def add_note(db, key, kind, note, origin="manual"):
    """What the research could not find or an important caveat (a company that stopped using it, a blocked source). kind: none_found | note."""
    db.execute("CREATE TABLE IF NOT EXISTS ra_uc_notes (id TEXT PRIMARY KEY, account_key TEXT, kind TEXT, note TEXT, origin TEXT, created_at TEXT)")
    note = (note or "").strip()
    if not note:
        raise ValueError("An empty note")
    if db.rows("SELECT id FROM ra_uc_notes WHERE account_key = ? AND kind = ? AND note = ?", [key, kind, note[:600]]):
        return
    db.execute("INSERT INTO ra_uc_notes (id, account_key, kind, note, origin, created_at) VALUES (?,?,?,?,?,?)", [new_id(), key, kind, note[:600], origin, now()])


def load_notes(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_uc_notes (id TEXT PRIMARY KEY, account_key TEXT, kind TEXT, note TEXT, origin TEXT, created_at TEXT)")
    out = {}
    for r in db.rows("SELECT * FROM ra_uc_notes ORDER BY created_at"):
        out.setdefault(r["account_key"], []).append(dict(r))
    return out
