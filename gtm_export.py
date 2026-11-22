"""The Excel workbook: ranked prospects, tiers, overlap, signals, contacts, evidence, method, gaps and scraper performance.

Spreadsheet-safe: any text that starts with = + - @ is prefixed so a spreadsheet never runs it as a formula. Filters and frozen header rows on every sheet.
"""
import io
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import custclass
import gtm
import intros
import reo_customers
import usecases

BENCH = Path(__file__).resolve().parent / "files" / "scraper-benchmark.json"
HEAD_FILL = PatternFill("solid", fgColor="1F2937")


def safe(v):
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return v
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


def _sheet(wb, title, header, rows, widths=None):
    ws = wb.create_sheet(title[:31])
    ws.append(header)
    for r in rows:
        ws.append([safe(x) for x in r])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{ws.max_row}"
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(h, min(max(len(h) + 4, 14), 48))
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    return ws


def _src(r):
    return " ; ".join(sorted({u for d in r["s"]["dims"].values() for u in d["sources"]}))[:600]


SETS = {"universe": ("Master Accounts", "Common Room Research Queue", "Evidence & Sources", "Scoring Methodology", "Data Gaps - Review Queue"),
        "targets": ("Tier 1 - Top 20", "Tier 2 - Next 30-50", "Tier 3 - Long Tail", "Existing Customers - Overlap", "Top 5 Switching Signals", "Contacts & Warm Intros", "Scoring Methodology")}


