"""Interview questions and invitation text for the research conversations.

The CORE questions follow the research form (/research) in the same order and wording, so call answers and form answers can be compared.
Built from the Mesa Business Strategy Lab brief (Reo.Dev: winning market share after a competitor acquisition):
  A. Where is the opportunity?   -> who uses what, who decides, renewal timing
  B. What is likely to change?   -> switching triggers and barriers, tested WITHOUT leading the person
  C. Why choose Reo.Dev?         -> what would make an evaluation worthwhile, proof, offers
  D. How to reach and convert?   -> channels, who is involved, how they like to be approached
  E. Revenue                     -> budget, deal size, speed
Rules baked in (from the brief's credibility constraint):
  * Never state or imply anything about Zoom, an acquisition, or what a vendor will do. Ask about change in general,
    and about the person's own past experience, so answers are evidence and not agreement with our hypothesis.
  * Open questions only, one at a time. Ask permission before recording or quoting.
  * This is research: no pitch in the call. Invitations disclose that the project's case company is Reo.Dev.
Everything here is plain text with {placeholders}: no model is involved, so output is predictable.
"""
import re

import personas

CORE = [
    ("1. Warm-up (2 min)", [
        "Could you walk me through your role and what your team at {company} is responsible for?",
    ]),
    ("2. The last time you acted on developer activity (5 min)", [
        "Tell me about the last time your team used developer activity (sign-ups, GitHub, community) to decide who to contact. What happened?",
        "Which signals do you trust, and which do you ignore?",
    ]),
    ("3. Tools and how you chose them (4 min)", [
        "Which tools do you use for this today, how did you choose them, and what else did you look at? Who was involved?",
        "If you could no longer use your main tool, how would you feel: very, somewhat or not disappointed? What would you miss most?",
    ]),
    ("4. Gaps and workarounds (4 min)", [
        "What is the last thing you wished your tool did, or the last workaround you built? (Let them answer first, then prompt: spreadsheets, exports, scripts, CRM copy-paste.)",
        "After a signal is spotted, who acts, and how does it reach sales? Where does it get lost?",
    ]),
    ("5. Change and switching (5 min)", [
        "Have you replaced or dropped a similar tool in the last two years? What triggered it?",
        "If not, what has kept you with what you have (contracts, integrations, habits, migration effort, time)?",
        "What would make you evaluate alternatives in the next year, and what would stop you? (Open first; only prompt after they answer.)",
        "If you did look at another tool, what would you need to see before it was worth your time? (Let them answer first, then prompt: migration help, a pilot, a comparison, references, a demo, security documents, an offer.)",
    ]),
    ("6. Focus, channels and who decides (4 min)", [
        "How important is it that a tool is built specifically for developer audiences, rather than being a general sales and marketing platform? Why?",
        "Where do you usually hear about new tools, and what makes you reply to (or ignore) a vendor's message?",
        "Who has the final say on tools like this, and who else is involved (RevOps, security, finance, engineering, leadership)?",
    ]),
    ("7. Close (2 min)", [
        "Is there anything I did not ask that I should have?",
        "Who else, at your company or elsewhere, would give me a different view? Would you introduce me?",
        "May I quote you anonymously in our write-up? May I follow up with a couple of short questions?",
    ]),
]

# Extra questions depending on whether the person uses the tool the project is about.
USAGE = {
    "current": ["You use it today: what made you choose it over the alternatives you looked at?",
                "How deeply is it wired into your CRM, alerts and reporting? How hard would it be to replace?",
                "Roughly when does it renew, and who decides whether you keep it? (Optional: skip if they would rather not say.)"],
    "past": ["You used it before: what made you stop? What replaced it?",
             "Looking back, what would have made you stay?"],
    "evaluated": ["You looked at it but did not buy: what decided it?"],
    "never": ["You have not used a dedicated tool for this: how do you cover the need today, and what has held you back?"],
}

