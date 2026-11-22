"""GTM execution strategy for the Common Room displacement campaign: the funnel, a play for each tier, reusable persona sequences for Tier 2, the eight-week timeline and the KPIs.

Everything here is a starting plan to be adjusted to Reo.Dev's actual sales capacity and renewal dates. Messages are drafts with [placeholders]; nothing is sent from here.
Rules the copy follows: no claim that a company is unhappy with Common Room (none is verified), nothing that assumes an inferred or historical customer uses Common Room today,
no performance numbers, additive positioning ("next to what you run"), a sourced public fact as the opener whenever one exists.
"""
import re

FUNNEL = [("1. Common Room customer evidence", "Is there enough public evidence that the company uses or used Common Room? Scored 0 to 100 as evidence strength, not a probability. Output: the customer universe."),
          ("2. Reo.Dev ICP and acquisition opportunity", "Only for companies that passed stage 1: is Reo.Dev relevant, and is there a reason to evaluate it? A separate score. Output: Tier 1, Tier 2 and Tier 3."),
          ("3. Contact strategy", "Who owns the tooling, who uses it daily, and is there a credible warm path. Output: contacts and introduction research per account."),
          ("4. Campaign execution", "Owners, next actions, due dates, responses, meetings and opportunity stages, tracked in the execution view."),
          ("5. Revenue measurement", "Reply, meeting and qualified-opportunity rates, pipeline and acquired ARR, with actual results kept apart from assumptions.")]

TIER_PLAYS = {
    1: {"name": "Tier 1: top 20", "style": "Leadership-led, account by account", "owner": "Reo.Dev founder or leader, with one GTM owner",
        "actions": ["Open the founder-led playbook for the account (buying committee, relationship evidence, ranked routes, messages, four-week plan).",
                    "Validate any claimed relationship before asking for an introduction; the Reo.Dev leaders' education and employers are not yet verified.",
                    "Where no credible warm path exists, send a founder-to-owner message grounded in one public fact about the company.",
                    "Offer a discovery conversation, then a small sample on the prospect's own data, then a scoped pilot. No performance claims."],
        "cadence": "Up to three touches over four weeks, each adding something new."},
    2: {"name": "Tier 2: next up to 50", "style": "Persona-based, semi-personalised", "owner": "SDR or GTM team member",
        "actions": ["Segment each account (developer tools, infrastructure and data, open source and community-led, AI and security, other).",
                    "Run the reusable segment sequence for the persona that uses the tool day to day; add account research only where it materially improves the message.",
                    "Log every response, meeting, objection and buying signal in the execution view.",
                    "Promote an account to Tier 1 handling when a reply or new evidence justifies it."],
        "cadence": "Three touches over three weeks, email and LinkedIn, then pause."},
    3: {"name": "Tier 3: the long tail", "style": "Low-touch nurture of confirmed, inferred and possible Common Room customers", "owner": "Marketing or GTM operations",
        "actions": ["Educational content and product comparisons written for the segment; never state or imply that a possible customer uses Common Room.", "Invite to webinars; share relevant case studies and product updates.",
                    "Monitor for renewal, leadership and tooling changes; check Common Room evidence for recency.", "Look for an independent source naming Common Room; promote to Tier 2 when evidence and signals justify it."],
        "cadence": "Monthly content; review the account quarterly."},
    "queue": {"name": "Common Room research queue", "style": "Evidence first, no displacement outreach", "owner": "Research",
              "actions": ["Find an independent source that names Common Room as a tool the company uses (job post, own page, talk).", "Send nothing: they are not displacement targets until Common Room evidence exists.",
                          "When evidence reaches the inferred threshold, rank the account into a tier."],
              "cadence": "Review when new evidence is added."},
}

TIMELINE = [("Weeks 1 to 2", "Validate and prepare", "Reo.Dev GTM lead with the research owner",
             ["Finalise the customer universe and the segments; resolve conflicting evidence.", "Complete account research, contacts and warm-path checks for Tier 1.", "Fill message placeholders and get the sample approach confirmed as deliverable by Reo.Dev.",
              "Confirm the overlap exclusions with Reo.Dev where it can share them."],
             "A reviewed Tier 1 list with owners, a named first contact and an approved message per account."),
            ("Weeks 3 to 4", "Launch Tier 1, pilot Tier 2", "Founder for Tier 1; SDR for the Tier 2 pilot",
             ["Introductions first where a relationship is confirmed; direct founder messages elsewhere.", "Start one Tier 2 segment as a controlled pilot (about ten accounts).", "Review replies and adjust the message."],
             "Messages sent and logged, first replies recorded, one Tier 2 segment live."),
            ("Weeks 5 to 6", "Discovery and evaluation", "Founder and sales engineer",
             ["Run discovery calls and show a small sample on the prospect's own data.", "Address migration and overlap concerns; keep it additive next to existing tools.", "Offer qualified accounts a scoped pilot."],
             "Meetings held and outcomes recorded; qualified accounts named with a source-backed reason."),
            ("Weeks 7 to 8", "Advance and optimise", "Reo.Dev GTM lead",
             ["Review pilots and move qualified deals forward.", "Retire messages that did not get replies; keep what did.", "Expand the working sequences to more Tier 2 accounts and update the tiers."],
             "A review of actual results against assumptions and the next campaign plan.")]