def build(g, evidence_rows, generated, which="all"):
    wb = Workbook()
    wb.remove(wb.active)
    conf = {"High": "High", "Medium": "Medium", "Low": "Low"}

    def group(r):
        if r["elig"]["excluded"]:
            return "Excluded: existing Reo.Dev customer"
        if r["elig"]["review"]:
            return "Overlap review (not contacted)"
        if r.get("watch"):
            return "Common Room research queue"
        return f"Tier {r['tier']}" if r["tier"] else "Not ranked"

    def account_row(r):
        a = r["a"]
        live = a.get("live") or {}

        def f(k, empty="Unknown"):
            v = ((live.get(k) or {}).get("value") or "").strip()
            return v if v and v.lower() != "unknown" else empty
        n = a.get("size")
        size = "Unknown" if not n else "Small (under 50)" if n < 50 else "Mid-market (50 to 1,000)" if n <= 1000 else "Large (over 1,000)"
        c = r["s"]["confidence"]
        negs = [x for x in a.get("signals", []) if x.get("about") == "common_room" and x.get("polarity") == "negative"]
        neg = " | ".join(f"{x['summary']} [{x.get('source_url', '')}]" for x in negs) or "None verified (unknown, not satisfied)"
        cu = r["cust"]
        path = intros.path_status(a.get("intros", []))
        why = r["elig"]["why"] if (r["elig"]["excluded"] or r["elig"]["review"]) else (cu["why"] if r.get("watch") else "")
        sources = " ; ".join(f"{u} ({dt or 'undated'}, {pts} pts)" for _, pts, _, u, dt in cu["sources"])
        return [r["rank"] if r["rank"] else "", r["name"], a["domain"], "Company", f("industry"), f("headquarters"), f("employee_count"), f("revenue", "Unknown (not researched)"), size,
                cu["score"], cu["label"] + (" (inferred, not verified)" if cu["class"] == custclass.INFERRED else ""), cu["usage"], sources,
                "High" if c >= 70 else "Medium" if c >= 40 else "Low", f"{r['s']['propensity']} (range {r['s']['range'][0]} to {r['s']['range'][1]})",
                group(r), why, neg, r["persona"], {"Verified": "Warm path confirmed", "Potential": "Possible, not confirmed"}.get(path, "None found"),
                r["channel"], r["next"], "; ".join(r["s"]["missing"]) or "none", _src(r)]

    def record_row(x):   # people and duplicate records are listed, not silently dropped
        return ["", x["name"], x.get("domain", ""), x["type"], "", "", "", "", "", "", "Not a company", "", x.get("source", ""), "", "", "Excluded record", x["reason"], "", "", "", "", "", "", ""]
    head = ["Rank", "Company", "Domain", "Record type", "Industry", "Geography (HQ)", "Headcount", "Revenue", "Account size", "Common Room customer confidence (0-100)", "Customer classification",
            "Current usage status", "Common Room evidence (URL, date, points)", "Research confidence", "Reo.Dev acquisition propensity (0-100)", "Tier / group", "Exclusion or queue reason",
            "Negative signals about Common Room", "ICP persona (team that uses it)", "Warm path", "Recommended outreach", "Recommended next action", "Missing evidence", "Source links"]
    pad = lambda msg: [["", msg] + [""] * (len(head) - 2)]
    ranked = sorted(g["all"], key=lambda r: (r["rank"] is None, r["rank"] or 0, r["name"].lower()))
    _sheet(wb, "Master Accounts", head, [account_row(r) for r in ranked] + [record_row(x) for x in g.get("records", [])], {"Source links": 60, "Recommended next action": 44, "Common Room evidence (URL, date, points)": 70, "Exclusion or queue reason": 50})
    _sheet(wb, "Tier 1 - Top 20", head, [account_row(r) for r in g["tier1"]] or pad("Empty"), {"Source links": 60, "Recommended next action": 44, "Common Room evidence (URL, date, points)": 70})
    _sheet(wb, "Tier 2 - Next 30-50", head, [account_row(r) for r in g["tier2"]] or pad("Empty"), {"Source links": 60, "Recommended next action": 44, "Common Room evidence (URL, date, points)": 70})
    pool = len(g["tier1"]) + len(g["tier2"]) + len(g["tier3"])
    _sheet(wb, "Tier 3 - Long Tail", head, [account_row(r) for r in g["tier3"]] or pad(f"No Tier 3 accounts: the eligible pool (confirmed or inferred Common Room customers) is {pool}; Tier 1 takes {gtm.TIER1} and Tier 2 up to {gtm.TIER2_MAX}, so Tier 3 starts above {gtm.TIER1 + gtm.TIER2_MAX}. {len(g['queue'])} companies wait in the Common Room Research Queue."), {"Source links": 60})
    _sheet(wb, "Common Room Research Queue", head, [account_row(r) for r in g["queue"]] or pad("Empty"), {"Source links": 60, "Common Room evidence (URL, date, points)": 70, "Exclusion or queue reason": 50})
    ex = [[r["name"], r["elig"]["label"], reo_customers.LABEL_EXCLUDED if r["elig"]["excluded"] else "Manual review: do not contact", r["s"]["propensity"], r["elig"]["why"], " ; ".join(r["elig"]["sources"])]
          for r in g["excluded"] + g["review"]]
    _sheet(wb, "Existing Customers - Overlap", ["Company", "Status", "Treatment", "Propensity score (kept for reference)", "Why", "Sources"],
           ex or [["None identified", "", "", "", "Reo.Dev's customer list has not been shared, so overlap verification is incomplete.", ""]], {"Why": 70, "Sources": 50})
    # signals: verified negative signals about Common Room itself, then everything else kept apart
    neg, other = [], []
    for r in g["all"]:
        for s in r["a"].get("signals", []):
            row = [r["name"], s.get("signal_type"), s.get("polarity"), s.get("basis"), s.get("about"), s.get("confidence"), s.get("summary"), s.get("source_url"), s.get("signal_date"), s.get("retrieved_at")]
            (neg if s.get("about") == "common_room" and s.get("polarity") == "negative" else other).append(row)
    sig_head = ["Company", "Type", "Polarity", "Basis", "About", "Confidence", "Summary", "Source", "Published", "Retrieved"]
    ws = _sheet(wb, "Top 5 Switching Signals", sig_head, neg[:5] or [["NONE", "", "", "", "", "", f"Verified negative signals about Common Room itself: {len(neg)}. The signals on file for these customers concern the customers' own layoffs, mergers and "
                                                                    "restructuring (company context). They are not evidence of dissatisfaction with Common Room and are listed on the next block for reference only.", "", "", ""]], {"Summary": 80, "Source": 50})
    ws.append([])
    ws.append(["Company-context signals (not about Common Room; NOT evidence of switching)"])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    for row in other:
        ws.append([safe(x) for x in row])
    people = []
    for r in g["all"]:
        for c in r["a"]["contacts"]:
            people.append([r["name"], r["elig"]["label"], c["name"], c["title"], c.get("team") or "", {"junior": "Junior", "mid": "Mid-level", "senior": "Senior"}.get(c.get("seniority_band"), ""), c.get("location") or "",
                           c["involvement_label"], c["interview_fit"], c["linkedin"] or "", c.get("linkedin_status") or "to send", c["stage_label"], c.get("why_this_person") or "", c["employment_verification"] or "unverified",
                           "Warm-introduction path: " + intros.path_status(r["a"].get("intros", [])) + ("; " + "; ".join(f"{i['person']} ({i['affiliation'] or 'path'})" for i in r["a"].get("intros", [])) if r["a"].get("intros") else " (nothing found or not researched; none invented)")])
    _sheet(wb, "Contacts & Warm Intros", ["Company", "Acquisition eligibility", "Name", "Title", "Team", "Level", "Location (stated)", "Involvement", "Interview fit", "LinkedIn", "LinkedIn request", "Interview stage",
                                           "Why this person", "Employment verification", "Warm introduction"], people, {"Why this person": 50, "Warm introduction": 40})
    _sheet(wb, "Evidence & Sources", ["Company", "Kind", "Detail", "Source", "Published", "Independent", "Confidence"], evidence_rows, {"Detail": 70, "Source": 50})
    meth = [["Two separate scores", "Common Room customer evidence (does the company use Common Room?) is scored apart from Reo.Dev acquisition propensity (would it be a good prospect?)."],
            ["Customer evidence (0-100)", "Vendor page 30 (all commonroom.io pages count as one source); independent job post or own page naming Common Room 35; independent reference 25; older than 18 months 10; generic fit 0. Each site counts once."],
            ["Customer classes", "Confirmed: direct evidence (case study, named testimonial, or two independent sources), whatever the score. High-confidence inferred: 60 or more, two or more sources, one independent of Common Room; inferred, not verified. Possible: 30 to 59, Insufficient evidence: under 30, Conflicting: contradicting evidence (all three wait in the Common Room Research Queue and are never ranked into a tier)."],
            ["Model", "100-point hypothesis model for acquisition propensity. Weights are strategic hypotheses, not validated switching probabilities."]]
    for k, w in gtm.WEIGHTS.items():
        meth.append([gtm.LABELS[k], f"{w} points"])
    meth += [["Unknown evidence", "Unknown stays unknown: it is shown as unknown, not as a signal. For ranking only it is held at a neutral 50%, and every score is shown with the range it could take (all unknown at 0 to all unknown at 100%)."],
             ["Confidence", "Share of the weight that rests on evidence."],
             ["Negative signals", "Only signals about Common Room itself. A customer's own layoffs, mergers or restructuring, and Common Room's acquisition, are not counted."],
             ["Eligibility", "Existing Reo.Dev customers are excluded; potential overlaps (a public logo) go to manual review. Reo.Dev's customer list is not available, so unknown overlap does not block research or drafting. Inferred accounts must never be told they use Common Room."],
             ["Tiers", f"Tier 1: top {gtm.TIER1} ranked accounts; Tier 2: next up to {gtm.TIER2_MAX}; Tier 3: the rest. Counts are real: tiers are not padded."],
             ["Overlap list", "Reo.Dev's customer list (about 200) has not been shared. Public logos are only 'potential overlap', never proof."],
             ["Generated", generated]]
    _sheet(wb, "Scoring Methodology", ["Item", "Detail"], meth, {"Detail": 110})
    gaps = []
    for r in g["all"]:
        a = r["a"]
        gaps.append([r["name"], r["elig"]["label"], "; ".join(r["s"]["missing"]) or "none", ", ".join(a["missing_fields"]) or "none", "yes" if r["people"] else "no junior or mid-level person on the team yet", r["next"]])
    _sheet(wb, "Data Gaps - Review Queue", ["Company", "Customer status", "Scoring dimensions with no evidence", "Profile fields missing", "Junior or mid-level contact", "Next action"], gaps, {"Next action": 60})
    perf = [["No benchmark has been run yet. Run: python scraper_bench.py", ""]]
    if BENCH.exists():
        b = json.loads(BENCH.read_text(encoding="utf-8"))
        if "own" in b:   # own scraper vs Firecrawl vs the combined rule, on the same pages
            perf = [["Baseline (own scraper), first run", json.dumps(b.get("baseline"))], ["Own scraper, this run", json.dumps(b["own"])], ["Firecrawl, this run", json.dumps(b.get("firecrawl"))],
                    ["Combined rule (own first; Firecrawl for JavaScript or thin pages; the better result wins)", json.dumps(b["combined"])]]
            for r in b["rows"]:
                f = r.get("firecrawl")
                perf.append([r["url"], f"own {r['own']['chars']} characters{' (needs JavaScript)' if r['own']['needs_js'] else ''}{' ' + r['own']['error'] if r['own']['error'] else ''}; Firecrawl "
                             + (f"{f['chars']} characters" if f and f["ok"] else (f['error'] if f else "not used")) + f"; combined used {r['combined']['via'] or 'own'} ({r['combined']['chars']})"])
        else:
            perf = [[f"Baseline measured {b['measured_at']}", json.dumps(b["summary"])]] + [[r["url"], f"{'ok' if r['ok'] else 'FAILED'}, {r['seconds']}s, {r['chars']} characters{', needs JavaScript' if r['needs_js'] else ''} {r['error']}"] for r in b["rows"]]
    _sheet(wb, "Scraper Performance", ["Item", "Result"], perf, {"Item": 60, "Result": 90})
    if which in SETS:   # the same data cut into the two deliverable workbooks
        for ws in list(wb.worksheets):
            if ws.title not in SETS[which]:
                wb.remove(ws)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
