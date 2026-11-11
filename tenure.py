"""How long have they demonstrably been using Common Room?

Kept apart, because mixing them up is the classic mistake:
  adoption date           a source STATES when they started or rolled it out
  usage by a date         a source published on that date shows them using it. They may have started long before.
  indirect evidence       suggests use but carries no usable date (an undated page, a logo, a job-ad mention)
  unknown                 nothing

An undated page cannot establish tenure. A date read from a listing page, a search snippet or anywhere the source itself does not state it is not
used either. Dates of employees joining, company founding, funding or anything not about Common Room are never used.
"""
import re

from ra_common import need_url, new_id, now, parse_ym, today, vendor_hosted, years_between, ym_now

CLASSES = {"adoption": "Confirmed adoption date", "usage_by": "Confirmed usage by date", "indirect": "Indirect evidence"}
EVIDENCE_TYPES = ("case_study", "company_blog", "webinar_or_podcast", "linkedin_post", "job_description", "conference_talk", "archived_page", "review_or_discussion", "other")
# where the date comes from. Only the first two can establish tenure.
DATE_BASES = {"publication": "The source's own publication date", "stated_in_text": "The text itself states the date",
              "unverified": "Date not stated by the source (a listing, snippet or guess): not used"}
BUCKETS = {"Below 1.5 years": "Potentially higher switching friction.", "1.5 to 2 years": "Intermediate evaluation window.",
           "Above 2 years": "Potentially more likely to evaluate alternatives.", "Unknown": "No tenure-based conclusion."}


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_tenure (id TEXT PRIMARY KEY, account_key TEXT, classification TEXT, adoption_date TEXT, usage_date TEXT, "
               "source_published TEXT, stated_duration_months INTEGER, evidence_type TEXT, source_url TEXT, quote TEXT, confidence TEXT, retrieved_at TEXT, "
               "origin TEXT, created_at TEXT, date_basis TEXT)")
    from ra_common import ensure_columns
    ensure_columns(db, "ra_tenure", {"date_basis": "TEXT"})
    db.execute("CREATE INDEX IF NOT EXISTS ra_tenure_acct ON ra_tenure (account_key)")
    # one-time: say where each older date came from. A date counts only if the source published it or its text states it.
    for r in db.rows("SELECT id, classification, adoption_date, usage_date, source_published, quote FROM ra_tenure WHERE date_basis IS NULL"):
        if r["classification"] == "indirect":
            basis = ""
        elif r["source_published"] and parse_ym(r["source_published"]):
            basis = "publication"
        elif r["classification"] == "adoption" or re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{4}|Q[1-4] \d{4}|\b20\d{2}\b", r["quote"] or "", re.I):
            basis = "stated_in_text"
        else:
            basis = "unverified"
        db.execute("UPDATE ra_tenure SET date_basis = ? WHERE id = ?", [basis, r["id"]])


def add(db, key, classification, source_url, adoption_date="", usage_date="", source_published="", stated_duration_months=None, evidence_type="other",
        quote="", confidence="low", retrieved_at="", origin="manual", date_basis=""):
    """Store one piece of tenure evidence. The rules are enforced here, not left to whoever types."""
    if classification not in CLASSES:
        raise ValueError("Choose a classification: confirmed adoption date, confirmed usage by date, or indirect evidence")
    source_url = need_url(source_url, "Tenure evidence")
    if classification == "adoption" and not parse_ym(adoption_date):
        raise ValueError("A confirmed adoption date needs the date the source states (for example 2025-02)")
    if classification == "usage_by" and not parse_ym(usage_date):
        raise ValueError("Usage by a date needs the date the source was published or the usage was shown (for example 2024-06)")
    if classification == "indirect":
        adoption_date = usage_date = ""   # indirect evidence never carries a date that counts
    if classification == "usage_by":
        adoption_date = ""                # a source that only shows usage does not state an adoption date
    if stated_duration_months and not parse_ym(source_published):
        raise ValueError("A stated duration (for example 'a year and a half') needs the date of the source that says it")
    if not date_basis:
        date_basis = "" if classification == "indirect" else ("publication" if parse_ym(source_published) else ("stated_in_text" if classification == "adoption" else "unverified"))
    if classification == "usage_by" and date_basis == "unverified":
        raise ValueError("Usage by a date needs the source's own publication date, or a date its text states. An undated page cannot establish tenure; save it as indirect evidence.")
    db.execute("INSERT INTO ra_tenure (id, account_key, classification, adoption_date, usage_date, source_published, stated_duration_months, evidence_type, source_url, "
               "quote, confidence, retrieved_at, origin, created_at, date_basis) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               [new_id(), key, classification, (adoption_date or "")[:20], (usage_date or "")[:20], (source_published or "")[:20],
                int(stated_duration_months) if stated_duration_months else None, evidence_type if evidence_type in EVIDENCE_TYPES else "other",
                source_url, (quote or "")[:500], confidence if confidence in ("high", "medium", "low") else "low", (retrieved_at or today())[:20], origin, now(), date_basis])


