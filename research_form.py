"""The research form's questions, in one place: the form page, the database, the responses page and the CSV all read this.

The core questions are tool-agnostic ("your current setup"), so they work for people who use any tool or none. Common Room
appears only as a status tap and one optional follow-up for people who use or have used it.
Quick-pick chips are neutral on purpose: they name things people already do, never a vendor, and never suggest an answer about the
future of any product. Pure code with no project imports, so the deployed dashboard can use it too.
"""
import json

MAX_TEXT = 2000
REFERRALS = 3
OPT_OUT = "Prefer not to say"
CR_STATUSES = ["I use it now", "I used it before", "I looked at it", "I have not used it"]

OTHER = "Other"
QUESTIONS = [
    {"id": "n1", "title": "Tell us about the last time your team used developer activity (sign-ups, GitHub, community) to decide who to contact. What happened?",
     "hint": "A short story is perfect: what you saw, who acted, what happened next.", "placeholder": "e.g. A few engineers from one company starred our repo and joined the community, so we...",
     "text_first": True,
     "groups": [{"name": "signals", "label": "Signals you rely on (tap any)", "options": ["Product sign-ups", "GitHub activity", "Docs visits", "Community activity", "Website visits", "Rep knowledge", "An intent data tool", OTHER]}]},
    {"id": "n2", "title": "Which tools do you use for this, how did you choose them, and what else did you look at?",
     "hint": "Who was involved, and what tipped the decision?", "placeholder": "",
     "groups": [{"name": "tools", "label": "Tools you use today (tap any)", "options": ["Common Room", "Pocus", "Clay", "Apollo", "ZoomInfo", "HubSpot", "Spreadsheets", OTHER, "None"]},
                {"name": "decider", "label": "Who has the final say on tools like this?", "kind": "select", "single": True,
                 "options": ["Me", "My manager", "Leadership or founders", "A buying committee", "Procurement or finance", "Not sure", OPT_OUT]}]},
    {"id": "n3", "title": "What does your current setup do that you’d hate to lose?",
     "hint": "", "placeholder": "",
     "groups": [{"name": "loss", "label": "If you could no longer use your main tool for this, how would you feel?", "kind": "select", "single": True,
                 "options": ["Very disappointed", "Somewhat disappointed", "Not disappointed", "I don’t use one"]}]},
    {"id": "n4", "title": "What’s the last thing you wished your tool did, or the last workaround you built?",
     "hint": "Tell us in your own words first. The taps below are only prompts.", "placeholder": "", "text_first": True,
     "groups": [{"name": "workarounds", "label": "Workarounds you use (tap any)", "options": ["Spreadsheets", "Manual exports", "Copy-paste into the CRM", "Custom scripts", "Data accuracy checks", "Reporting by hand", OTHER, "Nothing major"]}]},
    {"id": "n5", "title": "After a signal is spotted, who acts, and how does it reach sales?",
     "hint": "", "placeholder": "",
     "groups": [{"name": "crm", "label": "Which CRM do you use?", "kind": "select", "single": True,
                 "options": ["Salesforce", "HubSpot", "Pipedrive", "Attio", "Zoho", OTHER, "No CRM (spreadsheets)"]},
                {"name": "route", "label": "How it gets there (tap any)", "options": ["Native CRM sync", "CSV exports", "Zapier / webhooks", "Slack alerts", "Manual copy-paste", "It doesn’t reach sales", OTHER]}]},
    {"id": "n6", "title": "Have you replaced or dropped a similar tool in the last two years? What triggered it?",
     "hint": "If not, tell us what has kept you with what you have.", "placeholder": "",
     "groups": [{"name": "switched", "label": "In the last two years, have you replaced or dropped a similar tool?", "kind": "select", "single": True,
                 "options": ["Yes, replaced one", "Yes, dropped one without replacing it", "No", "Not sure"]}]},
    {"id": "n7", "title": "What would make you evaluate alternatives in the next year, and what would stop you?",
     "hint": "Tell us in your own words first. The taps below are only prompts.", "placeholder": "", "text_first": True,
     "groups": [{"name": "triggers", "label": "Would make me look (tap any)", "options": ["Pricing or packaging change", "Missing integration", "Support quality", "Roadmap fit", "Data accuracy", "New team or budget", "Contract renewal", OTHER]},
                {"name": "blockers", "label": "Would stop me (tap any)", "options": ["Contract term", "Integrations already in place", "Team habits", "Migration effort", "Security review", "No time", OTHER]}]},
    {"id": "n11", "title": "If you did look at another tool, what would you need to see before it was worth your time?",
     "hint": "Tell us in your own words first. The taps below are only prompts.", "placeholder": "", "text_first": True,
     "groups": [{"name": "proof", "label": "What would help most (tap any)", "options": ["A migration plan or help moving over", "A free pilot on our own data", "A side-by-side comparison", "Customers like us as references", "A live demo of our use case", "Security and compliance documents", "A time-limited offer", "Onboarding and support commitments", OTHER]}]},
    {"id": "n8", "title": "How important is it that a tool is built specifically for developer audiences, rather than being a general sales and marketing platform? Why?",
     "hint": "", "placeholder": "",
     "groups": [{"name": "focus", "label": "How important is a developer-specific tool?", "kind": "select", "single": True,
                 "options": ["Essential", "Helpful", "Doesn’t matter", "I prefer a general platform"]}]},
    {"id": "n9", "title": "If you use or have used Common Room: what works best and what works worst?",
     "hint": "Optional. Skip it if this doesn’t apply.", "placeholder": "", "optional_note": True,
     "only_if": ["now", "before"], "followup": True,
     "groups": [{"name": "renewal", "label": "Roughly when does it renew?", "kind": "select", "single": True, "only_if": ["now"],
                 "options": ["Before January", "January or February", "March to June", "July or later", "Month to month", "Not sure", OPT_OUT]}]},
    {"id": "n12", "title": "Where do you usually hear about new tools, and what makes you reply to (or ignore) a vendor’s message?",
     "hint": "", "placeholder": "",
     "groups": [{"name": "channels", "label": "Where you hear about tools (tap any)", "options": ["Peers or colleagues", "LinkedIn", "Vendor emails", "Communities or Slack groups", "Events or webinars", "Review sites like G2", "Search", "Newsletters or podcasts", OTHER]}]},
    {"id": "n10", "title": "Who else should we talk to?",
     "hint": "Only add people you are happy for us to contact. We will say you suggested them.", "placeholder": "", "groups": [], "referrals": True},
]
BY_ID = {q["id"]: q for q in QUESTIONS}

