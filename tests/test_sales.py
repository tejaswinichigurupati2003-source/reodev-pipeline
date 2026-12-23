"""The Reo.Dev sales app: its pages, the activity log, and the message copy (which must never name a competitor)."""
import json
import re

import pytest

import contacts
import db
import intel
import pipeline_io
import sales_app as S


@pytest.fixture
def client(tmp_path, monkeypatch):
    import sales_toolkit
    monkeypatch.setattr(sales_toolkit, "_ready", False)
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(S, "PASSWORD", "")
    with db.connect() as c:
        intel.sync_accounts(c, [{"name": "Acme", "domain": "acme.dev", "status": "verified_public", "how_identified": "x", "evidence": "x", "source_url": "https://acme.dev/", "first_seen": "2026-11-01", "last_scraped": "2026-11-06"}], "2026-11-06")
        key = intel.slug("acme.dev")
        add = lambda f, v: intel.add_fact(c, key, f, v, "https://acme.dev/x", "2026-11-01", "medium", "fact", "manual")
        add("why_now", "2026-06: Acme raised a Series A. 2026-11: Acme hired a Head of Growth.")
        add("github_presence", "GitHub organisation acme: 12,345 stars across its latest repositories, 90 followers; top repository acme-core (9,000 stars).")
        add("headquarters", "Berlin, Germany")
        contacts.add_contact(c, key, "Ann Growth", "Head of Growth", evidence_url="https://acme.dev/team")
    return S.app.test_client()


def test_pages_load_and_the_log_records_what_happened(client):
    assert "Acme" in client.get("/accounts").get_data(as_text=True)
    page = client.get("/a/acme-dev").get_data(as_text=True)
    assert "Why now" in page and "Ann Growth" in page and "2026-11: Acme hired a Head of Growth" in page
    assert page.index("2026-11: Acme hired") < page.index("2026-06: Acme raised")                      # newest event first
    assert client.post("/a/acme-dev/log", data={"status": "contacted"}).status_code == 400             # no token, no write
    tok = re.search(r'name="csrf" value="(\w+)"', page).group(1)
    r = client.post("/a/acme-dev/log", data={"csrf": tok, "status": "contacted", "owner": "Sam", "flag": "in_pipeline", "note": "Sent first email"})
    assert r.status_code == 302
    again = client.get("/a/acme-dev").get_data(as_text=True)
    assert "Status: Contacted" in again and "Already in Reo.Dev&#39;s pipeline" in again or "Already in Reo.Dev's pipeline" in again
    assert '"status": "contacted"' in client.get("/accounts").get_data(as_text=True)
    assert "Acme" in client.get("/export.csv").get_data(as_text=True)


def test_no_message_copy_names_a_competitor_or_the_acquisition():
    M = S.messaging()
    for a in M["angles"]:
        text = json.dumps({"us": a["us"], "eu": a["eu"]})
        assert not re.search(r"common ?room|zoom|acquisition|competitor", text, re.I), a["name"]
    assert not re.search(r"common ?room", json.dumps(M["rules"]), re.I)


def test_events_are_split_and_sorted():
    assert S.events("2025-07: A raised. 2026-11: B launched.") == ["2026-11: B launched", "2025-07: A raised"]


@pytest.mark.parametrize("path", ["/", "/accounts", "/pipeline", "/reference", "/scenarios", "/positioning", "/campaign", "/plan", "/model", "/playbook"])
def test_every_page_loads_without_template_leaks(client, path):
    r = client.get(path, follow_redirects=True)
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and "{{" not in body and "Traceback" not in body and ">None<" not in body


def test_prospect_facing_content_never_names_a_competitor_or_the_acquisition():
    for name in ("assets_copy", "assets_strategy"):
        text = json.dumps({k: v for k, v in S.content(name).items() if k != "self_check"})   # the self-check keys are schema names
        assert text != "{}" and not re.search(r"common ?room|zoom|acquisition|competitor", text, re.I), name


