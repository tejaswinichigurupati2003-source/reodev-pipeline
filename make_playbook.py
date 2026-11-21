"""Writes one company's founder-led playbook as a readable document from the current records.

    python make_playbook.py incident-io        # writes files/playbooks/incident-io-founder-led-playbook.md
Nothing is sent. Messages keep [placeholders] for anything a person must fill in.
"""
import sys
from pathlib import Path

import db
import gtm
import intel
import intel_views
import network
import playbook
import reo_customers
import toolkit

OUT = Path(__file__).resolve().parent / "files" / "playbooks"


def render(key):
    with db.connect() as c:
        intel.init(c)
        reo_customers.init(c)
        g = gtm.build(intel_views.board_rows(intel.load_all(c)), reo_customers.manual(c))
        r = next(x for x in g["all"] if x["key"] == key)
        net = intel_views._net(c, r)
        notes = [n["note"] for n in r["a"].get("uc_notes", []) if n["kind"] == "note"]
    pb = playbook.build(r, net)
    L = []
    w = L.append
    w(f"# Founder-led playbook: {r['name']}\n")
    w(f"**Tier {r['tier']}, rank {r['rank']}** | customer status: {r['elig']['label']} | built from recorded research; every claim has a source or is labelled; nothing is sent.\n")
    w(f"> **Highest-priority next action:** {pb['next_action']}\n")
    w("## 1. Why this account is Tier A\n")
    o = pb["objective"]
    w(f"- {o['why']}\n- Use case on record: {o['use_case']}.\n- Opportunity (hypothesis): {o['opportunity']}\n- Timing: {o['timing']}")
    w("- Score breakdown (hypothesis weights, not probabilities):")
    for d in r["s"]["dims"].values():
        w(f"  - {d['label']}: {'unknown (assumed 50%)' if d['assumed'] else str(round(d['value'] * 100)) + '%'}: {d['why']}")
    w(f"- Fit caveats: {'; '.join(toolkit._fit_caveats(r['a'])) or 'none recorded'}\n")
    w("## 2. Buying committee (all current per the pages cited)\n")
    w("| Name | Title | Role (judgement, to confirm) | Evidence |\n|---|---|---|---|")
    for c in pb["committee"]:
        w(f"| {c['name']} | {c['title']} | {c['role_in_buying'].replace('_', ' ')} | \"{c['quote']}\" [{c['published'] or 'undated'}]({c['source_url']}) |")
    w("\nNot found publicly: named developer-relations, community, revenue-operations or growth owners. Treat the roles above as hypotheses until a conversation confirms who owns signal tooling day to day.\n")
    w("## 3. Reo.Dev leadership and the relationship evidence\n")
    for l in net["leaders"]:
        if l["name"] == "Reo.Dev (company)":
            inv = ", ".join(f["org"] for f in l["facts"] if f["status"] == "verified")
            w(f"- **Reo.Dev investors (verified from press):** {inv}.")
            continue
        facts = "; ".join(f"{f['org']} ({f['kind']}, {'verified' if f['status'] == 'verified' else 'supplied, NOT verified'})" for f in l["facts"])
        w(f"- **{l['name']}**, {l['role_now']}: {facts}.")
    w("\n**Result of the overlap search:** no page states that any buying-committee member, or incident.local's investors, shares a verified affiliation with a Reo.Dev leader. "
      "Incident.io's investors (Insight Partners, Index Ventures, Point Nine, Mantis VC) do not overlap with Reo.Dev's (Elevation Capital, Heavybit, India Quotient, Foster Ventures, Uncorrelated Ventures, Antler, Boldcap and named angels). "
      "No education is stated publicly for any committee member, so alumni overlap cannot be tested. The education claims supplied for Reo.Dev's leaders (IIT Kharagpur, IIT Delhi, IIIT Allahabad, ISB) are **not yet verified by any public page we could read**, so none is used.\n".replace("incident.local's", "Incident.io's"))
    w(f"**Conclusion: {pb['relationship']['statement']}**\n")
    w("Verification tasks for Reo.Dev leadership (no one has been asked yet):")
    for t in pb["relationship"]["verification_tasks"]:
        w(f"- {t}")
    w("- Ask each leader to confirm, with a source, their education and prior employers, so alumni and employer overlaps can be tested properly.\n")
    w("## 4. Routes ranked (initial-assumption weights: credibility 30, buying-committee access 25, commercial relevance 20, likelihood of an introduction 15, speed and effort 10)\n")
    for i, rt in enumerate(net["routes"], 1):
        dims = "; ".join(f"{l} {v}%" for l, v, wt in rt["score_dims"])
        w(f"{i}. **{rt['label']}**, score {rt['score']}: {rt['leader'] or 'Reo.Dev leader'} to {rt['target']} ({rt['title']}). {rt['evidence']} ({dims})")
    w(f"\n**Recommended route:** {pb['entry']['channel']}. **First stakeholder:** {pb['entry']['first_stakeholder']}. **Who sends:** {pb['entry']['initiator']}. Why: {pb['entry']['why']}\n")
    w("## 5. Public context worth knowing\n")
    for n in notes:
        if n.startswith("Public appearance") or n.startswith("Hook"):
            w(f"- {n}")
    w("\n## 6. Messages (drafts for approval; fill the [placeholders])\n")
    m = pb["messages"]
    w("**Direct founder message to the first stakeholder**\n\n> " + m["direct_message"].replace("\n", "\n> ") + "\n")
    w("**Personalised email**\n\n> " + m["email"].replace("\n", "\n> ") + "\n")
    w("**LinkedIn note**\n\n> " + m["linkedin"] + "\n")
    w("**Follow-ups**\n")
    for f in m["followups"]:
        w("> " + f + "\n")
    w("**Meeting request and agenda**\n\n> " + m["meeting_request"] + "\n")
    w("**Intermediary messages:** not applicable. No intermediary has been identified; the intermediary and forwardable templates stay in the dashboard for use if one is confirmed.\n")
    w("## 7. Discovery conversation and offer\n")
    mt = pb["meeting"]
    w(f"- Purpose: {mt['purpose']}\n- Questions: " + " ".join(f"({i}) {q}" for i, q in enumerate(mt["questions"], 1)))
    w("- Likely objections: " + "; ".join(f"{o}: {a}" for o, a in mt["objections"]))
    w(f"- Demo: {mt['demo']}\n- Offer: {mt['offer']}\n- Desired next commitment: {mt['next_commitment']}\n")
    w("## 8. Four-week sequence and route to a qualified opportunity\n")
    for wk, st, d in pb["sequence"]:
        w(f"- **{wk}: {st}.** {d}")
    w("\n**Qualified opportunity means:** a booked meeting where the owner of revenue tooling agrees to review a sample of their own accounts, then a named owner and a scoped pilot. Success is measured by logged steps: introduction requested, confirmed (only when someone confirms it), declined, message sent, accepted, replied, meeting booked, opportunity created.\n")
    w("## 9. Contingency\n")
    w(f"- No warm path: {pb['contingency']['no_warm_path']}\n- If an intermediary declines: {pb['contingency']['intermediary_declines']}\n")
    w("## 10. Limits of this research\n")
    w("- Committee titles for two people come from theorg.com (community-maintained); one co-founder's title conflicts across sources.\n- No DevRel, community or RevOps owner is named publicly.\n"
      "- Customer status against Reo.Dev's customer list is unverified, so nothing may be sent yet.\n- Some quotes were captured through summarising tools and should be checked on the page before use.\n")
    return "\n".join(L) + "\n", r


if __name__ == "__main__":
    key = sys.argv[1] if len(sys.argv) > 1 else "incident-io"
    text, r = render(key)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{key}-founder-led-playbook.md").write_text(text, encoding="utf-8")
    print("wrote", OUT / f"{key}-founder-led-playbook.md", len(text.split()), "words")