# Answers saved by the first version of the form keep their old ids, so older responses still display.
LEGACY_TITLES = {
    "q1": "How does your team use Common Room day to day, and who uses it?", "q2": "What decision or action does it help you make? Can you give a recent example?",
    "q3": "How did you choose it, and what else did you consider?", "q4": "What does it do well that you’d hate to lose?",
    "q5": "Where does it fall short, or what do you work around with spreadsheets or other tools?",
    "q6": "How do you currently know which developers or companies are ready to buy?", "q7": "How does the data reach sales or your CRM, and does that work smoothly?",
    "q8": "When does your contract renew, and who decides whether you keep the tool?", "q9": "What would make you evaluate an alternative, and what would stop you?",
    "q10": "Who else should we talk to?",
}
LEGACY_IDS = list(LEGACY_TITLES)

# One-tap questions on the first and last steps. Stored under "profile" in the answers.
PROFILE = [
    {"name": "function", "label": "Which team are you on?", "options": ["Marketing", "Sales", "Revenue operations", "DevRel / Community", "Product", "Engineering", "Founder / executive", "Other"]},
    {"name": "seniority", "label": "Which best describes your role?", "options": ["Hands-on specialist", "Team lead or manager", "Head of a team or function", "Executive or founder", "Prefer not to say"]},
    {"name": "size", "label": "Company size (people)", "options": ["1 to 10", "11 to 50", "51 to 200", "201 to 1,000", "More than 1,000"]},
    {"name": "sells", "label": "What does your company sell?", "options": ["A developer tool or API", "Open-source software or services", "Data or infrastructure", "Other business software (SaaS)", "Something else"]},
]
# The call and time-zone questions are no longer shown (calls are arranged in the invitation message). The definitions stay so
# responses saved while they existed still display and export.
CALL_YES = "A short call or meet (about 20 minutes)"
CALL_NO = "I can’t do a call, so I’ll fill in the survey"
CALL = {"name": "call", "label": "How would you like to take part?", "options": [CALL_YES, CALL_NO]}
SCHEDULE = [
    {"name": "window", "label": "Best time for a 20-minute call", "options": ["Weekday mornings", "Weekday afternoons", "Weekday evenings", "Flexible"]},
    {"name": "zone", "label": "Your time zone", "options": ["India (IST)", "UK (GMT/BST)", "Central Europe (CET)", "US Eastern", "US Central", "US Pacific", "Singapore / Asia Pacific", "Australia (AEST)", "Other"]},
]
FIELD_GROUPS = PROFILE + [CALL] + SCHEDULE


