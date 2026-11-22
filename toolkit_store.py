"""Toolkit workflow: draft -> approved -> sent (or failed) -> replied -> meeting booked. A person approves; sending is gated; nothing is simulated.

Sending needs an email integration that is not configured here (set EMAIL_PROVIDER and its credentials). Until it is, 'Send' refuses and says why: it never
pretends to deliver. Before any send, send_gate() rechecks eligibility, the recipient, the approval, the content and duplicate sends.
"""
import json
import os
import re

import reo_customers
import toolkit
from ra_common import new_id, now

STATES = ["draft", "approved", "sent", "failed", "replied", "meeting_booked"]
LABEL = {"draft": "Draft", "approved": "Approved", "sent": "Sent", "failed": "Failed", "replied": "Replied", "meeting_booked": "Meeting booked"}
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_toolkits (id TEXT PRIMARY KEY, account_key TEXT, tier INTEGER, status TEXT, internal_md TEXT, sections_json TEXT, email_subject TEXT, email_body TEXT, "
               "recipient_name TEXT, recipient_email TEXT, recipient_source TEXT, approved_by TEXT, approved_at TEXT, content_hash TEXT, sent_at TEXT, error TEXT, outcome_note TEXT, "
               "created_at TEXT, updated_at TEXT, superseded INTEGER DEFAULT 0)")
    db.execute("CREATE INDEX IF NOT EXISTS ra_toolkits_acct ON ra_toolkits (account_key)")


def _hash(sections, subject, body):
    import hashlib
    return hashlib.sha256(json.dumps([sections, subject, body], sort_keys=True).encode()).hexdigest()[:16]


def generate(db, r):
    """Create (or regenerate) the draft for one ranked company row from gtm.build. Raises ValueError with the reasons when it must not be generated."""
    init(db)
    sections = toolkit.external_sections(r)   # raises ValueError when research is insufficient or the account is excluded
    toolkit.pdf_bytes(r)                       # raises if internal language would reach the external document
    email = toolkit.covering_email(r)
    db.execute("UPDATE ra_toolkits SET superseded = 1 WHERE account_key = ? AND status IN ('draft', 'approved')", [r["key"]])
    tid = new_id()
    db.execute("INSERT INTO ra_toolkits (id, account_key, tier, status, internal_md, sections_json, email_subject, email_body, recipient_name, recipient_email, recipient_source, approved_by, approved_at, "
               "content_hash, sent_at, error, outcome_note, created_at, updated_at, superseded) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
               [tid, r["key"], r["tier"] or 0, "draft", toolkit.internal_brief(r), json.dumps(sections), email["subject"], email["body"], "", "", "", "", "", _hash(sections, email["subject"], email["body"]),
                "", "", "", now(), now()])
    return tid


def latest(db, key):
    init(db)
    rows = db.rows("SELECT * FROM ra_toolkits WHERE account_key = ? AND superseded = 0 ORDER BY created_at DESC", [key])
    return dict(rows[0]) if rows else None


def edit(db, tid, subject, body, recipient_name, recipient_email, recipient_source):
    """Edit the covering email and the recipient. Any edit returns an approved toolkit to draft: it must be approved again."""
    t = db.rows("SELECT * FROM ra_toolkits WHERE id = ?", [tid])[0]
    if t["status"] in ("sent", "replied", "meeting_booked"):
        raise ValueError("A toolkit that was sent can no longer be edited. Generate a new draft.")
    if recipient_email and not EMAIL.fullmatch(recipient_email.strip()):
        raise ValueError("That does not look like an email address")
    if recipient_email and not (recipient_source or "").strip():
        raise ValueError("A recipient address needs the public page or source it came from. Guessed addresses are not accepted.")
    db.execute("UPDATE ra_toolkits SET email_subject = ?, email_body = ?, recipient_name = ?, recipient_email = ?, recipient_source = ?, status = 'draft', approved_by = '', approved_at = '', updated_at = ? WHERE id = ?",
               [subject.strip()[:200], body.strip()[:4000], (recipient_name or "").strip()[:120], (recipient_email or "").strip()[:200], (recipient_source or "").strip()[:300], now(), tid])


def approve(db, tid, approver):
    t = db.rows("SELECT * FROM ra_toolkits WHERE id = ?", [tid])[0]
    if t["status"] != "draft":
        raise ValueError("Only a draft can be approved")
    if "[First name]" in t["email_body"] or "[Sender name]" in t["email_body"] or "[Sender name]" in t["email_subject"]:
        raise ValueError("Fill in the placeholders ([First name], [Sender name]) before approving")
    db.execute("UPDATE ra_toolkits SET status = 'approved', approved_by = ?, approved_at = ?, content_hash = ?, updated_at = ? WHERE id = ?",
               [approver, now(), _hash(json.loads(t["sections_json"]), t["email_subject"], t["email_body"]), now(), tid])


def provider_configured():
    return bool(os.getenv("EMAIL_PROVIDER", "").strip())


def send_gate(db, tid, r):
    """Every reason this toolkit may not be sent now. Empty list means all checks passed. r is the account's current ranked row (re-evaluated at send time)."""
    t = db.rows("SELECT * FROM ra_toolkits WHERE id = ?", [tid])[0]
    why = []
    if r["elig"]["excluded"] or r["elig"]["review"]:
        why.append("Overlap with a Reo.Dev customer: " + r["elig"]["label"])
    elif not r["elig"]["sendable"]:
        why.append("Reo.Dev overlap is unknown (its customer list is not available): a person must record the overlap check, with a source, before any send")
    if t["status"] != "approved" or not t["approved_by"]:
        why.append("Not approved by a person")
    elif _hash(json.loads(t["sections_json"]), t["email_subject"], t["email_body"]) != t["content_hash"]:
        why.append("Content changed after approval")
    if not EMAIL.fullmatch((t["recipient_email"] or "").strip()) or not (t["recipient_source"] or "").strip():
        why.append("No valid recipient with a source")
    if db.rows("SELECT id FROM ra_toolkits WHERE account_key = ? AND status IN ('sent', 'replied', 'meeting_booked') AND lower(recipient_email) = ? AND id <> ?",
               [t["account_key"], (t["recipient_email"] or "").lower(), tid]):
        why.append("Duplicate: this recipient already received a toolkit")
    try:
        toolkit.external_sections(r)
    except ValueError as e:
        why.append("Research no longer sufficient: " + str(e))
    if not provider_configured():
        why.append("No email integration is configured (set EMAIL_PROVIDER and its credentials). Nothing is sent or simulated")
    return why


def set_outcome(db, tid, status, note=""):
    if status not in ("replied", "meeting_booked", "failed"):
        raise ValueError("Unknown outcome")
    t = db.rows("SELECT status FROM ra_toolkits WHERE id = ?", [tid])[0]
    if t["status"] not in ("sent", "replied", "meeting_booked") and status != "failed":
        raise ValueError("Only a toolkit that was sent has an outcome to track")
    db.execute("UPDATE ra_toolkits SET status = ?, outcome_note = ?, updated_at = ? WHERE id = ?", [status, (note or "")[:300], now(), tid])
