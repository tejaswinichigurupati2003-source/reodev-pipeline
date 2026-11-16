"""People to interview, linked to a company's research profile.

Target: marketing operations and marketing growth people at verified Common Room customers, close to the tool's data, workflows or evaluation.
A person at a customer is not automatically a user: involvement is its own field, and "confirmed user" needs evidence.
A senior title is a flag to check involvement, never an automatic rejection.
"""
import re
from urllib.parse import quote_plus

from ra_common import need_url, new_id, now, today

STAGES = [("research_qualified", "Research Qualified"), ("contact_discovery", "Contact Discovery"), ("contact_qualification", "Contact Qualification"),
          ("ready", "Ready for Outreach"), ("sent", "Outreach Sent"), ("replied", "Replied"), ("scheduled", "Interview Scheduled"),
          ("completed", "Interview Completed"), ("disqualified", "Disqualified / No Response")]
STAGE_LABEL = dict(STAGES)
CONTACT_STAGES = [s for s, _ in STAGES[2:]]
PROGRESS = ["contact_qualification", "ready", "sent", "replied", "scheduled", "completed"]
COMPANY_STAGES = [("research", "Research"), ("contact_discovery", "Contact Discovery"), ("contact_qualification", "Contact Qualification"), ("ready", "Ready for Outreach"),
                  ("sent", "Outreach Sent"), ("replied", "Replied"), ("scheduled", "Interview Scheduled"), ("completed", "Interview Completed")]
COMPANY_STAGE_LABEL = dict(COMPANY_STAGES)
INVOLVEMENT = {"direct_user": "Direct user", "workflow_owner": "Workflow owner", "tool_evaluator": "Tool evaluator", "indirect": "Indirect stakeholder", "unknown": "Unknown"}
PRIORITY_LABEL = {1: "Priority 1: Marketing operations", 2: "Priority 2: Growth and demand generation", 3: "Priority 3: Adjacent role", 0: "Deprioritised", None: "Not a target role"}
LEARN = {1: "How the data and workflows run day to day, integration and data-quality limits, how ROI is measured, and who decides on the tool.",
         2: "How growth and demand programmes use the signals, what they report on, what is missing, and what would make them look at another tool.",
         3: "What they use the signals for in their own work and what gets in the way. Only relevant with evidence of direct involvement.",
         0: "Only if they own or evaluate the tool: budget, ROI and the decision to switch.", None: "Unclear. Check involvement before reaching out."}

_EXEC = re.compile(r"\b(ceo|cto|cmo|coo|cro|cfo|chief|founder|co-?founder|president|owner)\b", re.I)
_LEADER = re.compile(r"\b(svp|evp|vp|vice president|head of|head,|director|general manager)\b", re.I)
_TECH = re.compile(r"\b(engineer|developer|devrel|advocate|advocacy|evangelist|architect|sre|scientist)\b", re.I)
_P1 = re.compile(r"marketing operations|marketing ops|marketing technolog|martech|marketing systems|marketing automation|marketing analytics operations|mops", re.I)
_P2 = re.compile(r"growth marketing|marketing growth|growth manager|growth operations|growth ops|demand gen|lifecycle|growth specialist|growth analyst|growth lead|abm|account.based marketing|revenue operations.{0,30}(marketing|martech|tool|system)|(marketing|martech|tool|system).{0,30}revenue operations|revops.{0,30}(marketing|martech)|(marketing|martech).{0,30}revops", re.I)
_P3 = re.compile(r"developer marketing|product marketing|community marketing", re.I)
_SALES = re.compile(r"sales development|business development|\bsdr\b|\bbdr\b|account executive|account manager|sales manager|customer success|sales operations|enablement", re.I)
_COMMUNITY = re.compile(r"community|ecosystem|advocate|advocacy", re.I)
_REVOPS = re.compile(r"revenue operations|revops|gtm operations|gtm systems|go-to-market (operations|systems)", re.I)
_GROWTH = re.compile(r"(?<![a-z])growth(?![a-z])", re.I)
_IC = re.compile(r"\b(analyst|specialist|associate|coordinator|executive|representative|engineer)\b", re.I)
_MGR = re.compile(r"\b(manager|lead|principal|owner)\b", re.I)


