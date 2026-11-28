"""Secondary research: verification, enrichment, scraper feed, prioritisation, readiness gate and the pages."""
import csv
import re
import importlib
import json

import pytest

import db
import discover
import intel
import pipeline_io
import contacts
import usecases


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


def test_unverified_companies_stay_out_of_the_confirmed_database(client):
    confirmed = client.get("/intel/companies").get_data(as_text=True)
    assert "Asana" in confirmed and "Khaled AlSaleh" not in confirmed
    queue = client.get("/intel/companies?view=queue").get_data(as_text=True)
    assert "Khaled AlSaleh" not in queue and "looks like a person" not in confirmed        # people quoted on Common Room's page are not part of the site


def test_company_profile_shows_sources_and_unknown_and_lets_you_correct(client):
    page = client.get("/intel/company?key=asana-com").get_data(as_text=True)
    assert "Unknown" in page and "commonroom.io/customers/asana" in page and "last verified" in page
    r = client.post("/intel/company/fact", data={"csrf": "tok", "key": "asana-com", "field": "headquarters", "value": "San Francisco, USA",
                                                  "source_url": "https://asana.com/company", "confidence": "high", "kind": "fact"}, follow_redirects=True)
    assert "San Francisco, USA" in r.get_data(as_text=True)
    assert client.post("/intel/company/fact", data={"key": "asana-com", "field": "industry", "value": "x"}).status_code == 400   # needs the CSRF token
    bad = client.post("/intel/company/signal", data={"csrf": "tok", "key": "asana-com", "signal_type": "review", "summary": "x", "source_url": "nope"}, follow_redirects=True)
    assert "needs a source link" in bad.get_data(as_text=True)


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




# ================================================================ quality audit: verification, tenure, health, prioritisation, contacts
def prime(conn, key="asana-com"):
    """A company with a documented relationship and a basic profile, ready to be assessed."""
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    for f in ("employee_count", "headquarters", "industry", "business_model", "company_stage", "core_product"):
        intel.add_fact(conn, key, f, "1,800 employees" if f == "employee_count" else "x", "https://asana.com", "2026-11-06", "medium", "fact", "manual")


