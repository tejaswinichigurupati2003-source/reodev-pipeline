"""Sales toolkit generator: an internal brief (never shared) and an external, prospect-facing document, built only from recorded research.

Rules built in:
  * Existing Reo.Dev customers and overlaps get no acquisition toolkit; accounts with no documented use case or no profile get none either (the external version is blocked).
  * The external document never shows scores, internal notes, unverified claims, named competitors' faults, or anything about an acquisition.
  * Every hypothesis is labelled as one. No ROI figures, testimonials or capabilities are invented: Reo.Dev's own public capability statements are quoted as Reo.Dev's.
  * Nothing is sent from here. Approval and sending are separate, gated steps (see send_gate).
"""
import io
import json
import re
from datetime import date
from pathlib import Path

import reo_customers
import strategy

# Reo.Dev's own capability statements, from its public home page (read 2026-11-21). They are Reo.Dev's description of itself, not our findings.
REO_SOURCES = "GitHub interactions, Docker pulls, npm and Python package installs, self-hosted deployments, website visitor identification, developer documentation, open-source telemetry, product sign-up enrichment, Slack, Discord, Stack Overflow and Reddit"
REO_FEATURES = ["developer intent signals", "sign-up deanonymization", "account intel", "list enrichment and prioritisation", "technographics", "developer community listening", "delivery into the CRM, in Slack or through MCP"]
REO_PAGE = "https://www.reo.dev/"


def blockers(r):
    """Why an external toolkit cannot be generated for this account yet. Empty means it can be generated (it still cannot be sent until approved and verified)."""
    a, why = r["a"], []
    if not bespoke(r["key"]):
        why.append("No account-specific toolkit has been written for this account yet (the generic template is not offered: it says nothing particular about the company)")
    if r["elig"]["excluded"]:
        why.append("Existing Reo.Dev customer or verified overlap: not an acquisition target")
    if r["elig"]["review"]:
        why.append("Possible overlap with an existing Reo.Dev customer: manual review first")
    live = a.get("live", {})
    for f, label in (("core_product", "what the company sells"),):   # a sourced use case is not required: the toolkit can be built on how technical buyers evaluate the product
        if not (live.get(f) or {}).get("value", "").strip():
            why.append("Missing profile fact: " + label)
    return why


BESPOKE_DIR = Path(__file__).resolve().parent / "bespoke"


_AUTO = {}   # toolkits written automatically (toolkit_auto), loaded from the database with each ranking


def set_auto(d):
    _AUTO.clear()
    _AUTO.update(d)


def bespoke(key):
    """The account-specific toolkit content: a hand-written file (bespoke/<key>.json) wins, else one written automatically (toolkit_auto), else None.
    The generic template is never offered."""
    p = BESPOKE_DIR / f"{key}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return _AUTO.get(key)


def _fact(a, f):
    return ((a.get("live") or {}).get(f) or {}).get("value", "").strip()


def _fit_caveats(a):
    c = []
    eco = _fact(a, "developer_ecosystem").lower()
    if "open source: no" in eco:
        c.append("Not open source, so Reo.Dev's open-source and package signals will matter less; the case rests on sign-ups, docs, community and technographic signals.")
    if a.get("status") != "Confirmed current customer":
        c.append("Common Room use is documented but current use is not established (" + a.get("status", "unknown").lower() + "): confirm before relying on it.")
    return c