def classify_role(title):
    """{'priority', 'seniority', 'function', 'note'}. priority: 1, 2, 3, 0 (deprioritised) or None (not a target role)."""
    t = (title or "").strip()
    if not t:
        return {"priority": None, "seniority": "Unknown", "function": "Unknown", "note": "No job title on file"}
    if _EXEC.search(t):
        sen = "Executive or founder"
    elif _LEADER.search(t):
        sen = "Senior leader"
    elif _MGR.search(t):
        sen = "Manager"
    elif _IC.search(t):
        sen = "Individual contributor"
    else:
        sen = "Unknown"
    mkt = _P1.search(t) or _P2.search(t)
    if sen == "Executive or founder":
        return {"priority": 0, "seniority": sen, "function": "Executive", "note": "Very senior; evaluate actual involvement before reaching out"}
    if _TECH.search(t) and not mkt:
        return {"priority": 0, "seniority": sen, "function": "Engineering or developer relations", "note": "Developer or engineering role without marketing tool ownership"}
    if re.search(r"\b(svp|evp|vp|vice president)\b", t, re.I) and not mkt:
        return {"priority": 0, "seniority": sen, "function": "Senior leadership", "note": "Very senior marketing or business leader; evaluate actual involvement"}
    if _P1.search(t):
        return {"priority": 1, "seniority": sen, "function": "Marketing operations", "note": "Senior leader: check hands-on involvement" if sen == "Senior leader" else ""}
    if _GROWTH.search(t) and not _TECH.search(t) and not _SALES.search(t) and not _P1.search(t) and not _P2.search(t):
        return {"priority": 2, "seniority": sen, "function": "Growth", "note": ("Senior leader: check hands-on involvement. " if sen == "Senior leader" else "") + "A growth role: confirm it covers marketing tooling"}
    if _P2.search(t):
        return {"priority": 2, "seniority": sen, "function": "Growth and demand generation", "note": "Senior leader: check hands-on involvement" if sen == "Senior leader" else ""}
    if _SALES.search(t) and not mkt:
        return {"priority": None, "seniority": sen, "function": "Sales or customer-facing", "note": "Sales role: not a marketing operations or growth role"}
    if _REVOPS.search(t) and not mkt:
        return {"priority": 3, "seniority": sen, "function": "Revenue or GTM operations", "note": "Include only if they own marketing tooling (check involvement)"}
    if _COMMUNITY.search(t) and not _P3.search(t):
        return {"priority": None, "seniority": sen, "function": "Community", "note": "Community role, not marketing operations or growth unless they also own the tooling"}
    if _P3.search(t):
        return {"priority": 3, "seniority": sen, "function": "Adjacent (product, developer or community marketing, GTM operations)", "note": "Include only with evidence of direct Common Room use"}
    return {"priority": None, "seniority": sen, "function": "Other", "note": "Not a marketing operations or growth role"}


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_contacts (id TEXT PRIMARY KEY, account_key TEXT, name TEXT, title TEXT, department TEXT, seniority TEXT, linkedin TEXT, "
               "email TEXT, email_source TEXT, employment_verification TEXT, involvement TEXT, involvement_evidence TEXT, evidence_url TEXT, workflows TEXT, "
               "interview_relevance TEXT, stage TEXT, notes TEXT, lead_key TEXT, origin TEXT, created_at TEXT, updated_at TEXT)")
    from ra_common import ensure_columns
    ensure_columns(db, "ra_contacts", {"response": "TEXT", "interview_notes": "TEXT", "outreach_message": "TEXT", "team": "TEXT", "seniority_band": "TEXT", "why_this_person": "TEXT", "location": "TEXT", "location_source": "TEXT", "linkedin_status": "TEXT", "linkedin_at": "TEXT"})
    db.execute("CREATE INDEX IF NOT EXISTS ra_contacts_acct ON ra_contacts (account_key)")


