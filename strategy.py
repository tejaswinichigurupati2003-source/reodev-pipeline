"""GTM execution strategy for the Common Room displacement campaign: the funnel, a play for each tier, reusable persona sequences for Tier 2, the eight-week timeline and the KPIs.

Everything here is a starting plan to be adjusted to Reo.Dev's actual sales capacity and renewal dates. Messages are drafts with [placeholders]; nothing is sent from here.
Rules the copy follows: no claim that a company is unhappy with Common Room (none is verified), nothing that assumes an inferred or historical customer uses Common Room today,
no performance numbers, additive positioning ("next to what you run"), a sourced public fact as the opener whenever one exists.
"""
import re

FUNNEL = [("1. The account universe", "Reo.Dev's official account list is the fixed universe of the campaign. It mixes accounts Reo.Dev knows use Common Room with lower-probability developer-tool companies, and does not say which is which."),
          ("2. What we know about Common Room use", "A separate 0 to 100 score for each account: how strong our public evidence is that it uses Common Room. 'None found yet' is a gap, not a finding. A message never states use unless it is confirmed."),
          ("3. Reo.Dev prospect score and tiers", "Each account is ranked by acquisition propensity (fit 30, switching evidence 30, buying signals 25, size 10, warm path 5). Tier 1 is the top 20, Tier 2 the next 50, Tier 3 the rest of the list."),
          ("4. Contact strategy and execution", "Who owns the tooling, whether there is a warm path, then owners, next actions, due dates, responses, meetings and opportunity stages in the execution view."),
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
    3: {"name": "Tier 3: the rest of Reo.Dev's list", "style": "Low-touch nurture", "owner": "Marketing or GTM operations",
        "actions": ["Educational content and product comparisons written for the segment; never state or imply that an account uses Common Room unless that is confirmed.", "Invite to webinars; share relevant case studies and product updates.",
                    "Monitor for renewal, leadership and tooling changes; check Common Room evidence for recency.", "Look for an independent source naming Common Room; promote to Tier 2 when evidence and signals justify it."],
        "cadence": "Monthly content; review the account quarterly."},
    "queue": {"name": "Not on Reo.Dev's list", "style": "Outside the campaign universe", "owner": "Research, with Reo.Dev",
              "actions": ["These are Common Room customers we found (confirmed or inferred from public evidence) that Reo.Dev's official list does not include.", "Tell Reo.Dev about them and let it decide whether to add them; send nothing meanwhile.",
                          "If Reo.Dev adds one, it joins the tiers and is ranked like the rest."],
              "cadence": "Review when Reo.Dev replies."},
}

TIMELINE = [("Weeks 1 to 2", "Validate and prepare", "Reo.Dev GTM lead with the research owner",
             ["Ask Reo.Dev which listed accounts it knows use Common Room (a relationship, a conversation or a detected script) and mark them; confirm the segments.", "Complete account research, contacts and warm-path checks for Tier 1.", "Fill message placeholders and get the sample approach confirmed as deliverable by Reo.Dev.",
              "Confirm the overlap exclusions with Reo.Dev where it can share them."],
             "A reviewed Tier 1 list with owners, a named first contact and an approved message per account."),
            ("Weeks 3 to 4", "Launch Tier 1, pilot Tier 2", "Founder for Tier 1; SDR for the Tier 2 pilot",
             ["Introductions first where a relationship is confirmed; direct founder messages elsewhere.", "Start one Tier 2 segment as a controlled pilot (about ten accounts).", "Review replies and adjust the message."],
             "Messages sent and logged, first replies recorded, one Tier 2 segment live."),
            ("Weeks 5 to 6", "Discovery and evaluation", "Founder and sales engineer",
             ["Run discovery calls and show a small sample on the prospect's own data.", "Address migration and workflow set-up concerns; keep it additive next to existing tools.", "Offer qualified accounts a trial (15 days is usual) with a free transition period where it fits, and import their data through S3 or APIs."],
             "Meetings held and outcomes recorded; qualified accounts named with a source-backed reason."),
            ("Weeks 7 to 8", "Advance and optimise", "Reo.Dev GTM lead",
             ["Review trials and move qualified deals forward. Reo.Dev's cycle is 4 to 6 weeks, so only early starters can close inside eight weeks: plan a follow-on period.", "Retire messages that did not get replies; keep what did.", "Expand the working sequences to more Tier 2 accounts and update the tiers."],
             "A review of actual results against assumptions and the next campaign plan.")]