KPIS = [("Reply rate", "Replies divided by messages sent"), ("Meeting rate", "Meetings booked divided by messages sent"), ("Qualified opportunity rate", "Qualified opportunities divided by meetings held"),
        ("Pipeline value", "Sum of opportunity values at qualified stage or later; actual values and assumed values are shown separately"), ("Win rate", "Won divided by won plus lost"),
        ("Acquired ARR", "Annual recurring revenue of won deals, actual values only")]

OUTREACH_STATUS = [("not_started", "Not started"), ("researching", "Researching"), ("drafted", "Drafted"), ("approved", "Approved by a person"), ("sent", "Sent (recorded by a person)"), ("replied", "Replied"), ("no_reply", "No reply")]
MEETING = [("none", "None"), ("booked", "Booked"), ("held_positive", "Held, positive"), ("held_neutral", "Held, neutral"), ("held_negative", "Held, negative")]
OPP_STAGE = [("none", "None"), ("qualified", "Qualified"), ("pilot", "Pilot"), ("proposal", "Proposal"), ("won", "Won"), ("lost", "Lost")]

SEGMENTS = [("Open source and community-led", re.compile(r"open[- ]source|\boss\b|github|community[- ]led|contributors?")),
            ("AI, data and machine learning", re.compile(r"\bai\b|machine learning|\bllm\b|vector|data (platform|pipeline|integration|warehouse)|analytics|\bml\b")),
            ("Infrastructure and observability", re.compile(r"infrastructure|devops|kubernetes|cloud|observability|monitoring|database|incident|platform engineering|orchestration|serverless")),
            ("Security", re.compile(r"security|appsec|vulnerab|identity|compliance")),
            ("Developer tools and APIs", re.compile(r"developer tool|dev ?tools?|\bapis?\b|\bsdks?\b|software development|code|\bcli\b"))]

_SEQ = {
    "Open source and community-led": ("a lot of evaluation happens in repositories, issues and community channels before anyone signs up",
                                      "contributors and self-hosters rarely carry a company name"),
    "AI, data and machine learning": ("technical evaluation happens in docs, notebooks and package installs before a form is filled in", "engineers trial the product from personal accounts"),
    "Infrastructure and observability": ("engineers trial infrastructure tools on their own and bring them to the team later", "the first signal is often a docs visit or a package install, not a lead"),
    "Security": ("security engineers research tools in communities and docs and rarely raise a hand", "buyers are cautious and evaluate quietly"),
    "Developer tools and APIs": ("developers evaluate APIs and SDKs hands-on before they talk to anyone", "sign-ups often use personal emails"),
    "Other": ("part of the evaluation by technical people happens where a revenue team cannot see it", "some contacts arrive without a company attached"),
}


def segment_of(r):
    a = r["a"]
    blob = " ".join(((a.get("live") or {}).get(f) or {}).get("value", "") for f in ("core_product", "target_customers", "industry", "developer_ecosystem", "likely_use_cases")).lower()
    for name, rx in SEGMENTS:
        if rx.search(blob):
            return name
    return "Other"


def sequence(segment):
    """Reusable three-touch email plus LinkedIn drafts for a segment. Placeholders stay until a person fills them; nothing assumes the company uses Common Room."""
    why, detail = _SEQ.get(segment, _SEQ["Other"])
    return {"segment": segment,
            "hypothesis": f"Hypothesis to test, not a finding: {why}; {detail}.",
            "touches": [("Email 1 (day 1)", f"Subject: {{company}} and the technical buyers you can't see\n\nHi [First name],\n\n[One sourced public fact about {{company}}.] In {segment.lower()}, {why}. I'm [Sender name] at Reo.Dev; we turn developer-source signals (GitHub, packages, docs, communities) into account and contact intelligence, next to the tools you already run.\n\nWould it be useful if I pulled a small sample for three of your target accounts so we can look at real data? No commitment.\n\n[Sender name]"),
                        ("LinkedIn note (day 3)", "Hi [First name], I work on Reo.Dev. I had a question about how {company} sees technical evaluators before they raise a hand. Open to connecting?"),
                        ("Email 2 (day 8)", "Hi [First name], one thing I should have added: [one new public fact or piece of content relevant to their role]. Still glad to share a small sample for a few accounts if that helps. If someone else owns this, a pointer would be great.\n\n[Sender name]"),
                        ("Email 3 (day 15)", "Hi [First name], I'll stop here so I don't clutter your inbox. If it ever becomes useful to see which technical evaluators sit behind your accounts, I'm easy to find. Either way, thanks.\n\n[Sender name]")]}


def promotion_rule():
    return "Move an account up a tier when it replies positively, when new evidence of Common Room use or a buying signal is added, or when a warm path is confirmed; move it down when evidence of use turns out to be only historical."