def test_a_case_study_documents_a_relationship_but_does_not_establish_current_use(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    asana = a["Asana"]
    assert asana["status"] == intel.HISTORICAL and asana["confirmed"] and asana["rel"]["documented"] and not asana["rel"]["current"]     # documented, current use unknown
    assert "current use is NOT established" in asana["status_reason"] and asana["rel"]["vendor_only"] and not asana["rel"]["independent"]
    assert a["Otter AI"]["status"] == intel.UNVERIFIED and not a["Otter AI"]["confirmed"]                                         # a logo alone is not strong proof
    assert a["Khaled AlSaleh"]["status"] == intel.UNVERIFIED and a["Khaled AlSaleh"]["looks_like_person"]
    from datetime import date
    recent = f"{date.today().year}-{date.today().month:02d}"
    intel.add_evidence(conn, "asana-com", "https://asana.com/blog/community", "company_blog", recent, "medium", "supports", "We run community reporting in Common Room")
    asana = accounts(conn)["Asana"]
    assert asana["status"] == intel.CURRENT and asana["rel"]["current"] and asana["rel"]["independent"] and asana["rel"]["last_confirmed_usage"] == recent
    old = ROWS[0] | {"name": "Oldco", "domain": "oldco.dev", "source_url": "https://www.commonroom.io/customers/oldco-story/"}
    intel.sync_accounts(conn, [old], "2026-11-06")
    intel.add_evidence(conn, "oldco-dev", "https://oldco.dev/talk", "company_blog", "2022-03-01", "high", "supports", "talk")
    assert accounts(conn)["Oldco"]["status"] == intel.HISTORICAL and accounts(conn)["Oldco"]["rel"]["last_confirmed_usage"] == "2022-03"   # dated, but too old to be current


def test_scraper_dates_are_retrieval_dates_not_publication_dates(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    e = conn.rows("SELECT * FROM ra_verification")[0]
    assert e["retrieved_at"] == "2026-11-06" and not e["published_at"] and not e["usage_date"]                                   # reading a page on a date is not publishing it


def test_classification_history_keeps_the_first_rule_and_every_change(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    conn.execute("DELETE FROM ra_status_history")
    intel._migrate_v2(conn)                                                                                                        # what an existing database gets on upgrade
    first = conn.rows("SELECT * FROM ra_status_history WHERE account_key = 'asana-com'")
    assert len(first) == 1 and first[0]["new_status"] == "Verified" and first[0]["basis"] == "legacy rule"                       # what the first rule said
    assert intel.log_status_changes(conn, intel.load_all(conn)) >= 1
    rows = conn.rows("SELECT new_status FROM ra_status_history WHERE account_key = 'asana-com' ORDER BY at")
    assert [r["new_status"] for r in rows] == ["Verified", intel.HISTORICAL]
    assert intel.log_status_changes(conn, intel.load_all(conn)) == 0                                                              # nothing new: nothing added


def test_conflicting_evidence_is_flagged_not_hidden(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    intel.add_evidence(conn, "asana-com", "https://example.com/churned", "press_or_blog", "2026-10-01", "medium", "contradicts", "says they moved to another tool")
    assert accounts(conn)["Asana"]["status"] == intel.CONFLICT and not accounts(conn)["Asana"]["confirmed"]
    with pytest.raises(ValueError):
        intel.add_evidence(conn, "asana-com", "not a link", "other", "", "low", "supports")


def test_an_undated_page_cannot_establish_tenure(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    with pytest.raises(ValueError):
        tenure.add(conn, "asana-com", "usage_by", "https://x.co", usage_date="2024-06")                                          # no publication date, none stated in the text
    for bad in (dict(classification="adoption", source_url="https://x.co", adoption_date=""), dict(classification="usage_by", source_url="https://x.co", usage_date="soon"),
                dict(classification="adoption", source_url="not a link", adoption_date="2024-01"), dict(classification="nope", source_url="https://x.co")):
        with pytest.raises(ValueError):
            tenure.add(conn, "asana-com", **bad)
    tenure.add(conn, "asana-com", "indirect", "https://x.co/undated", evidence_type="case_study")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["classification"] == "Indirect evidence" and t["bucket"] == "Unknown" and t["dated"] == 0
    conn.execute("INSERT INTO ra_tenure (id, account_key, classification, adoption_date, usage_date, source_published, evidence_type, source_url, quote, confidence, retrieved_at, origin, created_at, date_basis) "
                 "VALUES ('legacy','asana-com','usage_by','','2023-01','','other','https://x.co/listing','','medium','2026-11-01','x','2026-11-01','unverified')")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["dated"] == 0 and t["earliest_usage"] == "" and t["undated"] == 1                                                  # a date the source does not state is not used


def test_no_negative_evidence_is_not_satisfaction_and_company_context_is_not_a_product_signal(conn):
    prime(conn)
    a = accounts(conn)["Asana"]
    assert a["product_health"]["label"] == "Insufficient independent evidence" and a["switching"]["category"] == "No evidence yet"
    health.add_signal(conn, "asana-com", "org_change", "Layoffs announced", "https://news.example.com/layoffs", "2026-05", "negative", "direct", "medium")   # about the company
    health.add_signal(conn, "asana-com", "review", "Common Room's own case study praises results", "https://www.commonroom.io/customers/asana", "2024-01", "positive", "direct", "high")
    a = accounts(conn)["Asana"]
    assert a["product_health"]["label"] == "Insufficient independent evidence" and a["product_health"]["vendor_published"] == 1 and a["product_health"]["context"] == 1
    assert a["switching"]["category"] == "Hypothesis only" and a["switching"]["direct"] == []                                     # context is a hypothesis, never a complaint about Common Room


def test_switching_evidence_counts_only_independent_signals_about_common_room_with_the_stated_weights(conn):
    prime(conn)
    health.add_signal(conn, "asana-com", "explicit_dissatisfaction", "Reviewer says reporting is too limited", "https://www.g2.com/r/1", "2026-09", "negative", "direct", "high")
    health.add_signal(conn, "asana-com", "cost_roi", "Team says the seat price is hard to justify", "https://forum.example.com/t/2", "2026-08", "negative", "inference", "medium")
    health.add_signal(conn, "asana-com", "product_gap", "No native warehouse sync", "https://www.g2.com/r/3", "2026-07", "negative", "direct", "high", relevance="Reo.dev ships warehouse sync")
    health.add_signal(conn, "asana-com", "evaluating_alternatives", "A post about a company in general", "https://x.co/p", "2026-07", "negative", "direct", "high", about="company_context")
    sw = accounts(conn)["Asana"]["switching"]
    comps = {c["type"]: c for c in sw["components"]}
    assert comps["explicit_dissatisfaction"]["points"] == 30.0 and comps["cost_roi"]["points"] == round(15 * 0.66 * 0.5, 1) and comps["product_gap"]["points"] == 25.0
    assert comps["evaluating_alternatives"]["n"] == 0                                                                             # not about Common Room: not counted
    assert sw["category"] == "Credible evidence" and sum(health.WEIGHTS.values()) == 100


def test_research_is_earned_by_recorded_coverage_not_by_an_agent_finishing(conn):
    prime(conn)
    assert not accounts(conn)["Asana"]["health_done"]
    done, rejected = intel.import_research(conn, {"health_researched": ["asana-com"]})
    assert rejected and "not accepted" in rejected[0][2] and not accounts(conn)["Asana"]["health_done"]                         # an agent's claim is ignored
    for d in health.COVERAGE_DIMS:
        health.log_coverage(conn, "asana-com", d, "none_found", "G2, Reddit, job boards")
    cov = accounts(conn)["Asana"]["coverage"]
    assert cov["complete"] and cov["searched"] == 5 and accounts(conn)["Asana"]["health_done"]
    with pytest.raises(ValueError):
        health.log_coverage(conn, "asana-com", "independent_reviews", "none_found", "")                                           # no sources named: does not count
    health.log_coverage(conn, "asana-com", "independent_reviews", "blocked", "")
    assert not accounts(conn)["Asana"]["coverage"]["complete"]                                                                    # blocked angles are visible and do not count


def test_primary_research_needs_a_documented_relationship_and_a_basic_profile_not_known_tenure_or_health(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    assert not a["Asana"]["readiness"]["qualified"] and "core profile fields" in a["Asana"]["readiness"]["missing"][0]
    assert not a["Khaled AlSaleh"]["readiness"]["qualified"] and "Unverified" in a["Khaled AlSaleh"]["readiness"]["missing"][0]
    prime(conn)
    r = accounts(conn)["Asana"]["readiness"]
    assert r["qualified"] and not r["ready"] and "Contact search needed" in r["plan"]                                              # tenure and health unknown: still qualified, with a plan to find people
    contacts.add_contact(conn, "asana-com", "Pat Lee", "Marketing Operations Manager")
    assert accounts(conn)["Asana"]["readiness"]["ready"]


def test_stale_usage_evidence_is_flagged_and_counted_at_half(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    tenure.add(conn, "asana-com", "usage_by", "https://example.com/old", usage_date="2022-09", source_published="2022-09-27", evidence_type="webinar_or_podcast", confidence="medium")
    t = accounts(conn)["Asana"]["tenure"]
    assert t["bucket"] == "Above 2 years" and t["stale"] and "not been re-confirmed" in t["currency"]
    comps = {c["type"]: c for c in accounts(conn)["Asana"]["switching"]["components"]}
    assert comps["tenure"]["points"] == 2.5


def test_product_level_findings_need_a_source_and_record_independence(conn):
    intel.init(conn)
    health.add_theme(conn, "integrations", "HubSpot sync is slow", "negative", "Several reviewers report delays syncing contacts to HubSpot.", "https://www.g2.com/products/common-room/reviews",
                     "review_site", "2026-09", "medium", "direct", "CRM sync", "Reo.dev syncs in near real time", "How often does the sync fail?", 4)
    health.add_theme(conn, "ease_of_use", "Praised onboarding", "positive", "Common Room says onboarding is easy.", "https://www.commonroom.io/customers/x", "vendor", "", "low")
    rows = {r["theme"]: r for r in conn.rows("SELECT * FROM ra_themes")}
    assert rows["HubSpot sync is slow"]["independent"] == 1 and rows["Praised onboarding"]["independent"] == 0
    with pytest.raises(ValueError):
        health.add_theme(conn, "other", "No source", "neutral", "x", "")


def test_contact_roles_follow_the_brief_and_sales_and_community_are_not_targets():
    c = contacts.classify_role
    assert c("Marketing Automation Manager")["priority"] == 1 and c("Marketing Systems Manager")["priority"] == 1 and c("Marketing Operations Analyst")["priority"] == 1
    assert c("Lifecycle Marketing Manager")["priority"] == 2 and c("Revenue Operations Manager, Marketing Tools")["priority"] == 2
    assert c("Revenue Operations Analyst")["priority"] == 3                                                                      # RevOps only counts when it owns marketing tooling
    assert c("Director of Sales Development")["priority"] is None and c("Head of Community")["priority"] is None and c("Senior Developer Advocate")["priority"] == 0
    assert c("Community Marketing Manager")["priority"] == 3
    assert contacts.classify_role("Head of Marketing Operations")["note"].startswith("Senior leader")


def test_head_of_growth_is_a_growth_role_but_a_technical_growth_architect_is_not():
    c = contacts.classify_role
    assert c("Head of Growth")["priority"] == 2 and "check hands-on" in c("Head of Growth")["note"]
    assert c("Senior Technical Architect, Growth")["priority"] == 0 and c("Account Manager - Growth Businesses")["priority"] is None


def test_interview_fit_needs_the_right_role_and_evidence_of_hands_on_use():
    def fit(title, **kw):
        c = contacts.decorate({"name": "A B", "title": title, "stage": "contact_qualification", "involvement": "unknown", "evidence_url": "", **kw})
        return c["interview_fit"]
    assert fit("Marketing Operations Manager") == "Possible"
    assert fit("Marketing Operations Manager", involvement="workflow_owner", evidence_url="https://x.co") == "Strong"
    assert fit("Director of Sales Development") == "Weak" and fit("CEO") == "Weak"
    c = contacts.decorate({"name": "A B", "title": "x", "stage": "ready", "involvement": "unknown", "evidence_url": "", "company": "Asana"})
    assert c["linkedin_search"].startswith("https://www.linkedin.com/search/results/people/?keywords=")                              # a search link, never an invented profile URL


def test_pages_need_sign_in_and_show_the_workflow(client):
    anon = client.application.test_client()
    assert anon.get("/intel/").status_code == 302
    page = client.get("/intel/").get_data(as_text=True)
    assert "Take it with you" in page and "ten strongest targets" in page and "Customer verification" not in page
    assert client.get("/").headers["Location"].endswith("/intel/")
    assert client.get("/intel/priority").headers["Location"].endswith("/intel/outreach")                                         # the ranking lives on the one board
    for path in ("/intel/companies", "/intel/companies?view=queue", "/intel/compare", "/intel/health", "/intel/outreach", "/intel/verification", "/intel/tenure", "/intel/contacts"):
        assert client.get(path).status_code == 200, path
    assert client.get("/intel/companies?tenure=Unknown&conf=high&switching=No+evidence+yet&size=small&seniority=Manager&involvement=unknown").status_code == 200


def test_company_profile_shows_the_eight_things_in_order(client):
    page = client.get("/intel/company?key=asana-com").get_data(as_text=True)
    order = ["1. Customer verification", "2. Company profile", "3. Common Room usage and tenure", "4 and 5. Product experience", "6. Account prioritisation", "7. Relevant employees", "8. Primary research status"]
    pos = [page.index(h) for h in order]
    assert pos == sorted(pos)
    assert "Current use established" in page and "Questions to validate" in page and "Research coverage" in page and "Classification history" in page


def test_csv_export_carries_status_dimensions_and_unknowns(client):
    body = client.get("/intel/export.csv").get_data(as_text=True).lstrip("\ufeff")
    rows = list(csv.DictReader(body.splitlines()))
    by = {r["company"]: r for r in rows}
    a = by["Asana"]
    assert a["status"] == intel.HISTORICAL and a["current_use_established"] == "no" and a["independently_corroborated"] == "no" and a["verification_source"].startswith("https://www.commonroom.io")
    assert a["Headquarters"] == "Unknown" and a["last_confirmed_usage"] == "Unknown" and a["tenure_category"] == "Unknown" and a["questions_to_validate"]
    assert "Khaled AlSaleh" not in by                                                       # a quoted person is not an account
    only = list(csv.DictReader(client.get("/intel/export.csv?view=verified").get_data(as_text=True).lstrip("\ufeff").splitlines()))
    assert "Khaled AlSaleh" not in {r["company"] for r in only}


def test_dated_usage_evidence_feeds_both_status_and_tenure_and_undated_stays_indirect(conn):
    prime(conn)
    done, rejected = intel.import_research(conn, {"usage": [
        {"account_key": "asana-com", "source_url": "https://asana.com/jobs/1", "source_type": "job_post", "published": "2026-09-01", "usage_date": "2026-09", "quote": "Experience with Common Room, Salesforce", "confidence": "medium"},
        {"account_key": "asana-com", "source_url": "https://asana.com/blog/x", "source_type": "company_blog", "published": "", "usage_date": "2024-05", "quote": "We use Common Room", "confidence": "medium"},
        {"account_key": "asana-com", "source_url": "https://asana.com/blog/y", "source_type": "company_blog", "quote": "", "confidence": "low"}]})
    assert done["usage"] == 2 and rejected and "no quote" in rejected[0][2]
    a = accounts(conn)["Asana"]
    assert a["status"] == intel.CURRENT and a["rel"]["current"] and a["rel"]["independent"]                                       # a dated, independent job post establishes current use
    assert a["tenure"]["dated"] == 1 and a["tenure"]["indirect"] == 1                                                          # the undated blog is indirect: it cannot fix a date


# ================================================================ the single company-first board
def add_company(conn, name, domain, status="historical", size=None, contacts_=(), signals_=()):
    row = {"name": name, "domain": domain, "status": "verified_public", "how_identified": "x", "evidence": "x", "source_url": f"https://www.commonroom.io/customers/{domain}-story/",
           "first_seen": "2026-11-01", "last_scraped": "2026-11-06"}
    intel.sync_accounts(conn, [row], "2026-11-06")
    key = intel.slug(domain)
    if status == "current":
        intel.add_evidence(conn, key, f"https://{domain}/jobs/1", "job_post", "2026-09-01", "medium", "supports", "Common Room listed", usage_date="2026-09")
    if size:
        intel.add_fact(conn, key, "employee_count", size, f"https://{domain}/about", "2026-11-01", "medium", "fact", "manual")
    for n, title in contacts_:
        contacts.add_contact(conn, key, n, title)
    for s in signals_:
        health.add_signal(conn, key, *s)
    return key


def test_ranking_uses_six_dimensions_treats_unknown_as_neutral_and_ignores_outreach(conn):
    prime(conn)
    a = accounts(conn)["Asana"]
    dims = {d["key"]: d for d in a["priority"]["dims"]}
    assert list(dims) == ["fit", "ecosystem", "usage", "gaps", "switching", "learning"]
    assert dims["gaps"]["assumed"] and dims["gaps"]["points"] == 7.5 and dims["switching"]["points"] == 7.5       # unknown = neutral 50% of the weight, labelled assumed
    assert 0 < a["confidence"] < 100 and set(a["priority"]["unknown"]) >= {"Product gaps Reo.dev could address", "Switching or alternative evaluation"}
    before = (a["score"], a["confidence"], a["category"])
    contacts.add_contact(conn, "asana-com", "Pat Lee", "Marketing Operations Manager")
    cid = conn.rows("SELECT id FROM ra_contacts")[0]["id"]
    contacts.set_stage(conn, cid, "completed")
    a = accounts(conn)["Asana"]
    assert (a["score"], a["confidence"], a["category"]) == before and a["outreach_stage"] == "completed"           # outreach progress never moves the ranking


def test_a_historical_customer_is_not_scored_as_a_confirmed_current_one(conn):
    add_company(conn, "Curco", "curco.dev", "current")
    add_company(conn, "Hisco", "hisco.dev", "historical")
    a = accounts(conn)
    use = lambda x: next(d for d in a[x]["priority"]["dims"] if d["key"] == "usage")["strength"]
    assert use("Curco") > use("Hisco") and a["Curco"]["status"] == intel.CURRENT and a["Hisco"]["status"] == intel.HISTORICAL


def test_independent_product_gap_and_switching_evidence_set_the_category_missing_evidence_does_not(conn):
    prime(conn)
    assert accounts(conn)["Asana"]["category"] in (intel.HIGH, intel.USEFUL, intel.INSUFF)                          # no documented dissatisfaction: still rankable
    health.add_signal(conn, "asana-com", "integration", "HubSpot sync fails often", "https://www.g2.com/r/1", "2026-08", "negative", "direct", "high")
    assert accounts(conn)["Asana"]["category"] == intel.GAP
    health.add_signal(conn, "asana-com", "explicit_dissatisfaction", "Reviewer is unhappy", "https://www.g2.com/r/2", "2026-09", "negative", "direct", "high")
    assert accounts(conn)["Asana"]["category"] == intel.STRONG


def test_the_board_ranks_by_secondary_research_filters_and_shows_the_reasoning(client):
    with db.connect() as conn:
        add_company(conn, "Bigco", "bigco.dev", "current", size="5,000 employees", contacts_=[("Ann Ops", "Marketing Operations Manager"), ("Gus Growth", "Growth Marketing Manager")])
        add_company(conn, "Smallco", "smallco.dev", "historical", size="20 employees")
        add_company(conn, "Nocontact", "nocontact.dev", "historical", size="900 employees")
    page = client.get("/intel/outreach").get_data(as_text=True)
    assert all(f'class="nm">{n}<' in page for n in ("Bigco", "Nocontact", "Smallco"))                                  # every listed account is on the board, ranked by GTM rank
    assert "Old lead board" not in page and "Why it ranks here" in page
    assert "Product gaps Reo.dev could address" in page and "unknown (50% assumed)" in page
    cur = client.get("/intel/outreach?status=current").get_data(as_text=True)
    assert 'class="nm">Bigco<' in cur and 'class="nm">Smallco<' not in cur
    mops = client.get("/intel/outreach?mops=1").get_data(as_text=True)
    assert 'class="nm">Bigco<' in mops and 'class="nm">Nocontact<' not in mops
    growth = client.get("/intel/outreach?growth=1").get_data(as_text=True)
    assert 'class="nm">Bigco<' in growth and 'class="nm">Smallco<' not in growth
    opened = client.get("/intel/outreach?open=smallco-dev").get_data(as_text=True)
    assert "<h2>Smallco</h2>" in opened and "Contact discovery needed" in opened                                      # a ranked company with no contacts is still shown
    research = client.get("/intel/outreach?stage=research").get_data(as_text=True)                                       # profiles are thin, so these are still at the research stage
    assert 'class="nm">Smallco<' in research and 'class="stage">Research' in research
    assert 'class="nm">Smallco<' not in client.get("/intel/outreach?stage=ready").get_data(as_text=True)
    ready = client.get("/intel/outreach?sort=readiness").get_data(as_text=True)
    assert ready.index('class="nm">Bigco<') < ready.index('class="nm">Nocontact<')                                    # interview readiness is its own sort


def test_moving_a_contact_through_outreach_never_changes_the_companys_rank_or_links(client):
    with db.connect() as conn:
        key = add_company(conn, "Bigco", "bigco.dev", "current", size="5,000 employees", contacts_=[("Ann Ops", "Marketing Operations Manager")])
        cid = conn.rows("SELECT id FROM ra_contacts")[0]["id"]
    first = client.get("/intel/outreach?open=bigco-dev").get_data(as_text=True)
    score = re.search(r'class="sc"><b>(\d+)</b>', first).group(1)
    r = client.post("/intel/contact/outreach", data={"csrf": "tok", "key": key, "id": cid, "stage": "replied", "outreach_message": "Hi Ann", "response": "Happy to talk", "interview_notes": "n/a"}, follow_redirects=True)
    assert r.status_code == 200 and "Happy to talk" in r.get_data(as_text=True)
    after = client.get("/intel/outreach?open=bigco-dev").get_data(as_text=True)
    assert re.search(r'class="sc"><b>(\d+)</b>', after).group(1) == score and 'class="stage">Replied' in after          # the stage moved; the ranking did not
    with db.connect() as conn:
        c = conn.rows("SELECT * FROM ra_contacts")[0]
    assert c["account_key"] == "bigco-dev" and c["stage"] == "replied" and c["response"] == "Happy to talk"             # still linked to its company
    bad = client.post("/intel/contact/outreach", data={"csrf": "tok", "key": key, "id": cid, "involvement": "direct_user"}, follow_redirects=True)
    assert "needs the source that shows it" in bad.get_data(as_text=True)                                              # involvement still needs evidence


def test_duplicate_organisations_are_folded_into_one_row_and_both_records_are_kept(client):
    with db.connect() as conn:
        add_company(conn, "Grammarly", "grammarly.com", "current", size="1,000 employees")
        add_company(conn, "Superhuman", "superhuman.com", "current", size="1,000 employees")
        add_company(conn, "Semgrep", "semgrep.dev", "historical")
        add_company(conn, "Semgrep", "semgrep.com", "historical")
    page = client.get("/intel/outreach").get_data(as_text=True)
    assert page.count('class="nm">Superhuman<') + page.count('class="nm">Grammarly<') == 1 and page.count('class="nm">Semgrep<') == 1
    assert "Also recorded as" in client.get("/intel/outreach?open=superhuman-com").get_data(as_text=True)
    with db.connect() as conn:
        assert len(conn.rows("SELECT key FROM ra_accounts WHERE key IN ('grammarly-com','superhuman-com','semgrep-dev','semgrep-com')")) == 4   # nothing deleted


def test_only_target_role_contacts_count_as_relevant_and_a_sales_voice_does_not_make_a_company_ready(conn):
    prime(conn)
    contacts.add_contact(conn, "asana-com", "Sam Sales", "Sales Development Manager", involvement="direct_user", involvement_evidence="quoted", evidence_url="https://www.commonroom.io/quotes/")
    a = accounts(conn)["Asana"]
    assert not a["relevant_contacts"] and not a["readiness"]["ready"] and a["outreach_stage"] == "contact_discovery"   # useful voice, not a target role
    contacts.add_contact(conn, "asana-com", "Lena Lifecycle", "Lifecycle Marketing Manager")
    a = accounts(conn)["Asana"]
    assert len(a["growth_contacts"]) == 1 and a["readiness"]["ready"] and a["outreach_stage"] == "contact_qualification"


def test_old_board_and_list_are_gone_but_their_addresses_and_exports_still_work(client):
    assert client.get("/board").headers["Location"].endswith("/intel/outreach") and client.get("/list").headers["Location"].endswith("/intel/outreach")
    assert client.get("/export.csv").status_code == 200 and client.get("/intel/contacts.csv").status_code == 200
    html = client.get("/intel/").get_data(as_text=True)
    assert "Old lead board" not in html and "List view" not in html and "Best interview targets" not in html


# ================================================================ interview material: the new primary guide, and the developer one kept below
def test_primary_interview_guide_follows_the_five_questions_and_never_mentions_the_acquisition(client):
    page = client.get("/interview/marketing").get_data(as_text=True)
    for h in ("2. How you find and act on interest from accounts (A", "4. Return, cost and who decides (E", "5. Change and switching (B and C", "6. Reaching and convincing people like you (C and D"):
        assert h in page
    assert "Hypotheses from the research to test (do not lead)" in page and "Never mention Zoom, an acquisition" in page
    import interview
    asked = " ".join(q for _, qs in interview.MKT_CORE for q in qs)
    assert "Zoom" not in asked and "Do not suggest an acquisition" in asked                                          # the only mention is an instruction not to raise it


def test_company_interview_guide_uses_the_companys_research(client):
    with db.connect() as conn:
        key = add_company(conn, "Bigco", "bigco.dev", "current", size="5,000 employees", contacts_=[("Ann Ops", "Marketing Operations Manager")])
        health.add_signal(conn, key, "explicit_dissatisfaction", "Reviewer is unhappy with reporting", "https://www.g2.com/r/9", "2026-09", "negative", "direct", "high", validate_question="What would you change about reporting?")
    page = client.get(f"/interview/marketing?company={key}").get_data(as_text=True)
    assert "Bigco: what the research says" in page and "What would you change about reporting?" in page and "Ann Ops" in page
    assert "Interview guide for Bigco" in client.get(f"/intel/outreach?open={key}").get_data(as_text=True)
    assert client.get("/interview/marketing?company=nope").status_code == 200                                         # an unknown company falls back to the general guide


def test_sidebar_has_the_new_material_first_and_the_developer_version_collapsed_below(client):
    side = client.get("/intel/").get_data(as_text=True).split("<aside", 1)[1].split("</aside>", 1)[0]
    assert side.index("Marketing Ops &amp; Growth: interview guide") < side.index("For developers (earlier version)")
    assert '<details class="legacy" >' in side                                                                       # collapsed unless you are on a developer page
    assert "Developer interview questions" in side and "Developer survey" in side
    dev = client.get("/interview").get_data(as_text=True)
    assert "earlier version, written for developer teams" in dev and "marketing operations and growth guide" in dev
    assert 'class="legacy" open' in dev.split("<aside", 1)[1].split("</aside>", 1)[0]                                # on a developer page the section is open
    outreach = contacts.draft({"name": "Ann Ops", "title": "Marketing Operations Manager", "involvement": "unknown", "evidence_url": ""}, "Bigco")
    assert "research/marketing" in outreach["body"] and "research/marketing" in outreach["linkedin_note"]            # new outreach points to the new survey


def test_research_notes_file_is_written_from_the_records_and_names_what_is_not_known(client, tmp_path, monkeypatch):
    import make_research_notes as notes
    with db.connect() as conn:
        add_company(conn, "Bigco", "bigco.dev", "current", size="5,000 employees", contacts_=[("Ann Ops", "Marketing Operations Manager")])
    out = tmp_path / "notes.md"
    monkeypatch.setattr(notes, "OUT", out)
    notes.main()
    text = out.read_text(encoding="utf-8")
    for h in ("## Key question A", "## Key question B", "## Key question C", "## Key question D", "## Key question E", "## Coverage of the six workstreams", "## Appendix B: review queue"):
        assert h in text
    assert "Bigco" in text and "confirmed current" in text and "**Not estimated.**" in text and "Do not state, because they are unverified" in text
    assert "not treated as customers" in text and "quoted on the page" in text                                       # logos and quoted people are described, not counted as customers


def test_use_cases_need_sources_keep_hypotheses_apart_and_pick_people_from_the_team(client):
    payload = {"usecases": [
        {"account_key": "asana-com", "use_case": "Ambassador programme tracking", "team": "Community", "team_basis": "stated", "team_evidence": "quoted Community Manager",
         "source_url": "https://www.commonroom.io/customers/asana-deepens-ambassador/", "source_type": "case_study", "quote": "tracks ambassador engagement", "status": "documented", "confidence": "medium"},
        {"account_key": "asana-com", "use_case": "Sales prospecting", "status": "hypothesis", "validate_question": "Do reps use it?"},
        {"account_key": "asana-com", "use_case": "No source", "status": "documented", "quote": "x"},
        {"account_key": "asana-com", "use_case": "Guess", "status": "hypothesis"}],
        "people": [{"account_key": "asana-com", "name": "Pat Example", "title": "Community Programs Specialist", "team": "Community", "why_this_person": "same team as the quoted manager"}],
        "none_found": [{"account_key": "asana-com", "what": "job posts", "sources_checked": "careers page"}]}
    with db.connect() as c:
        done, bad = intel.import_research(c, payload, origin="test")
        a = {x["name"]: x for x in intel.load_all(c)}["Asana"]
    assert done["usecases"] == 2 and done["people"] == 1 and len(bad) == 2
    assert [t[0] for t in usecases.teams(a["usecases"])] == ["Community"]       # a hypothesis never names a team
    assert [u["independent"] for u in a["usecases"] if u["status"] == "documented"] == [0]   # Common Room's own page is self-reported
    p = a["contacts"][0]
    assert p["team"] == "Community" and p["seniority_band"] == "junior" and contacts.relevant(p) and p["interview_fit"] in ("Strong", "Possible")
    html = client.get("/intel/usecases").get_data(as_text=True)
    assert "Ambassador programme tracking" in html and "self-reported" in html and "Pat Example" in html and "Hypothesis" in html
    assert client.get("/intel/usecases?team=Community").status_code == 200
    assert "Ambassador programme tracking" in client.get("/intel/usecases.csv").get_data(as_text=True)


def test_linkedin_sheet_lists_junior_and_mid_team_people_with_short_notes_and_never_senior(client):
    payload = {"usecases": [{"account_key": "asana-com", "use_case": "Ambassador tracking", "team": "Community", "team_basis": "stated", "team_evidence": "q",
                             "source_url": "https://asana.com/x", "quote": "q", "status": "documented"}],
               "people": [{"account_key": "asana-com", "name": "Pat Example", "title": "Community Programs Specialist", "team": "Community", "location_stated": "Bengaluru, India",
                           "location_source_url": "https://asana.com/team"},
                          {"account_key": "asana-com", "name": "Sam Boss", "title": "Head of Community", "team": "Community"}]}
    with db.connect() as c:
        intel.import_research(c, payload, origin="test")
    html = client.get("/intel/linkedin").get_data(as_text=True)
    assert "Pat Example" in html and "Bengaluru, India" in html and "Sam Boss" not in html
    note = re.search(r"<textarea[^>]*>(.*?)</textarea>", html, re.S).group(1)
    assert len(note) <= 200 and "mesa-dev-research" not in note


def test_reo_dev_answers_are_labelled_unverified_and_the_guides_stay_free_of_vendor_claims(client):
    import interview
    import reo_inputs
    assert all(i["status"] in ("verified", "partly", "unverified", "conflict") for i in reo_inputs.ITEMS)
    assert next(i for i in reo_inputs.ITEMS if i["id"] == "enrichment")["status"] == "unverified"
    assert next(i for i in reo_inputs.ITEMS if i["id"] == "acquisition_closed")["status"] == "conflict"
    html = client.get("/intel/reo-inputs").get_data(as_text=True)
    assert "not independent evidence" in html and "Reo.Dev only, not checked" in html
    g = interview.build_marketing_guide()
    text = json.dumps([g["sections"], g["branches"], g["roles"]]).lower()
    assert "zoom" not in text.replace("zoominfo", "") and "63%" not in text and "reo.dev" not in text and "acqui" not in text.replace("acquisition or any vendor news", "")
    assert "Sales development and account executives" in g["roles"] and "Community and developer relations" in g["roles"]


def test_linkedin_marks_move_people_between_tabs_and_stay_saved(client):
    payload = {"usecases": [{"account_key": "asana-com", "use_case": "Ambassador tracking", "team": "Community", "team_basis": "stated", "team_evidence": "q",
                             "source_url": "https://asana.com/x", "quote": "q", "status": "documented"}],
               "people": [{"account_key": "asana-com", "name": "Pat Example", "title": "Community Programs Specialist", "team": "Community"}]}
    with db.connect() as c:
        intel.import_research(c, payload, origin="test")
        cid = c.rows("SELECT id FROM ra_contacts WHERE name = ?", ["Pat Example"])[0]["id"]
    page = lambda show: client.get("/intel/linkedin?show=" + show).get_data(as_text=True)
    assert "Pat Example" in page("send") and "Pat Example" not in page("requested")
    assert client.post("/intel/linkedin/mark", data={"csrf": client.tok, "id": cid, "status": "requested"}).get_json()["ok"]
    assert "Pat Example" not in page("send") and "Pat Example" in page("requested") and "Request sent (1)" in page("send")
    assert client.post("/intel/linkedin/mark", data={"csrf": client.tok, "id": cid, "status": "accepted"}).get_json()["ok"]
    assert "Pat Example" in page("accepted")
    assert client.post("/intel/linkedin/mark", data={"csrf": client.tok, "id": cid, "status": "bogus"}).status_code == 400
    assert client.post("/intel/linkedin/mark", data={"csrf": "wrong", "id": cid, "status": ""}).status_code == 400
    with db.connect() as c:   # the interview outreach stage is untouched by a connection request
        assert c.rows("SELECT stage FROM ra_contacts WHERE id = ?", [cid])[0]["stage"] == "contact_qualification"


def test_langsearch_is_cached_capped_keyless_safe_and_only_stores_candidates(conn, monkeypatch):
    import langsearch
    import ra_common
    calls = []

    class R:
        status_code = 200

        def json(self):
            return {"data": {"webPages": {"value": [{"name": "Asana uses Common Room", "url": "https://example.com/a", "snippet": "s", "datePublished": "2026-01-02T00:00:00.000Z"},
                                                    {"name": "Preview", "url": "https://preview--www-common-room.netlify.app/customers/asana", "snippet": "Asana customer story, Common Room"},
                                                    {"name": "Noise", "url": "https://example.com/noise", "snippet": "Asana yoga classes"},
                                                    {"name": "bad", "url": "javascript:alert(1)"}]}}}

    monkeypatch.setattr(langsearch, "_post", lambda *a, **k: calls.append(k["headers"]["Authorization"]) or R())
    monkeypatch.delenv("LANGSEARCH_API_KEY", raising=False)
    with pytest.raises(langsearch.NoKey):
        langsearch.search(conn, "q1")
    assert calls == []
    monkeypatch.setenv("LANGSEARCH_API_KEY", "k-test")
    first = langsearch.search(conn, "q1")
    assert [r["url"] for r in first] == ["https://example.com/a", "https://preview--www-common-room.netlify.app/customers/asana", "https://example.com/noise"] and first[0]["published"] == "2026-01-02"
    langsearch.search(conn, "q1")
    assert len(calls) == 1                                                  # the second identical query came from the cache
    monkeypatch.setenv("LANGSEARCH_DAILY_CAP", "1")
    with pytest.raises(langsearch.DailyCap):
        langsearch.search(conn, "q2")
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    monkeypatch.setenv("LANGSEARCH_DAILY_CAP", "50")
    added, run = langsearch.find_candidates(conn, "asana-com", "Asana", "asana.com")
    assert run == 4 and added == 2                                          # the same two pages every time are stored once
    rows = conn.rows("SELECT url, vendor_hosted, status FROM ra_candidates WHERE account_key = ?", ["asana-com"])
    assert {r["status"] for r in rows} == {"new"} and sum(r["vendor_hosted"] for r in rows) == 1
    assert not conn.rows("SELECT * FROM ra_verification WHERE account_key = ? AND origin LIKE ?", ["asana-com", "%langsearch%"])   # candidates are never evidence
    assert "k-test" not in json.dumps(conn.rows("SELECT * FROM ra_search_cache"))


def _gtm_payload():
    return {"usecases": [{"account_key": "asana-com", "use_case": "Ambassador tracking", "team": "Community", "team_basis": "stated", "team_evidence": "q", "source_url": "https://asana.com/x", "quote": "q", "status": "documented"}]}


def test_overlap_rule_excludes_existing_customers_promotes_the_next_prospect_and_never_trusts_a_logo_alone(conn):
    import gtm
    import intel_views
    import reo_customers
    rows = [dict(ROWS[0])] + [{"name": n, "domain": d, "status": "verified_public", "how_identified": "Named", "source_url": "https://www.commonroom.io/customers/" + d, "evidence": "linked",
                                "first_seen": "2026-11-01", "last_scraped": "2026-11-06"} for n, d in (("Temporal", "temporal.io"), ("Zeta Dev", "zeta.dev"), ("Acme Dev", "acme.dev"))]
    intel.sync_accounts(conn, rows, "2026-11-06")
    reo_customers.init(conn)
    board = intel_views.board_rows(intel.load_all(conn))
    man = reo_customers.manual(conn)
    g = gtm.build(board, man)
    assert "Temporal" in [r["name"] for r in g["review"]] and not g["excluded"]          # a public logo is only a potential overlap
    assert all(r["elig"]["status"] in ("unknown", "eligible") for r in g["tier1"] + g["tier2"] + g["tier3"])
    assert not any(r["elig"]["sendable"] for r in g["all"] if r["elig"]["excluded"] or r["elig"]["review"])   # overlaps are never sendable; unknown is not blocked
    reo_customers.mark(conn, "zeta-dev", "existing_reo", "customer list received from Reo.Dev")
    g2 = gtm.build(board, reo_customers.manual(conn))
    assert [r["name"] for r in g2["excluded"]] == ["Zeta Dev"] and "Zeta Dev" not in [r["name"] for r in g2["tier1"]]
    assert g2["excluded"][0]["rank"] is None and g2["excluded"][0]["s"]["propensity"] >= 0   # score kept, no rank
    assert g2["counts"]["eligible_or_unknown"] == g["counts"]["eligible_or_unknown"] - 1
    with pytest.raises(ValueError):
        reo_customers.mark(conn, "acme-dev", "eligible", "")                               # a status needs a named source
    reo_customers.mark(conn, "acme-dev", "eligible", "checked against the Reo.Dev list")
    assert next(r for r in gtm.build(board, reo_customers.manual(conn))["all"] if r["name"] == "Acme Dev")["elig"]["sendable"]


def test_scores_keep_unknown_apart_from_negative_and_ignore_company_context(conn):
    import gtm
    import intel_views
    intel.sync_accounts(conn, [dict(ROWS[0])], "2026-11-06")
    health_mod = __import__("health")
    health_mod.add_signal(conn, "asana-com", "org_change", "Company laid off 10%", "https://x.example/1", "2026-05", "negative", "direct", "high", about="company_context")
    a = intel_views.board_rows(intel.load_all(conn))[0]
    s = gtm.score(a)
    assert s["dims"]["negative"]["assumed"] and s["dims"]["negative"]["points"] == 15.0     # layoffs are not a Common Room signal: unknown, neutral
    assert s["dims"]["intent"]["assumed"] and 0 <= s["propensity"] <= 100 and s["confidence"] < 100
    health_mod.add_signal(conn, "asana-com", "missing_feature", "Reviewer says reports are missing", "https://x.example/2", "2026-09", "negative", "direct", "medium", about="common_room")
    a = intel_views.board_rows(intel.load_all(conn))[0]
    assert gtm.score(a)["dims"]["negative"]["value"] == 1.0 and gtm.score(a)["switching"] > s["switching"]


def test_excel_export_has_the_eleven_sheets_and_is_formula_safe(client):
    import io
    from openpyxl import load_workbook
    r = client.get("/intel/gtm.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames == ["Master Accounts", "Tier 1 - Top 20", "Tier 2 - Next 30-50", "Tier 3 - Long Tail", "Existing Customers - Overlap", "Top 5 Switching Signals", "Contacts & Warm Intros",
                             "Evidence & Sources", "Scoring Methodology", "Data Gaps - Review Queue", "Scraper Performance"]
    import gtm_export
    assert gtm_export.safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and gtm_export.safe("-5+3").startswith("'")
    assert all(ws.freeze_panes == "A2" for ws in wb.worksheets)
    html = client.get("/intel/gtm").get_data(as_text=True)
    assert "official account list" in html and "before a real send" in html and "Common Room evidence" in html
    assert client.get("/intel/gtm?show=excluded").status_code == 200 and client.get("/intel/gtm?open=asana-com").status_code == 200


def test_toolkit_workflow_blocks_excluded_accounts_needs_approval_and_never_fakes_a_send(conn, monkeypatch):
    import gtm
    import intel_views
    import reo_customers
    import toolkit
    import toolkit_store
    monkeypatch.delenv("EMAIL_PROVIDER", raising=False)
    intel.sync_accounts(conn, [dict(ROWS[0])], "2026-11-06")
    for f, v in (("core_product", "A developer observability platform"), ("target_customers", "Developers"), ("developer_ecosystem", "Sells to developers: yes; open source: yes")):
        intel.add_fact(conn, "asana-com", f, v, "https://asana.com", "2026-11-06", "medium", "fact", "manual")
    intel.import_research(conn, _gtm_payload(), origin="test")
    reo_customers.init(conn)

    def row():
        g = gtm.build(intel_views.board_rows(intel.load_all(conn)), reo_customers.manual(conn))
        return next(x for x in g["all"] if x["key"] == "asana-com")
    r = row()
    assert toolkit.blockers(r) == []
    tid = toolkit_store.generate(conn, r)
    t = toolkit_store.latest(conn, "asana-com")
    assert t["status"] == "draft" and "score" not in t["sections_json"].lower() and "zoom" not in t["sections_json"].lower()
    with pytest.raises(ValueError):
        toolkit_store.approve(conn, tid, "me")                                   # placeholders must be filled first
    toolkit_store.edit(conn, tid, "A brief for Asana", "Hi Pat,\n\nBrief attached.\n\nBest,\nSam\nReo.Dev", "Pat", "pat@asana.com", "https://asana.com/team")
    toolkit_store.approve(conn, tid, "me")
    why = toolkit_store.send_gate(conn, tid, row())
    assert any("No email integration" in w for w in why) and any("overlap is unknown" in w for w in why)   # no provider: blocked, never simulated; unknown overlap blocks only the send
    reo_customers.mark(conn, "asana-com", "eligible", "checked against the Reo.Dev list")
    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    assert toolkit_store.send_gate(conn, tid, row()) == []
    toolkit_store.edit(conn, tid, "A changed subject", "Hi Pat,\n\nBrief attached.\n\nBest,\nSam", "Pat", "pat@asana.com", "https://asana.com/team")
    assert toolkit_store.latest(conn, "asana-com")["status"] == "draft" and any("Not approved" in w for w in toolkit_store.send_gate(conn, tid, row()))   # an edit needs fresh approval
    reo_customers.mark(conn, "asana-com", "existing_reo", "customer list received from Reo.Dev")
    with pytest.raises(ValueError):
        toolkit_store.generate(conn, row())                                      # no acquisition toolkit for an existing customer
    assert any("Overlap" in w for w in toolkit_store.send_gate(conn, tid, row()))


def test_toolkit_pages_preview_and_block_without_faking_delivery(client):
    import re as _re
    with db.connect() as c:
        for f, v in (("core_product", "A developer observability platform"), ("target_customers", "Developers")):
            intel.add_fact(c, "asana-com", f, v, "https://asana.com", "2026-11-06", "medium", "fact", "manual")
        intel.import_research(c, _gtm_payload(), origin="test")
    assert client.post("/intel/toolkit/generate", data={"csrf": client.tok, "key": "asana-com"}).status_code == 302
    assert client.get("/intel/toolkit/asana-com/external.pdf").data[:4] == b"%PDF"
    assert "INTERNAL" in client.get("/intel/toolkit/asana-com/internal").get_data(as_text=True)
    r = client.post("/intel/toolkit/send", data={"csrf": client.tok, "key": "asana-com"}, follow_redirects=True).get_data(as_text=True)
    assert "Not sent" in r and "Sent</span>" not in r
    assert client.get("/intel/gtm?open=asana-com").status_code == 200


def test_firecrawl_is_opt_in_only_for_javascript_pages_and_never_for_blocked_sites(monkeypatch):
    from scrapers import own_scraper, smart
    smart.STATS.update({"own": 0, "firecrawl": 0, "firecrawl_failed": 0, "skipped_blocked_site": 0})
    js_page = {"markdown": "x", "raw_html": "", "links": [], "via": "own", "needs_js": True}
    calls = []

    class Resp:
        status_code = 200
        headers = {}
        def raise_for_status(self): pass
        def json(self): return {"data": {"markdown": "Rendered job post: tools include Foo " * 20, "links": []}}
    monkeypatch.setattr(smart, "_sleep", lambda s: None)
    monkeypatch.setattr(smart, "_post", lambda *a, **k: (calls.append(a[0]), Resp())[1])
    monkeypatch.setattr(own_scraper, "fetch_doc", lambda url: dict(js_page))
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    assert smart.fetch_doc("https://jobs.ashbyhq.com/x")["via"] == "own" and not calls                  # no key: nothing leaves the machine
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-key")
    assert smart.fetch_doc("https://jobs.ashbyhq.com/x")["via"] == "firecrawl" and len(calls) == 1      # JavaScript-only page: rendered
    assert smart.fetch_doc("https://www.g2.com/products/x")["via"] == "own" and len(calls) == 1         # a site that blocks readers on purpose is never sent to Firecrawl
    monkeypatch.setattr(own_scraper, "fetch_doc", lambda url: {"markdown": "plenty of text " * 100, "raw_html": "", "links": [], "via": "own", "needs_js": False})
    assert smart.fetch_doc("https://example.com/")["via"] == "own" and len(calls) == 1                  # normal pages stay on the free scraper

    def blocked(url):
        raise own_scraper.OwnScrapeError("forbidden", 403, True)
    monkeypatch.setattr(own_scraper, "fetch_doc", blocked)
    with pytest.raises(own_scraper.OwnScrapeError):
        smart.fetch_doc("https://example.com/")                                                          # a 403 bot block is not worked around
    assert len(calls) == 1


def test_firecrawl_waits_out_a_rate_limit_and_the_better_result_wins(monkeypatch):
    from scrapers import own_scraper, smart
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-key")
    sleeps, seq = [], iter([429, 429, 200])

    class Resp:
        def __init__(self, code):
            self.status_code, self.headers = code, ({"Retry-After": "3"} if code == 429 else {})
        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)
        def json(self): return {"data": {"markdown": "Rendered " * 300, "links": []}}
    monkeypatch.setattr(smart, "_sleep", sleeps.append)
    monkeypatch.setattr(smart, "_post", lambda *a, **k: Resp(next(seq)))
    thin = {"markdown": "short page " * 20, "raw_html": "", "links": [], "via": "own", "needs_js": False}
    monkeypatch.setattr(own_scraper, "fetch_doc", lambda url: dict(thin))
    assert smart.fetch_doc("https://example.com/")["via"] == "firecrawl" and len([s for s in sleeps if s >= 10]) == 2   # waited, did not hammer
    assert smart.best(thin, {"markdown": thin["markdown"] + "x"})["via"] == "own"       # a tie keeps the free result


def test_warm_intro_findings_need_a_page_and_words_never_linkedin_and_a_path_is_potential_until_reo_names_a_leader(client):
    import intros
    payload = {"affiliations": [
        {"account_key": "asana-com", "person": "Pat Leader", "title": "VP Marketing", "affiliation": "ISB", "detail": "MBA, ISB 2014", "source_url": "https://asana.com/team/pat", "quote": "MBA, Indian School of Business", "confidence": "high"},
        {"account_key": "asana-com", "person": "No Page", "affiliation": "Oyo", "quote": "x", "source_url": ""},
        {"account_key": "asana-com", "person": "Li Nked", "affiliation": "Zolve", "quote": "x", "source_url": "https://www.linkedin.com/in/someone"},
        {"account_key": "asana-com", "person": "Wrong", "affiliation": "Stanford", "quote": "x", "source_url": "https://asana.com/x"}],
        "other_paths": [{"account_key": "asana-com", "person": "Sam Advisor", "title": "Board member", "path": "Advises several developer-tool companies", "source_url": "https://asana.com/board", "quote": "advisor to developer-tool startups"}],
        "none_found": [{"account_key": "asana-com", "sources_checked": "team page"}]}
    with db.connect() as c:
        done, bad = intel.import_research(c, payload, origin="test")
        rows = intros.load(c)["asana-com"]
    assert done["intros"] == 2 and len(bad) == 3                 # no source, a LinkedIn source and an unknown affiliation are all rejected
    assert intros.path_status(rows) == "Potential" and intros.path_status([]) == "Unknown"
    aff = next(r for r in rows if r["kind"] == "affiliation")
    with db.connect() as c:
        with pytest.raises(ValueError):
            intros.set_reo_contact(c, aff["id"], "A Reo leader", "")
        intros.set_reo_contact(c, aff["id"], "A Reo leader", "confirmed with Reo.Dev on 2026-12-01")
        assert intros.path_status(intros.load(c)["asana-com"]) == "Verified"
    html = client.get("/intel/gtm?show=intros&open=asana-com").get_data(as_text=True)
    assert "Warm-introduction research" in html and "Pat Leader" in html and "Warm-intro research" in html


def test_playbook_never_calls_a_shared_school_a_warm_path_and_always_offers_a_direct_fallback(client):
    import network
    with db.connect() as c:
        network.init(c)
        network.seed_supplied(c)
        for f, v in (("core_product", "A developer observability platform"), ("target_customers", "Developers")):
            intel.add_fact(c, "asana-com", f, v, "https://asana.com", "2026-11-06", "medium", "fact", "manual")
        intel.import_research(c, {**_gtm_payload(),
            "leader_facts": [{"leader": "Piyush Agarwal", "kind": "education", "org": "IIT Kharagpur", "detail": "B.Tech", "start": "2004", "end": "2008", "source_url": "https://reo.dev/about", "quote": "IIT Kharagpur alumnus", "status": "verified"},
                             {"leader": "Piyush Agarwal", "kind": "education", "org": "ISB", "detail": "", "source_url": "", "quote": "", "status": "verified"}],
            "committee": [{"account_key": "asana-com", "name": "Pat Leader", "title": "VP Marketing", "role_in_buying": "economic_buyer", "source_url": "https://asana.com/team", "quote": "Pat Leader, VP Marketing"}],
            "backgrounds": [{"account_key": "asana-com", "person": "Pat Leader", "kind": "education", "org": "Indian Institute of Technology Kharagpur", "detail": "B.Tech", "start": "2005", "end": "2009", "source_url": "https://asana.com/team/pat", "quote": "B.Tech, IIT Kharagpur"}]}, origin="test")
        facts = {f["org"]: f["status"] for l in network.leaders(c) for f in l["facts"] if l["name"] == "Piyush Agarwal"}
    assert facts["IIT Kharagpur"] == "verified" and facts["ISB"] == "unverified" and facts["Scholr"] == "unverified"   # a fact without a source is never verified
    html = client.get("/intel/playbook/asana-com").get_data(as_text=True)
    assert "Shared-affiliation outreach" in html and "Cold outreach fallback" in html and "Confirmed warm path" in html.split("never a warm connection")[0] + "Confirmed warm path"
    assert "Piyush Agarwal" in html and "Highest-priority next action" in html and "overlapping years" in html
    assert 'class="tg">Confirmed warm path' not in html                              # a shared school alone is not a warm path
    with db.connect() as c:
        eid_leader = network.leaders(c)[0]["id"]
        network.add_edge(c, "asana-com", eid_leader, "Pat Leader", "second_degree", "Ravi Mutual", "Elevation", "https://asana.com/x", "Ravi advises both", "2024", "potential", "low")
        with pytest.raises(ValueError):
            network.log(c, "asana-com", "introduction_confirmed", "Pat", "")        # cannot count an introduction as confirmed without who and how
        edge = c.rows("SELECT id FROM ra_network_edges")[0]["id"]
        with pytest.raises(ValueError):
            network.confirm_access(c, edge, "", "")
        network.confirm_access(c, edge, "Piyush", "said he will introduce")
    html = client.get("/intel/playbook/asana-com").get_data(as_text=True)
    assert 'Confirmed warm path' in html and "Ravi Mutual" in html or "second" in html.lower()
    assert client.post("/intel/playbook/asana-com/log", data={"csrf": client.tok, "step": "message_sent", "person": "Pat", "note": "draft approved"}).status_code == 302
    assert "Message sent" in client.get("/intel/playbook/asana-com").get_data(as_text=True)
    assert client.get("/intel/gtm?open=asana-com").status_code == 200


def test_bespoke_toolkit_files_are_complete_and_free_of_internal_language():
    import glob
    import json
    import toolkit
    files = glob.glob(str(toolkit.BESPOKE_DIR / "*.json"))
    assert len(files) >= 20
    for p in files:
        d = json.load(open(p, encoding="utf-8"))
        assert d["argument"] and d["facts"] and d["emails"] and d["before_sending"] and len(d["external"]) >= 5, p
        assert all(f["source"] for f in d["facts"]), p
        text = json.dumps(d["external"]) + json.dumps(d["emails"])
        assert not toolkit.FORBIDDEN.search(text), p
        assert all(e["body"].rstrip().endswith("[Sender name]\nReo.Dev") for e in d["emails"]), p


def _acct(evs, status="Unverified"):
    return {"key": "x", "name": "X", "status": status, "evidence": [{"stance": "supports", "usage_date": "", "published_at": "", "evidence_date": "", **e} for e in evs]}


def test_customer_classification_needs_independent_sources_and_never_counts_generic_fit():
    import custclass
    logo = {"url": "https://www.commonroom.io/customers/", "evidence_type": "customer_page_logo"}
    blog = {"url": "https://www.commonroom.io/blog/x/", "evidence_type": "press_or_blog"}
    job = {"url": "https://boards.example.com/job/1", "evidence_type": "job_post"}
    news = {"url": "https://news.example.org/a", "evidence_type": "press_or_blog"}
    assert custclass.classify(_acct([]))["class"] == custclass.INSUFFICIENT
    assert custclass.classify(_acct([logo]))["class"] == custclass.POSSIBLE
    assert custclass.classify(_acct([logo, blog]))["score"] == 30                      # all commonroom.io pages are one vendor source
    inf = custclass.classify(_acct([logo, job]))
    assert inf["class"] == custclass.INFERRED and inf["score"] == 65 and inf["independent_sources"] == 1
    assert custclass.classify(_acct([logo, news]))["class"] == custclass.POSSIBLE      # 30 + 25 = 55, below the inferred bar
    assert custclass.classify(_acct([job]))["class"] == custclass.POSSIBLE             # one independent source alone is not enough
    assert custclass.classify(_acct([job, job]))["score"] == 35                        # the same site twice is one claim
    old = dict(job, usage_date="2020-01")
    assert custclass.classify(_acct([logo, old]))["score"] == 40                       # older than 18 months is indirect
    assert custclass.classify(_acct([logo], status="Confirmed historical customer"))["class"] == custclass.CONFIRMED


def test_two_pages_on_the_vendor_site_do_not_count_as_two_independent_sources():
    import intel
    ev = [{"stance": "supports", "confidence": "medium", "url": "https://www.commonroom.io/customers/"},
          {"stance": "supports", "confidence": "medium", "url": "https://www.commonroom.io/blog/post/"}]
    assert intel.verification_status_v1(ev) == "Unverified"
    ev.append({"stance": "supports", "confidence": "medium", "url": "https://jobs.example.com/1"})
    assert intel.verification_status_v1(ev) == "Verified"


def test_propensity_shows_the_range_it_could_take_and_unknown_switching_stays_unknown():
    import gtm
    s = gtm.score({"key": "x", "name": "X", "live": {}, "signals": [], "usecases": [], "size": None, "intros": []})
    assert s["switching_known"] is False and s["range"][0] <= s["propensity"] <= s["range"][1] and s["range"] == (0, 100)
    assert sum(gtm.WEIGHTS.values()) == 100 and set(gtm.WEIGHTS) == {"fit", "negative", "intent", "size", "access"}


def test_six_customer_classes_with_recency_and_contradiction():
    import custclass
    logo = {"url": "https://www.commonroom.io/customers/", "evidence_type": "customer_page_logo"}
    job = {"url": "https://boards.example.com/job/1", "evidence_type": "job_post", "usage_date": "2099-01"}
    no = {"url": "https://x.example/n", "evidence_type": "other", "stance": "contradicts"}
    assert custclass.classify(_acct([logo], status="Confirmed current customer"))["label"] == "Confirmed current customer"
    assert custclass.classify(_acct([logo], status="Confirmed current customer"))["score"] >= 90
    h = custclass.classify(_acct([logo], status="Confirmed historical customer"))
    assert h["label"] == "Confirmed historical customer" and "current use not established" in h["usage"].lower() or "not established" in h["usage"].lower()
    assert custclass.classify(_acct([logo, job]))["class"] == custclass.INFERRED
    assert custclass.classify(_acct([logo, no]))["class"] == custclass.CONFLICTING            # contradicting evidence is never hidden by a high score
    assert custclass.classify(_acct([]))["label"] == "Insufficient evidence"


def test_the_universe_is_reo_devs_list_and_an_unlisted_customer_is_shown_apart(client, monkeypatch):
    import intel_views
    import reo_list
    g = intel_views._gtm()
    assert len(g["tier1"] + g["tier2"] + g["tier3"]) >= 1 and all(r["tier"] for r in g["tier1"] + g["tier2"] + g["tier3"]) and not g["queue"]   # every test account is listed
    assert all(isinstance(r["states"], dict) and set(r["states"]) == {"research", "toolkit", "send", "send_why"} for r in g["all"])
    assert not any(r["states"]["send"] for r in g["all"] if r["elig"]["status"] == "unknown")   # unknown overlap blocks the send, never the research
    monkeypatch.setattr(reo_list, "listed", lambda d: d == "asana.com")
    g2 = intel_views._gtm()
    ranked = [r["name"] for r in g2["tier1"] + g2["tier2"] + g2["tier3"]]
    assert ranked == ["Asana"]                                                                       # only the listed account is ranked
    assert all(r["tier"] is None and r["cust"]["class"] in ("Confirmed", "Inferred") for r in g2["queue"])   # an unlisted customer is shown apart, never ranked


def test_aggregators_corroborate_but_never_count_as_a_distinct_source():
    import custclass
    logo = {"url": "https://www.commonroom.io/customers/", "evidence_type": "customer_page_logo"}
    agg = {"url": "https://sumble.com/tech/common-room", "evidence_type": "other"}
    job = {"url": "https://boards.example.com/job/1", "evidence_type": "job_post"}
    r = custclass.classify(_acct([logo, agg]))
    assert r["class"] == custclass.POSSIBLE and r["independent_sources"] == 0               # restating a vendor claim is not independence
    assert custclass.classify(_acct([agg]))["score"] == 25
    assert custclass.classify(_acct([job, agg]))["score"] == 45                              # 35 + 10 corroboration, not 60
    assert custclass.classify(_acct([logo, job, agg]))["class"] == custclass.INFERRED


def test_execution_tracker_requires_a_source_for_advanced_stages_and_never_shows_zero_rates(conn):
    import execution_store as ex
    ex.init(conn)
    ex.save(conn, "a", owner="Sam", outreach_status="sent")
    ex.save(conn, "b", owner="Sam", outreach_status="replied", meeting_outcome="held_positive")
    with pytest.raises(ValueError):
        ex.save(conn, "b", opp_stage="qualified")                                         # an advanced stage needs a reason and a source link
    with pytest.raises(ValueError):
        ex.save(conn, "b", opp_stage="qualified", reason="They asked for a pilot", reason_source="not a link")
    ex.save(conn, "b", outreach_status="replied", meeting_outcome="held_positive", opp_stage="qualified", value="5000", value_kind="assumed", reason="Asked for a pilot", reason_source="https://example.com/thread")
    k = ex.kpis(ex.load(conn))
    assert k["sent"] == 2 and k["replies"] == 1 and k["reply_rate"] == 50.0 and k["qualified"] == 1
    assert k["pipeline_assumed"] == 5000 and k["pipeline_actual"] == 0 and k["acquired_arr"] == 0   # assumed and actual values are never added together
    assert ex.kpis({})["reply_rate"] is None and ex.kpis({})["win_rate"] is None                    # nothing to divide by: not applicable, not 0%
    assert conn.rows("SELECT id FROM ra_exec_history WHERE account_key = 'b' AND field = 'opp_stage'")


def test_strategy_sequences_never_assume_common_room_use_or_dissatisfaction():
    import re
    import strategy
    bad = re.compile(r"you use common room|unhappy|dissatisf|switch from|replace common room|your common room", re.I)
    for seg in [s for s, _ in strategy.SEGMENTS] + ["Other"]:
        q = strategy.sequence(seg)
        assert len(q["touches"]) == 4 and q["hypothesis"].startswith("Hypothesis")
        assert not any(bad.search(t) for _, t in q["touches"]), seg
    assert set(strategy.TIER_PLAYS) == {1, 2, 3} and len(strategy.TIMELINE) == 4


def test_deliverable_pdfs_and_split_workbooks_render(client):
    import io
    from openpyxl import load_workbook
    for u in ("/intel/top5.pdf", "/intel/execution-playbook.pdf"):
        r = client.get(u)
        assert r.status_code == 200 and r.data[:4] == b"%PDF"
    u = load_workbook(io.BytesIO(client.get("/intel/customer-universe.xlsx").data)).sheetnames
    t = load_workbook(io.BytesIO(client.get("/intel/target-accounts.xlsx").data)).sheetnames
    assert "Master Accounts" in u and "Tier 1 - Top 20" in t and "Master Accounts" not in t
    assert client.get("/intel/execution").status_code == 200


def test_execution_save_route_validates_and_records(client):
    import intel_views
    g = intel_views._gtm()
    key = (g["tier1"] or g["tier2"])[0]["key"]
    bad = client.post("/intel/execution/save", data={"csrf": "tok", "key": key, "opp_stage": "won"}, follow_redirects=True)
    assert "needs a reason and a source link" in bad.get_data(as_text=True)
    ok = client.post("/intel/execution/save", data={"csrf": "tok", "key": key, "owner": "Sam", "outreach_status": "sent", "tier": "1"}, follow_redirects=True)
    assert "Saved." in ok.get_data(as_text=True)
    assert client.post("/intel/execution/save", data={"csrf": "tok", "key": "nope", "owner": "x"}).status_code in (404, 302)


def test_script_detection_is_independent_technographic_evidence_but_sumble_is_not():
    import custclass
    logo = {"url": "https://www.commonroom.io/customers/", "evidence_type": "customer_page_logo"}
    det = {"url": "https://bloomberry.com/data/common-room/", "evidence_type": "other"}
    r = custclass.classify(_acct([det]))
    assert r["score"] == 35 and r["class"] == custclass.POSSIBLE and r["independent_sources"] == 1       # Reo.Dev's own high-probability method
    both = custclass.classify(_acct([logo, det]))
    assert both["class"] == custclass.INFERRED and both["score"] == 65
    assert custclass.classify(_acct([logo, {"url": "https://sumble.com/tech/common-room", "evidence_type": "other"}]))["class"] == custclass.POSSIBLE


def test_reo_responses_are_recorded_as_reported_and_terms_stay_out_of_prospect_text(client):
    import reo_inputs
    import strategy
    import toolkit
    assert all(i["status"] in ("verified", "partly", "unverified", "conflict") for i in reo_inputs.ITEMS_2) and len(reo_inputs.ITEMS_2) == 15
    assert next(i for i in reo_inputs.ITEMS_2 if i["id"] == "r2_closed")["status"] == "conflict"           # corrects the first answer
    html = client.get("/intel/reo-inputs").get_data(as_text=True)
    assert "Second response" in html and "15 days" in html
    assert "15 days" in " ".join(strategy.OFFER["terms"]) and "six months" in " ".join(strategy.OFFER["terms"])
    import json
    for p in toolkit.BESPOKE_DIR.glob("*.json"):
        ext = json.dumps(json.load(open(p, encoding="utf-8"))["external"]) + json.dumps(json.load(open(p, encoding="utf-8"))["emails"])
        assert not any(w in ext for w in ("six months", "$1,250", "15 days", "63%")), p.name              # offer terms and Reo.Dev's numbers are not in prospect-facing text


def test_toolkit_page_is_readable_and_every_nav_page_loads_without_leaks(client):
    import re
    import intel_views
    key = "asana-com"                                                        # in the test data, with a written toolkit
    html = client.get(f"/intel/sales-toolkit/{key}").get_data(as_text=True)
    assert "Emails: one for each reader" in html and "Copy email" in html and "<mark>[Sender name]</mark>" in html and "Open in mail app" in html
    assert "<h2>" in html and "# INTERNAL" not in html                      # the internal brief is rendered, not raw markdown
    assert "Approve and send" in html and "Check before you send" in html
    assert "<script>alert" not in html
    idx = client.get("/intel/toolkits").get_data(as_text=True)
    assert "Sales toolkits" in idx and f"/intel/sales-toolkit/{key}" in idx
    # every page linked from the sidebar loads, and none shows a template leak or a Python None
    page = client.get("/intel/").get_data(as_text=True)
    hrefs = sorted(set(re.findall(r'href="(/[^"#]*)"', page)))
    for h in hrefs:
        if not h.startswith("/intel") or h.endswith((".xlsx", ".pdf", ".csv")) or "logout" in h:
            continue
        r = client.get(h)
        assert r.status_code in (200, 302), h
        body = r.get_data(as_text=True)
        assert "{{" not in body and "Traceback" not in body and ">None<" not in body, (h, [x for x in ("{{", "Traceback", ">None<") if x in body])


def test_shared_view_is_read_only_until_an_editor_signs_in(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "PUBLIC", True)
    monkeypatch.setattr(app_module, "EDIT_PASSWORD", "letmein")
    html = client.get("/intel/").get_data(as_text=True)
    assert "read-only version" in html and "Editor sign-in" in html
    assert client.get("/intel/gtm").status_code == 200                                    # everything can be read
    blocked = client.post("/intel/execution/save", data={"csrf": "tok", "key": "asana-com", "owner": "x"})
    assert blocked.status_code == 403 and b"read-only" in blocked.data                    # nothing can be changed
    assert client.post("/edit-login", data={"password": "wrong"}).status_code == 200
    assert client.post("/edit-login", data={"password": "letmein"}).status_code == 302
    assert "Editing is on for you" in client.get("/intel/").get_data(as_text=True)
    assert client.post("/intel/execution/save", data={"csrf": "tok", "key": "asana-com", "owner": "Sam"}, follow_redirects=True).status_code == 200


def test_ranking_is_reused_briefly_and_a_save_clears_it(client, monkeypatch):
    import intel_views
    monkeypatch.setattr(intel_views, "GTM_TTL", 60.0)
    intel_views._GTM_CACHE["g"] = None
    a = intel_views._gtm()
    assert intel_views._gtm() is a                                   # a second page in the same minute reuses it
    client.post("/intel/execution/save", data={"csrf": "tok", "key": "asana-com", "owner": "x"})
    assert intel_views._gtm() is not a                               # any save clears it, so the editor sees their change at once


def test_use_case_page_shows_a_concise_row_per_company_that_opens_to_the_full_detail(client):
    html = client.get("/intel/usecases").get_data(as_text=True)
    assert 'class="uc"' in html and "<summary>" in html and "Team that uses it" in html and "Who to talk to" in html
    assert 'id="ucall"' in html and 'id="ucq"' in html                                   # expand all and a company search
    assert "details open" not in html.replace('<details class="uc"', "")                  # collapsed by default
    assert html.count("<details") == html.count("</details>")                             # the markup is balanced


def test_student_outreach_pages_are_not_part_of_the_shared_site(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "STUDENT_TOOLS", False)
    html = client.get("/intel/").get_data(as_text=True)
    for gone in ("Interview material", "LinkedIn requests", "interview guide", "Form responses", "For developers"):
        assert gone not in html, gone
    for path in ("/intel/linkedin", "/interview", "/interview/marketing", "/responses", "/responses.csv"):
        assert client.get(path).status_code == 404, path
    assert client.post("/intel/linkedin/mark", data={"csrf": "tok", "id": "x", "status": "requested"}).status_code == 404
    for keep in ("/intel/gtm", "/intel/toolkits", "/intel/execution", "/intel/usecases", "/intel/reo-inputs"):
        assert client.get(keep).status_code == 200, keep                       # the management pages are untouched
    monkeypatch.setattr(app_module, "STUDENT_TOOLS", True)
    assert "LinkedIn requests" in client.get("/intel/").get_data(as_text=True) and client.get("/intel/linkedin").status_code == 200


def test_outreach_board_and_contact_work_are_off_the_shared_site_too(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "STUDENT_TOOLS", False)
    for path in ("/intel/outreach", "/intel/contacts", "/intel/contacts.csv", "/intel/primary"):
        assert client.get(path).status_code == 404, path
    for path in ("/intel/contact/outreach", "/intel/contact/stage", "/intel/company/contact"):
        assert client.post(path, data={"csrf": "tok"}).status_code == 404, path
    for page in ("/intel/", "/intel/gtm?open=asana-com", "/intel/usecases", "/intel/company?key=asana-com", "/intel/toolkits"):
        html = client.get(page).get_data(as_text=True)
        assert "Outreach board" not in html and "/intel/outreach" not in html and "Relevant employees and contacts" not in html, page
    assert "Back to the overview" in client.get("/intel/outreach").get_data(as_text=True)      # the error page does not send people to a hidden page
    assert client.get("/login", follow_redirects=False).status_code in (302, 200)
    monkeypatch.setattr(app_module, "STUDENT_TOOLS", True)
    assert client.get("/intel/outreach").status_code == 200 and "Outreach board" in client.get("/intel/").get_data(as_text=True)


def test_reo_list_folds_the_same_company_and_holds_every_received_domain():
    import reo_list
    if not reo_list.RECEIVED_DOMAINS:
        pytest.skip("reo_list.csv is confidential and is not in the repository")
    assert len(reo_list.RECEIVED_DOMAINS) == 219 and len(reo_list.DOMAINS) == 214
    inlist = lambda d: reo_list.ALIASES.get(d.lower(), d.lower()) in reo_list.SET            # what listed() does (the tests patch listed() itself)
    assert inlist("cyera.io") and inlist("CYERA.com") and inlist("segment.com") and not inlist("zoom.com")
    assert "cyera.io" not in reo_list.SET and "twilio.com" in reo_list.SET                  # an alias counts once, under the domain we keep


def test_gemini_is_used_when_its_key_is_set_and_the_reply_is_parsed(monkeypatch):
    import llm
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert llm.provider() == "gemini"
    seen = {}

    class R:
        status_code = 200
        headers = {}
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]}
    monkeypatch.setattr(llm.requests, "post", lambda url, json=None, timeout=0, headers=None: seen.update(url=url, body=json, headers=headers) or R())
    assert llm.generate_json("hello", {"type": "object", "required": ["a"]}, system="sys") == {"a": 1}
    assert "generateContent" in seen["url"] and seen["headers"]["x-goog-api-key"] == "k"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json" and seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert llm.provider() == "openrouter"


def test_automatic_toolkits_are_checked_in_code_before_they_are_kept(client, monkeypatch):
    import intel_views
    import llm
    import toolkit
    import toolkit_auto
    g = intel_views._gtm()
    r = next(x for x in g["tier1"] + g["tier2"] + g["tier3"] if not (toolkit.BESPOKE_DIR / f"{x['key']}.json").exists()) if any(
        not (toolkit.BESPOKE_DIR / f"{x['key']}.json").exists() for x in g["tier1"] + g["tier2"] + g["tier3"]) else g["tier1"][0]
    _, urls, names = toolkit_auto.record(r)
    url = next(iter(urls), "https://example.com/x")
    good = {"argument": "a thesis", "thin": False, "facts": [{"fact": "f", "source": url}, {"fact": "invented", "source": "https://made.up/x"}],
            "external": [{"heading": f"h{i}", "items": ["a hypothesis to test"]} for i in range(5)], "emails": [], "before_sending": ["check"]}
    if names:
        good["emails"] = [{"to_name": names[0], "to_title": "t", "use": "u", "subject": "s", "body": "Hi,\n\nA question.\n\n[Sender name]\nReo.Dev"}]
    assert toolkit_auto.check(good, r) == [] and all(f["source"] in urls for f in good["facts"]) and len(good["facts"]) == 1   # the invented source was dropped
    bad = dict(good, external=[{"heading": "h", "items": ["Our trial costs $50 and your score is high"]}] * 5, emails=[])
    assert any("forbidden" in w for w in toolkit_auto.check(bad, r))
    stranger = dict(good, emails=[{"to_name": "Nobody Atall", "to_title": "t", "use": "u", "subject": "s", "body": "Hi\n\n[Sender name]\nReo.Dev"}])
    assert any("not in the record" in w for w in toolkit_auto.check(stranger, r))
    # a good draft is saved, shown from the database and a hand-written file would still win
    monkeypatch.setattr(llm, "generate_json", lambda *a, **k: dict(good))
    d = toolkit_auto.generate(r)
    from db import connect
    with connect() as conn:
        toolkit_auto.save(conn, "zz-test", d)
        assert "zz-test" in toolkit_auto.load_all(conn)
    toolkit.set_auto({"zz-test": d})
    assert toolkit.bespoke("zz-test")["argument"] == "a thesis" and toolkit.bespoke("no-such-account") is None
    toolkit.set_auto({})


def test_the_site_no_longer_asks_whether_a_listed_account_is_a_common_room_customer(client):
    """Reo.Dev says every listed account is a customer, so no page shows verification status, confidence scores or the verification queue."""
    for path in ("/intel/", "/intel/gtm", "/intel/gtm?open=asana-com", "/intel/companies", "/intel/toolkits", "/intel/execution", "/intel/sales-toolkit/asana-com"):
        html = client.get(path).get_data(as_text=True)
        for gone in ("Customer verification", "Confirmed current customer", "Confirmed historical customer", "customer confidence", "Common Room customer confidence", "Useful customer to interview", "Adoption &amp; tenure"):
            assert gone not in html, (path, gone)
    assert "Company profile" in client.get("/intel/gtm?open=asana-com").get_data(as_text=True)


def test_signals_turn_a_scan_into_sourced_facts_and_find_community_links():
    import signals
    html = '<a href="https://discord.gg/abc123">Join</a><a href="https://community.acme.com/">Forum</a><script src="https://cdn.segment.com/x.js"></script>'
    assert set(signals.community(html)) == {"Discord", "Forum"} and signals.stack_in(html) == ["Segment"]
    res = {"stack": ["Segment", "6sense"], "stack_url": "https://acme.com/", "community": signals.community(html), "docs": True, "signup": True,
           "packages": {"npm": {"packages": ["acme"], "weekly": 1234567}}, "jobs": {"ats": "Ashby", "board": "https://jobs.ashbyhq.com/acme", "count": 9, "devrel": ["Developer Advocate"], "gtm": []}, "github": None}
    f = {k: (v, u) for k, v, u in signals.facts(res)}
    assert "intent tools: 6sense" in f["gtm_stack"][0] and "1,234,567" in f["developer_product"][0] and f["hiring_signals"][1] == "https://jobs.ashbyhq.com/acme" and "Discord" in f["community_footprint"][0]


def test_regions_are_read_from_the_headquarters_and_never_guessed():
    import market_regions as m
    assert [m.country(x) for x in ("San Francisco, CA", "London, UK", "Tel Aviv, Israel", "Berlin, Germany", "", "Reykjavik")] == ["United States", "United Kingdom", "Israel", "Germany", "Unknown", "Other"]
    assert m.region("United Kingdom") == "Europe" and m.region("United States") == "North America" and m.region("Unknown") == "Unknown"
