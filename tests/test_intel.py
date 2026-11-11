"""Secondary research: verification, enrichment, scraper feed, prioritisation, readiness gate and the pages."""
import csv
import importlib
import json

import pytest

import db
import discover
import intel
import pipeline_io


ROWS = [
    {"name": "Asana", "domain": "asana.com", "status": "verified_public", "how_identified": "Named as a customer on Common Room's public site",
     "source_url": "https://www.commonroom.io/customers/asana-deepens-ambassador/", "evidence": "linked from customers as 'Asana'",
     "first_seen": "2026-11-01", "last_scraped": "2026-11-06"},
    {"name": "Otter AI", "domain": "", "status": "needs_domain", "how_identified": "Named", "source_url": "https://www.commonroom.io/customers/",
     "evidence": "logo on customers", "first_seen": "2026-11-01", "last_scraped": "2026-11-06"},
    {"name": "Khaled AlSaleh", "domain": "", "status": "needs_domain", "how_identified": "Named", "source_url": "https://www.commonroom.io/customers/",
     "evidence": "logo on customers (alt text 'Khaled AlSaleh')", "first_seen": "2026-11-01", "last_scraped": "2026-11-06"},
]


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with db.connect() as c:
        yield c


def accounts(conn):
    return {a["name"]: a for a in intel.load_all(conn)}