PERSONA = {
    "DevRel / Community / Developer Marketing": [
        "Which developer signals do you trust (stars, docs visits, installs, community activity, event leads)? Which do you ignore?",
        "How do you connect community activity to pipeline or revenue today? What gets lost between community and sales?",
        "How do you share findings with sales: reports, alerts, meetings?",
    ],
    "Growth / Demand Gen / Marketing leader": [
        "How does a free sign-up or an open-source user become a paying customer at {company}? Where does it stall?",
        "Which signals decide which accounts get marketing or sales attention? Who built that scoring?",
        "How do you decide where the next marketing dollar goes? What do you need to see to move budget?",
    ],
    "RevOps / GTM Ops / Sales leader": [
        "How does product and community data reach your CRM today? Who maintains that pipeline?",
        "What would a migration involve for you (data, integrations, retraining, security review)? How long would it take?",
        "How do reps use the signals day to day, and how do you know they do?",
    ],
    "Founder / CEO": [
        "What are your top go-to-market priorities this year, and where does developer-led demand fit?",
        "How do you decide between building something in-house and buying a tool? What budget range is realistic?",
    ],
    "General": [
        "What does a typical week look like for you when it comes to finding and following up with developer-led leads?",
    ],
}

SIGNOFF = "Thank you again. I will send a short summary of what I learned if you would like one."


def persona_key(persona, title):
    """Map a lead's persona (or, for people found by name, their title) to one of PERSONA's keys."""
    if persona in PERSONA:
        return persona
    tier = personas.classify(title or "")
    return tier[1] if tier and tier[1] in PERSONA else "General"


def _fill(text, ctx):
    return re.sub(r"\{(\w+)\}", lambda m: ctx.get(m.group(1), m.group(0)), text)


def build_guide(lead, usage=None):
    """The interview plan for one lead. `usage` is one of USAGE's keys or None (ask it first)."""
    company = lead.get("company") or "your company"
    name = lead.get("contact_name") or ""
    pk = persona_key(lead.get("persona"), lead.get("contact_title"))
    ctx = {"company": company, "first_name": (name.split() or ["there"])[0]}
    sections = [(h, [_fill(q, ctx) for q in qs]) for h, qs in CORE]
    sections.insert(3, ("3b. Do they use Common Room? (ask after the tool questions, then pick the branch)", [
        "Have you used Common Room? Ask this after the tool questions, not before. (current user / used before / looked at it / never) Then use the matching branch below."]))
    branches = {k: [_fill(q, ctx) for q in v] for k, v in USAGE.items()}
    persona_qs = [_fill(q, ctx) for q in PERSONA[pk]]
    context = []
    if lead.get("company_type"):
        context.append(f"{company}: {lead['company_type'].replace('_', ' ')}" + (f", headcount {lead['headcount']}" if lead.get("headcount") else ""))
    if lead.get("devrel_evidence"):
        context.append("Public developer-community signal: " + lead["devrel_evidence"].split(" | ")[0][:300])
    if lead.get("how_identified"):
        context.append("How we found them: " + lead["how_identified"])
    if lead.get("persona") == personas.KNOWN_USER_PERSONA:
        context.append("They are quoted on Common Room's public customers page, so they very likely use it. Do not mention that page "
                       "unless they bring it up; ask the usage question as normal.")
    return {"name": name or "(no contact yet)", "title": lead.get("contact_title") or "", "company": company, "persona": pk,
            "context": context, "sections": sections, "branches": branches, "persona_questions": persona_qs, "signoff": SIGNOFF,
            "usage": usage}