def add_contact(db, key, name, title, linkedin="", email="", email_source="", employment_verification="", involvement="unknown", involvement_evidence="",
                evidence_url="", workflows="", interview_relevance="", department="", stage="contact_qualification", notes="", lead_key="", origin="manual",
                team="", seniority_band="", why_this_person="", location="", location_source=""):
    name = (name or "").strip()[:120]
    if not name:
        raise ValueError("A contact needs a name")
    if linkedin and not linkedin.strip().lower().startswith(("http://", "https://")):
        raise ValueError("The LinkedIn address must be a web link")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
        raise ValueError("That does not look like an email address")
    if email and not (email_source or "").strip():
        raise ValueError("A professional email needs the public page it came from. Guessed addresses are not stored.")
    involvement = involvement if involvement in INVOLVEMENT else "unknown"
    if involvement in ("direct_user", "workflow_owner", "tool_evaluator") and not (evidence_url or "").strip():
        raise ValueError("A direct user, workflow owner or tool evaluator needs the source that shows it. Otherwise keep it Unknown.")
    if evidence_url:
        evidence_url = need_url(evidence_url, "Evidence of involvement")
    role = classify_role(title)
    dup = db.rows("SELECT id FROM ra_contacts WHERE account_key = ? AND lower(name) = ?", [key, name.lower()])
    if dup:
        raise ValueError(f"{name} is already on this company's list")
    db.execute("INSERT INTO ra_contacts (id, account_key, name, title, department, seniority, linkedin, email, email_source, employment_verification, involvement, "
               "involvement_evidence, evidence_url, workflows, interview_relevance, stage, notes, lead_key, origin, created_at, updated_at, team, seniority_band, why_this_person, location, location_source) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, name, (title or "").strip()[:160], (department or role["function"])[:120], role["seniority"], (linkedin or "").strip()[:300],
                (email or "").strip()[:200], (email_source or "").strip()[:300], (employment_verification or "").strip()[:300], involvement,
                (involvement_evidence or "").strip()[:400], evidence_url or "", (workflows or "").strip()[:400],
                (interview_relevance or LEARN[role["priority"]])[:500], stage if stage in STAGE_LABEL else "contact_qualification", (notes or "")[:500], lead_key or "", origin, now(), now(),
                (team or "").strip()[:80], seniority_band if seniority_band in ("junior", "mid", "senior") else "", (why_this_person or "")[:400],
                (location or "").strip()[:120], (location_source or "").strip()[:300] if (location or "").strip() else ""])


def set_stage(db, contact_id, stage):
    if stage not in CONTACT_STAGES:
        raise ValueError("Unknown stage")
    db.execute("UPDATE ra_contacts SET stage = ?, updated_at = ? WHERE id = ?", [stage, now(), contact_id])


def update_contact(db, contact_id, fields):
    """Correct a contact. Same rules as adding one (evidence is needed for involvement and email)."""
    cur = db.rows("SELECT * FROM ra_contacts WHERE id = ?", [contact_id])
    if not cur:
        raise ValueError("Contact not found")
    c = {**cur[0], **{k: (v or "").strip() for k, v in fields.items() if k in ("name", "title", "linkedin", "email", "email_source", "employment_verification", "involvement",
                                                                             "involvement_evidence", "evidence_url", "workflows", "interview_relevance", "notes", "response", "interview_notes", "outreach_message")}}
    if c["involvement"] in ("direct_user", "workflow_owner", "tool_evaluator") and not c["evidence_url"]:
        raise ValueError("A direct user, workflow owner or tool evaluator needs the source that shows it.")
    if c["email"] and not c["email_source"]:
        raise ValueError("A professional email needs the public page it came from.")
    role = classify_role(c["title"])
    db.execute("UPDATE ra_contacts SET name=?, title=?, linkedin=?, email=?, email_source=?, employment_verification=?, involvement=?, involvement_evidence=?, evidence_url=?, "
               "workflows=?, interview_relevance=?, notes=?, seniority=?, department=?, response=?, interview_notes=?, outreach_message=?, updated_at=? WHERE id=?",
               [c["name"], c["title"], c["linkedin"], c["email"], c["email_source"], c["employment_verification"], c["involvement"] if c["involvement"] in INVOLVEMENT else "unknown",
                c["involvement_evidence"], c["evidence_url"], c["workflows"], c["interview_relevance"] or LEARN[role["priority"]], c["notes"], role["seniority"], role["function"], c.get("response") or "", c.get("interview_notes") or "",
                c.get("outreach_message") or "", now(), contact_id])