KPIS = [("Reply rate", "Replies divided by messages sent"), ("Meeting rate", "Meetings booked divided by messages sent"), ("Qualified opportunity rate", "Qualified opportunities divided by meetings held"),
        ("Pipeline value", "Sum of opportunity values at qualified stage or later; actual values and assumed values are shown separately"), ("Win rate", "Won divided by won plus lost"),
        ("Acquired ARR", "Annual recurring revenue of won deals, actual values only")]

OUTREACH_STATUS = [("not_started", "Not started"), ("researching", "Researching"), ("drafted", "Drafted"), ("approved", "Approved by a person"), ("sent", "Sent (recorded by a person)"), ("replied", "Replied"), ("no_reply", "No reply")]
MEETING = [("none", "No meeting yet"), ("booked", "Booked"), ("held_positive", "Held, positive"), ("held_neutral", "Held, neutral"), ("held_negative", "Held, negative")]
OPP_STAGE = [("none", "No opportunity yet"), ("qualified", "Qualified"), ("pilot", "Pilot"), ("proposal", "Proposal"), ("won", "Won"), ("lost", "Lost")]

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


# What Reo.Dev told us on 2026-11-22 (second written response). It is the company's own account, not independent evidence, and none of it is in a prospect-facing document yet.
OFFER = {"summary": "A free period to ease the transition and reduce switching costs.",
         "terms": ["Usual trial: 15 days.", "Depending on the opportunity, discounts can go up to six months of free access.",
                   "A free transition period around the customer's existing Common Room contract can be discussed; the billing start date is worked out per opportunity.",
                   "Data imports through S3 and APIs. There is no native Common Room integration.", "No other standard incentives are currently specified; quarter-end discount offers have been used before."],
         "say_to_prospects": "Say 'a free trial and, depending on the situation, a transition period' until Reo.Dev approves exact wording. Do not quote durations or discounts, and do not compare prices: the startup plan ($1,250 a month) and the roughly $30K starting contract are not yet reconciled with Common Room's $27K median."}
SALES_CYCLE = ("Reo.Dev's historical cycle is about 4 to 6 weeks; startups move faster and enterprises slower, and some replacement opportunities include a direct data comparison. "
               "There is no separate benchmark for Common Room users, and no replacement-campaign deal has closed yet, so there is no closed-won record for this motion.")
CAPACITY = "Reo.Dev reports no fixed cap on accounts per GTM engineer: capacity depends on each account's complexity. Partners implement separately and Reo.Dev does not pay their fees, so never promise partner-funded implementation."
POSITIONING = ["Position on the quality and coverage of developer data and the value of several use cases together, not on individual data points and never as an attack on Common Room.",
               "The 63% vs 24% enrichment comparison may be used subtly as supporting evidence, only after Reo.Dev verifies the sample (anonymous GitHub handles; ownership and Slack coverage unconfirmed). Keep it out of prospect-facing text until then, and always name the feature it measures.",
               "An account with an in-house build is not excluded: position on the breadth of enrichment and having several use cases together.",
               "Many accounts run both tools for a period: offer a side-by-side evaluation, and ask Reo.Dev for reference customers who did."]
OBJECTIONS = [("Developer data is not a priority for us right now", "Reo.Dev reports this is the more common reason deals were lost. Do not push: move the account to nurture, note the trigger to revisit (a launch, a new community, a renewal) and keep the sourced signal that made it relevant."),
              ("Some workflows are easier to set up on Common Room", "Reo.Dev has seen this (workflow flexibility at VeloDB). Before any trial, list the two or three workflows the team actually runs, check each can be rebuilt (S3 or API import, no native integration), and say plainly where one cannot."),
              ("We already have a system", "It sits next to the CRM and the current tools. Offer a side-by-side evaluation; many teams run both for a while."),
              ("Contract timing", "Ask when they next review tools. A free transition period around the existing contract can be discussed, so there is no need to wait for the renewal to start."),
              ("Adoption or complexity", "Ask who actually uses it day to day and what they see; Reo.Dev hears that account executives find it too complex.")]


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
