"""Founder-led account penetration playbook for one Tier A company, built only from recorded research.

Who should approach whom, why, how, what to say and how to progress. Messages use verified context and placeholders for anything not known; none claims a relationship that
is not confirmed. If no credible warm path exists the playbook says so and gives the strongest direct-outbound route. Nothing is sent from here.
"""
import network
import toolkit

STEPS = [("Day 1", "Research and relationship confirmation", "Confirm current roles of the people below on their company pages. Ask each Reo.Dev leader whether they know anyone at the account or at its investors, and record the answer."),
         ("Day 2 to 3", "Internal introduction request", "If an intermediary is identified and the leader confirms access, send the intermediary request. If not, skip to the direct route."),
         ("Day 4 to 5", "Personalised outreach", "Send the founder-to-executive message or the personalised email to the first stakeholder, only if no introduction is in progress."),
         ("Week 2", "Follow up or an alternate stakeholder", "One short follow-up that adds something new. If silent, try the second stakeholder. Do not chase an intermediary who has not replied."),
         ("Week 3", "Value-led outreach", "Offer a small sample of technical signals for a few of their accounts, or one relevant piece of content, with no ask."),
         ("Week 4", "Review and decide", "Qualify (a meeting is booked), nurture (a reply with a later date) or deprioritise. Record why.")]


def _first(name):
    return (name or "there").split()[0]