def decorate(c):
    role = classify_role(c.get("title"))
    c["role"] = role
    c["priority_label"] = PRIORITY_LABEL[role["priority"]]
    c["involvement_label"] = INVOLVEMENT.get(c.get("involvement"), "Unknown")
    confirmed = c.get("involvement") == "direct_user" and bool(c.get("evidence_url"))
    c["confirmed_user"] = confirmed
    c["screening_note"] = "" if confirmed else "Not a confirmed Common Room user. Screen involvement on the call."
    c["interview_fit"], c["interview_fit_why"] = interview_fit(c, role)
    c["linkedin_search"] = "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(f"{c.get('name', '')} {c.get('company', '')}".strip())
    c["stage_label"] = STAGE_LABEL.get(c.get("stage"), "Contact Qualification")
    return c


def interview_fit(c, role):
    """How useful this person would be for a 15-minute interview, with the reasons. Strong needs a target role AND evidence they work with the tool."""
    hands_on = c.get("involvement") in ("direct_user", "workflow_owner", "tool_evaluator") and bool(c.get("evidence_url"))
    p, sen = role["priority"], role["seniority"]
    team = (c.get("team") or "").strip()
    if team:   # picked from the team the research says uses the tool
        why = [f"on the {team} team", "hands-on seniority" if sen in ("Individual contributor", "Manager", "Unknown") else "senior: check day-to-day involvement",
               "involvement evidenced" if hands_on else "involvement not evidenced"]
        if sen == "Executive or founder":
            return "Weak", "; ".join(why)
        return ("Strong" if hands_on and sen in ("Individual contributor", "Manager", "Unknown") else "Possible"), "; ".join(why)
    reasons = []
    if p in (1, 2):
        reasons.append("marketing operations or growth role" if p == 1 else "growth or demand generation role")
    elif p == 3:
        reasons.append("adjacent role")
    elif p == 0:
        reasons.append("deprioritised role")
    else:
        reasons.append("not a marketing operations or growth role")
    if sen in ("Individual contributor", "Manager"):
        reasons.append("hands-on seniority")
    elif sen in ("Senior leader", "Executive or founder"):
        reasons.append("senior: check day-to-day involvement")
    reasons.append("involvement evidenced" if hands_on else "involvement not evidenced")
    if p in (1, 2) and hands_on:
        return "Strong", "; ".join(reasons)
    if (p in (1, 2)) or (hands_on and p in (3, None) and sen not in ("Executive or founder",)):
        return "Possible", "; ".join(reasons)
    return "Weak", "; ".join(reasons)


def relevant(c):
    """A target contact: a marketing operations or growth / demand generation role, or an adjacent role (product, developer or community marketing, revenue
    operations) with evidence that they use, run or evaluate the tool. Someone in sales or customer success with evidence of use is a useful voice, but is
    not a target-role contact and does not make a company ready for outreach."""
    role = classify_role(c.get("title"))
    p = role["priority"]
    hands_on = c.get("involvement") in ("direct_user", "workflow_owner", "tool_evaluator") and bool(c.get("evidence_url"))
    if (c.get("team") or "").strip() and role["seniority"] != "Executive or founder":   # picked from the team the research says uses the tool
        return True
    return p in (1, 2) or (p == 3 and hands_on)


def involved(c):
    """Has evidence of using, running or evaluating the tool, whatever the role."""
    return c.get("involvement") in ("direct_user", "workflow_owner", "tool_evaluator") and bool(c.get("evidence_url"))