def _list(form, key):
    """All values for a form key: works with Flask's MultiDict (getlist) and with a plain dict."""
    if hasattr(form, "getlist"):
        return form.getlist(key)
    v = form.get(key)
    return v if isinstance(v, list) else ([v] if v else [])


def parse(form):
    """Turn the submitted form into {"answers": {...}, "quote_ok": bool}. Only known questions and known chip values survive,
    and every text is trimmed and length-capped, so nothing unexpected reaches the database."""
    answers = {}
    for q in QUESTIONS:
        entry = {}
        text = (form.get(q["id"]) or "").strip()[:MAX_TEXT]
        if text:
            entry["text"] = text
        chips = {}
        for g in q["groups"]:
            picked = [v for v in _list(form, f"{q['id']}_{g['name']}") if v in g["options"]]
            picked = list(dict.fromkeys(picked))  # no repeats, order kept
            if g.get("single"):
                picked = picked[:1]
            if OTHER in picked:   # "Other" comes with a typed answer: store it as "Other: what they typed"
                said = (form.get(f"{q['id']}_{g['name']}_other") or "").strip()[:100]
                if said:
                    picked = [f"{OTHER}: {said}" if v == OTHER else v for v in picked]
            if picked:
                chips[g["name"]] = picked
        if chips:
            entry["chips"] = chips
        if q.get("referrals"):
            refs = []
            for i in range(1, REFERRALS + 1):
                name = (form.get(f"ref_name_{i}") or "").strip()[:120]
                how = (form.get(f"ref_contact_{i}") or "").strip()[:200]
                if name or how:
                    refs.append({"name": name, "contact": how})
            if refs:
                entry["referrals"] = refs
        if entry:
            answers[q["id"]] = entry
    profile = {}
    for g in FIELD_GROUPS:
        v = (form.get(f"p_{g['name']}") or "").strip()
        if v in g["options"]:
            if v == OTHER:
                said = (form.get(f"p_{g['name']}_other") or "").strip()[:100]
                if said:
                    v = f"{OTHER}: {said}"
            profile[g["name"]] = v
    out = {"answers": answers, "quote_ok": (form.get("quote_ok") or "") == "yes"}
    if profile:
        out["profile"] = profile
    return out


def dumps(parsed):
    return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))


def loads(text):
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def qa_list(parsed):
    """For display: [(question title, text, [(group label, [chips])], referrals)] for the questions that were answered."""
    out = []
    for q in QUESTIONS:
        a = (parsed.get("answers") or {}).get(q["id"])
        if not a:
            continue
        groups = [(g["label"], a["chips"][g["name"]]) for g in q["groups"] if a.get("chips", {}).get(g["name"])]
        out.append({"id": q["id"], "title": q["title"], "text": a.get("text", ""), "groups": groups, "referrals": a.get("referrals", [])})
    for qid in LEGACY_IDS:  # answers saved by the first version of the form
        a = (parsed.get("answers") or {}).get(qid)
        if a:
            groups = [(name.replace("_", " ").capitalize(), vals) for name, vals in (a.get("chips") or {}).items()]
            out.append({"id": qid, "title": LEGACY_TITLES[qid], "text": a.get("text", ""), "groups": groups, "referrals": a.get("referrals", [])})
    return out


def profile_list(parsed):
    """For display: [(label, value)] for the dropdowns the person filled in."""
    p = parsed.get("profile") or {}
    return [(g["label"], p[g["name"]]) for g in FIELD_GROUPS if p.get(g["name"])]


def flatten(parsed):
    """One plain-text cell per question, for the CSV: 'answer text | Label: chip; chip | Referrals: name (how)'."""
    row = {}
    for item in qa_list(parsed):
        parts = [item["text"]] if item["text"] else []
        parts += [f"{label}: {'; '.join(chips)}" for label, chips in item["groups"]]
        if item["referrals"]:
            parts.append("Referrals: " + "; ".join(f"{r['name']} ({r['contact']})" if r["contact"] else r["name"] for r in item["referrals"]))
        row[item["id"]] = " | ".join(parts)
    for q in QUESTIONS:
        a = (parsed.get("answers") or {}).get(q["id"]) or {}
        row[q["id"] + "_text"] = a.get("text", "")
        for g in q["groups"]:
            row[f"{q['id']}_{g['name']}"] = "; ".join((a.get("chips") or {}).get(g["name"], []))
    row["quote_ok"] = "yes" if parsed.get("quote_ok") else ""
    for g in FIELD_GROUPS:
        row["p_" + g["name"]] = (parsed.get("profile") or {}).get(g["name"], "")
    return row