def test_the_model_defaults_and_scenarios_are_present_and_labelled():
    D, P = S.content("model_defaults"), S.content("plan")
    assert D["inputs"] and all(i["kind"] in ("verified", "assumption", "target") for i in D["inputs"])
    assert {s["id"] for s in P["scenarios"]} == {"optimistic", "neutral", "adverse"}


# ---------------------------------------------------------------- the AI layer
import sales_ai


def _csrf(client):
    client.get("/")
    with client.session_transaction() as s:
        return s["csrf"]


SIGN = "\n\n[Sender name]\nReo.Dev"
GOOD = {"subject": "Who installs acme-core", "email": "Hi Ann,\n\nAcme's repository has 12,345 stars. Which companies are behind the installs?" + SIGN, "linkedin_note": "Hi Ann, I follow acme-core.", "followup": "A new release shipped; does your team see who adopts it?"}


def test_a_draft_is_checked_in_code_and_retried_once(monkeypatch):
    calls = []
    bad = dict(GOOD, email="Hi Ann, unlike Common Room we cost $500." + SIGN)
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: (calls.append(1) or (bad if len(calls) == 1 else GOOD)))
    out = sales_ai.draft({"name": "Acme", "domain": "acme.dev", "seg": "x", "region": "Europe", "size": "", "hq": "", "does": "", "why": []}, None, {"name": "A", "us": {}, "eu": {}}, "us")
    assert len(calls) == 2 and out["draft"]["email"] == GOOD["email"] and out["checks"]
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: bad)
    with pytest.raises(ValueError):
        sales_ai.draft({"name": "Acme", "domain": "", "seg": "x", "region": "Europe", "size": "", "hq": "", "does": "", "why": []}, None, {"name": "A", "us": {}, "eu": {}}, "us")


def test_check_draft_rules():
    assert sales_ai.check_draft(GOOD) == []
    assert sales_ai.check_draft(dict(GOOD, email=GOOD["email"].replace("Reo.Dev", "Bye"))) and sales_ai.check_draft(dict(GOOD, subject="Top 10 tips"))
    assert sales_ai.check_draft(dict(GOOD, followup="We saw you visited our pricing page"))


def test_ask_only_returns_real_accounts(monkeypatch):
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"answer": "Two.", "keys": ["acme-dev", "ghost-co"]})
    r = sales_ai.ask("who?", [{"key": "acme-dev", "name": "Acme", "tier": "Priority", "seg": "s", "region": "r", "band": "b", "score": 5, "status": "new", "contact": True, "tags": [], "one": ""}])
    assert r["keys"] == ["acme-dev"]


def test_reply_withholds_a_rule_breaking_answer_and_sets_the_next_step(monkeypatch):
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"intent": "not_now", "summary": "Busy until Q2", "objection": "", "reply": "Fine, our price is low." + SIGN, "next_status": "bogus", "follow_up_days": 400})
    d = sales_ai.reply({"name": "A", "domain": "", "seg": "", "region": "", "size": "", "hq": "", "does": "", "why": []}, "not now", [])
    assert d["reply"] == "" and d["next_status"] == "not_now" and d["follow_up_days"] == 90


def test_api_needs_the_token_and_respects_the_daily_cap(client, monkeypatch):
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"answer": "One.", "keys": ["acme-dev"]})
    assert client.post("/api/ask", json={"q": "who?"}).status_code == 400
    tok = _csrf(client)
    r = client.post("/api/ask", json={"q": "who is new?"}, headers={"X-CSRF": tok})
    assert r.status_code == 200 and r.get_json()["accounts"][0]["name"] == "Acme"
    monkeypatch.setattr(sales_ai, "DAILY_CAP", 1)
    assert client.post("/api/ask", json={"q": "again?"}, headers={"X-CSRF": tok}).status_code == 429


def test_logging_contacted_schedules_a_follow_up_that_shows_on_today(client):
    page = client.get("/a/acme-dev").get_data(as_text=True)
    tok = re.search(r'name="csrf" value="(\w+)"', page).group(1)
    client.post("/a/acme-dev/log", data={"csrf": tok, "status": "contacted", "owner": "Sam", "due": "2020-01-01"})
    assert "Follow up" in client.get("/engage").get_data(as_text=True)                                           # overdue, so it is due today
    client.post("/a/acme-dev/log", data={"csrf": tok, "status": "meeting"})
    assert "Follow up" not in client.get("/").get_data(as_text=True)                                       # a booked meeting clears the follow-up


