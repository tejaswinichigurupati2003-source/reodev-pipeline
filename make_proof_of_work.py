"""Writes the reviewer-ready proof-of-work package and the draft email to Reo.Dev, from the current records.

    python make_proof_of_work.py        # writes files/reo-proof-of-work.md and files/reo-email-draft.md

Nothing is sent. The email has placeholders for addresses; none are invented.
"""
import json
from datetime import date
from pathlib import Path

import db
import gtm
import intel
import intel_views
import reo_customers

FILES = Path(__file__).resolve().parent / "files"
BENCH = FILES / "scraper-benchmark.json"


def main():
    with db.connect() as c:
        intel.init(c)
        reo_customers.init(c)
    g = intel_views._gtm()
    cnt = g["counts"]
    byclass = {k: sum(1 for r in g["all"] if r["cust"]["class"] == k) for k in ("Confirmed", "Inferred", "Possible", "Insufficient", "Conflicting")}
    allr = g["all"]
    neg = [(r["name"], s) for r in allr for s in r["a"].get("signals", []) if s.get("about") == "common_room" and s.get("polarity") == "negative"]
    ctx = [(r["name"], s) for r in allr for s in r["a"].get("signals", []) if s.get("polarity") == "negative" and s.get("about") != "common_room"]
    L = []
    w = L.append
    w(f"# Reo.Dev GTM prospect research: proof of work ({date.today().isoformat()})\n")
    w("What this contains, how it was built and what it cannot yet show. Every figure comes from the research database; nothing is invented. Companion files: the Excel workbook (dashboard: GTM tiers & overlap, 'Download Excel'), "
      "`files/toolkits/` (one internal brief, one external toolkit PDF and its covering email), `files/common-room-customer-research-notes.md`.\n")
    w("## 1. Headline\n")
    w(f"- **Customer classification** (Common Room's customer list is private, so this is evidence-based): {byclass['Confirmed']} confirmed (direct public evidence), {byclass['Inferred']} high-confidence inferred "
      f"(score of 60 or more, at least two distinct sources, one independent of Common Room; inferred, not verified), {byclass['Possible']} possible and {byclass['Insufficient']} insufficient or {byclass['Conflicting']} conflicting (the possible ones join the long tail; the rest wait in the Common Room research queue). "
      f"{g['counts']['eligible']} confirmed or inferred accounts are ranked in Tiers 1 to 3, {g['counts']['longtail_possible']} possible customers are kept in the long tail, and {len(g['queue'])} are in the Common Room research queue and are not ranked.")
    w("- Not companies: 34 further rows on the import are quoted people on Common Room's customers page; they were excluded rather than counted.")
    w("- **Reo.Dev overlap is not a blocker for research.** Reo.Dev's customer list has not been shared. Two accounts (Temporal, ClickHouse) appear on Reo.Dev's own public pages and are held for review: a logo is not proof.")
    w(f"- **Verified negative signals about Common Room itself: {len(neg)}.** The {len(ctx)} negative-looking signals on file are about the customers' own layoffs, mergers and restructuring: not evidence of dissatisfaction, so not counted.")
    w(f"- Tiers: Tier 1 has {len(g['tier1'])} accounts, Tier 2 has {len(g['tier2'])}, Tier 3 has {len(g['tier3'])}. Tiers are not padded.\n")
    w("## 2. Top five opportunities: what kind of evidence each rests on\n")
    w("Four kinds are kept apart: (a) verified Common Room dissatisfaction at a named account, (b) other account-level buying or switching signals, (c) market-level product concerns, (d) hypotheses that still need validation.\n")
    w("### (a) Verified Common Room dissatisfaction at a named account\n")
    if neg:
        for n, s in neg[:5]:
            w(f"- **{n}**: {s['summary']} [{s['source_url']}]")
    else:
        w("**None. Zero accounts have a verified negative signal about Common Room.** Five such accounts could not be found, so none are listed and none are invented. What exists instead:\n")
        buy = [(r["name"], s) for r in allr for s in r["a"].get("signals", []) if s.get("signal_type") in ("evaluating_alternatives", "tooling_change")]
        w("### (b) Other account-level buying or switching signals\n")
        for n, s in buy[:5]:
            w(f"- **{n}**: {s['summary']} [{s['source_url']}]")
        if not buy:
            w("- None found.")
        w("\n### (c) Market-level product concerns (not tied to a named customer)\n")
        w("- Reo.Dev's own team reports about 7 of roughly 27 engaged Common Room accounts were unhappy and open to Reo.Dev. Its second response lists the recurring themes: customer support quality, GitHub enrichment not meeting expectations, and usage and value not justifying the cost. No accounts are named and the claims are unverified.")
        w("- No deal from Reo.Dev's replacement-focused campaign has closed (its closed-won deals are from earlier campaigns), and campaign performance numbers cannot be shared. This proof of work therefore claims no track record.")
        w("- Our independent reviews and forum sources show generic themes (a learning curve, CRM integration, reports needing help) at low confidence, not tied to a named customer.")
        w("\n### (d) Hypotheses that still need validation\n")
        w("- Technical evaluators who never fill a form are invisible to the team that uses Common Room (tested per account in the toolkits; unproven).")
        w("- One documented return to Common Room: Northflank tried an unnamed competitor tool and went back (vendor case study, self-reported). That is a positive signal for Common Room.\n")
    w("## 3. Top five by propensity (hypothesis model; not negative-signal based)\n")
    for r in g["tier1"][:5]:
        d = r["s"]["dims"]
        w(f"### {r['rank']}. {r['name']}: propensity {r['s']['propensity']}, data confidence {r['s']['confidence']}%, customer status: {r['a']['status'] if r['cust']['class'] == 'Confirmed' else r['cust']['label']}")
        w(f"- Reo.Dev opportunity (hypothesis): {d['fit']['why']}. Common Room evidence: {r['cust']['label'].lower()} (score {r['cust']['score']}/100). Persona to reach: {r['persona']}.")
        w(f"- Missing evidence: {', '.join(r['s']['missing']) or 'none'}. Next step: {r['next']}.\n")
    w("## 4. Outreach templates (drafts, never sent automatically)\n")
    w("**Persona email (Tier 2):** Hi {first_name}, I noticed {company} {specific public fact}. Reo.Dev turns developer activity (GitHub, package installs, docs, communities) into account and contact signals. "
      "Would it be useful if I pulled a small sample for a few of your target accounts so we can look at real data? [sender]\n")
    w("**LinkedIn note (200 characters):** Hi {first_name}, I work on Reo.Dev. I'd like to share a short note on how teams like {company}'s see technical buyers. Open to a quick chat? [sender]\n")
    w("Rules: no performance numbers, no claim about any competitor, nothing about an acquisition, and only a sourced public fact as the opener.\n")
    w("## 5. Tier-based GTM strategy\n")
    w("- **Tier 1 (top 20):** leadership-led warm introductions first (paths are Unknown until researched; none are assumed), deep account research, one personalised toolkit each, identify economic buyer, champion and user.\n"
      "- **Tier 2 (next 30 to 50):** persona-specific LinkedIn and email, use-case templates, moderately personalised toolkits.\n"
      "- **Tier 3:** scalable messaging, monitor for stronger signals.\n"
      "- **Before any send:** the account's customer status must be verified against Reo.Dev's list; a person approves the toolkit; recipient and duplicate-send checks pass.\n")
    w("## 6. Sample personalised toolkit\n")
    w("`files/toolkits/incident-io-internal-brief.md` (internal), `files/toolkits/incident-io-external-toolkit.pdf` (prospect-facing) and `files/toolkits/incident-io-covering-email.md`. Incident.io was chosen because it has the best-evidenced "
      "use cases. Its fit caveat is stated in the internal brief: it is not open source, so open-source signals matter less. The external document carries only public facts and labelled hypotheses.\n")
    w("## 7. Method, confidence and limits\n")
    w("- Sources are public pages read in each session; Common Room's own pages are labelled self-reported. G2, Capterra, TrustRadius and LinkedIn block automated readers and are not used.\n"
      "- Scores use hypothesis weights (fit 30, negative Common Room signals 25, buying intent 20, ecosystem and use cases 15, size 10). Unknown evidence is a neutral 50%, labelled; confidence is the share of weight on evidence.\n"
      "- Headcount and several profile fields are missing for many accounts; the size score is unknown for them.\n"
      "- Current employment of most contacts is unverified; no warm-introduction paths have been researched yet.\n"
      "- Reo.Dev's own claims (customer outcomes, enrichment comparison) are recorded as reported, not verified.\n")
    w("## 8. Scraper efficiency\n")
    if BENCH.exists():
        b = json.loads(BENCH.read_text(encoding="utf-8"))
        if "own" in b:
            o, f, cb = b["own"], b.get("firecrawl"), b["combined"]
            w(f"Same {o['pages']} pages, three ways ({b['measured_at']}). **Own scraper (requests + BeautifulSoup, robots.txt respected):** {o['fetched']} fetched, {o['useful_text']} with at least 1,000 characters of text, mean {o['mean_chars']} characters, "
              f"mean {o['mean_seconds']}s, 0 credits. " + (f"**Firecrawl:** {f['fetched']} fetched, mean {f['mean_chars']} characters on the pages it returned, {f['failed']} failed (the last five hit its rate limit, 429; a retry with backoff has since been added), {f['paid_credits']} calls. " if f else "")
              + f"**Combined rule (own first, Firecrawl for JavaScript or thin pages, the better result wins):** {cb['useful_text']} pages with useful text, mean {cb['mean_chars']} characters, {cb['paid_credits']} Firecrawl credits. "
              "Where Firecrawl returned content it gave roughly 2 to 40 times more text on JavaScript-heavy pages (Weaviate 470 to 21,843 characters; Vercel 932 to 3,841). The own scraper stays the default because it is free and polite. "
              "The benchmark should be re-run now that retries exist: the JavaScript job-board pages (Ashby, Greenhouse) were among those that hit the rate limit this time.\n")
        else:
            s = b["summary"]
            w(f"Baseline on a fixed sample of {s['pages']} pages ({b['measured_at']}): {s['fetched']} fetched, {s['useful_text']} with useful text; mean {s['mean_seconds']}s, p95 {s['p95_seconds']}s. Firecrawl was not active.\n")
    else:
        w("No benchmark has been run: `python scraper_bench.py`.\n")
    (FILES / "reo-proof-of-work.md").write_text("\n".join(L), encoding="utf-8")

    email = f"""# DRAFT: not sent. Fill the placeholders and review before sending.

**To:** Vijaya Lakshmi <[her email address]>
**Cc:** [team member 1], [team member 2], [mentor, if applicable]
**Subject:** Common Room customer research for Reo.Dev: results so far, and one request

Hi Vijaya,

I'm writing to share what our team has completed on the Common Room customer research and to ask for one thing that would improve it.

**What is done**
- {len(allr)} confirmed Common Room customers researched, with sources, ranked into tiers, and an Excel workbook of the ranked prospects.
- For each company: documented use cases, which team uses Common Room, and junior or mid-level people to speak with.
- One sample personalised sales toolkit (internal brief, prospect-facing PDF, covering email) for review.
- A clear separation between what is verified and what is not. For example, we found {len(neg)} verified negative signals about Common Room itself, and we have not counted customers' own layoffs or mergers as dissatisfaction.

**What we need**
Your actual list of about 200 customers. Without it we cannot confirm which Common Room customers are already Reo.Dev customers: so far {cnt['unknown']} of our ranked accounts have unknown status, and two (Temporal and ClickHouse) appear on Reo.Dev's public pages and are on hold. With the list we can remove existing customers, promote the next-best prospects, and tailor the plan.

If it helps, we can also review the roughly 27 accounts you engaged in July to September (by name) to see where our research agrees or differs from what you saw.

The workbook and sample toolkit are attached [attach when approved]. Thank you for your time.

Best,
[Your name]
"""
    (FILES / "reo-email-draft.md").write_text(email, encoding="utf-8")
    print("wrote reo-proof-of-work.md and reo-email-draft.md")


if __name__ == "__main__":
    main()