def build(r, net):
    a, name = r["a"], r["name"]
    committee = [c for c in net["committee"] if c["current"] != "left"]
    routes = net["routes"]
    best = routes[0]
    docd = [u for u in a.get("usecases", []) if u["status"] == "documented" and u["source_type"] != "job_post"]   # a job post is not a public statement about how the company works
    target = next((c for c in committee if c["name"] == best["target"]), committee[0] if committee else None)
    people = [l for l in net["leaders"] if l["name"] != "Reo.Dev (company)"]   # the company record only holds its investors
    senders = [l["name"] for l in people]
    blockers = toolkit.blockers(r)
    pb = {"company": name, "key": r["key"], "tier": r["tier"], "blockers": blockers}

    # A. objective
    tn = a["tenure"]
    pb["objective"] = {"why": f"Ranked {r['rank']} (Tier {r['tier']}): propensity {r['s']['propensity']} on a hypothesis model, fit {r['s']['fit']}, data confidence {r['s']['confidence']}%.",
                       "use_case": (docd[0]["use_case"].split(":")[0] if docd else "No documented use case yet") + (f" ({docd[0]['team']})" if docd else ""),
                       "opportunity": "Technical-buyer visibility next to the stack they run today (hypothesis to test; not a finding about their team).",
                       "timing": (f"Common Room use is documented from {tn.get('explicit_adoption') or tn.get('earliest_usage')} (status: {a['status']}). Contract term and renewal date are unknown: ask, do not assume."
                                  if tn.get("earliest_usage") or tn.get("explicit_adoption") else "No timing evidence found."),
                       "status": r["elig"]["label"]}
    # B. committee
    pb["committee"] = committee
    # C. relationship intelligence
    verified_leaders = [(l["name"], f["org"], f["detail"]) for l in net["leaders"] for f in l["facts"] if f["status"] == "verified"]
    pb["relationship"] = {"best_route": best, "leaders_verified_facts": verified_leaders,
                          "statement": ("A confirmed warm path exists: " + best["leader"] + " to " + best["target"] + ".") if best["label"] == network.LABELS[0] else
                                       (f"No confirmed warm path. Strongest candidate: {best['label']}: {best['leader']} to {best['target']} ({best['evidence']})." if best["type"] != "direct" else
                                        "No credible warm introduction was found in public sources. The strongest route is direct, evidence-led outreach."),
                          "verification_tasks": [f"Ask {l['name']} whether they know anyone at {name} or its investors, and whether they are willing to introduce (record the answer)." for l in people]}
    # D. entry strategy
    first = target
    pb["entry"] = {"initiator": ("Reo.Dev founder or leader (whoever is closest to the target's function)" if best["type"] == "direct" else best["leader"]),
                   "first_stakeholder": (f"{first['name']}, {first['title']}" if first else "Not identified: find a named owner of go-to-market tooling first"),
                   "channel": ("Introduction through " + (best["target"]) if best["label"] in network.LABELS[:2] else "Personalised email, then LinkedIn note, from a founder"),
                   "why": best["evidence"] or "A founder-to-executive message is the most credible direct route, and it is grounded only in public facts about the company."}
    # E. messages
    co = name
    ctx = ((lambda h: h[0].lower() + h[1:])(docd[0]["use_case"].split(":")[0].strip()) if docd else "how it finds technical buyers")
    has_public = bool(docd)
    _fw = ("They saw your public write-up on " + ctx + " and had a few ideas to compare with how you do it.") if has_public else "They have been following the company and had a few ideas to compare with how you do it."
    _dm = ("I read how " + co + "'s revenue team works from buying signals (" + ctx + ")") if has_public else ("I have been following " + co)
    fm = _first(first["name"]) if first else "[First name]"
    ft = first["title"] if first else "[title]"
    sender = "[Founder name]"
    prod = (a.get("live", {}).get("core_product", {}) or {}).get("value", "")
    pb["messages"] = {
        "to_intermediary": ("Only if an intermediary is identified and a Reo.Dev leader confirms the relationship. No intermediary has been confirmed for this account.\n\nHi [Intermediary name], I hope you are well. "
                            f"I'm working on how developer-tool companies see technical buyers, and I noticed {co} is working on it publicly. Would you be comfortable introducing me to {fm}, or tell me if it is not a good fit? "
                            "Happy to send a short blurb you can forward. No pressure either way. [Founder name]"),
        "forwardable": (f"Hi {fm}, [Intermediary name] thought you might find this useful: [Founder name] at Reo.Dev has been looking at how developer-tool teams find technical buyers who never fill in a form. "
                        f"{_fw} Open to a 20-minute conversation? Their note is below."),
        "direct_message": (f"Hi {fm}, I'm {sender}, a founder at Reo.Dev. {_dm}, and I'm curious how much of the technical evaluation by engineers and SREs you can see "
                           f"before someone fills in a form. We build signals for that from developer sources. I'd value 20 minutes to compare notes, and I'm happy to bring a small sample for a few of your target accounts so it is about real data. "
                           f"No pitch, and no problem if the timing is wrong."),
        "email": (f"Subject: Seeing technical buyers at {co}\n\nHi {fm},\n\n{(co + ' has described building a signal-based pipeline process (' + ctx + ').') if has_public else (co + ' sells to engineering teams.')} A question rather than a pitch: how much of the technical evaluation "
                  f"(docs, trials, community, self-serve sign-ups) do you see before someone raises a hand? At Reo.Dev we turn developer-source signals into account and contact intelligence. "
                  f"I attached a short brief with ideas I would want to test with you, labelled as hypotheses. Would 20 minutes next week suit you?\n\nBest,\n{sender}\nReo.Dev"),
        "linkedin": f"Hi {fm}, I'm {sender} at Reo.Dev. I read how {co} works from buying signals and have a question about technical buyers. Open to connecting?",
        "followups": [f"Week 2: Hi {fm}, one thing I should have added: [one new, relevant, public fact, for example a talk or post by their team]. Still happy to share a small sample for a few of your accounts if useful.",
                      f"Week 3: Hi {fm}, no reply needed. Sharing [specific piece of content relevant to {ft}] in case it is useful. If a different colleague owns this, I'd be grateful for a pointer."],
        "meeting_request": (f"Would 20 minutes work on [date/time, time zone]? Agenda: (1) how you find and prioritise technical buyers today, (2) where it is hard to see, (3) if useful, a look at a small sample of signals for 3 of your accounts. "
                            "I will keep to the time and send notes afterwards.")}
    # F. meeting strategy
    pb["meeting"] = {"purpose": "Learn how they find and prioritise technical buyers and test one hypothesis with real data. Not a pitch.",
                     "questions": ["Which signals lead to a conversation today, and which technical evaluators go unseen?", "How are sign-ups, docs readers and community members identified?",
                                   "Who owns the tooling, who uses it daily, and who decides?", "When do you next review these tools, and what would you want proved first?"],
                     "objections": [("We already have a system", "It sits next to the CRM and your current tools: show a sample on three of their accounts and let the data answer."),
                                    ("Contract timing", "Ask when they next review; offer a sample now and nothing else."),
                                    ("Adoption or complexity", "Ask who actually uses it day to day and what they see.")],
                     "demo": "A sample of technical signals for 3 to 5 of their target accounts (no claims about results).", "offer": "A free sample for a few target accounts; no commitment.",
                     "next_commitment": "A second meeting with the person who owns revenue tooling to review the sample, or a named owner for a short pilot scope."}
    # G. sequence
    pb["sequence"] = STEPS
    # H. contingency
    pb["contingency"] = {"no_warm_path": "Direct outreach from a founder, grounded only in public facts about the company and the stakeholder's role. No claim of familiarity.",
                         "intermediary_declines": "Thank them and do not ask again. Move to the direct route with the same stakeholder or try the second stakeholder; never pressure the intermediary."}
    # I. measurement
    pb["measurement"] = ["Introduction requested", "Introduction confirmed (only when the intermediary confirms)", "Introduction declined", "Message sent", "Request accepted", "Replied", "Meeting booked", "Opportunity created", "Next action"]
    # the single highest-priority next action
    if blockers:
        nxt = "Resolve before outreach: " + "; ".join(blockers)
    elif not r["elig"]["sendable"]:
        nxt = "Before any send, a person records the Reo.Dev overlap check for " + name + " with a source (the customer list is not available); research and drafting can continue."
    elif best["type"] != "direct" and best["label"] != network.LABELS[0]:
        nxt = f"Ask {best['leader']} to confirm whether they can introduce {best['target']}; record the answer."
    else:
        nxt = f"Founder sends the direct message to {first['name'] if first else 'the first stakeholder'} after approval."
    pb["next_action"] = nxt
    pb["senders"] = senders
    return pb