# ---------------------------------------------------------------- the multichannel play
V = {"name": "Acme", "domain": "acme.dev", "seg": "x", "region": "North America", "size": "", "hq": "", "does": "Acme sells a vector database", "contacts": [{"name": "Ann Growth", "title": "Head of Growth"}],
     "why": [{"label": "Recent event", "text": "2026-11: Acme raised $40M Series B and hired a Head of Growth", "url": ""}, {"label": "Hiring", "text": "DevRel roles: 3", "url": ""}]}
PLAY = {"hooks": [{"fact": "Acme raised $40M Series B and hired a Head of Growth in November", "so_what": "New leader reviews tooling", "format": "Timely congratulation"}],
        "targets": [{"role": "Head of Growth", "name": "Ann Growth", "priority": "second", "why": "owns growth", "channels": ["linkedin", "Email"]}, {"role": "Ghost", "name": "Nobody Real", "priority": "x", "why": "w", "channels": ["call"]}],
        "avoid": [{"who": "Interns", "why": "no budget"}],
        "steps": [{"day": 1, "channel": "Email", "audience": "Ann Growth", "concept": "a teaser of public numbers", "hook": 0}, {"day": 4, "channel": "linkedin", "audience": "Ann Growth", "concept": "a question", "hook": 0},
                  {"day": 9, "channel": "call", "audience": "Ann Growth", "concept": "a short call", "hook": 5}, {"day": 12, "channel": "Time travel", "audience": "x", "concept": "nonsense", "hook": 0}], "watch": "launch week"}


def test_channel_names_are_normalised_and_unknown_ones_dropped():
    assert [sales_ai.canon(x) for x in ("linkedin", "Phone Call", "GitHub issues", "ads", "email", "Time travel")] == ["LinkedIn message", "Phone call", "Community or GitHub", "LinkedIn ads", "Email", ""]


def test_a_play_must_be_specific_and_never_invents_a_person():
    import copy
    p = copy.deepcopy(PLAY)
    assert sales_ai.check_play(p, V, {"Ann Growth"}) == []
    assert [t["name"] for t in p["targets"]] == ["Ann Growth", ""] and p["targets"][0]["priority"] == "lead" and p["targets"][1]["priority"] == "second"
    assert p["steps"][2]["hook"] == 0 and len(p["steps"]) == 3                                           # a bad hook index falls back, an unknown channel is dropped
    q = copy.deepcopy(PLAY)
    q["hooks"][0]["fact"] = "A generic statement about the market"
    assert sales_ai.check_play(q, V, {"Ann Growth"})                                                      # a hook that is not a fact from the record is refused
    r = copy.deepcopy(PLAY)
    r["hooks"][0]["fact"] += " unlike Common Room"
    assert sales_ai.check_play(r, V, {"Ann Growth"})


def test_expected_conversion_comes_from_the_benchmark_table_not_the_model():
    import copy
    p = copy.deepcopy(PLAY)
    sales_ai.check_play(p, V, {"Ann Growth"})
    e = sales_ai.expected(p)
    one = e["channels"]["Email"]["meeting"]
    assert one == [0.001, 0.01, 0.024] and e["channels"]["LinkedIn message"]["meeting"][1] == 0.025 and e["channels"]["LinkedIn ads"]["meeting"] is None
    lo, base, hi = e["combined"]
    assert 0 < lo < base < hi < 0.1                                                                       # three people-touches stay a small, honest number
    assert sales_ai.violates("They raised $40M", "raised $40M") is False and sales_ai.violates("they raised $99M", "raised $40M") is True


