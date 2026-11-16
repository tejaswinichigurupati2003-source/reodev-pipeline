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


# ---------------------------------------------------------------- the second form: marketing operations and growth people
# The first form (above) was written for developer teams. The research now targets the people who run, measure and buy customer-signal tools: marketing
# operations, growth and demand generation. It asks about the same five questions (opportunity, what could change, what would make a different tool
# worth trying, how to reach people, how it turns into revenue) in marketing's terms. It never mentions Zoom, an acquisition or what any vendor will do:
# people are asked about change in general, so what we hear is evidence and not agreement with a hypothesis.
MKT_TOOLS = ["Common Room", "Common Room (used before)", "Pocus", "Clay", "Apollo", "ZoomInfo", "6sense", "Koala", "HubSpot", "Spreadsheets", OTHER, "None"]
MKT_QUESTIONS = [
    {"id": "m1", "title": "Which tools do you use today to spot interest from accounts or communities?", "hint": "", "placeholder": "",
     "groups": [{"name": "tools", "label": "Tools you use today (tap any)", "options": MKT_TOOLS}]},
    {"id": "m2", "title": "How long has your team used Common Room?", "hint": "", "placeholder": "",
     "groups": [{"name": "tenure", "label": "How long has your team used Common Room?", "kind": "select", "single": True,
                 "options": ["Less than 1 year", "1 to 2 years", "More than 2 years", "We have not used it", "Not sure"]}]},
    {"id": "m3", "title": "What does your team use it for?", "hint": "", "placeholder": "",
     "groups": [{"name": "uses", "label": "What does your team use it for? (tap any)",
                 "options": ["Finding in-market accounts", "Prospecting and outreach lists", "Alerting sales to activity", "Tracking community or developer activity", "Reporting and attribution", "Enriching CRM data", "Identifying website visitors and sign-ups", OTHER, "We do not use it"]}]},
    {"id": "m4", "title": "How easy is it to show the return on it?", "hint": "", "placeholder": "",
     "groups": [{"name": "roi", "label": "How easy is it to show the return on your main tool for this?", "kind": "select", "single": True,
                 "options": ["Easy", "Possible with effort", "Hard", "We do not measure it", "Not sure"]}]},
    {"id": "m5", "title": "What is the biggest gap in how you do this today?", "hint": "", "placeholder": "",
     "groups": [{"name": "gap", "label": "What is the biggest gap in how you do this today? (tap any)",
                 "options": ["Data is not accurate", "Missing integrations", "Reporting and attribution", "Hard to set up or maintain", "Hard for the wider team to use", "Too expensive", "Poor support", "Nothing major", OTHER]}]},
    {"id": "m6", "title": "When would you next review your tools for this?", "hint": "", "placeholder": "",
     "groups": [{"name": "when", "label": "When would you next review the tools you use for this?", "kind": "select", "single": True,
                 "options": ["At my next renewal", "In the next 6 months", "In the next year", "Only if something changes", "I do not plan to", "Not sure"]}]},
    {"id": "m7", "title": "What would make you evaluate an alternative?", "hint": "", "placeholder": "",
     "groups": [{"name": "trigger", "label": "What would make you look at an alternative? (tap any)",
                 "options": ["A price rise at renewal", "A missing integration", "Data quality problems", "Low adoption on my team", "A change in ownership or product direction", "Better results elsewhere", "A change in my team or leadership", "Nothing would", OTHER]}]},
    {"id": "m8", "title": "What would you need to see before trying another tool?", "hint": "", "placeholder": "",
     "groups": [{"name": "proof", "label": "What would you need to see before trying another tool? (tap any)",
                 "options": ["A free pilot on our own data", "Migration help", "Proof from similar companies", "Fit with our HubSpot or Salesforce setup", "Clear pricing", "A security and compliance review", "Nothing would", OTHER]}]},
    {"id": "m9", "title": "If you could change one thing about how you find and act on customer signals, what would it be?", "hint": "", "placeholder": "In a few words", "line": True, "groups": []},
    {"id": "m10", "title": "Who else should we ask?", "hint": "", "placeholder": "", "groups": [], "referrals": True},
]
MKT_BY_ID = {q["id"]: q for q in MKT_QUESTIONS}
MKT_PROFILE = [
    {"name": "function", "label": "Which team are you on?", "options": ["Marketing operations", "Growth or demand generation", "Lifecycle or product marketing", "Developer or community marketing", "Revenue operations", "Sales", "Founder / executive", OTHER]},
    {"name": "seniority", "label": "Which best describes your role?", "options": ["Hands-on specialist", "Team lead or manager", "Head of a team or function", "Executive or founder", "Prefer not to say"]},
    {"name": "size", "label": "Company size (people)", "options": ["1 to 10", "11 to 50", "51 to 200", "201 to 1,000", "More than 1,000"]},
]
MKT_SHOWN = ("function", "seniority", "size")

