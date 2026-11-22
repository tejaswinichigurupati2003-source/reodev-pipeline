"""Execution tracking for the campaign: one live record per account (owner, next action, due date, outreach status, response, meeting outcome, opportunity stage and a source-backed reason),
with every change kept in a history table. Recording a status here never sends anything: 'sent' means a person says they sent it.

Measurement keeps actual results apart from assumptions: a pipeline value is marked actual or assumed and the two are never added together.
"""
import strategy
from ra_common import new_id, now

STATUS = dict(strategy.OUTREACH_STATUS)
MEETING = dict(strategy.MEETING)
STAGE = dict(strategy.OPP_STAGE)
ADVANCED = ("qualified", "pilot", "proposal", "won", "lost")


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_exec (account_key TEXT PRIMARY KEY, owner TEXT, next_action TEXT, due_date TEXT, outreach_status TEXT, response TEXT, meeting_outcome TEXT, "
               "opp_stage TEXT, value REAL, value_kind TEXT, reason TEXT, reason_source TEXT, updated_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS ra_exec_history (id TEXT PRIMARY KEY, account_key TEXT, field TEXT, old TEXT, new TEXT, at TEXT)")


def load(db):
    init(db)
    return {r["account_key"]: dict(r) for r in db.rows("SELECT * FROM ra_exec")}


def save(db, key, owner="", next_action="", due_date="", outreach_status="not_started", response="", meeting_outcome="none", opp_stage="none", value="", value_kind="assumed", reason="", reason_source=""):
    init(db)
    if outreach_status not in STATUS or meeting_outcome not in MEETING or opp_stage not in STAGE:
        raise ValueError("Choose a status from the lists.")
    if due_date and len(due_date) != 10:
        raise ValueError("Use a due date like 2026-12-01.")
    if opp_stage in ADVANCED and not ((reason or "").strip() and (reason_source or "").strip().lower().startswith(("http://", "https://"))):
        raise ValueError("Moving an account to " + STAGE[opp_stage].lower() + " needs a reason and a source link for it.")
    try:
        val = float(value) if str(value).strip() != "" else None
    except ValueError:
        raise ValueError("The value must be a number.")
    if val is not None and val < 0:
        raise ValueError("The value cannot be negative.")
    kind = value_kind if value_kind in ("actual", "assumed") else "assumed"
    new = {"owner": owner.strip()[:80], "next_action": next_action.strip()[:300], "due_date": due_date, "outreach_status": outreach_status, "response": response.strip()[:500],
           "meeting_outcome": meeting_outcome, "opp_stage": opp_stage, "value": val, "value_kind": kind, "reason": reason.strip()[:400], "reason_source": reason_source.strip()[:400]}
    old = db.rows("SELECT * FROM ra_exec WHERE account_key = ?", [key])
    if old:
        o = dict(old[0])
        for f, v in new.items():
            if str(o.get(f) if o.get(f) is not None else "") != str(v if v is not None else ""):
                db.execute("INSERT INTO ra_exec_history (id, account_key, field, old, new, at) VALUES (?,?,?,?,?,?)", [new_id(), key, f, str(o.get(f) if o.get(f) is not None else ""), str(v if v is not None else ""), now()])
        db.execute("UPDATE ra_exec SET owner=?, next_action=?, due_date=?, outreach_status=?, response=?, meeting_outcome=?, opp_stage=?, value=?, value_kind=?, reason=?, reason_source=?, updated_at=? WHERE account_key = ?",
                   [new["owner"], new["next_action"], new["due_date"], new["outreach_status"], new["response"], new["meeting_outcome"], new["opp_stage"], new["value"], new["value_kind"], new["reason"], new["reason_source"], now(), key])
    else:
        db.execute("INSERT INTO ra_exec (account_key, owner, next_action, due_date, outreach_status, response, meeting_outcome, opp_stage, value, value_kind, reason, reason_source, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   [key, new["owner"], new["next_action"], new["due_date"], new["outreach_status"], new["response"], new["meeting_outcome"], new["opp_stage"], new["value"], new["value_kind"], new["reason"], new["reason_source"], now()])
        db.execute("INSERT INTO ra_exec_history (id, account_key, field, old, new, at) VALUES (?,?,?,?,?,?)", [new_id(), key, "created", "", outreach_status, now()])


def kpis(rows):
    """Measured from recorded statuses only. A rate with a zero denominator is None (not applicable yet), never 0%."""
    r = list(rows.values())
    sent = [x for x in r if x["outreach_status"] in ("sent", "replied", "no_reply")]
    replied = [x for x in r if x["outreach_status"] == "replied"]
    met = [x for x in r if x["meeting_outcome"] != "none"]
    held = [x for x in r if x["meeting_outcome"].startswith("held")]
    qual = [x for x in r if x["opp_stage"] in ("qualified", "pilot", "proposal", "won")]
    won = [x for x in r if x["opp_stage"] == "won"]
    lost = [x for x in r if x["opp_stage"] == "lost"]

    def rate(n, d):
        return round(100 * n / d, 1) if d else None
    pipe = lambda kind: round(sum(x["value"] or 0 for x in qual if x["value_kind"] == kind), 2)
    return {"accounts_tracked": len(r), "sent": len(sent), "replies": len(replied), "meetings": len(met), "held": len(held), "qualified": len(qual), "won": len(won), "lost": len(lost),
            "reply_rate": rate(len(replied), len(sent)), "meeting_rate": rate(len(met), len(sent)), "qualified_rate": rate(len(qual), len(held)), "win_rate": rate(len(won), len(won) + len(lost)),
            "pipeline_actual": pipe("actual"), "pipeline_assumed": pipe("assumed"), "acquired_arr": round(sum(x["value"] or 0 for x in won if x["value_kind"] == "actual"), 2)}