def test_play_and_asset_endpoints_work_and_assets_are_checked(client, monkeypatch):
    import copy
    ok = copy.deepcopy(PLAY)
    ok["hooks"][0]["fact"] = "Acme hired a Head of Growth in 2026-11"
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: copy.deepcopy(ok))
    tok = _csrf(client)
    r = client.post("/api/play", json={"key": "acme-dev"}, headers={"X-CSRF": tok})
    assert r.status_code == 200 and r.get_json()["play"]["expected"]["combined"]
    assert client.post("/api/play", json={"key": "acme-dev"}, headers={"X-CSRF": tok}).get_json()["cached"] is True
    play = r.get_json()["play"]
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"subject": "A quick question", "hook": "Acme hired a Head of Growth in 2026-11.", "value": "We can run a sample on your own data.", "ask": "Want it?"})
    a = client.post("/api/asset", json={"key": "acme-dev", "channel": "Email", "hooks": play["hooks"], "step": play["steps"][0]}, headers={"X-CSRF": tok})
    body = a.get_json()["asset"]["body"]
    assert a.status_code == 200 and a.get_json()["asset"]["subject"] == "A quick question" and body.startswith("Hi Ann,") and body.endswith("[Sender name]\nReo.Dev")
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"subject": "Quick one", "hook": "Hi", "value": "Our price beats Common Room.", "ask": "Ok?"})
    assert client.post("/api/asset", json={"key": "acme-dev", "channel": "Email", "hooks": play["hooks"], "step": play["steps"][0]}, headers={"X-CSRF": tok}).status_code == 502


# ---------------------------------------------------------------- growth: landing, tests, referrals, customers, deals
import sales_growth as G


def _form_token(client, path="/sample"):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" value="(\w+)"', page).group(1)


def test_landing_counts_one_view_per_visitor_and_a_submission_becomes_a_scored_matched_lead(client):
    tok = _form_token(client)
    client.get("/sample")                                                                                   # a reload by the same visitor is not a second view
    with db.connect() as c:
        assert c.rows("SELECT count(*) AS n FROM sales_events WHERE kind = 'view'")[0]["n"] == 1
    r = client.post("/sample", data={"csrf": tok, "email": "ann@acme.dev", "name": "Ann Growth", "role": "Growth or demand generation", "repo": "github.com/acme/core"})
    assert r.status_code == 302 and "thanks" in r.headers["Location"]
    with db.connect() as c:
        lead = c.rows("SELECT * FROM sales_leads")[0]
        assert lead["account_key"] == "acme-dev" and lead["score"] >= 85 and lead["variant"] in ("A", "B")
        assert c.rows("SELECT count(*) AS n FROM sales_events WHERE kind = 'lead'")[0]["n"] == 1
    assert "Ann Growth" in client.get("/leads").get_data(as_text=True)
    bad = client.post("/sample", data={"csrf": tok, "email": "not-an-email"})
    assert bad.status_code == 200 and "work email" in bad.get_data(as_text=True)
    bot = client.post("/sample", data={"csrf": tok, "email": "bot@x.io", "website": "spam"})
    with db.connect() as c:
        assert c.rows("SELECT count(*) AS n FROM sales_leads")[0]["n"] == 1                               # the honeypot saved nothing


def test_europe_needs_consent_and_the_page_is_public_even_with_a_password(client, monkeypatch):
    tok = _form_token(client, "/sample?region=eu")
    r = client.post("/sample?region=eu", data={"csrf": tok, "email": "x@acme.dev", "region": "eu"})
    assert "tick the box" in r.get_data(as_text=True)
    monkeypatch.setattr(S, "PASSWORD", "secret")
    assert client.get("/sample").status_code == 200 and client.get("/refer").status_code == 200 and client.get("/accounts").status_code == 302


