"""The two PDF deliverables: the Top 5 Opportunity Brief and the GTM Execution Playbook, built from the current records. Nothing here invents a fact: every statement comes from the
research database, and what is only a hypothesis or an assumption is labelled as one."""
import io
from datetime import date

import intros
import strategy


def _styles():
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    st = getSampleStyleSheet()
    return {"h1": ParagraphStyle("h1", parent=st["Title"], fontSize=20, leading=24, alignment=0, spaceAfter=4),
            "h2": ParagraphStyle("h2", parent=st["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=4),
            "h3": ParagraphStyle("h3", parent=st["Heading3"], fontSize=11, spaceBefore=8, spaceAfter=2),
            "p": ParagraphStyle("p", parent=st["BodyText"], fontSize=9.5, leading=13, spaceAfter=3),
            "sm": ParagraphStyle("sm", parent=st["BodyText"], fontSize=8, leading=10.5, textColor="#555555")}


def _doc(title):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate
    buf = io.BytesIO()
    return buf, SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=title)


def _esc(t):
    return str(t if t is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def _build(title, add):
    from reportlab.platypus import Paragraph, Spacer
    S = _styles()
    buf, doc = _doc(title)
    el = []
    P = lambda style, text: el.append(Paragraph(_esc(text) if style != "raw" else text, S["p" if style == "raw" else style]))
    add(P, el, Spacer)
    doc.build(el)
    return buf.getvalue()


def top5_pdf(g):
    top = g["tier1"][:5]
    neg = sum(1 for r in g["all"] for s in r["a"].get("signals", []) if s.get("about") == "common_room" and s.get("polarity") == "negative")
    classes = {}
    for r in g["all"]:
        classes[r["cust"]["label"]] = classes.get(r["cust"]["label"], 0) + 1

    def add(P, el, Spacer):
        P("h1", "Top 5 opportunity brief")
        P("sm", f"Reo.Dev competitive acquisition research, {date.today().isoformat()}. Built from public sources. Scores are evidence-strength heuristics and hypothesis weights, not probabilities.")
        P("h2", "How to read this")
        P("p", "Two separate scores. Common Room customer confidence (0 to 100) is how strong the public evidence is that the company uses or used Common Room. Reo.Dev acquisition propensity is how good a prospect it would be. "
               "Reo.Dev's official account list (which Reo.Dev says are all Common Room customers) decides which accounts are ranked; the confidence score is our own public evidence of Common Room use.")
        P("p", "Customer universe: " + "; ".join(f"{n} {k.lower()}" for k, n in sorted(classes.items(), key=lambda kv: -kv[1])) + f". All {len(g['tier1']) + len(g['tier2']) + len(g['tier3'])} ranked accounts are on Reo.Dev's official list; {len(g['queue'])} Common Room customers we found are not.")
        P("p", f"Verified negative signals about Common Room itself: {neg}. No account here is shown as dissatisfied. The reasons below are evidence of fit and hypotheses to test, not complaints.")
        for i, r in enumerate(top, 1):
            a, cu, s = r["a"], r["cust"], r["s"]
            P("h2", f"{i}. {r['name']}")
            P("p", f"Common Room customer confidence: {cu['score']}/100, {cu['label']}. {cu['usage']}. Acquisition propensity: {s['propensity']}/100 (range {s['range'][0]} to {s['range'][1]} depending on what is unknown), Tier {r['tier']}, rank {r['rank']}.")
            P("h3", "Evidence that they use Common Room")
            for h, pts, why, url, dt in cu["sources"]:
                P("sm", f"{why} ({dt or 'undated'}): {url}")
            P("h3", "Why Reo.Dev may be relevant (hypotheses to test)")
            P("p", s["dims"]["fit"]["why"] + ".")
            P("p", "Buying or switching signals: " + (s["dims"]["intent"]["why"] if not s["dims"]["intent"]["assumed"] else "none found (unknown, not read as satisfied or dissatisfied)") + ".")
            P("h3", "Who to approach")
            cs = [c for c in a["contacts"] if c.get("stage") != "disqualified"][:3]
            if cs:
                for c in cs:
                    P("sm", f"{c['name']}, {c['title'] or 'no title'} ({c.get('team') or 'team unknown'}).")
            else:
                P("sm", "No named contact yet.")
            P("p", "Warm introduction: " + {"Verified": "a shared affiliation is verified", "Potential": "an affiliation is verified but no Reo.Dev leader is named", "Unknown": "none found; no connection is assumed"}[intros.path_status(a.get("intros", []))] + ".")
            P("p", "Recommended next step: " + r["next"] + ".")
            P("sm", "Gaps: " + ("; ".join(s["missing"]) or "none") + ".")
    return _build("Top 5 opportunity brief", add)


def playbook_pdf(g):
    seg_count = {}
    for r in g["tier1"] + g["tier2"] + g["tier3"]:
        seg = strategy.segment_of(r)
        seg_count[seg] = seg_count.get(seg, 0) + 1

    def add(P, el, Spacer):
        P("h1", "GTM execution playbook")
        P("sm", f"Reo.Dev Common Room displacement campaign, {date.today().isoformat()}. A starting plan to adjust to Reo.Dev's real sales capacity and renewal dates. Messages are drafts; nothing is sent from the dashboard.")
        P("h2", "The funnel")
        for n, d in strategy.FUNNEL:
            P("p", f"{n}: {d}")
        P("h2", "Today's numbers")
        P("p", f"Tier 1: {len(g['tier1'])}. Tier 2: {len(g['tier2'])}. Tier 3: {len(g['tier3'])}. Not on Reo.Dev's list: {len(g['queue'])}. Segments among eligible accounts: " + "; ".join(f"{k} {v}" for k, v in sorted(seg_count.items(), key=lambda kv: -kv[1])) + ".")
        P("h2", "A play for each tier")
        for k in (1, 2, 3, "queue"):
            t = strategy.TIER_PLAYS[k]
            P("h3", f"{t['name']}: {t['style']}")
            P("sm", f"Owner: {t['owner']}. Cadence: {t['cadence']}")
            for x in t["actions"]:
                P("p", "- " + x)
        P("p", strategy.promotion_rule())
        P("h2", "Eight-week timeline (illustrative)")
        for wk, name, owner, tasks, out in strategy.TIMELINE:
            P("h3", f"{wk}: {name}")
            P("sm", f"Owner: {owner}")
            for x in tasks:
                P("p", "- " + x)
            P("sm", "Done when: " + out)
        P("h2", "Offer and terms (reported by Reo.Dev, not yet in writing)")
        P("p", strategy.OFFER["summary"])
        for x in strategy.OFFER["terms"]:
            P("p", "- " + x)
        P("sm", strategy.OFFER["say_to_prospects"])
        P("p", "Sales cycle: " + strategy.SALES_CYCLE)
        P("p", "Capacity: " + strategy.CAPACITY)
        P("h2", "Positioning rules")
        for x in strategy.POSITIONING:
            P("p", "- " + x)
        P("h2", "Objections and how to answer")
        for o, a in strategy.OBJECTIONS:
            P("p", o + ": " + a)
        P("h2", "Tier 2 sequences by segment (drafts)")
        for seg in [s for s, _ in strategy.SEGMENTS] + ["Other"]:
            q = strategy.sequence(seg)
            P("h3", seg + (f" ({seg_count.get(seg, 0)} eligible accounts)" if seg in seg_count else ""))
            P("sm", q["hypothesis"])
            for name, text in q["touches"]:
                P("p", name + ": " + text)
        P("h2", "Measurement")
        for k, d in strategy.KPIS:
            P("p", f"{k}: {d}.")
        P("p", "Results are only ever what has been recorded in the execution view. Forecasts are labelled as assumptions and never mixed with actual results.")
    return _build("GTM execution playbook", add)