def invite(lead, form_url, sender, note=""):
    """(subject, email_body, linkedin_message). Written by students about a project: never as Reo.Dev, never a pitch.
    It is upfront that Reo.Dev is the project's case company, and that the sender is a student and not a Reo.Dev employee."""
    name = lead.get("contact_name") or ""
    first = (name.split() or ["there"])[0]
    company = lead.get("company") or "your company"
    role = lead.get("contact_title")
    about = f"your experience as {role} at {company}" if role else f"your experience at {company}"
    subject = f"Student research: 20 minutes on developer signals at {company}"
    body = (f"Hi {first},\n\n"
            "I am a student at Mesa School of Business working on a strategy project about how developer-focused companies "
            "find and act on developer activity (GitHub, docs, community, sign-ups). " + note +
            "The project's case company is Reo.Dev, but I am a student, not a Reo.Dev employee, and this is research, not a sales call.\n\n"
            f"Would you be open to a 20-minute chat about {about}? Just reply with a time that suits you and I will fit around it.\n\n"
            f"If a call is hard, a two-minute survey works too, and you can skip anything: {form_url}\n\n"
            "Results go to our instructors and the case company in combined form only, never by name.\n\n"
            f"Thank you,\n{sender}\nMesa School of Business")
    linkedin = (f"Hi {first}, I am a Mesa School of Business student working on a project about how developer-focused companies use "
                f"developer activity data (the case company is Reo.Dev, but I am a student, not an employee, and this is not a sales call). "
                f"Could we have a 20-minute chat about your work at {company}? If a call is hard, a two-minute survey works too: {form_url}")
    return subject, body, linkedin


def invite_short(lead, form_url, sender):
    """(subject, body) of the very short first email: the call first, and the two-minute survey link as the fallback. The fuller details
    (that the case company is Reo.Dev, that the sender is a student and not an employee, who sees the results) are on the survey page and
    go in the second message once the person replies."""
    name = lead.get("contact_name") or ""
    first = (name.split() or ["there"])[0]
    company = lead.get("company") or "your company"
    role = (lead.get("contact_title") or "").strip()
    about = f"your work as {role} at {company}" if role and len(role) <= 45 else f"your work at {company}"
    subject = f"Student research: 20 minutes on developer signals at {company}"
    body = (f"Hi {first},\n\n"
            "I am a Mesa School of Business student working on a project about how developer teams use developer activity. "
            f"Would you be open to a quick 20-minute chat about {about}? "
            f"If a call is hard, a two-minute survey works too: {form_url}\n\n"
            f"Thank you,\n{sender}")
    return subject, body


def to_markdown(guide):
    lines = [f"# Interview guide: {guide['name']}", f"{guide['title']} at {guide['company']}  (persona: {guide['persona']})", ""]
    if guide["context"]:
        lines += ["## Context (internal)"] + [f"- {c}" for c in guide["context"]] + [""]
    for head, qs in guide["sections"]:
        lines += [f"## {head}"] + [f"{i}. {q}" for i, q in enumerate(qs, 1)] + [""]
    lines += ["## Branch by usage"] + [f"**{k}**\n" + "\n".join(f"- {q}" for q in v) for k, v in guide["branches"].items()] + [""]
    lines += [f"## For their role ({guide['persona']})"] + [f"- {q}" for q in guide["persona_questions"]] + ["", guide["signoff"]]
    return "\n".join(lines)