def test_the_ab_test_math_only_calls_a_winner_with_enough_data(client):
    assert G.ztest(0, 0, 1, 1) is None and G.ztest(50, 1000, 50, 1000) == pytest.approx(1.0)
    assert G.ztest(40, 1000, 80, 1000) < 0.01
    tok = _csrf(client)
    client.post("/lab/simulate", data={"csrf": tok})
    with db.connect() as c:
        live, sim = G.variant_stats(c), G.variant_stats(c, True)
    assert all(v["views"] == 0 for v in live) and all(v["views"] == 150 for v in sim)                     # demo traffic never mixes with real traffic
    assert sim[0]["call"] == "Control" and sim[1]["call"] in ("Winner", "Loser", "No clear difference")
    client.post("/lab/clear-sim", data={"csrf": tok})
    with db.connect() as c:
        assert G.variant_stats(c, True)[0]["views"] == 0


def test_creative_variants_are_scored_and_unsafe_ones_dropped(monkeypatch):
    good = {"headline": "See which companies use your open-source project", "body": "A sample from public GitHub and package activity for developer relations and growth teams.", "cta": "Get my sample", "idea": "Teaser insight"}
    bad = {"headline": "Better than Common Room", "body": "Cheaper too, only $99", "cta": "Click here", "idea": "x"}
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"variants": [bad, good]})
    out = sales_ai.variants("hero", "AI")
    assert len(out) == 1 and out[0]["rubric"]["score"] >= 70 and out[0]["rubric"]["parts"]["Safe claims"] == 10
    assert sales_ai.rubric(bad)["parts"]["Safe claims"] == 0 and sales_ai.rubric(bad)["score"] < out[0]["rubric"]["score"]


def test_referral_links_attribute_leads_to_the_referrer(client):
    tok = _csrf(client)
    client.post("/referrals/new", data={"csrf": tok, "name": "Sam Investor", "org": "Fund", "kind": "investor"})
    with db.connect() as c:
        code = c.rows("SELECT code FROM sales_referrers")[0]["code"]
    assert client.get(f"/r/{code}").status_code == 302
    t2 = _form_token(client)
    client.post("/sample", data={"csrf": t2, "email": "lee@other.io", "name": "Lee"})
    r = client.post("/refer", data={"csrf": _form_token(client, "/refer"), "you": "Sam", "company": "Other Co", "code": code})
    assert "Thank you" in r.get_data(as_text=True)
    page = client.get("/referrals").get_data(as_text=True)
    assert "Sam Investor" in page and re.search(r"<td>2</td>", page)                                      # both leads carry his code


def test_customers_move_the_account_to_won_and_health_follows_the_checklist(client):
    tok = _csrf(client)
    old = (G.date.today() - G.timedelta(days=20)).isoformat()
    client.post("/customers/add", data={"csrf": tok, "key": "acme-dev", "started": old, "acv": "30000"})
    assert 'class="pill g">On track' not in client.get("/customers").get_data(as_text=True)                  # data and signals milestones are overdue
    page = client.get("/customers").get_data(as_text=True)
    assert "At risk" in page or "Watch" in page
    assert '"status": "won"' in client.get("/accounts").get_data(as_text=True)
    for k in ("data", "signals", "team"):
        client.post(f"/customers/acme-dev/toggle/{k}", data={"csrf": tok})
    assert "On track" in client.get("/customers").get_data(as_text=True)


def test_the_deal_desk_and_new_pages_load(client):
    for p in ("/deals", "/lab", "/leads", "/customers", "/referrals", "/refer", "/sample", "/sample/thanks"):
        r = client.get(p)
        assert r.status_code == 200 and "{{" not in r.get_data(as_text=True)



# ---------------------------------------------------------------- Scout: company intelligence and stored toolkits
import company_intel
import sales_toolkit

HOME = "# Acme\nAcme sells a vector database for AI teams building retrieval apps. " * 12
ABOUT = "# About\nAnn Growth, Head of Growth. We started Acme in 2022 to make search simple. " * 8
FEED = """<?xml version="1.0"?><rss><channel><item><title>Acme 2.0 ships hybrid search</title><link>https://acme.dev/blog/2</link><pubDate>Mon, 23 Nov 2026</pubDate></item><item><title>Why we built Acme</title><link>https://acme.dev/blog/1</link></item></channel></rss>"""


