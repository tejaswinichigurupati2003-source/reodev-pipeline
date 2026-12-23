"""The outreach kit: the four-step sequence and its evidence. Shared by Reo GTM Studio and the older campaign center, so it imports nothing from either.
An account with no entry in outreach.json gets the same sequence with no figures."""
import json
import re
from pathlib import Path

OPS = re.compile(r"revops|revenue op|sales op|gtm op|marketing op", re.I)


def evidence():
    return json.loads((Path(__file__).resolve().parent / "outreach.json").read_text(encoding="utf-8"))


def messages(co, to_name, cc_name, ev):
    first = to_name.split()[0] if to_name else "[First name]"
    ops = cc_name.split()[0] if cc_name else "[RevOps colleague]"
    subject = ev["subject"] if ev else f"{co}’s developer activity: how much is pipeline?"
    opening = ev["opening"] if ev else f"{co} has developers trying what you build long before anyone fills in a form."
    view = f"It shows downloads, GitHub activity and some of the companies named on recent forks: {ev['link']}" if ev else "It shows the public developer activity we can see, and where it stops."
    return [
        {"n": 1, "day": 0, "channel": "Email", "subject": subject,
         "body": f"Hi {first},\n\n{opening}\n\nMost of that activity never turns into a name your team can act on. We track repo and package activity and match it to the people and companies behind it.\n\nOn a sample of your own data, we can show how many look like your buyers. Worth a look?\n\n[Your name]\nReo.Dev"},
        {"n": 2, "day": 3, "channel": "LinkedIn", "attach": "page", "note": f"Hi {first}, I wrote to you about {co}’s developer activity. I have a one-page view from public data for you. Happy to connect.",
         "body": f"Hi {first}, I wrote about {co}’s developer activity. I put together a one-page view from public data. It is yours to keep.\n\n{view}\n\nIf it is useful, {ops} on your RevOps side may want the detail.\n\n[Your name]"},
        {"n": 3, "day": 7, "channel": "Email", "subject": "How another team ran both tools before renewal", "attach": "video", "hold": "Send only after Reo.Dev names a customer who agrees to talk.",
         "body": f"Hi {first},\n\nSeveral teams first ran Reo beside Common Room to see better open-source data, then made their call at renewal.\n\nOne of them is happy to share how it went, in their own words. I can put you in touch.\n\nWould that help?\n\n[Your name]\nReo.Dev"},
        {"n": 4, "day": 12, "channel": "Email", "subject": "A scorecard for your renewal meeting", "hold": "Outcome pricing is a proposal: confirm it with Reo.Dev first.",
         "body": f"Hi {first},\n\nRenewal season usually lands this decision on your desk. We can run Reo next to Common Room for 15 days, free, on the same sample, and score both on what you care about.\n\nYou keep the scorecard for your renewal meeting, whichever tool you pick. If Reo comes out ahead, we price it on outcomes.\n\nHas your renewal quote or support changed since the Zoom news?\n\n[Your name]\nReo.Dev"},
    ]