# ---------------------------------------------------------------- the screens (one question per screen, grouped into acts)
ACTS = [("about", "About you", "👋"), ("use", "How you work", "🧭"), ("gaps", "Gaps and signals", "🔍"),
        ("change", "Change", "🔄"), ("wrap", "Wrap up", "✅")]
ACT_OF = {"n1": "use", "n2": "use", "n3": "use", "n4": "gaps", "n5": "gaps", "n6": "change", "n7": "change", "n8": "change", "n9": "change", "n10": "wrap", "n11": "change", "n12": "change"}


def build_screens():
    """The ordered screens. Short single-choice questions get their own one-tap screen (they answer and move on); each main
    question then has one screen for its tap-to-select chips and its written answer. Any call or meeting is arranged in the
    invitation message, not in this form."""
    out = [{"id": "intro", "type": "intro", "act": None},
           {"id": "you", "type": "you", "act": "about", "title": "About you"}]
    for g in PROFILE:
        out.append({"id": "p_" + g["name"], "type": "single", "name": "p_" + g["name"], "label": g["label"], "options": g["options"], "act": "about"})
    out.append({"id": "cr_status", "type": "single", "name": "cr_status", "label": "Have you used Common Room?", "options": CR_STATUSES,
                "act": "about", "note": "Tap one. Only the last few questions depend on it."})
    for q in QUESTIONS:
        for g in q["groups"]:
            if g.get("kind") == "select":
                out.append({"id": f"{q['id']}_{g['name']}", "type": "single", "name": f"{q['id']}_{g['name']}", "label": g["label"],
                            "options": g["options"], "act": ACT_OF[q["id"]], "only_if": g.get("only_if"), "qid": q["id"], "followup": bool(q.get("followup"))})
        out.append({"id": q["id"], "type": "question", "q": q, "act": ACT_OF[q["id"]]})
    out.append({"id": "finish", "type": "finish", "act": "wrap", "title": "Review and send"})
    return out


def csv_columns():
    """Every column of the responses CSV, in a stable order: who, the one-tap answers, each question as one readable cell, then the
    analysis columns (one per tap group and one per typed answer, so they can be filtered and counted in a spreadsheet)."""
    cols = ["created_at", "name", "email", "company", "role", "cr_status", "consent", "availability"] + [f"p_{g['name']}" for g in FIELD_GROUPS]
    cols += [q["id"] for q in QUESTIONS] + LEGACY_IDS
    for q in QUESTIONS:
        cols.append(q["id"] + "_text")
        cols += [f"{q['id']}_{g['name']}" for g in q["groups"]]
    return cols + ["quote_ok"]


def _base(v):
    """'Other: something they typed' counts as plain 'Other' in the tally."""
    return OTHER if isinstance(v, str) and v.startswith(OTHER + ": ") else v


def tally(parsed_list, cr_list=()):
    """Counts of every one-tap and chip answer across responses: [{"title", "label", "n", "counts": [(option, count)]}].
    `n` is how many people answered that group, so percentages are of those who answered, not of everyone."""
    out = []

    def add(title, label, options, getter):
        counts, n = {o: 0 for o in options}, 0
        for item in getter:
            vals = [_base(v) for v in item if _base(v) in counts]
            n += 1 if vals else 0
            for v in vals:
                counts[v] += 1
        out.append({"title": title, "label": label, "n": n, "counts": [(o, counts[o]) for o in options]})

    add("About you", "Have you used Common Room?", CR_STATUSES, [[c] if c else [] for c in cr_list])
    for g in PROFILE:
        add("About you", g["label"], g["options"], [[(p.get("profile") or {}).get(g["name"])] for p in parsed_list])
    for q in QUESTIONS:
        for g in q["groups"]:
            add(q["title"], g["label"], g["options"], [((((p.get("answers") or {}).get(q["id"]) or {}).get("chips")) or {}).get(g["name"], []) for p in parsed_list])
    return out