# ================================================================ the primary guide: marketing operations and growth people at Common Room customers
# Built from the secondary research (see files/common-room-customer-research-notes.md) and the five key questions in the brief:
#   A. Where is the opportunity?  -> how they find and act on signals, which tools, who owns them, when they review
#   B. What is likely to change?  -> triggers, barriers, anything that changed, tested WITHOUT leading the person
#   C. Why choose Reo.Dev?        -> what they would need to see: proof points, pilots, comparisons, migration help
#   D. How to reach and convert?  -> where they hear about tools, what makes them reply, who else is involved
#   E. How to turn it into revenue? -> budget owner, renewal timing, how return is measured
# The ground rule is the same as for the developer guide: never state or imply anything about Zoom, an acquisition or what a vendor will do. Ask about
# change in general and about the person's own past. What they raise themselves is evidence; what we suggest is not.
MKT_CORE = [
    ("1. Warm-up (2 min)", [
        "Could you walk me through your role and what your team at {company} is responsible for? Who do you work with most closely (sales, RevOps, product, community)?",
    ]),
    ("2. How you find and act on interest from accounts (A, 6 min)", [
        "Tell me about the last time you used a signal about an account or a community to decide who to approach. What was the signal, who acted, and what happened?",
        "Which signals do you trust, and which do you ignore?",
        "After a signal is spotted, who acts on it and how does it reach sales? Where does it get lost?",
        "Which workflows run every day or week, and who owns them? (Listen for: alerts, lead scoring, outbound lists, event follow-up, reporting.)",
        "Which visitors, sign-ups or community members can you identify today, and how? What is that worth to you? (Listen for: whether it is the main reason they bought.)",
    ]),
    ("3. Your tools and how they are connected (A and B, 6 min)", [
        "Which tools do you use for this today? Who owns each one day to day?",
        "How are they connected to your CRM, your data warehouse, Slack and your ad or email tools? What breaks or needs manual work?",
        "How did you choose them, who was involved, and what else did you look at?",
        "How accurate is the data you get, and how would you know? What do you do when a record is wrong?",
        "What do you still do in spreadsheets, exports or scripts?",
        "Who on the team actually logs in and uses it, and who only sees alerts or reports from it? What do account owners see?",
    ]),
    ("4. Return, cost and who decides (E, 4 min)", [
        "How do you show leadership the return on this tool? Which numbers? How easy or hard is that?",
        "Who owns the budget, and who decides whether it is kept? (Optional: roughly when it renews and how long the contract runs, if they are comfortable saying.)",
        "Who else is involved when a tool like this is bought or changed: RevOps, sales leadership, finance, security, engineering?",
    ]),
    ("5. Change and switching (B and C, 6 min)", [
        "Have you replaced, added or dropped a tool for this in the last two years? What triggered it?",
        "Have you ever run two tools for the same job side by side? What happened, and how did you decide?",
        "Has another vendor approached you about this in the last year? How did you respond? (Do not name any vendor.)",
        "What has kept you with what you have (contracts, integrations, habits, migration effort, time)?",
        "Has anything changed recently that affects how you think about your tools: in your company, your team, pricing, the product or the vendor? (Let them raise anything. Do not suggest an acquisition or any vendor news.)",
        "What would make you look at an alternative in the next year, and what would stop you? (Open first; only prompt after they answer.)",
        "If you did look at another tool, what would you need to see before it was worth your time? (Let them answer first, then prompt: a pilot on your own data, migration help, proof from similar companies, a comparison, security documents.)",
    ]),
    ("6. Reaching and convincing people like you (C and D, 4 min)", [
        "Where do you usually hear about new tools, and which sources do you trust (peers, communities, events, review sites, newsletters, vendors)?",
        "What makes you reply to a vendor's message, and what makes you ignore it? What would a good first message look like?",
        "Who would you want to be involved in an evaluation, and what would each of them need to see?",
    ]),
    ("7. Close (2 min)", [
        "Is there anything I did not ask that I should have?",
        "Who else, at your company or elsewhere, would give me a different view? Would you introduce me?",
        "May I quote you anonymously in our write-up? May I follow up with a couple of short questions?",
    ]),
]

MKT_USAGE = {
    "uses Common Room now": [
        "What does your team use it for day to day? Can you give a recent example?",
        "What would you hate to lose, and where does it fall short?",
        "How long have you used it, what did you use before, and how was the rollout?",
        "How deeply is it wired into your CRM, alerts and reporting? How hard would it be to replace?",
    ],
    "used it before": ["What made you stop, and what replaced it?", "Looking back, what would have made you stay?"],
    "looked at it, did not buy": ["What decided it? What did you choose instead?"],
    "uses other tools or none": ["How do you cover the need today, and what has held you back from a dedicated tool?"],
}