def test_a_feed_is_parsed_and_only_verified_people_and_posts_are_kept(monkeypatch):
    items = company_intel.parse_feed(FEED)
    assert [i["title"] for i in items] == ["Acme 2.0 ships hybrid search", "Why we built Acme"] and items[0]["date"].startswith("Mon, 23 Nov")
    monkeypatch.setattr(company_intel.own_scraper, "fetch_doc", lambda url: ({"markdown": HOME, "raw_html": ""} if url.rstrip("/").endswith("acme.dev") else {"markdown": ABOUT, "raw_html": ""} if url.endswith("/about") else (_ for _ in ()).throw(RuntimeError("404"))))
    monkeypatch.setattr(company_intel.own_scraper, "fetch_text", lambda url: FEED if url.endswith("/blog/rss.xml") else (_ for _ in ()).throw(RuntimeError("404")))
    monkeypatch.setattr(company_intel.sales_ai, "_gen", lambda *a, **k: {"positioning": "A vector database", "themes": ["Search"], "recent": [{"title": "Invented launch", "date": "", "url": ""}],
                                                                       "people": [{"name": "Ann Growth", "title": "Head of Growth", "quote": "Ann Growth, Head of Growth"}, {"name": "Zed Ghost", "title": "CEO", "quote": "Zed Ghost is CEO"}], "customers": [], "stack": []})
    r = company_intel.scan("acme.dev", "Acme")
    assert [p["name"] for p in r["people"]] == ["Ann Growth"]                                               # a name that is not on the about page is dropped
    assert [x["title"] for x in r["recent"]] == ["Acme 2.0 ships hybrid search", "Why we built Acme"]       # an invented post is dropped, feed posts are kept
    assert r["scraped_at"] and r["sources"]


def test_a_toolkit_is_built_stored_and_served_with_its_intelligence(client, monkeypatch):
    import copy
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: copy.deepcopy({"hooks": [{"fact": "Acme hired a Head of Growth in 2026-11", "so_what": "x", "format": "Hiring trigger"}], "targets": [{"role": "Head of Growth", "name": "Ann Growth", "priority": "lead", "why": "w", "channels": ["Email", "LinkedIn message", "Phone call"]}],
                                                                       "avoid": [], "steps": [{"day": 1, "channel": "Email", "audience": "Ann Growth", "concept": "teaser", "hook": 0}, {"day": 4, "channel": "LinkedIn message", "audience": "Ann Growth", "concept": "q", "hook": 0},
                                                                                              {"day": 8, "channel": "Phone call", "audience": "Ann Growth", "concept": "call", "hook": 0}], "watch": "launch",
                                                                       "subject": "A quick question", "hook": "Acme hired a Head of Growth in 2026-11.", "value": "A sample on your data.", "ask": "Want it?", "connect_note": "Hi Ann", "opener": "Hi", "reason": "r", "question": "q?", "voicemail": "v"}))
    vs, _ = S.load()
    v = next(x for x in vs if x["key"] == "acme-dev")
    t = sales_toolkit.build(v, {"positioning": "A vector database", "recent": [{"title": "Acme 2.0", "date": "2026-11", "url": ""}], "scraped_at": "2026-12-01"})
    assert len(t["assets"]) == 3 and all("asset" in a for a in t["assets"]) and t["assets"][0]["asset"]["body"].startswith("Hi Ann,")
    with db.connect() as c:
        sales_toolkit.save_intel(c, "acme-dev", {"positioning": "A vector database", "scraped_at": "2026-12-01", "sources": ["https://acme.dev/"]})
        sales_toolkit.save_toolkit(c, "acme-dev", t)
    d = client.get("/api/toolkit/acme-dev").get_json()
    assert d["intel"]["positioning"] == "A vector database" and d["toolkit"]["play"]["steps"][0]["channel"] == "Email"
    assert client.get("/api/toolkit/ghost").status_code == 404 and sales_toolkit.stale("2020-01-01") and not sales_toolkit.stale(t["built_at"])