def draft(c, company, sender="Tejaswini", form_url="https://mesa-dev-research.vercel.app/research/marketing"):
    """A personalised request for 15 minutes. Never sent by the app. It only says they use Common Room when a source shows it."""
    first = (c.get("name") or "there").split()[0]
    role = classify_role(c.get("title"))
    area = (c.get("team") or "").strip().lower() or {1: "marketing operations", 2: "growth and demand generation", 3: "marketing"}.get(role["priority"], "your team")
    about = (f"how your team uses Common Room at {company}" if c.get("involvement") in ("direct_user", "workflow_owner", "tool_evaluator") and c.get("evidence_url")
             else f"how teams like yours run customer and community intelligence tools")
    subject = f"15 minutes on {area if area != 'your team' else 'how you work'} at {company}?"
    body = (f"Hi {first},\n\nI'm working on a project about how companies use customer and community data to decide where to focus. "
            f"Given your work in {area} at {company}, I'd value your first-hand view on {about}.\n\n"
            f"Could I ask for 15 minutes at a time that suits you? If a call is hard, this short form works too: {form_url}\n\n"
            f"Thank you,\n{sender}")
    note = f"Hi {first}, I'm working on a project on customer data tools. Could I ask for 15 minutes on your {area} work at {company}? Or this 2-min form: mesa-dev-research.vercel.app/research/marketing"
    if (c.get("team") or "").strip():   # picked from the team that uses the tool: a short student request, no survey link
        note = f"Hi {first}, I'm a student researching how teams use customer data tools. Could we connect? I'd value 15 minutes on your {area} work at {company}."
    if len(note) > 200:
        note = f"Hi {first}, I'm working on a project on how teams use customer data tools. Could I ask for 15 minutes on your work at {company}?"
    return {"subject": subject, "body": body, "linkedin_note": note[:200]}


LINKEDIN_STATUS = {"": "To send", "requested": "Request sent", "accepted": "Accepted", "skipped": "Skipped (wrong person or not found)"}


def set_linkedin(db, contact_id, status):
    """Where a LinkedIn connection request stands. Separate from the interview outreach stage: a connection request is not an interview request."""
    if status not in LINKEDIN_STATUS:
        raise ValueError("Unknown LinkedIn status")
    if not db.rows("SELECT id FROM ra_contacts WHERE id = ?", [contact_id]):
        raise ValueError("Unknown person")
    db.execute("UPDATE ra_contacts SET linkedin_status = ?, linkedin_at = ?, updated_at = ? WHERE id = ?", [status, now() if status else "", now(), contact_id])


def tag_team(db, key, name, team, band="", why="", workflows="", involvement="", involvement_evidence="", evidence_url="", location="", location_source=""):
    """A person already on the list: record the team the research points to and why they were picked. Never overwrites a value a person typed, and
    involvement is only raised when the source for it is supplied."""
    rows = db.rows("SELECT * FROM ra_contacts WHERE account_key = ? AND lower(name) = ?", [key, (name or "").strip().lower()])
    if not rows:
        return False
    c = rows[0]
    upd = {"team": (c.get("team") or team or "")[:80], "seniority_band": (c.get("seniority_band") or band or "") if (c.get("seniority_band") or band or "") in ("junior", "mid", "senior") else "",
           "why_this_person": (c.get("why_this_person") or why or "")[:400], "workflows": (c.get("workflows") or workflows or "")[:400]}
    if location and not c.get("location"):
        upd.update(location=location[:120], location_source=(location_source or "")[:300])
    if involvement in ("direct_user", "workflow_owner", "tool_evaluator") and evidence_url and c.get("involvement") in (None, "", "unknown", "indirect"):
        upd.update(involvement=involvement, involvement_evidence=(involvement_evidence or "")[:400], evidence_url=evidence_url)
    db.execute("UPDATE ra_contacts SET " + ", ".join(k + " = ?" for k in upd) + ", updated_at = ? WHERE id = ?", list(upd.values()) + [now(), c["id"]])
    return True