def usable(r):
    """A record can establish a date only if it is dated and the source itself (publication or its own text) says so."""
    return r.get("classification") in ("adoption", "usage_by") and (r.get("date_basis") in ("publication", "stated_in_text"))


def summarise(records, as_of=None):
    """Everything the screens show about one company's tenure. Pure function of the evidence rows."""
    as_of = as_of or ym_now()
    adopt = [(parse_ym(r["adoption_date"]), r) for r in records if usable(r) and r["classification"] == "adoption" and parse_ym(r["adoption_date"])]
    usage = [(parse_ym(r["usage_date"]), r) for r in records if usable(r) and r["classification"] == "usage_by" and parse_ym(r["usage_date"])]
    indirect = [r for r in records if not usable(r)]
    out = {"classification": "Unknown", "explicit_adoption": "", "earliest_usage": "", "latest_usage": "", "source_published": "", "evidence_type": "",
           "min_known_years": None, "estimate": "", "confidence": "", "source_url": "", "bucket": "Unknown", "hypothesis": BUCKETS["Unknown"], "notes": [],
           "records": len(records), "indirect": len(indirect), "dated": len(adopt) + len(usage), "vendor_only": False, "stale": False, "currency": "",
           "independent": 0, "undated": sum(1 for r in records if r["classification"] != "indirect" and not usable(r))}
    dated = adopt + usage
    if not dated:
        if records:
            out["classification"] = CLASSES["indirect"]
            out["notes"].append("Only undated or indirect evidence. An undated page cannot establish tenure, so there is no tenure conclusion.")
        return out
    first_adopt = min(adopt, key=lambda t: t[0][0] * 12 + t[0][1]) if adopt else None
    earliest = min(dated, key=lambda t: t[0][0] * 12 + t[0][1])
    latest = max(dated, key=lambda t: t[0][0] * 12 + t[0][1])
    out["classification"] = CLASSES["adoption"] if first_adopt else CLASSES["usage_by"]
    out["explicit_adoption"] = first_adopt[1]["adoption_date"] if first_adopt else ""
    out["earliest_usage"], out["latest_usage"] = (earliest[1]["adoption_date"] or earliest[1]["usage_date"]), (latest[1]["adoption_date"] or latest[1]["usage_date"])
    best = first_adopt[1] if first_adopt else earliest[1]
    out["source_published"], out["evidence_type"], out["confidence"], out["source_url"] = best["source_published"], best["evidence_type"], best["confidence"], best["source_url"]
    out["min_known_years"] = max(0.0, years_between(earliest[0], latest[0]))
    out["vendor_only"] = all(vendor_hosted(r["source_url"]) for _, r in dated)
    out["independent"] = sum(1 for _, r in dated if not vendor_hosted(r["source_url"]))
    since = years_between((first_adopt or earliest)[0], as_of)
    out["years_since"] = since
    if first_adopt:
        out["bucket"] = "Below 1.5 years" if since < 1.5 else ("1.5 to 2 years" if since <= 2 else "Above 2 years")
        if first_adopt[0][2] in ("year", "quarter"):
            out["notes"].append("The source gives only a " + first_adopt[0][2] + ", so the exact month is not known.")
    else:   # usage shown by a date: the real start could be earlier, so a young date proves nothing
        if since >= 2:
            out["bucket"] = "Above 2 years"
        elif since >= 1.5:
            out["bucket"] = "1.5 to 2 years"
            out["notes"].append("Usage is shown from this date; the real start may be earlier, so tenure is at least this long.")
        else:
            out["bucket"] = "Unknown"
            out["notes"].append("Usage was shown only recently. The real start could be much earlier, so no tenure conclusion is drawn.")
    out["hypothesis"] = BUCKETS[out["bucket"]]
    last = out["latest_usage"]
    if years_between(latest[0], as_of) > 1.5:
        out["stale"] = True
        out["currency"] = f"Latest dated evidence of use is {last}: current use has not been re-confirmed recently"
        out["notes"].append(f"The latest dated evidence is from {last}, more than 18 months ago. The category assumes they still use it; that is not confirmed.")
    else:
        out["currency"] = f"Latest dated evidence of use is {last}"
    est = [(parse_ym(r["source_published"]), r["stated_duration_months"]) for r in records if usable(r) and r.get("stated_duration_months") and parse_ym(r["source_published"])]
    if est:
        (y, m, _), months = est[0]
        total = y * 12 + m - months
        lo, hi = total - 3, total + 3
        out["estimate"] = f"{lo // 12}-{lo % 12 or 12:02d} to {hi // 12}-{hi % 12 or 12:02d}"
        out["notes"].append(f"Estimated adoption window: the source says they had used it for {months} months as of its date (plus or minus 3 months). An estimate, not a stated date.")
    if out["vendor_only"]:
        out["notes"].append("All dated evidence is published by Common Room itself (self-reported).")
    if out["undated"]:
        out["notes"].append(f"{out['undated']} further record(s) carry a date the source does not state; they are not used.")
    return out