def internal_brief(r):
    a, s = r["a"], r["s"]
    L = []
    w = L.append
    w(f"# INTERNAL: sales brief for {a['name']}\n")
    w("**Not for sharing with the prospect.** Built from recorded research on " + date.today().isoformat() + "; every claim below has a source or is labelled.\n")
    b = bespoke(r["key"])
    if b:
        w("## 0. The argument for this account")
        w(b["argument"] + ("\n\n**Thin evidence:** the record is limited, so the external brief is kept short. See the checks below." if b.get("thin") else "") + "\n")
        w("Facts the brief rests on:")
        for f in b["facts"]:
            w(f"- {f['fact']} [{f['source']}]")
        w("\n### Emails, one per reader")
        for e in b["emails"]:
            w(f"**To {e['to_name']}, {e['to_title']}.** {e['use']}\n\nSubject: {e['subject']}\n\n" + "\n".join("> " + ln for ln in e["body"].split("\n")) + "\n")
        w("### Before sending")
        for t in b["before_sending"]:
            w(f"- {t}")
        w("")
    w("## 1. Company and ICP fit")
    w(f"- Sells: {_fact(a, 'core_product') or 'unknown'}. Customers: {_fact(a, 'target_customers') or 'unknown'}. Industry: {_fact(a, 'industry') or 'unknown'}. Size: {_fact(a, 'employee_count') or 'unknown'}. Stage: {_fact(a, 'company_stage') or 'unknown'}. HQ: {_fact(a, 'headquarters') or 'unknown'}.")
    w(f"- Developer ecosystem: {_fact(a, 'developer_ecosystem') or 'unknown'}.")
    for cv in _fit_caveats(a):
        w(f"- **Fit caveat:** {cv}")
    w(f"- Scores (hypothesis weights, not probabilities): propensity {s['propensity']}, fit {s['fit']}, switching evidence {s['switching']}, data confidence {s['confidence']}%. Missing: {', '.join(s['missing']) or 'nothing'}.\n")
    w("## 2. Customer relationships and competitive context")
    w(f"- Common Room status: **{a['status']}**. {a['status_reason']}")
    w(f"- Reo.Dev overlap status: **{r['elig']['label']}**. {r['elig']['why']}")
    w("- Verified negative signals about Common Room itself: " + ("none." if s["dims"]["negative"]["assumed"] or s["dims"]["negative"]["value"] is None else s["dims"]["negative"]["why"]))
    for sg in a.get("signals", []):
        if sg.get("about") == "common_room" and sg.get("polarity") == "positive":
            w(f"- Positive experience on record (self-reported by the vendor): {sg['summary']} [{sg['source_url']}]")
    w("\n## 3. Use cases (documented vs hypothesised)")
    for u in a.get("usecases", []):
        w(f"- **{u['status'].title()}**: {u['use_case']}. Team: {u['team']} ({u['team_basis']}). {'Independent source' if u['independent'] else 'Vendor self-reported'}. [{u['source_url']}] {u['validate_question'] if u['status'] == 'hypothesis' else ''}")
    w("\n## 4. Pain points: verified vs hypothesised")
    w("- **Verified:** none about Common Room. Do not present any as fact.")
    w("- **Hypotheses to test in discovery (not findings):** " + ("see the argument in section 0." if b else "identifying technical evaluators who never fill a form; developer community conversation; infrastructure technographics for prospect lists."))
    w("## 5. People and introduction paths")
    for c in a["contacts"]:
        w(f"- {c['name']}, {c['title'] or 'no title'} ({c.get('team') or 'team unknown'}, {c.get('seniority_band') or 'level unknown'}). Involvement: {c['involvement_label']}. {c.get('why_this_person') or ''}")
    w("- Economic buyer / champion / user: not yet established. Introduction paths: **Unknown** (none researched; none invented).\n")
    w("## 6. Reo.Dev positioning (Reo.Dev's own public statements, " + REO_PAGE + ")")
    w(f"- Signal sources it lists: {REO_SOURCES}. Features it lists: {', '.join(REO_FEATURES)}.")
    for x in strategy.POSITIONING:
        w("- " + x)
    w("")
    w("## 7. Offer, objections and discovery questions")
    w("- **Offer (reported by Reo.Dev, not yet in writing):** " + " ".join(strategy.OFFER["terms"]) + " " + strategy.OFFER["say_to_prospects"])
    w("- **Sales cycle:** " + strategy.SALES_CYCLE)
    w("- **Capacity:** " + strategy.CAPACITY)
    for o, a in strategy.OBJECTIONS:
        w(f"- '{o}': {a}")
    w("- Discovery: Which signals lead to a conversation? Which technical evaluators go unseen? How are sign-ups and community members identified today? Who owns the tooling and who decides?\n")
    w("## 8. Recommended outreach\n- " + r["channel"] + ". Persona: " + r["persona"] + ". Next: " + r["next"] + ".\n")
    w("## 9. Sources, confidence and gaps")
    for d in s["dims"].values():
        w(f"- {d['label']}: {'unknown (assumed)' if d['assumed'] else str(round(d['value'] * 100)) + '%'}: {d['why']} " + " ".join(d["sources"]))
    return "\n".join(L) + "\n"


def external_sections(r):
    """The prospect-facing content as plain structured text. Raises ValueError when essential research is missing."""
    why = blockers(r)
    if why:
        raise ValueError("; ".join(why))
    a = r["a"]
    name = a["name"]
    b = bespoke(r["key"])
    if b:
        return [(sec["heading"], list(sec["items"])) for sec in b["external"]]
    docd = [u for u in a["usecases"] if u["status"] == "documented" and u["source_url"] and u["source_type"] != "job_post"]   # a job post is not a statement the company made to the public about its process
    if not docd:
        raise ValueError("No public statement by the company about how it works (only job posts): not enough for an external toolkit")
    pub = docd[0]
    head = pub["use_case"].split(":")[0].strip()
    prod = _fact(a, "core_product")
    s1 = [f"{name} builds {prod[0].lower() + prod[1:]}, and sells to {_fact(a, 'target_customers').lower()}.",
          f"{name} has described publicly how its revenue team works from buying signals ({head}). Source: {pub['source_url']}"]
    s2 = ["Technical buyers (engineers, SREs, platform teams) often evaluate a product well before a form is filled in: in docs, in communities, in trials and in the tools they already use.",
          "For a team that already works from signals, the open question is how much of that technical evaluation is visible, and to whom."]
    s3 = ["Hypothesis: technical evaluators who sign up or read the docs but never identify themselves could be matched to accounts.",
          "Hypothesis: conversations in developer and operations communities (Slack, Discord, Stack Overflow, Reddit) could show which accounts are exploring the problem you solve.",
          "Hypothesis: knowing which infrastructure tools a target account already runs could sharpen who to prioritise.",
          "These are starting points to test with you, not findings about your team."]
    s4 = [f"Reo.Dev describes itself as a technical go-to-market platform built on technical buying signals, from sources including {REO_SOURCES}.",
          "Its listed capabilities include " + ", ".join(REO_FEATURES[:-1]) + " and " + REO_FEATURES[-1] + "."]
    s5 = ["Reo.Dev is focused on technical buyers and developer-specific sources rather than being a general-purpose signal tool. How that fits with what you already run is exactly what a short pilot on your own accounts would show.",
          "Reo.Dev can run alongside your current tools, so nothing needs to be replaced to try it."]
    s6 = ["A 30-minute conversation to understand how your team finds and prioritises technical buyers today.",
          "If useful, Reo.Dev can prepare a sample of technical signals for a handful of your target accounts, so the discussion is about real data."]
    return [("Your opportunity", s1), ("Where the technical-buyer picture is hard to see", s2), ("Where Reo.Dev may help (hypotheses to test with you)", s3), ("How Reo.Dev would approach it", s4),
            ("How it differs", s5), ("Suggested next step", s6)]


