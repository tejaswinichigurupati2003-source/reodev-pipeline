"""Outreach kits: the four-step sequence for each account, shown the way the buyer would see it, with its evidence, one-page view and video.
An account with no entry in content/outreach.json gets the same sequence with no figures, and says what still has to be produced."""
import re

from flask import abort, render_template

TARGET = re.compile(r"growth|marketing|demand|revops|revenue op|gtm|developer rel|devrel|community", re.I)
OPS = re.compile(r"revops|revenue op|sales op|gtm op|marketing op", re.I)


def people(v):
    cr = v.get("cr") or {}
    return [p for p in list(v.get("contacts") or []) + list(cr.get("users") or []) + list(cr.get("champions") or []) if p.get("name")]


def recipient(v):
    """(to, cc): a growth or developer-relations person if we have one, else the first champion or contact. cc is an operations person, or None."""
    ps = people(v)
    champs = (v.get("cr") or {}).get("champions") or []
    to = next((p for p in ps if TARGET.search(p.get("title") or "")), None) or (champs[0] if champs else (ps[0] if ps else None))
    cc = next((p for p in ps if OPS.search(p.get("title") or "") and (not to or p["name"] != to["name"])), None)
    return to, cc


def messages(v, ev):
    to, cc = recipient(v)
    first = to["name"].split()[0] if to else "[First name]"
    ops = cc["name"].split()[0] if cc else "[RevOps colleague]"
    co = v["name"]
    subject = ev["subject"] if ev else f"{co}’s developer activity: how much is pipeline?"
    opening = ev["opening"] if ev else f"{co} has developers trying what you build long before anyone fills in a form."
    view = f"It shows downloads, GitHub activity and some of the companies named on recent forks: {ev['link']}" if ev else "It shows the public developer activity we can see, and where it stops."
    steps = [
        {"n": 1, "day": 0, "channel": "Email", "subject": subject,
         "body": f"Hi {first},\n\n{opening}\n\nMost of that activity never turns into a name your team can act on. We track repo and package activity and match it to the people and companies behind it.\n\nOn a sample of your own data, we can show how many look like your buyers. Worth a look?\n\n[Your name]\nReo.Dev"},
        {"n": 2, "day": 3, "channel": "LinkedIn", "attach": "page", "note": f"Hi {first}, I wrote to you about {co}’s developer activity. I have a one-page view from public data for you. Happy to connect.",
         "body": f"Hi {first}, I wrote about {co}’s developer activity. I put together a one-page view from public data. It is yours to keep.\n\n{view}\n\nIf it is useful, {ops} on your RevOps side may want the detail.\n\n[Your name]"},
        {"n": 3, "day": 7, "channel": "Email", "subject": "How another team ran both tools before renewal", "attach": "video", "hold": "Send only after Reo.Dev names a customer who agrees to talk.",
         "body": f"Hi {first},\n\nSeveral teams first ran Reo beside Common Room to see better open-source data, then made their call at renewal.\n\nOne of them is happy to share how it went, in their own words. I can put you in touch.\n\nWould that help?\n\n[Your name]\nReo.Dev"},
        {"n": 4, "day": 12, "channel": "Email", "subject": "A scorecard for your renewal meeting", "hold": "Outcome pricing is a proposal: confirm it with Reo.Dev first.",
         "body": f"Hi {first},\n\nRenewal season usually lands this decision on your desk. We can run Reo next to Common Room for 15 days, free, on the same sample, and score both on what you care about.\n\nYou keep the scorecard for your renewal meeting, whichever tool you pick. If Reo comes out ahead, we price it on outcomes.\n\nHas your renewal quote or support changed since the Zoom news?\n\n[Your name]\nReo.Dev"},
    ]
    return to, cc, steps


def register(app, load, content):
    def evidence():
        return content("outreach")

    @app.route("/kits")
    def kits():
        vs, _ = load()
        ev = evidence()
        rows = sorted(vs, key=lambda v: (v["key"] not in ev, not recipient(v)[0], v["tier"], v["name"].lower()))
        return render_template("sales/kits.html", rows=[(v, recipient(v)[0]) for v in rows], ev=ev, total=len(vs))

    @app.route("/kit/<key>")
    def kit(key):
        vs, _ = load()
        v = next((x for x in vs if x["key"] == key), None)
        if not v:
            abort(404)
        ev = evidence().get(key)
        to, cc, steps = messages(v, ev)
        return render_template("sales/kit.html", v=v, ev=ev, to=to, cc=cc, steps=steps)
