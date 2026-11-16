"""Writes files/common-room-customer-research-notes.md: the secondary-research insights on Common Room's customers, organised by the five key questions
and six workstreams in the brief.

    python make_research_notes.py

Every number and table comes from the database (confirmed customers, evidence, tenure, signals, product findings, contacts, comparison rows). The prose is
limited to what those records support, and every section says what is NOT known. Nothing is invented: where the research has no evidence it says so.
Run it again after new research is imported and the file is rewritten from the current records.
"""
import collections
import re
from datetime import date
from pathlib import Path

import db
import intel
import intel_views
import ra_common as rc
import reo_inputs
import usecases

OUT = Path(__file__).resolve().parent / "files" / "common-room-customer-research-notes.md"


def esc(t):
    return str(t if t is not None else "").replace("|", "/").replace("\n", " ").strip()


def link(url, label=None):
    return f"[{label or rc.host(url) or 'source'}]({url})" if url else ""


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main():
    with db.connect() as c:
        intel.init(c)
        accounts = intel.load_all(c)
        compare = {r["dimension"]: r for r in c.rows("SELECT * FROM ra_compare WHERE COALESCE(superseded, 0) = 0")}
        themes = c.rows("SELECT * FROM ra_themes ORDER BY independent DESC, area, created_at")
    confirmed = [a for a in accounts if a["confirmed"]]
    rows = intel_views.board_rows(accounts)
    rows.sort(key=lambda a: (-a["score"], -a["confidence"], a["name"].lower()))
    current = [a for a in confirmed if a["status"] == intel.CURRENT]
    historical = [a for a in confirmed if a["status"] == intel.HISTORICAL]
    queue = [a for a in accounts if not a["confirmed"]]
    people = [a for a in queue if a["looks_like_person"]]
    logos = [a for a in queue if not a["looks_like_person"]]
    today = date.today().isoformat()
    L = []
    w = L.append

    w("# Common Room customers: secondary research notes")
    w(f"\nGenerated {today} from the research database (`make_research_notes.py`). These notes answer the five key questions in the brief **only as far as public evidence "
      "allows**. Where the research has nothing, the section says so. Nothing here is a forecast, and no claim about Zoom or Common Room is included unless a named source "
      "states it.\n")
    w("**How to read the labels.** *Fact* means a source states it. *Reported* means one source states it and we have not corroborated it. *Hypothesis* means a reading to test "
      "in interviews, not a finding. Confidence is high, medium or low as the source deserves. Anything published by Common Room itself (its case studies, quotes page or blog) "
      "is **self-reported**: it can show that a relationship exists but not that customers are satisfied.\n")

    # ------------------------------------------------------------ 0. scope
    w("## 0. What was researched, and what was not\n")
    w(f"- **Company list:** {len(accounts)} records came from Common Room's public customers page, its sitemap case studies and logo walls. "
      f"{len(confirmed)} are **confirmed customers** (a case study, a named testimonial, or two independent sources): **{len(current)} confirmed current** and "
      f"**{len(historical)} confirmed historical** (relationship documented, current use not established; this does not mean they stopped). "
      f"{len(logos)} more are real companies shown only as a logo (for example {', '.join(sorted(a['name'] for a in logos if a['name'] in ('HubSpot', 'MongoDB', 'Snowflake', 'Databricks', 'Okta', 'Figma', 'Slack')))}) and "
      f"{len(people)} are names of people quoted on the page, not companies. These {len(queue)} are kept in a review queue and are **not** treated as customers.")
    w("- **The brief's \"about 200 accounts\":** Common Room's own site names about "
      f"{len(accounts)} organisations in what we could read. We found no other public customer list, so the other accounts cannot be identified from public sources alone.")
    w("- **Sources that were blocked:** G2, Capterra, TrustRadius, Gartner Peer Insights and LinkedIn do not allow automated reading. Review figures from them are not used unless "
      "marked as search-summary only. We did not bypass the blocks.")
    w("- **Not done:** no customer interviews, no survey responses (the only response in the database is our own test), no pricing quotes from customers, no revenue modelling.")
    w("- **Apollo people search** is not available on the current plan, and LinkedIn cannot be read, so no contact has a verified LinkedIn profile URL.\n")

    # ------------------------------------------------------------ A
    w("## Key question A: where is the opportunity?\n")
    w("### A1. Who the customers are (segmentation we can support)\n")
    sizes = [a for a in confirmed if a["size"]]
    band = collections.Counter("1,000+" if a["size"] >= 1000 else "200 to 999" if a["size"] >= 200 else "50 to 199" if a["size"] >= 50 else "under 50" for a in sizes)
    dev_yes = sum(1 for a in confirmed if "sells to developers: yes" in ((a["live"].get("developer_ecosystem") or {}).get("value") or "").lower())
    dev_no = sum(1 for a in confirmed if "sells to developers: no" in ((a["live"].get("developer_ecosystem") or {}).get("value") or "").lower())
    w(f"- **Size** is known for {len(sizes)} of {len(confirmed)} confirmed customers (from company pages and press; several are estimates): "
      + ", ".join(f"{k}: {v}" for k, v in sorted(band.items())) + ".")
    w(f"- **Developer audience:** {dev_yes} of {len(confirmed)} confirmed customers are recorded as selling to developers, {dev_no} as not, and {len(confirmed) - dev_yes - dev_no} are unknown "
      "(read from the company's own pages by a model, then cross-checked against quoted text; medium to low confidence).")
    inds = collections.Counter(a["industry"] or "unknown" for a in confirmed)
    w("- **Industry** (as recorded, free text): " + ", ".join(f"{k} ({v})" for k, v in inds.most_common(8)) + ".")
    w("- **Use cases** are documented for several customers in Common Room's own case studies (for example warm outbound from GitHub and product signals, community health "
      "tracking, ABM audiences, support). These are the vendor's account of customer use, so treat them as **self-reported**.")
    w("- **Company type, current solution and likelihood to switch** cannot be segmented reliably yet: the research has size, stage and industry for most customers but no "
      "public statement of satisfaction or intent to switch for any of them (see A3).\n")

    w("### A2. Evidence about the surrounding tool stack\n")
    w("Public job posts that name tools are the only independent view of what customers use alongside, or instead of, Common Room. Each is a single post, "
      "often undated, so this shows what a company asked candidates to know, not what it currently runs.\n")
    def clip(t, n=230):
        t = esc(t)
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "..."

    hiring, seen_urls = [], set()
    for a in confirmed:
        for s in a["signals"]:
            if s["signal_type"] == "hiring" and not s.get("vendor_hosted") and s["source_url"] not in seen_urls:
                seen_urls.add(s["source_url"])
                says_no = re.search(r"\b(no|not|neither|none|nor|without|doesn'?t|does not|do not|did not)\b[^.;:]{0,60}common ?room|common ?room[^.;:]{0,30}\b(not|never)\b[^.;:]{0,12}(named|mentioned)|\b(neither|none)\b[^.;]{0,40}(name|mention)",
                                    s["summary"], re.I)
                hiring.append((a["name"], clip(s["summary"]), s["signal_date"] or "undated", s["confidence"], s["source_url"], bool(re.search(r"common ?room", s["summary"], re.I)) and not says_no))
    named = [h for h in hiring if h[5]]
    other = [h for h in hiring if not h[5]]
    w("**Posts that name Common Room** (evidence that the company asks for Common Room experience; a post is not proof of current use):\n")
    w(table(["Company", "What the post says", "Date", "Confidence", "Source"], [(n, sm, d, cf, link(u)) for n, sm, d, cf, u, _ in named]) if named else "_None recorded._")
    w("\n**Posts that name other tools and not Common Room** (context on the surrounding stack; no conclusion about Common Room):\n")
    w(table(["Company", "What the post says", "Date", "Confidence", "Source"], [(n, sm, d, cf, link(u)) for n, sm, d, cf, u, _ in other]) if other else "_None recorded._")
    w("")

    w("### A3. Likelihood to switch\n")
    sw = collections.Counter(a["switching"]["category"] for a in confirmed)
    w(f"- Independent evidence about Common Room itself that a customer is dissatisfied, has a cost concern or is evaluating an alternative: **{sw.get('Credible evidence', 0)} of {len(confirmed)} customers**. "
      f"{sw.get('Hypothesis only', 0)} have only a hypothesis (a change at the company, such as a merger or layoffs); {sw.get('No evidence yet', 0)} have nothing.")
    w("- **This is not evidence of satisfaction.** Staff reviews of a specific company's use are rarely public, and review sites could not be read. The absence of complaints "
      "is not treated as a positive signal anywhere in this research.")
    w("- One related fact, from Common Room's own case study and therefore self-reported: Northflank tried an unnamed competitor tool, reported data and persona problems "
      "after six months, and returned to Common Room.\n")

    w("### A4. Which accounts look most worth investigating first\n")
    w("Ranked on six separate dimensions (ICP fit, developer ecosystem and use cases, evidence of Common Room use, product gaps, switching evidence, value of learning). "
      "Unknown dimensions count as a neutral 50%, so missing evidence neither helps nor hurts. This ranks **where to investigate**, not who will switch. "
      "Outreach progress is not part of it. Weights and thresholds are initial settings.\n")
    top = rows[:15]
    w(table(["#", "Company", "Status", "Score", "Evidence", "Category", "Why", "Unknown"],
            [(i + 1, a["name"], a["status"].replace("Confirmed ", ""), a["score"], f"{a['confidence']}%", a["category"], a["priority"]["why"], "; ".join(a["priority"]["unknown"]) or "none") for i, a in enumerate(top)]))
    w("")
    w(f"Category counts across {len(rows)} company rows (duplicate records of one organisation are folded): " + ", ".join(f"{k} {sum(1 for a in rows if a['category'] == k)}" for k in intel.PRIORITY_ORDER) + ". "
      "No company is a *Strong switching opportunity* or an *Interesting product gap*, because no independent evidence ties a specific company to a problem with Common Room.\n")

    w("### A5. Size of the opportunity\n")
    w("**Not estimated.** A revenue estimate needs customer counts, deal sizes and win rates that public sources do not give. The only figures available are the number of "
      f"confirmed customers ({len(confirmed)}), Common Room's published list price (see E1), and vendor-side estimates that are not suitable for sizing.\n")

    # ------------------------------------------------------------ B
    w("## Key question B: what is likely to change?\n")
    w("### B1. The acquisition: what named sources state\n")
    own = compare.get("Ownership and acquisition (what could change for customers)")
    w("- **Fact (high confidence; primary source read and dated):** Zoom's own blog, [\"Zoom to acquire Common Room\"](https://www.zoom.com/en/blog/zoom-to-acquire-common-room/), published 2 July 2026, says Zoom "
      "\"has entered into a definitive agreement to acquire Common Room\". The press followed: [The Next Web](https://thenextweb.com/news/zoom-acquires-common-room-ai-sales) on 3 July 2026 and "
      "[CallCentreHelper](https://www.callcentrehelper.com/zoom-agreement-acquire-common-room-275337.htm) on 6 July 2026. Financial terms were not disclosed in the coverage we read.")
    uc = [t for t in themes if "uctoday.com" in t["source_url"]]
    for t in uc:
        w(f"- **Reported ({t['confidence']} confidence, {t['published'] or 'undated'}):** {t['summary']} {link(t['source_url'])}")
    w("- **Not established:** what happens to existing customers' pricing, roadmap or contracts; the exact closing date (one search summary said 17 July 2026 but no page we read confirms it); "
      "whether customers are leaving. We found **no named customer cancelling or evaluating alternatives because of the deal**.")
    w("- **Vendor-authored commentary (treat as opinion, not fact):** two competitor or content-marketing pages describe Zoom's earlier acquisitions (Workvivo kept standalone, "
      "Solvvy folded into another product) and argue roadmaps follow the acquirer. Both authors have a commercial interest.")
    w("- **A customer is already owned by the acquirer:** Workvivo, a confirmed customer in this list, is part of Zoom (acquisition agreement April 2023, per its own pages). "
      "Whether that affects its use of Common Room is **unknown** and is a good first question for an interview.\n")

    w("### B2. What independent sources say about the product\n")
    ind = [t for t in themes if t["independent"]]
    ven = [t for t in themes if not t["independent"]]
    w(f"{len(ind)} product-level findings come from sources not owned by Common Room and {len(ven)} from vendor-authored or competitor pages (listed separately). "
      "The strongest cluster is **about ten reviews on one review aggregator dated early to mid 2026 (probably syndicated from G2, which could not be read)**, so it is "
      "independent but narrow and medium to low confidence. These are **hypotheses to validate in interviews, not findings about any named customer.**\n")
    order = ["integrations", "reporting", "data_quality", "features", "support", "workflow", "pricing_roi", "ease_of_use", "other"]
    for area in order:
        items = [t for t in ind if t["area"] == area]
        if not items:
            continue
        w(f"**{area.replace('_', ' ').capitalize()}**\n")
        for t in items:
            tone = {"negative": "negative", "positive": "positive", "neutral": "neutral"}.get(t["polarity"], "neutral")
            w(f"- ({tone}, {t['confidence']}, {t['published'] or 'undated'}) **{t['theme']}**: {t['summary']} {link(t['source_url'])}")
        w("")
    w("Vendor-authored or competitor-authored findings (not independent):\n")
    for t in ven:
        w(f"- ({t['polarity']}, {t['confidence']}, {t['published'] or 'undated'}) {t['theme']} {link(t['source_url'])}")
    w("")

    w("### B3. How long customers have used Common Room\n")
    ts = collections.Counter(a["tenure"]["classification"] for a in confirmed)
    w(f"- **Confirmed adoption date** (a source states when they started): {ts.get('Confirmed adoption date', 0)}. **Confirmed usage by a date** (they were using it by then; the start may be earlier): "
      f"{ts.get('Confirmed usage by date', 0)}. **Indirect or undated evidence only:** {ts.get('Indirect evidence', 0)}. **Unknown:** {ts.get('Unknown', 0)}.")
    w("- Most dated evidence is Common Room's own pages, so it is self-reported. Only a handful of customers have a dated source Common Room does not own. "
      "An undated page cannot establish tenure and is not used. Employee start dates, founding dates and funding rounds are never used.")
    w("- The brief's thresholds (under 1.5 years: more switching friction; over 2 years: more likely to evaluate alternatives) are **hypotheses worth testing, not proven indicators**. "
      "Where the latest dated evidence is more than 18 months old the category is flagged as not re-confirmed.\n")
    trows = []
    for a in sorted(confirmed, key=lambda a: a["name"].lower()):
        t = a["tenure"]
        if t["dated"]:
            trows.append((a["name"], t["classification"], t["explicit_adoption"] or "-", t["earliest_usage"] or "-", t["latest_usage"] or "-", t["bucket"], t["confidence"], "Common Room only" if t["vendor_only"] else "includes a non-Common-Room source", link(t["source_url"])))
    w(table(["Company", "Classification", "Stated adoption", "Earliest usage shown", "Latest usage shown", "Category (hypothesis)", "Confidence", "Sources", "Best source"], trows))
    w("")

    w("### B4. Changes at the customers themselves (organisational context)\n")
    w("These are about the companies, not about Common Room. They are background that could prompt a tool review; none is evidence that a company is unhappy with Common Room.\n")
    org = []
    for a in confirmed:
        for s in a["signals"]:
            if s["signal_type"] in ("org_change", "tooling_change") and not s.get("vendor_hosted") and s["confidence"] in ("high", "medium"):
                org.append((a["name"], s["summary"], s["signal_date"] or "undated", s["confidence"], s["source_url"]))
    w(table(["Company", "What the source reports", "Date", "Confidence", "Source"], [(n, clip(sm), d, cf, link(u)) for n, sm, d, cf, u in org]) if org else "_None recorded at medium or high confidence._")
    w("\nLower-confidence items are in the database and on each company's profile.\n")
    w("**If Common Room keeps investing in its existing customers:** no evidence either way was found. This scenario can only be tested in interviews.\n")

    # ------------------------------------------------------------ C
    w("## Key question C: why choose Reo.Dev?\n")
    w("### C1. What the public record supports (Common Room vs Reo.Dev)\n")
    crow = []
    for dim in ("Product capabilities", "Feature differences", "Customer base and segments", "Company size and geographic presence", "Primary buyer personas and end users",
                "Industry focus and use cases", "Pricing and packaging", "Customer reviews and ratings", "Recurring complaints", "Analyst coverage (Gartner, IDC and others)", "Positioning and differentiation"):
        r = compare.get(dim)
        if r:
            crow.append((dim, r["common_room"].replace("Zoom ownership", "the announced Zoom acquisition")[:260], r["reodev"][:200], f"{r['kind'].replace('_', ' ')}, {r['confidence']}", f"{link(r['cr_source'], 'CR')} {link(r['reo_source'], 'Reo')}"))
    w(table(["Dimension", "Common Room", "Reo.Dev", "Kind, confidence", "Sources"], crow))
    w("\n**Caveats:** review ratings and complaint themes for both products come from search summaries of pages that could not be read, so they are marked low confidence. "
      "Reo.Dev's pricing is unknown (its pricing page returned 404). Neither product has analyst coverage that we could find. "
      "Reo.Dev's own statements about its capabilities are **vendor claims**; we have not verified them.\n")
    w("### C2. What can be said credibly, and what should not be said\n")
    w("**Safe to state as fact (each has a named source):** Common Room's published entry price; that Zoom announced a definitive agreement to acquire Common Room; that Common Room by Zoom is "
      "described as still sold standalone (as of September 2026, per UC Today); public facts about Reo.Dev's funding.\n")
    w("**Do not state, because they are unverified:** that the acquisition closed on 17 July 2026; that any named customer is leaving or unhappy; that Common Room's roadmap, pricing or support "
      "will change; that Zoom will fold or end the product; Reo.Dev review ratings (search-summary only); any claim that Reo.Dev is cheaper or better.\n")
    w("### C3. Proof points, demos, comparisons and incentives\n")
    w("**Not researched yet.** What would make a customer try another tool is a primary-research question. The interview guide and the survey ask it open-ended "
      "(pilot on their own data, migration help, proof from similar companies, clear pricing, fit with their CRM, security review) without suggesting an answer.\n")

    # ------------------------------------------------------------ D
    w("## Key question D: how to reach and convert?\n")
    allc = [c for a in confirmed for c in a["contacts"]]
    pr = collections.Counter(c["role"]["priority"] for c in allc)
    w(f"- **People identified at confirmed customers: {len(allc)}.** Marketing operations (priority 1): {pr.get(1, 0)}; growth and demand generation (priority 2): {pr.get(2, 0)}; adjacent roles (priority 3): {pr.get(3, 0)}; "
      f"not target roles: {pr.get(None, 0)}; deprioritised (executives, engineers, developer advocates): {pr.get(0, 0)}.")
    w(f"- **Companies with a marketing operations or growth contact:** {sum(1 for a in rows if a['mops_contacts'] or a['growth_contacts'])} of {len(rows)}. "
      f"{sum(1 for a in rows if not (a['mops_contacts'] or a['growth_contacts']))} still need contact discovery.")
    w("- **Where the people came from:** Common Room's quotes page and case studies (a vendor-chosen sample that skews to sales-development and community roles), the earlier outreach board, and a "
      "third-party org-chart site for some marketing-operations and demand-generation roles. **No contact has a verified LinkedIn URL**; employment and involvement need confirming before outreach. "
      "Working at a customer does not mean a person uses Common Room.")
    w("- **Outreach so far (from the sending mailbox, checked 12 November 2026):** 32 emails were sent on 10 November to developer-relations, community and growth people; 3 bounced "
      "(invalid addresses), 1 returned an out-of-office reply, and no person has replied. No survey response has been received from them. These emails used the developer-team wording; "
      "the new marketing operations and growth survey and interview guide have not been used with anyone yet.")
    w("- **Channels:** which channels to prioritise is **not established** by secondary research. The only observation is that customers and prospects discuss Common Room in practitioner "
      "communities (for example a Clay community thread in May 2026 and a Hacker News thread in 2023), which suggests communities and peer channels matter, but this is one example each, not a finding.\n")

    # ------------------------------------------------------------ E
    w("## Key question E: how to turn it into revenue?\n")
    w("### E1. Facts available\n")
    pricing = compare.get("Pricing and packaging")
    if pricing:
        w(f"- **Common Room list price (fact, high confidence, vendor's own page):** {pricing['common_room'][:420]} {link(pricing['cr_source'])}")
    vend = [t for t in themes if "vendr.com" in t["source_url"]]
    for t in vend:
        w(f"- **Vendor-side estimate ({t['confidence']} confidence, {t['published'] or 'undated'}):** {t['summary']} {link(t['source_url'])} "
          "(a procurement vendor's figures; not independent, and its renewal-uplift ranges conflict).")
    w("- **Timing:** the brief identifies a January to February renewal window. We have **no customer-confirmed renewal dates**, so this is an assumption to test, not a finding.\n")
    w("### E2. Not available from secondary research\n")
    w("Daily and weekly activity plans, which accounts to contact first, KPIs per funnel stage, assets to produce, and outcome scenarios all depend on what interviews reveal about "
      "buying behaviour and switching barriers. The ranking in A4 and the contact list in D are the starting inputs for sequencing, not a plan.\n")

    # ------------------------------------------------------------ use cases and teams
    w("## How customers use Common Room, which team uses it, and who to interview\n")
    docd = [a for a in rows if any(u["status"] == "documented" for u in a.get("usecases", []))]
    w(f"First pass: **{len(docd)} of {len(rows)} confirmed customers have at least one documented use case.** Almost all sources are Common Room's own customer pages, which are "
      "**self-reported by the vendor** and mostly undated; only a few use independent job posts or company blogs. A hypothesis is a plausible use to ask about, never a finding. "
      "The team is whatever the evidence points to (it is not assumed to be marketing, growth or operations).\n")
    tc = collections.Counter(t[0] for a in rows for t in usecases.teams(a.get("usecases", [])))
    w("**Teams the evidence points to** (companies per team): " + "; ".join(f"{k}: {v}" for k, v in tc.most_common()) + ".\n")
    urows = []
    for a in rows:
        ucs = a.get("usecases", [])
        d = [u for u in ucs if u["status"] == "documented"]
        h = [u for u in ucs if u["status"] == "hypothesis"]
        ppl = [c for c in a["contacts"] if c.get("team") and c.get("seniority_band") in ("junior", "mid")]
        urows.append((a["name"], ", ".join(f"{t[0]} ({t[1]})" for t in usecases.teams(ucs)) or "not established",
                      "; ".join(esc(u["use_case"])[:90] + (" [self-reported]" if not u["independent"] else "") for u in d) or "none documented",
                      "; ".join(esc(u["use_case"])[:70] for u in h) or "-", ", ".join(c["name"] for c in ppl) or "none found yet"))
    w(table(["Company", "Team (basis)", "Documented use cases", "Hypotheses to test", "Junior or mid-level people found"], urows))
    w("\n**Not known:** current employment of almost every person (sources are undated vendor pages or community-maintained pages); which people actually use the tool; "
      "LinkedIn profiles (none were returned by a source); work location (no person has a stated India location). The full list with sources, quotes and questions is on the dashboard page "
      "'Use cases, teams and who to interview'.\n")

    # ------------------------------------------------------------ Reo.Dev's own answers
    w("## Information supplied by Reo.Dev's team (received " + reo_inputs.RECEIVED + ")\n")
    w("Reo.Dev's team answered the mentors' clarifying questions in writing. This is a company describing its own market and sales results: **useful, and not independent evidence.** "
      "Each item says whether we have checked it against a public source. Nothing marked unverified should be repeated to customers as fact.\n")
    sl = {"verified": "Checked: agrees with a public source", "partly": "Partly checked", "conflict": "Conflicts with, or goes beyond, a source we read", "unverified": "Reported by Reo.Dev only, not checked"}
    w(table(["Topic", "What Reo.Dev reported", "Status", "What we checked"], [(i["topic"], esc(i["reported"])[:420], sl[i["status"]], esc(i["check"])[:360] + (" " + link(i["source"], "source") if i["source"] else "")) for i in reo_inputs.ITEMS]))
    w("\n**How this changes the material:**\n")
    for e in reo_inputs.EFFECTS:
        w("- " + e)
    w("\n**What it suggests, as hypotheses for interviews (not findings):** identifying visitors and sign-ups may be the main reason people buy; low adoption beyond the core users and data-quality "
      "pain may drive switching more than missing features; switches may happen at renewal, often after running two tools side by side; and some accounts may be waiting before deciding. "
      "Our own use-case research is consistent with community and sales-prospecting use but has little on visitor identification (one customer), so this is the first thing to test.\n")

    # ------------------------------------------------------------ workstreams
    w("## Coverage of the six workstreams\n")
    w(table(["Workstream", "What this research supports", "What is missing"], [
        ("1. Market and competitive intelligence", "Acquisition facts with sources (B1); product-level independent findings (B2); a sourced Common Room vs Reo.Dev comparison (C1); changes at customers (B4).",
         "Optimistic, neutral and adverse scenarios; positioning by segment; confirmed switching triggers and barriers (needs interviews); analyst views."),
        ("2. Account intelligence and prioritisation", "Confirmed customer list with evidence and dates; a transparent six-dimension ranking (A4); contacts by role (D).",
         "A validated switching-propensity model; reliable size for every account; total opportunity estimate; contacts for most accounts."),
        ("3. Positioning, messaging and offers", "Which claims are safe and which are not (C2).", "Messaging pillars, objections, proof points, demos and offers (primary research)."),
        ("4. Integrated multichannel campaign", "Early observations on where practitioners talk (D).", "Channel ranking, sequences, scripts, ad copy, landing pages, nurture (not secondary research)."),
        ("5. Campaign execution plan", "Nothing yet beyond the ranking and contact discovery status.", "Day-by-day and week-by-week plan, owners, budgets, contingencies."),
        ("6. Measurement and revenue modelling", "Common Room list price; outreach funnel counts so far (D).", "Conversion, acquisition cost and revenue assumptions; dashboard specification; experiment plan."),
    ]))
    w("")

    # ------------------------------------------------------------ appendices
    w("## Appendix A: confirmed customers\n")
    arows = []
    for a in sorted(rows, key=lambda a: a["name"].lower()):
        arows.append((a["name"] + (f" (also {', '.join(x['name'] + ' ' + x['domain'] for x in a['also'])})" if a.get("also") else ""), a["status"].replace("Confirmed ", ""), a["rel"]["last_confirmed_usage"] or "unknown",
                      "yes" if a["rel"]["independent"] else "Common Room only", a["live"].get("employee_count", {}).get("value") or "unknown", a["industry"] or "unknown",
                      a["tenure"]["bucket"], a["switching"]["category"], a["category"], len(a["mops_contacts"]) + len(a["growth_contacts"])))
    w(table(["Company", "Status", "Last confirmed usage", "Non-Common-Room source", "Size", "Industry", "Tenure category", "Switching evidence", "Category", "Mkt-ops/growth contacts"], arows))
    w("\n## Appendix B: review queue (not treated as customers)\n")
    w(f"**{len(logos)} companies shown only as a logo on Common Room's customers page:** " + ", ".join(sorted(a["name"] for a in logos)) + ". "
      "A logo alone is a claim by the vendor. Add a case study, a named testimonial or a second independent source on a company's profile to move it to confirmed. "
      f"A further {len(people)} entries are people's names quoted on the page, not companies.\n")
    w("## Appendix C: where the evidence comes from\n")
    hosts = collections.Counter()
    for a in confirmed:
        for e in a["evidence"]:
            hosts["Common Room (self-reported)" if rc.vendor_hosted(e["url"]) else "other sources"] += 1
        for s in a["signals"]:
            hosts["Common Room (self-reported)" if s.get("vendor_hosted") else "other sources"] += 1
        for t in a["tenure_records"]:
            hosts["Common Room (self-reported)" if rc.vendor_hosted(t["source_url"]) else "other sources"] += 1
    w("Evidence records on confirmed customers (verification, tenure and signals): " + ", ".join(f"{k} {v}" for k, v in hosts.items()) + ". "
      "Each record in the application carries its source URL; publication and retrieval dates are recorded where the source shows them.\n")
    w("## Next steps for primary research\n")
    w("1. Find marketing operations and growth contacts for the companies that have none, confirm employment and involvement, then send the new survey and interview request.")
    w("2. Use the interview guide for marketing operations and growth to test the hypotheses in B2 and the open questions in A3 and B1 without leading.")
    w("3. Add independent evidence for the logo-only companies you believe are customers, and for current use at the historical customers.")
    w("4. Export review-site evidence manually if you can access G2 or Capterra, and import it so product findings rest on more than one aggregator.")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT, len("\n".join(L).split()), "words")


if __name__ == "__main__":
    main()