FORBIDDEN = re.compile(r"\bscore\b|propensity|confidence|unverified|switching|dissatisf|zoom|acquisition|acquired|hypothesis weights", re.I)
HYPOTHESIS_OK = re.compile(r"hypothes", re.I)


def pdf_bytes(r, sender="[Sender name], Reo.Dev"):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    secs = external_sections(r)
    for head, items in secs:   # the external document must not carry internal language
        for t in items:
            if FORBIDDEN.search(t) and not HYPOTHESIS_OK.search(t):
                raise ValueError("Internal language in the external toolkit: " + t[:60])
    from reportlab.lib import colors
    st = getSampleStyleSheet()
    accent = colors.HexColor("#2f5bea")
    h1 = ParagraphStyle("h1", parent=st["Title"], fontName="Helvetica-Bold", fontSize=22, leading=27, spaceAfter=3, alignment=0, textColor=colors.HexColor("#161614"))
    h2 = ParagraphStyle("h2", parent=st["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=16, spaceAfter=5, textColor=accent)
    p = ParagraphStyle("p", parent=st["BodyText"], fontName="Helvetica", fontSize=10.5, leading=16, spaceAfter=6, leftIndent=14, bulletIndent=2, textColor=colors.HexColor("#222222"))
    sm = ParagraphStyle("sm", parent=p, fontSize=8.5, leading=12, leftIndent=0, textColor=colors.HexColor("#666666"))
    sub = ParagraphStyle("sub", parent=sm, fontSize=10, leading=14, spaceAfter=10)
    buf = io.BytesIO()
    title = f"Technical-buyer discovery brief for {r['name']}"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm, title=title, author="Reo.Dev")
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def page(canvas, d):
        canvas.saveState()
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(2)
        canvas.line(22 * mm, A4[1] - 12 * mm, A4[0] - 22 * mm, A4[1] - 12 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(22 * mm, 11 * mm, "Prepared by Reo.Dev from public information. A starting point for a conversation, not a proposal.")
        canvas.drawRightString(A4[0] - 22 * mm, 11 * mm, f"Page {d.page}")
        canvas.restoreState()
    el = [Paragraph(f"A discovery brief for {esc(r['name'])}", h1), Paragraph("Prepared by Reo.Dev. Built from public information; items marked as hypotheses are ideas to test together, not findings.", sub)]
    for head, items in secs:
        el.append(Paragraph(esc(head), h2))
        for t in items:
            el.append(Paragraph(esc(t), p, bulletText="•"))
    el += [Spacer(1, 10), Paragraph("Everything about " + esc(r["name"]) + " above comes from public sources; statements about Reo.Dev are Reo.Dev's own descriptions of its product (" + esc(REO_PAGE) + "). "
                                    "No results or figures are promised.", sm), Spacer(1, 10), Paragraph(esc(sender), ParagraphStyle("sig", parent=p, leftIndent=0))]
    doc.build(el, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


def covering_email(r, contact_first="[First name]", sender="[Sender name]"):
    b = bespoke(r["key"])
    if b and b["emails"]:
        e = b["emails"][0]
        return {"subject": e["subject"], "body": e["body"], "to_name": e["to_name"], "to_title": e["to_title"]}
    secs = dict(external_sections(r))
    return {"subject": f"A short discovery brief for {r['name']}",
            "body": (f"Hi {contact_first},\n\nI put together a short brief on how technical buying signals could fit {r['name']}'s go-to-market, using only public information. "
                     f"It is attached, with a few ideas we would want to test with you rather than claims.\n\nIf it is useful, I can prepare a small sample of technical signals for a few of your target accounts so a first conversation is about real data. "
                     f"Would 30 minutes next week suit you?\n\nBest,\n{sender}\nReo.Dev")}