VARIANTS = {
    "developers": {"label": "For developers", "questions": QUESTIONS, "by_id": BY_ID, "profile": PROFILE, "field_groups": FIELD_GROUPS, "tools_qid": "n2", "legacy": True,
                   "path": "/research", "ticket": "reodev-research-draft-v3"},
    "marketing": {"label": "For marketing operations and growth", "questions": MKT_QUESTIONS, "by_id": MKT_BY_ID, "profile": MKT_PROFILE, "field_groups": MKT_PROFILE, "tools_qid": "m1",
                  "legacy": False, "path": "/research/marketing", "ticket": "reodev-research-draft-mkt-v1"},
}
DEFAULT_VARIANT = "developers"


def _variant(name):
    return VARIANTS.get(name) or VARIANTS[DEFAULT_VARIANT]


def _list(form, key):
    """All values for a form key: works with Flask's MultiDict (getlist) and with a plain dict."""
    if hasattr(form, "getlist"):
        return form.getlist(key)
    v = form.get(key)
    return v if isinstance(v, list) else ([v] if v else [])


def parse(form, variant=DEFAULT_VARIANT):
    """Turn the submitted form into {"answers": {...}, "quote_ok": bool, "variant": name}. Only known questions and known chip values survive,
    and every text is trimmed and length-capped, so nothing unexpected reaches the database."""
    V = _variant(variant)
    answers = {}
    for q in V["questions"]:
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
    for g in V["field_groups"]:
        v = (form.get(f"p_{g['name']}") or "").strip()
        if v in g["options"]:
            if v == OTHER:
                said = (form.get(f"p_{g['name']}_other") or "").strip()[:100]
                if said:
                    v = f"{OTHER}: {said}"
            profile[g["name"]] = v
    out = {"answers": answers, "quote_ok": (form.get("quote_ok") or "") == "yes", "variant": variant if variant in VARIANTS else DEFAULT_VARIANT}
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


def variant_of(parsed):
    """Answers saved before the second form existed carry no variant: they are from the developer form."""
    return parsed.get("variant") if parsed.get("variant") in VARIANTS else DEFAULT_VARIANT


def qa_list(parsed):
    """For display: [(question title, text, [(group label, [chips])], referrals)] for the questions that were answered."""
    V = _variant(variant_of(parsed))
    out = []
    for q in V["questions"]:
        a = (parsed.get("answers") or {}).get(q["id"])
        if not a:
            continue
        groups = [(g["label"], a["chips"][g["name"]]) for g in q["groups"] if a.get("chips", {}).get(g["name"])]
        out.append({"id": q["id"], "title": q["title"], "text": a.get("text", ""), "groups": groups, "referrals": a.get("referrals", [])})
    if V["legacy"]:
        for qid in LEGACY_IDS:  # answers saved by earlier versions of the form
            a = (parsed.get("answers") or {}).get(qid)
            if a and qid not in V["by_id"]:
                groups = [(name.replace("_", " ").capitalize(), vals) for name, vals in (a.get("chips") or {}).items()]
                out.append({"id": qid, "title": LEGACY_TITLES[qid], "text": a.get("text", ""), "groups": groups, "referrals": a.get("referrals", [])})
    return out


def profile_list(parsed):
    """For display: [(label, value)] for the dropdowns the person filled in."""
    p = parsed.get("profile") or {}
    return [(g["label"], p[g["name"]]) for g in _variant(variant_of(parsed))["field_groups"] if p.get(g["name"])]


def flatten(parsed):
    """One plain-text cell per question, for the CSV: 'answer text | Label: chip; chip | Referrals: name (how)'."""
    V = _variant(variant_of(parsed))
    row = {"variant": variant_of(parsed)}
    for item in qa_list(parsed):
        parts = [item["text"]] if item["text"] else []
        parts += [f"{label}: {'; '.join(chips)}" for label, chips in item["groups"]]
        if item["referrals"]:
            parts.append("Referrals: " + "; ".join(f"{r['name']} ({r['contact']})" if r["contact"] else r["name"] for r in item["referrals"]))
        row[item["id"]] = " | ".join(parts)
    for q in V["questions"]:
        a = (parsed.get("answers") or {}).get(q["id"]) or {}
        row[q["id"] + "_text"] = a.get("text", "")
        for g in q["groups"]:
            row[f"{q['id']}_{g['name']}"] = "; ".join((a.get("chips") or {}).get(g["name"], []))
    row["quote_ok"] = "yes" if parsed.get("quote_ok") else ""
    for g in V["field_groups"]:
        row["p_" + g["name"]] = (parsed.get("profile") or {}).get(g["name"], "")
    return row


