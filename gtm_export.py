"""The Excel workbook: ranked prospects, tiers, overlap, signals, contacts, evidence, method, gaps and scraper performance.

Spreadsheet-safe: any text that starts with = + - @ is prefixed so a spreadsheet never runs it as a formula. Filters and frozen header rows on every sheet.
"""
import io
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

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


def build(g, evidence_rows, generated):
    wb = Workbook()
    wb.remove(wb.active)
    conf = {"High": "High", "Medium": "Medium", "Low": "Low"}

    def account_row(r):
        a = r["a"]
        return [r["rank"] if r["rank"] else "", r["name"], a["domain"], a["status"], r["elig"]["label"], f"Tier {r['tier']}" if r["tier"] else "Not ranked", r["s"]["propensity"], r["s"]["fit"],
                r["s"]["switching"], f"{r['s']['confidence']}%", r["persona"], r["channel"], r["ready"], r["next"], "; ".join(r["s"]["missing"]) or "none", _src(r)]
    head = ["Rank", "Company", "Domain", "Common Room status", "Acquisition eligibility", "Tier", "Propensity (0-100)", "Fit score", "Switching evidence score", "Data confidence", "Persona (team that uses it)",
            "Channel", "Outreach readiness", "Recommended next action", "Missing evidence", "Source links"]
    ranked = sorted(g["all"], key=lambda r: (r["rank"] is None, r["rank"] or 0, r["name"].lower()))
    _sheet(wb, "Master Accounts", head, [account_row(r) for r in ranked], {"Source links": 60, "Recommended next action": 44, "Outreach readiness": 36})
    _sheet(wb, "Tier 1 - Top 20", head, [account_row(r) for r in g["tier1"]], {"Source links": 60, "Recommended next action": 44})
    _sheet(wb, "Tier 2 - Next 30-50", head, [account_row(r) for r in g["tier2"]], {"Source links": 60, "Recommended next action": 44})
    _sheet(wb, "Long Tail", head, [account_row(r) for r in g["tier3"]] or [["", "No accounts in Tier 3: every eligible account fits in Tiers 1 and 2"] + [""] * 14], {"Source links": 60})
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
    meth = [["Model", "100-point hypothesis model. Weights are strategic hypotheses, not validated switching probabilities."]]
    for k, w in gtm.WEIGHTS.items():
        meth.append([gtm.LABELS[k], f"{w} points"])
    meth += [["Unknown evidence", "Counts as a neutral 50% and is labelled assumed. Missing evidence is never read as negative."],
             ["Confidence", "Share of the weight that rests on evidence."],
             ["Negative signals", "Only signals about Common Room itself. A customer's own layoffs, mergers or restructuring, and Common Room's acquisition, are not counted."],
             ["Eligibility", "Overrides the score. Existing Reo.Dev customers are excluded and kept in a separate view; potential overlaps go to manual review; unknown accounts may be ranked but cannot be sent to until verified."],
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
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