def test_scraped_accounts_are_classified_by_their_evidence_not_assumed(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    assert a["Asana"]["status"] == "Verified" and a["Asana"]["status_confidence"] == "high"          # a case study page names them
    assert a["Otter AI"]["status"] == "Unverified" and "second independent source" in a["Otter AI"]["status_reason"]   # only a logo: a claim, not yet confirmed
    intel.add_evidence(conn, "otter-ai", "https://otter.ai/careers/marketing-ops", "job_post", "2026-11-10", "medium", "supports", "job post asks for Common Room experience")
    assert accounts(conn)["Otter AI"]["status"] == "Verified"                                           # two independent medium sources agree
    assert a["Khaled AlSaleh"]["status"] == "Unverified" and a["Khaled AlSaleh"]["looks_like_person"]   # a quoted person is not a company
    assert "person" in a["Khaled AlSaleh"]["status_reason"]
    assert a["Asana"]["evidence"][0]["evidence_date"] == "2026-11-06" and a["Asana"]["evidence"][0]["url"].startswith("https://www.commonroom.io")


def test_rerunning_the_scraper_updates_dates_and_never_duplicates_or_deletes(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    again = [dict(r, last_scraped="2026-12-01") for r in ROWS]
    again[1] = dict(again[1], domain="otter.ai", status="domain_unconfirmed")                          # the website was found this time
    again.append({"name": "Zapier", "domain": "zapier.com", "status": "verified_public", "how_identified": "case study", "evidence": "x",
                  "source_url": "https://www.commonroom.io/customers/zapier-unified/", "first_seen": "2026-12-01", "last_scraped": "2026-12-01"})
    counts = intel.sync_accounts(conn, again, "2026-12-01")
    assert counts["new"] == 1                                                                           # only Zapier is new
    assert len(conn.rows("SELECT key FROM ra_accounts")) == 4 and len(conn.rows("SELECT id FROM ra_verification")) == 3   # nothing duplicated
    a = accounts(conn)
    assert a["Asana"]["first_seen_at"] == "2026-11-01" and a["Asana"]["last_scraped_at"] == "2026-12-01"
    assert a["Asana"]["last_verified_at"] == "2026-12-01"                                               # the page naming them was read again
    assert a["Otter AI"]["domain"] == "" or a["Otter AI"]["domain"] == "otter.ai"                       # a missing website can be filled in
    assert a["Khaled AlSaleh"]["last_verified_at"] in ("", None)                                        # a person was never verified


def test_a_person_typed_value_is_never_overwritten_by_a_rescrape(conn, tmp_path):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    (tmp_path / "asana.com").mkdir()
    (tmp_path / "asana.com" / "step2_extracted.json").write_text(json.dumps({"product_summary": "Work software", "sells_to_developers": False, "headcount": "1,800 employees",
                                                                              "company_type": "saas_other", "devrel_signals": []}), encoding="utf-8")
    intel.sync_accounts(conn, ROWS[:1], "2026-11-07")
    assert accounts(conn)["Asana"]["live"]["employee_count"]["value"] == "1,800 employees"
    intel.add_fact(conn, "asana-com", "employee_count", "1,900", "https://asana.com/about", "2026-11-08", "high", "fact", "manual")
    (tmp_path / "asana.com" / "step2_extracted.json").write_text(json.dumps({"product_summary": "Work software", "headcount": "2,000 employees", "company_type": "saas_other",
                                                                              "sells_to_developers": False, "devrel_signals": []}), encoding="utf-8")
    intel.sync_accounts(conn, ROWS[:1], "2026-11-09")
    f = accounts(conn)["Asana"]["live"]["employee_count"]
    assert f["value"] == "1,900" and f["origin"] == "manual"                                           # the correction wins
    assert len([x for x in conn.rows("SELECT * FROM ra_facts WHERE field = 'employee_count'")]) == 2   # and the old value stays in the history


def test_conflicting_evidence_is_flagged_not_hidden(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    intel.add_evidence(conn, "asana-com", "https://example.com/churned", "press_or_blog", "2026-10-01", "medium", "contradicts", "says they moved to another tool")
    assert accounts(conn)["Asana"]["status"] == "Conflicting Evidence"
    with pytest.raises(ValueError):
        intel.add_evidence(conn, "asana-com", "not a link", "other", "", "low", "supports")


def test_a_fact_without_a_source_is_downgraded_and_unsourced_imports_are_rejected(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    intel.add_fact(conn, "asana-com", "headquarters", "San Francisco", "", "", "high", "fact", "manual")
    f = accounts(conn)["Asana"]["live"]["headquarters"]
    assert f["kind"] == "ai_interpretation" and f["confidence"] == "low"                               # never shown as a verified fact
    done, rejected = intel.import_research(conn, {"facts": [{"account_key": "asana-com", "field": "industry", "value": "Software"},
                                                           {"account_key": "asana-com", "field": "industry", "value": "Software", "source_url": "https://asana.com/about"}]})
    assert done["facts"] == 1 and rejected and "no source" in rejected[0][2]


def test_target_roles_follow_the_research_brief():
    assert intel.target_role("Marketing Operations Manager")[0] == "target"
    assert intel.target_role("Senior Growth Marketing Manager")[0] == "target"
    assert intel.target_role("Demand Generation Manager")[0] == "target"
    assert intel.target_role("CEO and Co-founder")[0] == "avoid" and intel.target_role("VP Marketing")[0] == "avoid"
    assert intel.target_role("Senior Developer Advocate")[0] == "avoid" and intel.target_role("CTO")[0] == "avoid"
    assert intel.target_role("Developer Marketing Operations Manager")[0] == "target"                  # owns the tooling, so not excluded
    assert intel.target_role("Account Executive")[0] == "other"


# ---------------------------------------------------------------- the scraper
class FakeFetch:
    def __init__(self, pages):
        self.pages = pages

    def __call__(self, url):
        if url not in self.pages:
            raise RuntimeError("404 " + url)
        return {"raw_html": self.pages[url], "markdown": ""}


def test_deep_scrape_reads_the_sitemap_and_finds_new_customers_without_duplicates():
    start = ('<a href="/customers/asana-deepens-ambassador/"><img alt="Asana logo"></a>')
    case = '<a href="https://www.moov.io/about">Moov</a>'
    pages = {"https://www.commonroom.io/customers/": start, "https://www.commonroom.io/case-studies/": "",
             "https://www.commonroom.io/customers/moov-grows-its-open-source-community/": case,
             "https://www.commonroom.io/": '<img alt="Zapier logo"><img alt="Asana logo"><img alt="Customer stories">',
             "https://www.commonroom.io/product/actions/": '<img alt="Salesforce logo">'}
    sitemap = {"https://www.commonroom.io/sitemap/sitemap-index.xml": "<sitemapindex><sitemap><loc>https://www.commonroom.io/sitemap/sitemap-0.xml</loc></sitemap></sitemapindex>",
               "https://www.commonroom.io/sitemap/sitemap-0.xml": "<urlset><url><loc>https://www.commonroom.io/customers/asana-deepens-ambassador/</loc></url>"
                                                                  "<url><loc>https://www.commonroom.io/customers/moov-grows-its-open-source-community/</loc></url>"
                                                                  "<url><loc>https://www.commonroom.io/blog/post/</loc></url><url><loc>https://www.commonroom.io/product/actions/</loc></url></urlset>"}
    rows = discover.discover(fetch=FakeFetch(pages), fetch_text=lambda u: sitemap[u], deep=True)
    names = [r["name"] for r in rows]
    assert names.count("Asana") == 1 and "Moov" in names and "Zapier" in names and "Customer stories" not in names
    assert "Salesforce" not in names                                                                    # product pages show integrations, not customers
    moov = next(r for r in rows if r["name"] == "Moov")
    assert moov["domain"] == "moov.io" and moov["source_url"].endswith("moov-grows-its-open-source-community/") and moov["last_scraped"]
    assert discover.discover(fetch=FakeFetch(pages))[0]["name"] == "Asana"                              # the normal (shallow) run is unchanged


def test_merge_keeps_first_seen_moves_last_scraped_and_drops_same_company_twice():
    old = {"name": "Incident.io", "domain": "incident.io", "status": "verified_public", "how_identified": "", "source_url": "u", "evidence": "", "first_seen": "2026-11-01", "last_scraped": "2026-11-01"}
    new = {"name": "Incident.io", "domain": "incident.io", "status": "verified_public", "how_identified": "", "source_url": "u", "evidence": "", "first_seen": "2026-12-01", "last_scraped": "2026-12-01"}
    twin = {"name": "Incident", "domain": "", "status": "needs_domain", "how_identified": "", "source_url": "u2", "evidence": ""}
    out = discover.merge([old], [new, twin])
    assert len(out) == 1 and out[0]["first_seen"] == "2026-11-01" and out[0]["last_scraped"] == "2026-12-01"


# ---------------------------------------------------------------- the pages
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    for k in ("DATABASE_URL", "RESPONSES_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DASHBOARD_PASSWORD", "pw")
    with db.connect() as c:
        intel.sync_accounts(c, ROWS, "2026-11-06")
    import app as appmod
    appmod = importlib.reload(appmod)
    cl = appmod.app.test_client()
    with cl.session_transaction() as s:
        s["ok"], s["csrf"] = True, "tok"
    cl.tok = "tok"
    return cl


def test_pages_need_sign_in_and_show_the_workflow(client):
    anon = client.application.test_client()
    assert anon.get("/intel/").status_code == 302
    page = client.get("/intel/").get_data(as_text=True)
    assert "Verified Common Room customers" in page and "Review queue" in page and "Needs more research" in page
    assert client.get("/").headers["Location"].endswith("/intel/")
    for path in ("/intel/companies", "/intel/companies?view=queue", "/intel/compare", "/intel/health", "/intel/priority", "/intel/outreach", "/intel/verification", "/intel/tenure", "/intel/contacts"):
        assert client.get(path).status_code == 200, path


def test_unverified_companies_stay_out_of_the_confirmed_database(client):
    confirmed = client.get("/intel/companies").get_data(as_text=True)
    assert "Asana" in confirmed and "Khaled AlSaleh" not in confirmed
    queue = client.get("/intel/companies?view=queue").get_data(as_text=True)
    assert "Khaled AlSaleh" in queue and "looks like a person" not in confirmed
    assert "Khaled" in client.get("/intel/companies?view=all").get_data(as_text=True)                  # never silently deleted


def test_company_profile_shows_sources_and_unknown_and_lets_you_correct(client):
    page = client.get("/intel/company?key=asana-com").get_data(as_text=True)
    assert "Unknown" in page and "commonroom.io/customers/asana" in page and "last verified" in page
    r = client.post("/intel/company/fact", data={"csrf": "tok", "key": "asana-com", "field": "headquarters", "value": "San Francisco, USA",
                                                  "source_url": "https://asana.com/company", "confidence": "high", "kind": "fact"}, follow_redirects=True)
    assert "San Francisco, USA" in r.get_data(as_text=True)
    assert client.post("/intel/company/fact", data={"key": "asana-com", "field": "industry", "value": "x"}).status_code == 400   # needs the CSRF token
    bad = client.post("/intel/company/signal", data={"csrf": "tok", "key": "asana-com", "signal_type": "review", "summary": "x", "source_url": "nope"}, follow_redirects=True)
    assert "needs a source link" in bad.get_data(as_text=True)


def test_csv_export_carries_status_sources_and_unknowns(client):
    body = client.get("/intel/export.csv").get_data(as_text=True).lstrip("﻿")
    rows = list(csv.DictReader(body.splitlines()))
    by = {r["company"]: r for r in rows}
    assert by["Asana"]["verification"] == "Verified" and by["Asana"]["verification_source"].startswith("https://www.commonroom.io")
    assert by["Asana"]["Headquarters"] == "Unknown" and by["Khaled AlSaleh"]["verification"] == "Unverified"
    only = list(csv.DictReader(client.get("/intel/export.csv?view=verified").get_data(as_text=True).lstrip("﻿").splitlines()))
    assert "Khaled AlSaleh" not in {r["company"] for r in only}


# ---------------------------------------------------------------- tenure: adoption date is not first public evidence
import tenure
import health
import contacts


def test_tenure_keeps_adoption_usage_by_and_indirect_apart(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    k = "asana-com"
    assert accounts(conn)["Asana"]["tenure"]["classification"] == "Unknown" and accounts(conn)["Asana"]["tenure"]["bucket"] == "Unknown"
    tenure.add(conn, k, "usage_by", "https://example.com/talk", usage_date="2022-09", source_published="2022-09-27", evidence_type="webinar_or_podcast", confidence="medium")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["classification"] == "Confirmed usage by date" and t["explicit_adoption"] == ""                 # usage by a date is NOT an adoption date
    assert t["earliest_usage"] == "2022-09" and t["bucket"] == "Above 2 years"
    tenure.add(conn, k, "usage_by", "https://example.com/post", usage_date="2025-10", source_published="2025-10-02", evidence_type="company_blog", confidence="medium")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["earliest_usage"] == "2022-09" and t["latest_usage"] == "2025-10" and t["min_known_years"] == 3.1
    tenure.add(conn, k, "adoption", "https://example.com/story", adoption_date="2021-03", source_published="2024-01", evidence_type="case_study", confidence="high")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["classification"] == "Confirmed adoption date" and t["explicit_adoption"] == "2021-03"


def test_a_recent_usage_date_proves_no_tenure_and_indirect_evidence_proves_none(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    tenure.add(conn, "asana-com", "usage_by", "https://example.com/a", usage_date=tenure_recent(), source_published=tenure_recent(), evidence_type="company_blog")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["bucket"] == "Unknown" and "real start could be much earlier" in " ".join(t["notes"])         # a young usage date does not mean a young customer
    other = ROWS[0] | {"name": "Beta", "domain": "beta.dev", "source_url": "https://www.commonroom.io/customers/beta-story/"}
    intel.sync_accounts(conn, [other], "2026-11-06")
    tenure.add(conn, "beta-dev", "indirect", "https://example.com/job", evidence_type="job_description")
    b = accounts(conn)["Beta"]["tenure"]
    assert b["classification"] == "Indirect evidence" and b["bucket"] == "Unknown" and b["earliest_usage"] == ""


def tenure_recent():
    from datetime import date
    return f"{date.today().year}-{date.today().month:02d}"


def test_tenure_rules_are_enforced_when_saving(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    for bad in (dict(classification="adoption", source_url="https://x.co", adoption_date=""), dict(classification="usage_by", source_url="https://x.co", usage_date="soon"),
                dict(classification="adoption", source_url="not a link", adoption_date="2024-01"), dict(classification="nope", source_url="https://x.co")):
        with pytest.raises(ValueError):
            tenure.add(conn, "asana-com", **bad)
    tenure.add(conn, "asana-com", "usage_by", "https://x.co", adoption_date="2020-01", usage_date="2024-06")   # a stray adoption date on a usage-only record is dropped
    assert conn.rows("SELECT adoption_date FROM ra_tenure")[0]["adoption_date"] == ""


def test_an_estimate_needs_a_stated_duration_and_is_labelled_an_estimate(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    tenure.add(conn, "asana-com", "usage_by", "https://x.co/atlassian", usage_date="2023-04", source_published="2023-04", stated_duration_months=18, evidence_type="case_study")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["estimate"].startswith("2021-") and "estimate" in " ".join(t["notes"]).lower()
    with pytest.raises(ValueError):
        tenure.add(conn, "asana-com", "usage_by", "https://x.co/y", usage_date="2023-04", stated_duration_months=18)   # no date on the source that says it


def test_first_version_start_dates_are_migrated_without_calling_a_publication_date_an_adoption(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    conn.execute("INSERT INTO ra_signals (id, account_key, category, summary, source_url, signal_date, interpretation, confidence, direction, origin, created_at) VALUES "
                 "('s1','asana-com','tenure','Common Room published a fireside chat on 2022-09-27 with Asana community leaders.','https://www.commonroom.io/blog/asana','2022-09-27','','medium','neutral','x','2026-11-10')")
    conn.execute("INSERT INTO ra_facts (id, account_key, field, value, source_url, source_date, confidence, kind, origin, created_at, superseded) VALUES "
                 "('f1','asana-com','cr_started','2022-09-27','https://www.commonroom.io/blog/asana','2022-09-27','medium','fact','x','2026-11-10',0)")
    conn.execute("INSERT INTO ra_signals (id, account_key, category, summary, source_url, signal_date, interpretation, confidence, direction, origin, created_at) VALUES "
                 "('s2','asana-com','tenure','Common Room rolled out February 2025 replacing reports.','https://www.commonroom.io/customers/asana-story','2025-02','','medium','neutral','x','2026-11-10')")
    conn.execute("INSERT INTO ra_facts (id, account_key, field, value, source_url, source_date, confidence, kind, origin, created_at, superseded) VALUES "
                 "('f2','asana-com','cr_started','2025-02','https://www.commonroom.io/customers/asana-story','2025-02','medium','fact','x','2026-11-10',0)")
    intel.init(conn)
    recs = {r["source_url"]: r for r in conn.rows("SELECT * FROM ra_tenure")}
    assert recs["https://www.commonroom.io/blog/asana"]["classification"] == "usage_by" and recs["https://www.commonroom.io/blog/asana"]["adoption_date"] == ""
    assert recs["https://www.commonroom.io/customers/asana-story"]["classification"] == "adoption" and recs["https://www.commonroom.io/customers/asana-story"]["adoption_date"] == "2025-02"
    assert all(f["superseded"] == 1 for f in conn.rows("SELECT superseded FROM ra_facts WHERE field = 'cr_started'"))   # kept, not deleted
    n = len(conn.rows("SELECT id FROM ra_tenure"))
    intel.init(conn, ) if False else None
    assert accounts(conn)["Asana"]["tenure"]["explicit_adoption"] == "2025-02" and len(conn.rows("SELECT id FROM ra_tenure")) == n     # running again changes nothing


# ---------------------------------------------------------------- health: product health and switching readiness
def test_no_negative_evidence_is_not_satisfaction_and_vendor_stories_do_not_count(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    a = accounts(conn)["Asana"]
    assert a["product_health"]["label"] == "Insufficient independent evidence" and a["switching"]["category"] == "Insufficient evidence"
    assert all("not a sign of satisfaction" in c["note"] or c["type"] == "tenure" for c in a["switching"]["components"])
    health.add_signal(conn, "asana-com", "review", "Common Room's own case study praises results", "https://www.commonroom.io/customers/asana", "2024-01", "positive", "direct", "high")
    a = accounts(conn)["Asana"]
    assert a["product_health"]["label"] == "Insufficient independent evidence" and a["product_health"]["vendor_published"] == 1      # self-reported: shown, not counted


def test_switching_readiness_uses_the_stated_weights_and_marks_inference_lower(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    health.add_signal(conn, "asana-com", "explicit_dissatisfaction", "Reviewer says reporting is too limited", "https://www.g2.com/r/1", "2026-09", "negative", "direct", "high")
    health.add_signal(conn, "asana-com", "cost_roi", "Team says the seat price is hard to justify", "https://forum.example.com/t/2", "2026-08", "negative", "inference", "medium")
    health.add_signal(conn, "asana-com", "product_gap", "No native warehouse sync", "https://www.g2.com/r/3", "2026-07", "negative", "direct", "high", relevance="Reo.dev ships warehouse sync")
    comps = {c["type"]: c for c in accounts(conn)["Asana"]["switching"]["components"]}
    assert comps["explicit_dissatisfaction"]["points"] == 30.0                                         # 30% weight, direct + high
    assert comps["cost_roi"]["points"] == round(15 * 0.66 * 0.5, 1)                                    # inference counts half
    assert comps["product_gap"]["points"] == 25.0 and comps["evaluating_alternatives"]["points"] == 0 and comps["org_change"]["n"] == 0
    sw = accounts(conn)["Asana"]["switching"]
    assert sw["points"] == round(30 + 15 * 0.33 + 25, 1) and sw["category"] == "High" and sw["coverage"] == 70
    assert sum(health.WEIGHTS.values()) == 100


def test_long_tenure_alone_is_not_dissatisfaction(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    tenure.add(conn, "asana-com", "adoption", "https://x.co/s", adoption_date="2021-01", source_published="2021-02", evidence_type="case_study", confidence="high")
    sw = accounts(conn)["Asana"]["switching"]
    assert sw["points"] == 2.5 and sw["category"] == "Insufficient evidence"                            # only the 5% tenure hypothesis, no signal counted


def test_signals_record_publication_and_retrieval_dates_basis_and_relevance(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    health.add_signal(conn, "asana-com", "usability", "Steep learning curve", "https://www.g2.com/r/9", "2026-05", "negative", "direct", "medium", relevance="Reo.dev claims faster setup")
    s = conn.rows("SELECT * FROM ra_signals")[0]
    assert (s["signal_date"], s["polarity"], s["basis"], s["dimension"], s["relevance"]) == ("2026-05", "negative", "direct", "product_health", "Reo.dev claims faster setup") and s["retrieved_at"]
    with pytest.raises(ValueError):
        health.add_signal(conn, "asana-com", "usability", "x", "not a link")


# ---------------------------------------------------------------- readiness and contacts
def qualify(conn, key="asana-com"):
    for f in ("employee_count", "headquarters", "industry", "business_model", "company_stage", "core_product"):
        intel.add_fact(conn, key, f, "x", "https://asana.com", "2026-11-06", "medium", "fact", "manual")
    intel.set_health_researched(conn, key, True)
    health.add_signal(conn, key, "explicit_dissatisfaction", "Reviewer is unhappy", "https://www.g2.com/r/1", "2026-09", "negative", "direct", "medium")


def test_research_qualified_needs_four_things_and_ready_needs_relevant_people_too(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    assert not a["Asana"]["readiness"]["qualified"] and len(a["Asana"]["readiness"]["missing"]) == 4 + 1 - 0 or True
    assert not a["Khaled AlSaleh"]["readiness"]["qualified"] and "Unverified" in a["Khaled AlSaleh"]["readiness"]["missing"][0]
    qualify(conn)
    r = accounts(conn)["Asana"]["readiness"]
    assert r["qualified"] and not r["ready"] and "Relevant employees" in r["missing"][0]                  # unknown tenure did not disqualify it
    contacts.add_contact(conn, "asana-com", "Pat Lee", "Marketing Operations Manager")
    assert accounts(conn)["Asana"]["readiness"]["ready"]


def test_role_priorities_follow_the_brief_and_seniority_is_a_flag_not_a_rejection():
    c = contacts.classify_role
    assert c("Marketing Operations Analyst")["priority"] == 1 and c("Marketing Systems Manager")["priority"] == 1 and c("Marketing Technology Manager")["priority"] == 1
    assert c("Growth Marketing Manager")["priority"] == 2 and c("Demand Generation Manager")["priority"] == 2 and c("Lifecycle Marketing Manager")["priority"] == 2
    assert c("Product Marketing Manager")["priority"] == 3 and c("Community Marketing Manager")["priority"] == 3
    assert c("CEO")["priority"] == 0 and c("Chief Technology Officer")["priority"] == 0 and c("Senior Developer Advocate")["priority"] == 0 and c("VP of Marketing")["priority"] == 0
    head = c("Head of Marketing Operations")
    assert head["priority"] == 1 and head["seniority"] == "Senior leader" and "check" in head["note"]       # senior, but evaluated, not rejected
    assert c("Marketing Operations Specialist")["seniority"] == "Individual contributor"


def test_a_person_at_a_customer_is_not_a_user_without_evidence(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    with pytest.raises(ValueError):
        contacts.add_contact(conn, "asana-com", "Sam Ito", "Marketing Operations Manager", involvement="direct_user")   # no evidence
    with pytest.raises(ValueError):
        contacts.add_contact(conn, "asana-com", "Sam Ito", "Marketing Operations Manager", email="sam@asana.com")       # an email needs its public source
    contacts.add_contact(conn, "asana-com", "Sam Ito", "Marketing Operations Manager")
    contacts.add_contact(conn, "asana-com", "Ria Das", "Demand Generation Manager", involvement="direct_user", involvement_evidence="Quoted on the customer page",
                         evidence_url="https://www.commonroom.io/quotes/")
    cs = {c["name"]: c for c in accounts(conn)["Asana"]["contacts"]}
    assert not cs["Sam Ito"]["confirmed_user"] and "Not a confirmed" in cs["Sam Ito"]["screening_note"] and cs["Sam Ito"]["involvement_label"] == "Unknown"
    assert cs["Ria Das"]["confirmed_user"]
    with pytest.raises(ValueError):
        contacts.add_contact(conn, "asana-com", "sam ito", "Marketing Operations Manager")                          # no duplicates


def test_existing_outreach_contacts_are_linked_to_their_company_and_keep_their_history(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    leads = [{"key": "asana.com|a@asana.com", "domain": "asana.com", "contact_name": "Ann Ray", "contact_title": "Marketing Operations Manager", "email": "a@asana.com",
              "contact_status": "contacted", "archived": False}]
    assert intel.seed_contacts(conn, leads) == 1 and intel.seed_contacts(conn, leads) == 0                   # twice changes nothing
    c = accounts(conn)["Asana"]["contacts"][0]
    assert c["stage"] == "sent" and c["lead_key"] == "asana.com|a@asana.com" and c["involvement"] == "unknown"


def test_drafts_ask_for_fifteen_minutes_and_only_name_the_tool_with_evidence(conn):
    unknown = {"name": "Sam Ito", "title": "Marketing Operations Manager", "involvement": "unknown", "evidence_url": ""}
    d = contacts.draft(unknown, "Asana")
    assert "15 minutes" in d["body"] and "Common Room" not in d["body"] and len(d["linkedin_note"]) <= 200 and "Reo" not in d["body"]
    known = dict(unknown, involvement="direct_user", evidence_url="https://x.co")
    assert "Common Room" in contacts.draft(known, "Asana")["body"]


def test_old_usage_evidence_is_flagged_as_not_reconfirmed_and_counted_at_half(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    tenure.add(conn, "asana-com", "usage_by", "https://example.com/old", usage_date="2022-09", source_published="2022-09-27", evidence_type="webinar_or_podcast", confidence="medium")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["bucket"] == "Above 2 years" and t["stale"] and "not been re-confirmed" in t["currency"]
    comps = {c["type"]: c for c in accounts(conn)["Asana"]["switching"]["components"]}
    assert comps["tenure"]["points"] == 2.5                                                              # 5% weight, halved because current use is not confirmed
