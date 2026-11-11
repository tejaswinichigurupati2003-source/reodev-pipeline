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


def test_priority_never_invents_a_score(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    assert a["Asana"]["category"] == "Needs more research"                                              # verified but nothing researched
    lines = {l["name"]: l for l in a["Asana"]["priority"]["lines"]}
    assert lines["Customer dissatisfaction signals"]["level"] == "Unknown" and lines["Switching feasibility (tenure)"]["level"] == "Unknown"
    assert a["Khaled AlSaleh"]["category"] == "Not assessable"
    # with real evidence it can be ranked, and says why
    for f, v in (("employee_count", "1,800 employees"), ("company_stage", "Public company"), ("developer_ecosystem", "Sells to developers: yes; open source: yes.")):
        intel.add_fact(conn, "asana-com", f, v, "https://asana.com", "2026-11-06", "medium", "fact", "manual")
    intel.add_signal(conn, "asana-com", "complaint", "Users report missing Salesforce sync", "https://g2.com/x", "2026-10", "integration gap", "medium", "toward_switching")
    intel.add_signal(conn, "asana-com", "review", "Rating fell from 4.6 to 4.1 over a year", "https://g2.com/y", "2026-10", "falling satisfaction", "medium", "toward_switching")
    intel.set_health_researched(conn, "asana-com", True)
    p = accounts(conn)["Asana"]["priority"]
    assert p["category"] == "Priority 1" and "two" in p["why"]
    assert all(l["why"] for l in p["lines"])                                                            # every line explains itself


def test_tenure_is_only_used_when_a_source_states_it(conn):
    intel.sync_accounts(conn, ROWS[:1], "2026-11-06")
    assert intel.tenure_years(accounts(conn)["Asana"]["live"]) is None
    intel.add_signal(conn, "asana-com", "tenure", "Case study says the rollout began in 2023", "https://www.commonroom.io/customers/x", "2023-05", "about three years", "high", "toward_switching")
    lines = {l["name"]: l for l in accounts(conn)["Asana"]["priority"]["lines"]}
    assert lines["Switching feasibility (tenure)"]["level"] == "High" and "Hypothesis" in lines["Switching feasibility (tenure)"]["why"]


def test_primary_research_opens_only_for_verified_and_researched_accounts(conn):
    intel.sync_accounts(conn, ROWS, "2026-11-06")
    a = accounts(conn)
    assert not a["Asana"]["readiness"]["ready"] and len(a["Asana"]["readiness"]["missing"]) == 2         # profile and health both missing
    assert not a["Khaled AlSaleh"]["readiness"]["ready"] and "Unverified" in a["Khaled AlSaleh"]["readiness"]["missing"][0]
    for f in ("employee_count", "headquarters", "industry", "business_model", "company_stage", "core_product"):
        intel.add_fact(conn, "asana-com", f, "x", "https://asana.com", "2026-11-06", "medium", "fact", "manual")
    assert not accounts(conn)["Asana"]["readiness"]["ready"]                                            # health research still missing
    intel.set_health_researched(conn, "asana-com", True)
    assert accounts(conn)["Asana"]["readiness"]["ready"]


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
    for path in ("/intel/companies", "/intel/companies?view=queue", "/intel/compare", "/intel/health", "/intel/priority", "/intel/primary"):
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
    bad = client.post("/intel/company/signal", data={"csrf": "tok", "key": "asana-com", "category": "review", "summary": "x", "source_url": "nope"}, follow_redirects=True)
    assert "needs a source link" in bad.get_data(as_text=True)


def test_csv_export_carries_status_sources_and_unknowns(client):
    body = client.get("/intel/export.csv").get_data(as_text=True).lstrip("﻿")
    rows = list(csv.DictReader(body.splitlines()))
    by = {r["company"]: r for r in rows}
    assert by["Asana"]["verification"] == "Verified" and by["Asana"]["verification_source"].startswith("https://www.commonroom.io")
    assert by["Asana"]["Headquarters"] == "Unknown" and by["Khaled AlSaleh"]["verification"] == "Unverified"
    only = list(csv.DictReader(client.get("/intel/export.csv?view=verified").get_data(as_text=True).lstrip("﻿").splitlines()))
    assert "Khaled AlSaleh" not in {r["company"] for r in only}