# ---------------------------------------------------------------- the screens (three short ones)
ACTS = [("setup", "Your setup", "\U0001f9ed"), ("work", "How it works", "\U0001f504"), ("wrap", "Finish", "\u2705")]
SHOWN_PROFILE = ("function", "size", "sells")   # the profile taps shown; the rest stay defined so older responses still display

COPY = {
    "developers": {"tag": "Student research \u00b7 case company: Reo.Dev", "headline": "How do you find your next developer customer?",
                   "lead": "A few quick taps about the tools your team uses. About two minutes.", "title": "A short research conversation"},
    "marketing": {"tag": "Student research \u00b7 case company: Reo.Dev", "headline": "How does your team decide which accounts to go after?",
                  "lead": "A few quick taps about how your team spots interest from accounts and communities, and how well that works. About three minutes.",
                  "title": "A short research conversation for marketing and growth teams"},
}


def _chips(field, label, options, multi):
    return {"field": field, "label": label, "options": options, "multi": multi}


def build_screens(variant=DEFAULT_VARIANT):
    """The ordered screens: a welcome, two short screens of taps (plus one optional line), and a finish with optional contact details.
    Anything deeper is asked in a call, which is arranged in the invitation message, not in this form."""
    if variant == "marketing":
        prof = {g["name"]: g for g in MKT_PROFILE}
        setup = [_chips("p_" + n, prof[n]["label"], prof[n]["options"], False) for n in MKT_SHOWN]
        for qid in ("m1", "m2", "m3"):
            g = MKT_BY_ID[qid]["groups"][0]
            setup.append(_chips(f"{qid}_{g['name']}", g["label"], g["options"], not g.get("single")))
        working = []
        for qid in ("m4", "m5", "m6", "m7", "m8"):
            g = MKT_BY_ID[qid]["groups"][0]
            working.append(_chips(f"{qid}_{g['name']}", g["label"], g["options"], not g.get("single")))
        working.append({"field": "m9", "kind": "line", "label": MKT_BY_ID["m9"]["title"], "placeholder": MKT_BY_ID["m9"]["placeholder"]})
        return [{"id": "intro", "type": "intro", "act": None},
                {"id": "setup", "type": "taps", "act": "setup", "title": "About you and your tools", "heading": "Your setup", "hint": "Tap what fits. Skip anything.", "groups": setup},
                {"id": "working", "type": "taps", "act": "work", "title": "How it is working", "heading": "How it is working today", "hint": "Tap what fits. Skip anything.", "groups": working},
                {"id": "finish", "type": "finish", "act": "wrap", "title": "Finish"}]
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
    analysis columns (one per tap group and one per typed answer, so they can be filtered and counted in a spreadsheet). Both forms share one file;
    the `variant` column says which form a row came from."""
    names = list(dict.fromkeys([g["name"] for g in FIELD_GROUPS] + [g["name"] for g in MKT_PROFILE]))
    cols = ["created_at", "variant", "name", "email", "company", "role", "cr_status", "consent", "availability"] + [f"p_{n}" for n in names]
    cols += [q["id"] for q in QUESTIONS] + [i for i in LEGACY_IDS if i not in BY_ID] + [q["id"] for q in MKT_QUESTIONS]
    for q in QUESTIONS + MKT_QUESTIONS:
        cols.append(q["id"] + "_text")
        cols += [f"{q['id']}_{g['name']}" for g in q["groups"]]
    return cols + ["quote_ok"]


def _base(v):
    """'Other: something they typed' counts as plain 'Other' in the tally."""
    return OTHER if isinstance(v, str) and v.startswith(OTHER + ": ") else v


def tally(parsed_list, cr_list=(), variant=DEFAULT_VARIANT):
    """Counts of every one-tap and chip answer across the responses to ONE form: [{"title", "label", "n", "counts": [(option, count)]}].
    `n` is how many people answered that group, so percentages are of those who answered, not of everyone."""
    V = _variant(variant)
    pairs = [(p, (list(cr_list) + [None] * len(parsed_list))[i]) for i, p in enumerate(parsed_list) if variant_of(p) == variant]
    parsed_list = [p for p, _ in pairs]
    cr_list = [c for _, c in pairs]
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
    for g in V["profile"]:
        add("About you", g["label"], g["options"], [[(p.get("profile") or {}).get(g["name"])] for p in parsed_list])
    for q in V["questions"]:
        for g in q["groups"]:
            add(q["title"], g["label"], g["options"], [((((p.get("answers") or {}).get(q["id"]) or {}).get("chips")) or {}).get(g["name"], []) for p in parsed_list])
    return out
