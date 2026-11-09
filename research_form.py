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
# Kept short on purpose: people from companies will not write essays for strangers. These are the answers that matter most for
# segmenting accounts and judging how well today's setup serves them and how likely they are to switch; everything deeper is asked in a call (see interview.py).
QUESTIONS = [
    {"id": "n2", "title": "Which of these do you use today to spot developer interest?", "hint": "", "placeholder": "",
     "groups": [{"name": "tools", "label": "Tools you use today (tap any)", "options": ["Common Room", "Common Room (used before)", "Pocus", "Clay", "Apollo", "ZoomInfo", "HubSpot", "Spreadsheets", OTHER, "None"]}]},
    {"id": "n3", "title": "How would you feel if you could no longer use your main tool for this?", "hint": "", "placeholder": "",
     "groups": [{"name": "loss", "label": "If you could no longer use your main tool for this, how would you feel?", "kind": "select", "single": True,
                 "options": ["Very disappointed", "Somewhat disappointed", "Not disappointed", "I don’t use one"]}]},
    {"id": "n6", "title": "In the last two years, have you replaced or dropped a similar tool?", "hint": "", "placeholder": "",
     "groups": [{"name": "switched", "label": "In the last two years, have you replaced or dropped a similar tool?", "kind": "select", "single": True,
                 "options": ["Yes, replaced one", "Yes, dropped one without replacing it", "No", "Not sure"]}]},
    {"id": "n13", "title": "How well does your setup show you who is ready to buy?", "hint": "", "placeholder": "",
     "groups": [{"name": "fit", "label": "How well does your current setup show you which developers or companies are ready to buy?", "kind": "select", "single": True,
                 "options": ["Very well", "Fairly well", "Not very well", "Poorly", "We have no setup for this"]}]},
    {"id": "n14", "title": "What is the biggest gap in how you do this today?", "hint": "", "placeholder": "",
     "groups": [{"name": "gap", "label": "What is the biggest gap in how you do this today? (tap any)", "options": ["Data is not accurate", "Missing integrations", "Too much manual work", "Hard to prove results", "Too expensive", "Poor support", "Nothing major", OTHER]}]},
    {"id": "n15", "title": "When would you think about changing your current tool?", "hint": "", "placeholder": "",
     "groups": [{"name": "when", "label": "When would you think about changing your current tool?", "kind": "select", "single": True,
                 "options": ["In the next 3 months", "In the next 6 months", "In the next year", "Only if something changes", "I don’t plan to", "Not sure"]}]},
    {"id": "n4", "title": "If you could change one thing about how you find and act on developer interest, what would it be?", "hint": "", "placeholder": "In a few words", "line": True, "groups": []},
    {"id": "n10", "title": "Who else should we ask?", "hint": "", "placeholder": "", "groups": [], "referrals": True},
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
    "n7": "What would make you look at an alternative in the next year?",
    "n1": "Tell us about the last time your team used developer activity (sign-ups, GitHub, community) to decide who to contact. What happened?",
    "n5": "After a signal is spotted, who acts, and how does it reach sales?",
    "n8": "How important is it that a tool is built specifically for developer audiences, rather than being a general sales and marketing platform? Why?",
    "n9": "If you use or have used Common Room: what works best and what works worst?",
    "n11": "If you did look at another tool, what would you need to see before it was worth your time?",
    "n12": "Where do you usually hear about new tools, and what makes you reply to (or ignore) a vendor’s message?",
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
    for qid in LEGACY_IDS:  # answers saved by earlier versions of the form
        a = (parsed.get("answers") or {}).get(qid)
        if a and qid not in BY_ID:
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


# ---------------------------------------------------------------- the screens (three short ones)
ACTS = [("setup", "Your setup", "🧭"), ("work", "How it works", "🔄"), ("wrap", "Finish", "✅")]
SHOWN_PROFILE = ("function", "size", "sells")   # the profile taps shown; the rest stay defined so older responses still display


def _chips(field, label, options, multi):
    return {"field": field, "label": label, "options": options, "multi": multi}


def build_screens():
    """The ordered screens: a welcome, two short screens of taps (plus one optional line), and a finish with optional contact details.
    Anything deeper is asked in a call, which is arranged in the invitation message, not in this form."""
    prof = {g["name"]: g for g in PROFILE}
    setup = [_chips("p_" + n, prof[n]["label"], prof[n]["options"], False) for n in SHOWN_PROFILE]
    tools = BY_ID["n2"]["groups"][0]
    setup.append(_chips("n2_tools", tools["label"], tools["options"], True))
    working = []
    for qid, gname in (("n13", "fit"), ("n3", "loss"), ("n14", "gap"), ("n6", "switched"), ("n15", "when")):
        g = next(x for x in BY_ID[qid]["groups"] if x["name"] == gname)
        working.append(_chips(f"{qid}_{gname}", g["label"], g["options"], not g.get("single")))
    working.append({"field": "n4", "kind": "line", "label": BY_ID["n4"]["title"], "placeholder": BY_ID["n4"]["placeholder"]})
    return [{"id": "intro", "type": "intro", "act": None},
            {"id": "setup", "type": "taps", "act": "setup", "title": "About you and your tools", "heading": "Your setup", "hint": "Tap what fits. Skip anything.", "groups": setup},
            {"id": "working", "type": "taps", "act": "work", "title": "How it is working", "heading": "How it is working today", "hint": "Tap what fits. Skip anything.", "groups": working},
            {"id": "finish", "type": "finish", "act": "wrap", "title": "Finish"}]


def csv_columns():
    """Every column of the responses CSV, in a stable order: who, the one-tap answers, each question as one readable cell, then the
    analysis columns (one per tap group and one per typed answer, so they can be filtered and counted in a spreadsheet)."""
    cols = ["created_at", "name", "email", "company", "role", "cr_status", "consent", "availability"] + [f"p_{g['name']}" for g in FIELD_GROUPS]
    cols += [q["id"] for q in QUESTIONS] + [i for i in LEGACY_IDS if i not in BY_ID]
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
