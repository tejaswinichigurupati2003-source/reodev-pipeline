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
    """(subject, email_body, linkedin_message). Written by students about a class project: never as Reo.Dev, never a pitch.
    It is upfront that Reo.Dev is the project's case company, and that the sender is a student and not a Reo.Dev employee."""
    name = lead.get("contact_name") or ""
    first = (name.split() or ["there"])[0]
    company = lead.get("company") or "your company"
    role = lead.get("contact_title")
    about = f"your experience as {role} at {company}" if role else f"your experience at {company}"
    subject = f"Student research: 20 minutes on developer signals at {company}"
    body = (f"Hi {first},\n\n"
            "I am a student at Mesa School of Business working on a class strategy project about how developer-focused companies "
            "find and act on developer activity (GitHub, docs, community, sign-ups). " + note +
            "The project's case company is Reo.Dev, but I am a student, not a Reo.Dev employee, and this is research, not a sales call.\n\n"
            f"Would you be open to a 20-minute chat about {about}? Just reply with a time that suits you and I will fit around it.\n\n"
            f"If a call is hard, a two-minute survey works too, and you can skip anything: {form_url}\n\n"
            "Results go to our instructors and the case company in combined form only, never by name.\n\n"
            f"Thank you,\n{sender}\nMesa School of Business")
    linkedin = (f"Hi {first}, I am a Mesa School of Business student working on a class project about how developer-focused companies use "
                f"developer activity data (the case company is Reo.Dev, but I am a student, not an employee, and this is not a sales call). "
                f"Could we have a 20-minute chat about your work at {company}? If a call is hard, a two-minute survey works too: {form_url}")
    return subject, body, linkedin


def invite_short(lead, sender):
    """(subject, body) of the very short first email. Call first, the survey as the fallback, and no link: a bare first email lands in
    the inbox more often, and the survey link goes in the reply once the person answers. The fuller details (that the case company is
    Reo.Dev, that the sender is a student and not an employee, who sees the results) also come in that second message, and are stated on
    the survey page. Ends with a one-line opt-out."""
    name = lead.get("contact_name") or ""
    first = (name.split() or ["there"])[0]
    company = lead.get("company") or "your company"
    role = (lead.get("contact_title") or "").strip()
    about = f"your work as {role} at {company}" if role and len(role) <= 45 else f"your work at {company}"
    subject = f"Student research: 20 minutes on developer signals at {company}"
    body = (f"Hi {first},\n\n"
            "I am a Mesa School of Business student working on a class project about how developer teams use developer activity. "
            f"Would you be open to a quick 20-minute chat about {about}? "
            "If a call is hard, I can send a two-minute survey instead.\n\n"
            f"Thank you,\n{sender}\n\n"
            "If you would rather not hear from me, just say so and I will not write again.")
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
