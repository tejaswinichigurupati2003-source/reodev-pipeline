"""One content workflow: from a recommended angle to channel drafts. Deterministic and offline: every sentence is built from the account's own evidence
and the canonical angle. Nothing is sent or published; drafts are saved, reviewed and exported by a person."""
import reco

K = reco.K
CORE = ("email", "linkedin", "ad", "call")  # generated together
ON_DEMAND = ("article", "reddit", "x", "slack_discord")  # generated when asked
CHANNELS = {"email": "Email", "linkedin": "LinkedIn message", "ad": "Paid ad", "call": "Call opener", "article": "Article outline",
            "reddit": "Reddit post", "x": "X thread", "slack_discord": "Slack or Discord contribution"}
STATES = ("draft", "needs_review", "approved", "rejected")
ASK = {  # the one question each angle puts to the reader
    "oss_revenue": "which of the companies behind that open-source usage already run it in production, and which look ready to pay",
    "signal_quality": "how many of the accounts flagged this quarter came with a trigger you could check, and how many you had to take on trust",
    "parallel_pilot": "what a second source would show next to what you use today, and how much of it would be new rather than the same names",
    "plg_handoff": "which of the companies signing up or installing look ready for a sales conversation, and which are just exploring",
    "devrel_proof": "which community and developer activity ends up at an account that later talks to sales",
    "budget_window": "how you will decide what to use to find and prioritise accounts now that the team is growing",
    "champion_route": "whether the people who already know this category have moved to companies where it would matter",
}


def _first(person):
    return (person["name"].split()[0] if person else "").strip()


def _hook(rec):
    ev = rec["evidence"][0] if rec["evidence"] else ""
    return ev.rstrip(". ")


def _region_note(region):
    return K["regions"].get(region, K["regions"]["US"])


def build(a, rec, channel, region="US"):
    """Draft text for one channel. `rec` is one entry from reco.recommend(...)['best'] or ['alternatives']."""
    ang = reco.ANGLES[rec["angle"]]
    p = rec["persona"]
    off = rec["offer"]
    hello = f"Hi {_first(p)}," if p else "Hi,"
    q = ASK[ang["id"]]
    hook = _hook(rec)
    soft = region == "Europe"
    if channel == "email":
        subj = f"{a['name']}: {ang['title'].lower()}"
        body = [hello, "", (f"I noticed: {hook}. " if hook else "") + (f"I wondered {q}?" if soft else f"The question I would want answered is {q}."), "",
                (f"If it is useful, I can share {off['title'].lower()}: {off['what'].lower()} " if soft else f"{off['title']}: {off['what']} ") + "You keep it either way.", "",
                "Would it be worth a short reply to say whether this is a live question for you?", "[your name]"]
        return f"Subject: {subj}\n\n" + "\n".join(body)
    if channel == "linkedin":
        return (f"{hello} " + (f"{hook}. " if hook else "") + f"I am curious {q}. " + (f"Happy to share {off['title'].lower()} if that helps." if soft else f"I can send {off['title'].lower()}, yours to keep.") + " [your name]")[:600]
    if channel == "ad":
        return (f"Headline: {ang['title']}\nText: {ang['thesis']} See {off['title'].lower()} for {a['name']}-style teams.\nCall to action: Get the sample\n"
                f"Audience: {K['personas'][ang['personas'][0]]['label']} at companies like {a['name']} (target by company list; no personal data).\nNote: no performance claim, no competitor name.")
    if channel == "call":
        return (f"Opener: \"{hello.rstrip(',')}, this is [your name]. I will be quick and you can tell me if it is not relevant. "
                f"{('I noticed ' + hook + '. ') if hook else ''}I am trying to understand {q}. Is that something you own?\"\n"
                f"If yes: offer {off['title'].lower()}. If no: ask who does. If objection: \"{rec['objections'][0]['theme'] if rec['objections'] else 'not a priority'}\" is fair; ask what would make it worth ten minutes.")
    if channel == "article":
        ev = "\n".join(f"- {e}" for e in rec["evidence"][:3]) or "- (add account-specific evidence before publishing)"
        ob = "\n".join(f"- {o['theme']}: {o['answer']}" for o in rec["objections"][:3])
        return (f"# {ang['title']}\n\n**Audience:** {K['personas'][ang['personas'][0]]['label']}. **Draft for review; no benchmark is claimed.**\n\n## The problem\n{ang['thesis']}\n\n"
                f"## What public evidence shows (example: {a['name']})\n{ev}\n\n## What to check before trusting any tool\n{ob}\n\n## A way to test it\n{off['title']}: {off['what']}\n\n"
                f"## Disclosure\nWritten by Reo.Dev. {ang['avoid']}")
    if channel == "reddit":
        return (f"Title: How do you tell which {('open-source users' if ang['id'] == 'oss_revenue' else 'accounts')} are worth a conversation?\n\n"
                f"I work at Reo.Dev (disclosure). {ang['thesis']} I am curious how teams here handle it: {q}? "
                "No pitch, genuinely comparing notes. Happy to share what we have learned if useful.\n\nBefore posting: read the subreddit's rules, check self-promotion limits, and do not link to Reo.Dev in the post.")
    if channel == "x":
        t = [f"1/ {ang['title']}.", f"2/ {ang['thesis']}", f"3/ One test: ask {q}.", f"4/ Whatever tool you use, ask for the source and the date behind every signal. If it cannot show them, treat it as a guess."]
        return "\n".join(t) + "\n\n(Draft; add no number you cannot source.)"
    if channel == "slack_discord":
        return (f"Context: a community the account's team already runs or joins (read its rules first).\n\nMessage: Disclosure, I work at Reo.Dev. A thought on something people here ask about: {ang['thesis']} "
                f"If it helps, here is how I would check it: {q}. Glad to share the checklist; no sales follow-up.")
    raise ValueError(channel)


def markdown(a, assets):
    """Export a set of saved assets for one account as Markdown."""
    L = [f"# {a['name']}: content pack", "", "Drafts only. Nothing here has been sent or published.", ""]
    for x in assets:
        L += [f"## {CHANNELS[x['channel']]} ({x['angle']}, {x['region']}, {x['state']})", "", x["text"], ""]
    return "\n".join(L)