# What the secondary research suggests customers may find hard. These are hypotheses to TEST, never to suggest. Source and confidence are in the notes file.
MKT_VALIDATE = [
    ("CRM and integration setup (a HubSpot sync issue was reported in independent reviews; low to medium confidence)",
     "How reliable is the data flow between the tool and your CRM? What breaks and who fixes it?"),
    ("In-app reporting (reviewers said reports needed vendor help; medium confidence)",
     "Which reports can you build yourself, and which need help? How do you answer 'what is this worth?'"),
    ("Data quality and record clean-up (reviewers said bad records are hard to remove)",
     "How do you find and fix wrong or duplicate records? How much time does that take?"),
    ("How broad the signals are (reviewers described them as broad; organisation versus account overlap)",
     "How do you decide which signals matter? How well do accounts and organisations line up?"),
    ("Support responsiveness (mixed in independent reviews)",
     "When something goes wrong, how long does it take to get an answer, and how does that affect your work?"),
    ("Cost and renewal (only vendor-side sources describe pricing)",
     "How did the price compare with what you expected? What happens at renewal?"),
    ("Identifying visitors, sign-ups and community members may be the main reason for buying (reported by Reo.Dev's sales team from its calls; not verified)",
     "What was the main reason you bought it, and what would you lose if you stopped?"),
    ("Complexity for the people who are not specialists, such as account executives (reported second-hand to Reo.Dev; not verified)",
     "Who uses it directly and who avoids it? What do account owners find hard?"),
    ("Profile and contact coverage for developer and community data such as GitHub, Slack and sign-ups (a vendor's own sample; not verified, do not quote it)",
     "How complete are the profiles it gives you for developers and community members, and how do you check?"),
    ("Switches follow the renewal cycle and teams often run two tools for a while (reported by Reo.Dev; not verified)",
     "When would you next decide whether to keep it, who makes that call, and what would you want proved first?"),
]

MKT_ROLES = {
    "Sales development and account executives": [
        "Walk me through how you start your day: what do you open first, and where does the tool fit in that?",
        "Which signals make you contact someone, and which do you ignore? What does a good lead look like?",
        "What do you wish the tool told you that it does not?",
        "How much of this do you do yourself, and how much is set up for you by operations?",
    ],
    "Community and developer relations": [
        "Which community channels do you track (forum, Slack, Discord, GitHub) and how do you pull them together?",
        "How do you identify the members who matter, and how does that reach sales or product?",
        "What is hard to see about a community member or a company from what you have today?",
    ],
    "Marketing operations": [
        "Which data fields, integrations and automations do you maintain, and what is the hardest to keep working?",
        "How do you govern data quality and who is accountable when it is wrong?",
        "When you evaluate a tool, what do you test first and how long does a proper test take?",
    ],
    "Growth and demand generation": [
        "Which programmes depend on these signals, and how do you tie them to pipeline?",
        "How do you decide where the next dollar goes, and what evidence would move budget?",
        "Which part of the journey from first signal to closed deal is hardest to see?",
    ],
    "Lifecycle, product marketing, community": [
        "How do community or product signals reach marketing and sales? What gets lost?",
        "What would you want to know about an account that you cannot see today?",
    ],
    "Revenue operations": [
        "How does this data reach the CRM, who maintains the pipeline, and what would a migration involve?",
        "How do reps use the signals and how do you know they do?",
    ],
}


def build_marketing_guide(account=None):
    """The primary guide, filled in for one company when its research record is given: what we know, what we do not, and the questions that follow."""
    company = (account or {}).get("name") or "your company"
    ctx = {"company": company}
    g = {"sections": [(h, [_fill(q, ctx) for q in qs]) for h, qs in MKT_CORE], "branches": {k: [_fill(q, ctx) for q in v] for k, v in MKT_USAGE.items()},
         "validate": MKT_VALIDATE, "roles": MKT_ROLES, "company": (account or {}).get("name") or ""}
    if account:
        t, rel = account["tenure"], account["rel"]
        known = []
        known.append(f"Customer status: {account['status']}. " + ("Current use is established." if rel["current"] else "Current use is not established, so confirm it first."))
        known.append("Tenure: " + (f"{t['classification']}; usage shown from {t['earliest_usage']}." if t["earliest_usage"] else "unknown. Ask how long and what they used before."))
        for s in account["signals"][:6]:
            if s.get("signal_type") in ("org_change", "evaluating_alternatives", "tooling_change", "hiring", "product_gap", "integration") and not s.get("vendor_hosted"):
                known.append(f"{s['summary'][:160]} (published {s['signal_date'] or 'unknown'}, {s['confidence']} confidence)")
        g["context"] = known
        g["company_questions"] = account["questions"]
        g["people"] = [(c["name"], c["title"], c["involvement_label"], c["interview_fit"]) for c in account["contacts"] if c["role"]["priority"] in (1, 2, 3)]
    return g
