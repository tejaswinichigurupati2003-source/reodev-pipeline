"""Warm-introduction research: leaders whose own public bios state a shared affiliation (IIT Kharagpur, ISB, Zolve, Oyo).

Only what a page states about a named person is stored, with the page and the words. Nothing is inferred from names, and private LinkedIn connections are never read.
The affiliation is VERIFIED when a source states it. The introduction PATH stays POTENTIAL until Reo.Dev names a leader who shares the affiliation (we do not know which
Reo.Dev leader holds which), and UNKNOWN when nothing was found or the company has not been researched.
"""
from ra_common import new_id, now

AFFILIATIONS = ("IIT Kharagpur", "ISB", "Zolve", "Oyo", "IIT Delhi", "IIIT Allahabad", "Scholr", "Phyllo", "Ninjacart", "Kuliza")   # the Reo.Dev leaders' claimed schools and employers: supplied, not yet verified


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_affiliations (id TEXT PRIMARY KEY, account_key TEXT, person TEXT, title TEXT, kind TEXT, affiliation TEXT, detail TEXT, source_url TEXT, "
               "quote TEXT, published TEXT, confidence TEXT, reo_contact TEXT, origin TEXT, created_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_aff_acct ON ra_affiliations (account_key)")


def add(db, key, person, title, kind, affiliation, detail, source_url, quote, published="", confidence="low", origin="manual"):
    init(db)
    person = (person or "").strip()
    if not person:
        raise ValueError("A person is needed")
    if not (source_url or "").strip().lower().startswith(("http://", "https://")):
        raise ValueError("A warm-introduction finding needs the page that states it")
    if not (quote or "").strip():
        raise ValueError("A warm-introduction finding needs the words from the page")
    if "linkedin.com" in source_url.lower():
        raise ValueError("LinkedIn pages are not read, so a LinkedIn page cannot be the source")
    if kind == "affiliation" and affiliation not in AFFILIATIONS:
        raise ValueError("Affiliation must be one of: " + ", ".join(AFFILIATIONS))
    if db.rows("SELECT id FROM ra_affiliations WHERE account_key = ? AND lower(person) = ? AND affiliation = ? AND source_url = ? AND superseded = 0", [key, person.lower(), affiliation or "", source_url]):
        return
    db.execute("INSERT INTO ra_affiliations (id, account_key, person, title, kind, affiliation, detail, source_url, quote, published, confidence, reo_contact, origin, created_at, superseded) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)", [new_id(), key, person[:120], (title or "")[:160], kind, affiliation or "", (detail or "")[:300], source_url[:400], quote[:300], (published or "")[:20],
                                                           confidence if confidence in ("high", "medium", "low") else "low", "", origin, now()])


def set_reo_contact(db, aff_id, name, source):
    """A person records which Reo.Dev leader shares the affiliation, with the source. That is what makes a path verified."""
    if not (name or "").strip() or not (source or "").strip():
        raise ValueError("Name the Reo.Dev leader and where you confirmed the shared affiliation")
    db.execute("UPDATE ra_affiliations SET reo_contact = ? WHERE id = ?", [f"{name.strip()} ({source.strip()})"[:300], aff_id])


def load(db):
    init(db)
    out = {}
    for r in db.rows("SELECT * FROM ra_affiliations WHERE superseded = 0 ORDER BY created_at"):
        out.setdefault(r["account_key"], []).append(dict(r))
    return out


def path_status(rows):
    """Verified (an affiliation and a named Reo.Dev leader who shares it), Potential (an affiliation is verified, no Reo.Dev leader named yet) or Unknown."""
    aff = [r for r in rows if r["kind"] == "affiliation"]
    if any(r.get("reo_contact") for r in aff):
        return "Verified"
    return "Potential" if aff or rows else "Unknown"