def test_scout_answers_from_the_record_and_the_anatomy_page_loads(client, monkeypatch):
    monkeypatch.setattr(sales_ai, "_gen", lambda *a, **k: {"answer": "Acme just hired a Head of Growth.", "next_step": "Write to Ann."})
    tok = _csrf(client)
    r = client.post("/api/scout", json={"key": "acme-dev", "q": "Who should I write to?"}, headers={"X-CSRF": tok})
    assert r.status_code == 200 and "Head of Growth" in r.get_json()["scout"]["answer"]
    page = client.get("/anatomy").get_data(as_text=True)
    assert all(w in page for w in ("Hook", "Value", "Ask", "Email", "LinkedIn ad", "Warm introduction")) and "{{" not in page


def test_the_deployed_app_imports_nothing_the_deploy_leaves_out():
    """The Vercel deploy excludes scrapers/, steps/, data/ and tests/: the sales site must start without them."""
    import subprocess, sys
    code = "import sys; import sales_app; bad = [m for m in sys.modules if m.split('.')[0] in ('scrapers', 'steps', 'company_intel', 'discover', 'pipeline')]; print(bad); sys.exit(1 if bad else 0)"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_journey_page_renders_and_the_deal_record_drives_the_forecast(client):
    for path in ("/", "/market", "/accounts", "/mapping", "/champions", "/campaigns", "/engage", "/toolkits", "/qualification", "/evaluation", "/negotiation", "/closing"):
        r = client.get(path)
        assert r.status_code == 200 and "{{" not in r.get_data(as_text=True), path
    tok = _csrf(client)
    h = {"X-CSRF": tok}
    assert client.post("/api/deal/acme-dev", json={"section": "qual", "data": {"budget": "yes", "authority": "yes", "need": "yes", "timeline": "no"}}).status_code == 400   # no CSRF header
    assert client.post("/api/deal/acme-dev", json={"section": "qual", "data": {"budget": "yes", "authority": "yes", "need": "yes", "timeline": "bogus"}}, headers=h).status_code == 200
    assert client.post("/api/deal/acme-dev", json={"section": "nope", "data": {}}, headers=h).status_code == 400
    assert client.post("/api/deal/acme-dev", json={"section": "close", "data": {"acv": 10000, "prob": 50}}, headers=h).status_code == 200
    assert client.post("/api/deal/acme-dev", json={"stage": "negotiating"}, headers=h).status_code == 200
    d = client.get("/api/deal/acme-dev").get_json()
    assert d["stage"] == "negotiating" and d["deal"]["qual"]["timeline"] == "unknown" and d["deal"]["close"]["acv"] == 10000
    page = client.get("/closing").get_data(as_text=True)
    assert "5,000" in page                                                                    # 10,000 x 50%
    assert client.get("/qualification").status_code == 200


def test_tracxn_facts_move_the_score():
    import sales_journey as J
    base = {"f": {"icp": 50, "value": 50, "propensity": 50, "feasibility": 50, "assumed": ["value"]}, "acv": 30000, "band": "x"}
    up = dict(base, tx={"employees": "1,200", "recent": True, "exited": False}); J.adjust_for_tracxn(up)
    assert up["f"]["propensity"] == 65 and up["acv"] == 60000 and "value" not in up["f"]["assumed"]
    down = dict(base, tx={"employees": "", "recent": False, "exited": True}); J.adjust_for_tracxn(down)
    assert down["f"]["propensity"] == 20 and down["acv"] == 30000


def test_outreach_kits_render_and_only_accounts_with_evidence_quote_figures(client):
    import sales_kit
    assert client.get("/kits").status_code == 200
    page = client.get("/kit/acme-dev").get_data(as_text=True)
    assert "Step 4" in page and "not produced yet" in page and "2.02M" not in page and "{{" not in page
    assert client.get("/kit/nobody").status_code == 404
    v = {"name": "Acme", "contacts": [{"name": "Ann Lee", "title": "CEO"}, {"name": "Bo Ray", "title": "Head of Growth"}], "cr": {"users": [{"name": "Cy Ng", "title": "RevOps lead"}]}}
    to, cc = sales_kit.recipient(v)
    assert to["name"] == "Bo Ray" and cc["name"] == "Cy Ng"
