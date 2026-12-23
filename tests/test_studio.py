import json, re, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio"))
OUT = ROOT / "studio" / "out" / "studio.json"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_STATE_DB", str(tmp_path / "s.db"))
    monkeypatch.setenv("STUDIO_DATABASE_URL", "")  # tests must never touch the hosted database, even if .env.local has one
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "")
    import importlib, gtm_studio as studio
    importlib.reload(studio)
    studio.PASSWORD = "pw"
    c = studio.app.test_client()
    return c, studio


def login(c):
    c.post("/login", data={"password": "pw"})
    page = c.get("/overview").get_data(as_text=True)
    return page


def csrf(c):
    with c.session_transaction() as s:
        return s["csrf"]


def data():
    return json.load(open(OUT, encoding="utf-8"))


def test_universe_reconciled():
    d = data()
    assert d["counts"] == {"received": 219, "organisations": 213}
    assert len({a["domain"] for a in d["accounts"]}) == 213
    assert [sum(a["tier"] == t for a in d["accounts"]) for t in (1, 2, 3)][0] == 20


def test_scoring_bounds_and_unknown_not_zero():
    for a in data()["accounts"]:
        assert 0 <= a["score"] <= 100
        assert round(sum(v["score"] for v in a["dims"].values()), 1) == a["score"] or a["reo_detected"]
        for v in a["dims"].values():
            if not v["evidenced"]:
                assert v["score"] > 0  # unknown gets a neutral prior, never zero


def test_every_angle_is_grounded_and_every_account_has_action():
    for a in data()["accounts"]:
        assert a["next_action"]
        for x in a["angles"]:
            assert any(x["evidence"]), a["domain"]
            assert x["message"] and (a["name"].split()[0] in x["message"] or x["key"] == "champion_route")


def test_curated_angles_complete_and_lead():
    cur = json.load(open(ROOT / "studio" / "curated_angles.json", encoding="utf-8"))
    by = {a["domain"]: a for a in data()["accounts"]}
    for dom, items in ((k, v) for k, v in cur.items() if not k.startswith("_")):
        assert len(items) >= 2 and by[dom]["angles"][0]["curated"]
        for x in items:
            for f in ("key", "title", "persona", "evidence", "why", "message", "cta", "objection", "risk", "validation", "confidence"):
                assert x.get(f), (dom, f)
            assert any(x["evidence"])


def test_auth_required_and_pages_render(client):
    c, _ = client
    assert c.get("/overview").status_code == 302
    login(c)
    d = data()
    top = d["accounts"][0]["domain"]
    for p in ("/overview", "/accounts", "/accounts?tier=1&gap=1", "/signals", "/messaging", "/messaging?key=oss_identity", "/channels", "/playbooks", "/methodology", "/findings",
              f"/accounts/{top}", f"/playbooks/{top}", f"/playbooks/{top}.md"):
        assert c.get(p).status_code == 200, p
    assert c.get("/accounts/nope.example").status_code == 404


def test_csrf_enforced(client):
    c, _ = client
    login(c)
    assert c.post("/accounts/vercel.com/task", data={"text": "x"}).status_code == 400


def test_cannot_record_sent_before_approval(client):
    c, studio = client
    login(c)
    a = next(a for a in data()["accounts"] if a["angles"] and not a["reo_detected"])
    aid, tok = a["angles"][0]["id"], csrf(c)
    r = c.post(f"/accounts/{a['domain']}/event", data={"csrf": tok, "kind": "sent", "angle": aid})
    assert r.status_code == 400
    c.post(f"/accounts/{a['domain']}/angle", data={"csrf": tok, "angle": aid, "act": "approve", "text": "edited"})
    assert c.post(f"/accounts/{a['domain']}/event", data={"csrf": tok, "kind": "sent", "angle": aid, "channel": "LinkedIn"}).status_code == 302
    assert "Engaged" in c.get(f"/accounts/{a['domain']}").get_data(as_text=True)


def test_disabled_without_password(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_STATE_DB", str(tmp_path / "s.db"))
    import importlib, gtm_studio as studio
    importlib.reload(studio)
    studio.PASSWORD = ""
    assert studio.app.test_client().get("/overview").status_code == 503


# ---- AI guardrails (the model is always mocked: no network, no spend) ----
def _angle():
    a = next(x for x in data()["accounts"] if x["angles"] and x["angles"][0].get("curated"))
    return a, a["angles"][0]


def test_check_text_rules():
    import ai
    a, x = _angle()
    src = ai.sources(x, a)
    nm = a["name"].split()[0]
    good = f"{nm} has an open source package that is widely used. Which of those companies run it in production? I can send you a free list."
    assert ai.check_text(good, src, a["name"], 10, 95) == []
    assert any("numbers" in p for p in ai.check_text(good + " It has 9,999,999 downloads.", src, a["name"], 10, 120))
    assert any("names" in p for p in ai.check_text(good + " Competitors like Zorblax agree.", src, a["name"], 10, 120))
    assert any("banned" in p for p in ai.check_text(good + " We guarantee results.", src, a["name"], 10, 120))
    assert any("link" in p for p in ai.check_text(good + " See https://x.com", src, a["name"], 10, 120))
    assert any("banned" in p for p in ai.check_text(good + " Your team is unhappy with it.", src, a["name"], 10, 120))
    assert any("company" in p for p in ai.check_text("Which of those companies run it in production? I can send you a free list of ten.", src, a["name"], 5, 95))


@pytest.fixture()
def aic(client, monkeypatch):
    c, studio = client
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    login(c)
    return c, studio


def _post(c, a, kind, **kw):
    return c.post(f"/accounts/{a['domain']}/ai/{kind}", data=dict(csrf=csrf(c), **kw))


def test_ai_rewrite_accepts_clean_and_discards_dirty(aic, monkeypatch):
    c, studio = aic
    a, x = _angle()
    nm = a["name"].split()[0]
    clean = (f"{nm} has an open source package that is widely used. Which companies behind that usage already run it in production, and which look ready for the hosted product? "
             "I can send you a free list of ten of them, built from public signals only, and you keep it either way.")
    calls = []
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: calls.append(1) or clean)
    j = _post(c, a, "rewrite", angle=x["id"], mode="tighter").get_json()
    assert j["ok"] and j["text"] == clean and len(calls) == 1
    calls.clear()
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: calls.append(1) or f"{nm} will triple your pipeline, guaranteed, says Zorblax Corp 400%.")
    j = _post(c, a, "rewrite", angle=x["id"], mode="tighter").get_json()
    assert not j["ok"] and "unchanged" in j["error"] and len(calls) == 2  # one retry, then discarded


def test_ai_triage_and_pressure_test_overrides(aic, monkeypatch):
    c, studio = aic
    a, x = _angle()
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: '{"intent":"interested","objection":"","next_step":"Book a call","confidence":"high"}')
    j = _post(c, a, "triage", reply="Please unsubscribe me, thanks. jane@corp.com").get_json()
    assert j["intent"] == "unsubscribe" and "Stop" in j["next_step"]
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: '{"intent":"launch missiles","next_step":"x","confidence":"zzz"}')
    j = _post(c, a, "triage", reply="Interesting, tell me more").get_json()
    assert j["intent"] == "other" and j["confidence"] == "low"
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: json.dumps(dict(claims=[dict(claim="c", support="unsupported", note="n")], objections=[], verdict="ready_for_review", fix="f")))
    assert _post(c, a, "test", angle=x["id"]).get_json()["verdict"] == "edit_first"
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: "not json")
    assert _post(c, a, "test", angle=x["id"]).get_json()["ok"] is False
    assert "[email]" in studio.ai.redact("write to jane@corp.com or +1 415 555 0100 https://x.io")


def test_ai_rate_limit_csrf_and_switch(aic, monkeypatch):
    c, studio = aic
    a, x = _angle()
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: '{"intent":"other","next_step":"n","confidence":"low"}')
    assert [_post(c, a, "triage", reply="hello there").status_code for _ in range(7)] == [200] * 6 + [429]
    assert c.post(f"/accounts/{a['domain']}/ai/triage", data=dict(reply="hello there")).status_code == 400  # no CSRF token
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert _post(c, a, "triage", reply="hello there").status_code == 503


def test_login_lockout(client):
    c, _ = client
    codes = [c.post("/login", data={"password": "wrong"}).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429
    assert c.post("/login", data={"password": "pw"}).status_code == 429  # even the right password waits out the lockout


# ---- live signals (network always mocked) ----
def _sig(kind, skey, fact, base=0):
    return dict(domain="livekit.io", kind=kind, skey=skey, fact=fact, url="https://x.test", source="test", event_at="", baseline=base)


def test_live_store_baselines_dedupes_and_surfaces_new(client):
    c, studio = client
    login(c)
    a = next(x for x in data()["accounts"] if x["domain"] == "livekit.io")
    with studio.app.app_context():
        db = studio.db(); live = studio.live
        n1 = live.store(db, a, [_sig("Hiring (DevRel)", "job:old role", "Open DevRel role: Old"), _sig("Community mention", "hn:1", "Post one (9 points)")], {})
        assert n1 == 1  # the existing job is a baseline, the Hacker News post is new
        assert live.store(db, a, [_sig("Hiring (DevRel)", "job:old role", "Open DevRel role: Old"), _sig("Community mention", "hn:1", "Post one (9 points)")], {}) == 0
        assert live.store(db, a, [_sig("Hiring (DevRel)", "job:new role", "Open DevRel role: New")], {}) == 1  # appears after the baseline run
        assert {r["skey"] for r in live.recent(db, only_relevant=False)} == {"hn:1", "job:new role"}
        assert {r["skey"] for r in live.recent(db)} == {"job:new role"}  # a bare community mention is not commercially relevant and stays out of the default feed
        # a 10% jump in downloads against the last reading becomes an Adoption signal; a 1% wobble does not
        assert live.store(db, a, [], {"pypi:livekit": (1_100_000.0, 1_000_000.0)}) == 1
        assert live.store(db, a, [], {"pypi:livekit": (1_110_000.0, 0.0)}) == 0


def test_cron_needs_secret(client, monkeypatch):
    c, studio = client
    monkeypatch.setattr(studio.live, "collect", lambda a, deep=False, sweep=False: ([], {}))
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert c.get("/cron/refresh").status_code == 404
    assert c.get("/cron/refresh", headers={"Authorization": "Bearer wrong"}).status_code == 404
    r = c.get("/cron/refresh", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and r.get_json()["refreshed"] > 0
    monkeypatch.delenv("CRON_SECRET")
    assert c.get("/cron/refresh", headers={"Authorization": "Bearer "}).status_code == 404


def test_timely_note_uses_stored_signal_only(aic, monkeypatch):
    c, studio = aic
    a, x = _angle()
    with studio.app.app_context():
        studio.live.store(studio.db(), a, [dict(domain=a["domain"], kind="Hiring (DevRel)", skey="job:z", fact="Open DevRel or community role: Staff Developer Advocate",
                                                url="https://x.test", source="Ashby job board", event_at="", baseline=0)], {})
        sid = studio.live.recent(studio.db())[0]["id"] if studio.live.recent(studio.db()) else None
    # first store is the account's first refresh, so the job was a baseline: add a second one that counts
    with studio.app.app_context():
        studio.live.store(studio.db(), a, [dict(domain=a["domain"], kind="Hiring (DevRel)", skey="job:y", fact="Open DevRel or community role: Senior Developer Advocate",
                                                url="https://x.test", source="Ashby job board", event_at="", baseline=0)], {})
        sid = studio.live.recent(studio.db())[0]["id"]
    nm = a["name"].split()[0]
    good = (f"{nm} is hiring a Senior Developer Advocate for community work, which usually means someone will soon be asked to show what that community is worth. "
            "Its open source package passes 1.8M installs a week, and the open source server is free to self-host. I can send you a free list of ten Cloud-ready companies behind that usage, built from public signals, and you keep it either way.")
    monkeypatch.setattr(studio.ai, "chat", lambda *a_, **k: good)
    j = _post(c, a, "timely", angle=x["id"], signal=str(sid)).get_json()
    assert j["ok"] and j["angle"] == x["id"]
    assert _post(c, a, "timely", angle=x["id"], signal="999999").status_code == 400  # unknown signal: refused, nothing sent to the AI
    assert _post(c, a, "timely", angle=x["id"], signal="1; DROP").status_code == 400


def test_news_same_name_guard():
    from studio import live
    k = {"domain": "kestra.io", "name": "Kestra", "summary": "Kestra is an open-source orchestration platform for infrastructure"}
    assert not live.about(k, "Kestra Impact - Kestra Medical Technologies defibrillator")
    assert live.about(k, "Kestra raises funding for workflow orchestration")
    assert live.BLOCK.search("Account Executive at LiveKit") and not live.BLOCK.search("LiveKit launches Cloud at scale")


def test_assistant_grounded_and_guarded(aic, monkeypatch):
    c, studio = aic
    a, _ = _angle()
    def post(q, **kw):
        return c.post("/assistant", data=dict(csrf=csrf(c), q=q, domain=a["domain"], **kw))
    monkeypatch.setattr(studio.ai, "chat", lambda *x, **k: f"Start with {a['name']}: lead with its best angle and confirm the Common Room status first.")
    j = post("What should I do first?").get_json()
    assert j["ok"] and any(x["domain"] == a["domain"] for x in j["accounts"])
    monkeypatch.setattr(studio.ai, "chat", lambda *x, **k: f"{a['name']} has 9,876,543 weekly installs, see https://x.test")
    assert not post("How big is it?").get_json()["ok"]  # invented figure and a link: discarded after one retry
    assert post("hi").status_code == 400
    assert c.get("/search?q=" + a["name"][:3]).get_json()


def test_reddit_source(monkeypatch):
    from studio import live
    import time
    now = time.time()
    posts = [dict(id="a1", title="Need SSO on free tier", score=2, num_comments=2, permalink="/r/kestra_io/comments/a1/x/", created_utc=now - 86400, selftext="hi"),
             dict(id="old", title="Ancient", score=9, num_comments=1, permalink="/r/kestra_io/comments/old/x/", created_utc=now - 90 * 86400, selftext="hi")]
    monkeypatch.setattr(live, "_get", lambda *a, **k: {"data": posts})
    sigs, _ = live.fetch_reddit({"domain": "kestra.io", "community": {"Reddit": "https://www.reddit.com/r/kestra_io"}})
    assert [x["skey"] for x in sigs] == ["rd:a1"] and "r/kestra_io" in sigs[0]["fact"]
    assert live.fetch_reddit({"domain": "x.io", "community": {}}) == ([], {})


def test_reddit_scan_matches_names_and_skips_generic(monkeypatch):
    from studio import live
    import time
    now = time.time()
    posts = [dict(id="p1", title="How's Kestra as an orchestrator?", subreddit="x", score=5, num_comments=3, permalink="/r/x/comments/p1/a/", created_utc=now - 3600, selftext="q"),
             dict(id="p2", title="Circle of friends", subreddit="x", score=1, num_comments=0, permalink="/r/x/comments/p2/a/", created_utc=now - 3600, selftext="q"),
             dict(id="p3", title="Kestra old news", subreddit="x", score=1, num_comments=0, permalink="/r/x/comments/p3/a/", created_utc=now - 90 * 86400, selftext="q")]
    monkeypatch.setattr(live, "_bulk", lambda sub: (posts, 200) if sub != "devops" else ([], 429)); monkeypatch.setattr(live.time, "sleep", lambda *_: None)
    found, checked = live.reddit_scan([{"domain": "kestra.io", "name": "Kestra"}, {"domain": "circle.so", "name": "Circle"}], subs=("a", "devops", "b"))
    assert list(found) == ["kestra.io"] and [x["skey"] for x in found["kestra.io"]] == ["rd:p1"] and checked == 1  # stopped at the 429


def test_cron_reddit_passes_guard_and_firecrawl_does_not_use_ai_quota(aic, monkeypatch):
    c, studio = aic
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    monkeypatch.setattr(studio.live, "reddit_scan", lambda accts: ({}, 0))
    assert c.get("/cron/reddit", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.get("/cron/reddit", headers={"Authorization": "Bearer wrong"}).status_code in (302, 404)
    a, _ = _angle()
    with studio.app.app_context():
        for _ in range(8):
            studio.db().execute("INSERT INTO studio_ai_log(at,kind,domain) VALUES(?,?,?)", (studio.now(), "firecrawl", a["domain"]))
        studio.db().commit()
    monkeypatch.setattr(studio.ai, "chat", lambda *x, **k: f"Start with {a['name']} and confirm the Common Room status first.")
    assert c.post("/assistant", data=dict(csrf=csrf(c), q="What first?", domain=a["domain"])).get_json()["ok"]


def test_generic_names_and_invented_names_are_rejected(aic, monkeypatch):
    from studio import live, ai
    assert live.fetch_hn({"name": "Imply", "domain": "imply.io"}) == ([], {})
    facts = "Kestra (kestra.io): Tier 1, score 75/100. Next action: Engage via the angle."
    assert ai.check_answer("Start with Kestra and engage via the angle.", facts) == []
    assert any("names" in p for p in ai.check_answer("Start with Kestra, then call Zorblax Dynamics about it.", facts))


def test_overview_cards_link_to_matching_filters(client):
    c, _ = client
    login(c)
    A = data()["accounts"]
    assert len(c.get("/accounts?tier=1").data) and b"has a recommended angle" in c.get("/accounts?angle=1").data
    n_gap = sum(a["evidence_gap"] for a in A)
    assert c.get("/accounts?gap=1").data.count(b'tag warn">') >= min(n_gap, 1)
    assert b"score 70 to 79" in c.get("/accounts?min=70&max=80").data and c.get("/accounts?cr=script_detected").status_code == 200
    html = c.get("/overview").data
    for href in (b"/accounts?tier=1", b"/accounts?angle=1", b"/accounts?gap=1", b"/accounts?cr=script_detected", b"/accounts?acted=1", b"/accounts?min=0&amp;max=10"):
        assert href in html, href
    j = c.get("/live/pulse").get_json()
    assert set(j) == {"last", "new24", "feed"}


def test_public_mode_needs_no_login_but_keeps_csrf(client, monkeypatch):
    c, studio = client
    monkeypatch.setattr(studio, "PUBLIC", True)
    assert c.get("/overview").status_code == 200 and c.get("/login").status_code == 302
    assert b"Sign out" not in c.get("/overview").data
    assert c.post("/signals/reddit", data={"csrf": "wrong"}).status_code == 400  # writes still need the page's own token


# ---------------- final sprint: recommendation service, content workflow, evidence rules
def _tok(c):
    return csrf(c)


def test_cr_classes_add_up_and_never_overclaim(client):
    import reco
    A = data()["accounts"]
    from collections import Counter
    n = Counter(reco.cr_class(a)[0] for a in A)
    assert sum(n.values()) == len(A) == 213 and data()["counts"]["received"] == 219
    assert set(n) <= set(reco.CR_CLASSES)
    assert n["current_supported"] <= 2  # only dated, documented current customers; a script alone never qualifies
    assert all(reco.cr_class(a)[0] != "current_supported" for a in A if a["cr_status"] == "script_detected" and a["domain"] not in reco.CRX)


def test_weights_and_eligibility_rules(client):
    import reco
    assert sum(reco.W.values()) == 100 and list(reco.W.values()) == [25, 20, 15, 15, 15, 10]
    A = {a["domain"]: a for a in data()["accounts"]}
    for a in A.values():
        r = reco.recommend(a)
        if a["reo_detected"]:
            assert r["best"] is None  # never prospect an existing Reo account
        for x in ([r["best"]] if r["best"] else []) + r["alternatives"]:
            assert 0 <= x["score"] <= 100 and x["missing"] and x["confidence"] in ("low", "medium", "high")
        for x in r["ineligible"]:
            assert x["why_not"]
        if r["best"] and r["best"]["angle"] == "parallel_pilot":
            assert (a["headcount"] or 0) <= 1000 and reco.cr_class(a)[0] != "insufficient"


def test_priority_order_follows_active_need_and_keeps_scores_separate(client):
    c, studio = client
    login(c)
    with studio.app.test_request_context():
        studio.session["ok"] = True
        rk = studio.ranked()
    needs = [len(r["need"]) for r in rk]
    assert needs == sorted(needs, reverse=True)  # active need leads
    assert all(r["warm"]["confirmed"] is False for r in rk)  # no warm connection is ever asserted
    assert {"score", "confidence"} <= set(rk[0]["a"]) and rk[0]["ready"] in ("Ready to draft", "Needs contact research", "Needs evidence", "Hold")


def test_objections_cite_the_deck_and_say_original_links_are_missing(client):
    import reco
    assert "Original review URLs not available" in reco.K["deck"]
    assert all(o["tool"] and o["role"] and o["proof_needed"] for o in reco.K["objections"])
    assert any("not Common Room" in o["tool"] for o in reco.K["objections"])  # the adjacent-tool review is labelled, not passed off as Common Room


def test_messaging_account_first_and_angle_first(client):
    c, studio = client
    login(c)
    a = next(x for x in data()["accounts"] if x["name"] == "Pulumi")
    h = c.get(f"/messaging?view=account&account={a['domain']}").get_data(as_text=True)
    assert "Recommended:" in h and "Activate this angle" in h and "Why other angles" in h
    h2 = c.get("/messaging?view=angle&angle=oss_revenue").get_data(as_text=True)
    assert "accounts that fit" in h2 and "Strong fit" in h2 + "Plausible"


def test_activate_creates_drafts_persists_review_state_and_exports(client):
    c, studio = client
    login(c)
    a = next(x for x in data()["accounts"] if x["name"] == "Pulumi")
    t = _tok(c)
    r = c.post(f"/accounts/{a['domain']}/activate", data={"csrf": t, "angle": "oss_revenue", "region": "Europe", "channel": ["email", "article", "reddit"]})
    assert r.status_code == 302
    page = c.get(f"/accounts/{a['domain']}?tab=strategy").get_data(as_text=True)
    assert "Email" in page and "Reddit post" in page and "Article outline" in page
    md = c.get(f"/accounts/{a['domain']}/assets.md").get_data(as_text=True)
    assert "Drafts only. Nothing here has been sent" in md and "Europe" in md and "I work at Reo.Dev" in md
    aid = int(re.search(r"/assets/(\d+)", page).group(1))
    assert c.post(f"/assets/{aid}", data={"csrf": t, "state": "approved", "text": "edited"}).status_code == 302
    assert "approved" in c.get(f"/accounts/{a['domain']}/assets.md").get_data(as_text=True)
    assert c.post(f"/assets/{aid}", data={"csrf": "bad", "state": "approved"}).status_code == 400
    assert c.post(f"/assets/{aid}", data={"csrf": t, "state": "sent"}).status_code == 400  # there is no 'sent' state: the app never sends
    assert c.post(f"/accounts/{a['domain']}/activate", data={"csrf": t, "angle": "nonsense"}).status_code == 400


def test_europe_drafts_make_no_gdpr_claim_and_no_invented_numbers(client):
    import reco, content
    a = next(x for x in data()["accounts"] if x["name"] == "Supabase")
    b = reco.recommend(a)["best"]
    for ch in list(content.CORE) + list(content.ON_DEMAND):
        for reg in ("US", "Europe"):
            t = content.build(a, b, ch, reg)
            assert "GDPR" not in t and "%" not in t and "guarantee" not in t.lower()


def test_campaigns_complete_and_exportable(client):
    c, studio = client
    login(c)
    camps = json.load(open(ROOT / "studio" / "campaigns.json", encoding="utf-8"))["campaigns"]
    assert len(camps) == 3
    for x in camps:
        assert len(x["article"].split()) > 300 and x["linkedin"] and len(x["x"]) >= 4 and x["reddit"]["body"] and x["community"]
        assert "Reo.Dev" in x["reddit"]["body"] or "Reo.Dev" in x["community"]  # disclosure
        assert c.get(f"/campaigns/{x['id']}.md").status_code == 200
    assert b"Proof Before Promises" in c.get("/channels").data


def test_toolkits_two_week_plan_and_playbook_export(client):
    c, studio = client
    login(c)
    h = c.get("/playbooks").get_data(as_text=True)
    doms = re.findall(r"/toolkits/([a-z0-9.-]+)\.md", h)
    assert 5 <= len(doms) <= 10
    md = c.get(f"/toolkits/{doms[0]}.md").get_data(as_text=True)
    assert "Two-week ABM plan" in md and "Days 13-14" in md and "Subject:" in md and "Internal relationship checks" in md
    assert "Two-week ABM plan" in c.get(f"/playbooks/{doms[0]}").get_data(as_text=True)


def test_nav_unchanged_and_no_send_routes(client):
    c, studio = client
    login(c)
    h = c.get("/overview").get_data(as_text=True)
    for label in ("Overview", "Accounts", "Signals", "Messaging", "Channels", "Playbooks", "What we found", "Methodology"):
        assert label in h
    rules = {r.rule for r in studio.app.url_map.iter_rules()}
    assert not any("send" in r or "publish" in r for r in rules)


def test_journey_oss_account_from_priority_to_approved_draft(client):
    c, studio = client
    login(c)
    t = _tok(c)
    dom = re.search(r'/accounts/([a-z0-9.-]+)"', c.get("/accounts").get_data(as_text=True)).group(1)  # top of the priority list
    page = c.get(f"/accounts/{dom}").get_data(as_text=True)
    assert "Outreach readiness" in page and "Evidence confidence" in page
    ang = re.search(r'name="angle" aria-label="Angle"><option value="([a-z_]+)"', c.get(f"/accounts/{dom}?tab=strategy").get_data(as_text=True))
    assert ang, "top priority account should have an eligible angle"
    if ang:
        c.post(f"/accounts/{dom}/activate", data={"csrf": t, "angle": ang.group(1)})
        aid = int(re.search(r"/assets/(\d+)", c.get(f"/accounts/{dom}?tab=strategy").get_data(as_text=True)).group(1))
        c.post(f"/assets/{aid}", data={"csrf": t, "state": "needs_review"})
        c.post(f"/accounts/{dom}/event", data={"csrf": t, "kind": "note", "note": "journey 1"})
    assert "journey 1" in c.get(f"/accounts/{dom}").get_data(as_text=True)


def test_journey_script_detected_account_gets_side_by_side_and_objections(client):
    c, studio = client
    login(c)
    a = next(x for x in data()["accounts"] if x["cr_status"] == "script_detected" and (x["headcount"] or 0) <= 1000 and not x["reo_detected"])
    h = c.get(f"/accounts/{a['domain']}?tab=strategy").get_data(as_text=True)
    assert "Buyer objections to prepare for" in h and "G2 review excerpts" in h
    assert "Tracking technology detected, current usage unconfirmed" in c.get(f"/accounts/{a['domain']}").get_data(as_text=True) or "Historical relationship" in c.get(f"/accounts/{a['domain']}").get_data(as_text=True)


def test_journey_enterprise_or_thin_account_is_held_back_honestly(client):
    import reco
    c, studio = client
    login(c)
    big = next(x for x in data()["accounts"] if (x["headcount"] or 0) > 1000)
    r = reco.recommend(big)
    assert all(x["angle"] != "parallel_pilot" for x in [r["best"]] + r["alternatives"] + r["others"] if x)
    assert any("Enterprise" in x["why_not"] for x in r["ineligible"] if x["angle"] == "parallel_pilot") or reco.cr_class(big)[0] == "insufficient"
    import reco as _r
    thin = next(x for x in data()["accounts"] if not _r.people(x))
    assert reco.readiness(thin, reco.recommend(thin))[0] != "Ready to draft"
    assert c.get(f"/accounts/{big['domain']}?tab=people").status_code == 200


def test_every_page_renders(client):
    c, studio = client
    login(c)
    for p in ("/overview", "/accounts", "/signals", "/messaging", "/channels", "/playbooks", "/findings", "/methodology", "/accounts?sort=score"):
        assert c.get(p).status_code == 200, p
    d = data()["accounts"][0]["domain"]
    for tab in ("summary", "people", "evidence", "strategy"):
        assert c.get(f"/accounts/{d}?tab={tab}").status_code == 200


def test_campaign_content_has_no_placeholders_internal_claims_or_unauthorised_offers():
    camps = json.load(open(ROOT / "studio" / "campaigns.json", encoding="utf-8"))["campaigns"]
    for x in camps:
        blob = json.dumps(x["article"]) + x["linkedin"] + " ".join(x["x"]) + x["reddit"]["body"] + x["community"]
        assert "[link]" not in blob and "G2" not in blob and "team deck" not in blob  # no placeholder links, no reference to a resource readers cannot open
        assert "pricing is now higher" not in blob and "twice as many" not in blob and "unverified" not in x["article"]  # internal or client-reported claims stay out of publishable text
        assert x["proposed_offer"]["status"].startswith("Proposed, not authorised")
    import reco
    assert all(o["status"].startswith("Proposed offer: not yet authorised") for o in reco.K["offers"].values())


def test_showcase_accounts_open_with_saved_drafts_and_named_people(client):
    c, studio = client
    login(c)
    with studio.app.test_request_context():
        studio.session["ok"] = True
        sc = studio.showcase()
    assert 5 <= len(sc) <= 10
    for r in sc:
        pg = c.get(f"/accounts/{r['a']['domain']}?tab=strategy").get_data(as_text=True)
        assert "Content pack (3)" in pg, r["a"]["name"]  # email, LinkedIn and ad are already saved
        assert "needs_review" in pg and "Subject:" in pg and "Headline:" in pg
    lk = next(a for a in data()["accounts"] if a["domain"] == "livekit.io")
    import reco
    assert reco.people(lk) and "Content pack (3)" in c.get("/accounts/livekit.io?tab=strategy").get_data(as_text=True)


def test_scoring_dedupes_evidence_and_does_not_reward_growth_as_intent(client):
    import reco
    lk = next(a for a in data()["accounts"] if a["domain"] == "livekit.io")
    b = reco.recommend(lk)["best"]
    assert sum("download" in e.lower() for e in b["evidence"]) == 1  # the package statistic counts once
    assert b["comp"]["timing"] <= reco.W["timing"] / 2  # growth signals alone earn at most half the timing points
    assert any("buying or switching intent" in m for m in b["missing"])
    with_intent = reco.recommend(lk, ["A team asked about switching away from Common Room"])["best"]
    assert with_intent["comp"]["timing"] > b["comp"]["timing"]


def test_default_feed_filters_irrelevant_signals_and_pages_use_one_vocabulary(client):
    c, studio = client
    login(c)
    import live
    assert live.relevant({"kind": "Hiring (DevRel)", "fact": "x"}) and not live.relevant({"kind": "Community post", "fact": "someone asked about a bug"})
    assert live.relevant({"kind": "Community post", "fact": "Common Room alternatives thread"})
    for p in ("/overview", "/accounts", "/findings", "/methodology"):
        h = c.get(p).get_data(as_text=True)
        assert "evidenced angle" not in h, p
    assert "at least one named person" in c.get("/methodology").get_data(as_text=True).lower()


def test_people_are_labelled_unverified_and_none_is_outreach_ready(client):
    c, studio = client
    login(c)
    h = c.get("/accounts/livekit.io?tab=people").get_data(as_text=True)
    assert "Verified, outreach-ready contacts: 0" in h and "current role evidenced" in h


def test_handle_is_never_used_as_a_greeting(client):
    import reco, content
    lk = next(a for a in data()["accounts"] if a["domain"] == "livekit.io")
    b = reco.recommend(lk)["best"]
    for ch in ("email", "linkedin", "call"):
        assert "Hi @" not in content.build(lk, b, ch, "US")


def test_stakeholder_enrichment_is_canonical_and_honest(client):
    import reco
    c, studio = client
    login(c)
    sk = reco.SK
    assert {"livekit.io", "supabase.com", "exa.ai", "fireworks.ai", "crusoe.ai", "tailscale.com", "lightning.ai", "vercel.com"} <= set(sk)
    for dom, lst in sk.items():
        assert sum(s["rank"] == "primary" for s in lst) == 1
        for s in lst:
            assert not s["name"].startswith("@") and s["urls"] and s["status"] in ("current", "dated")
    a = next(x for x in studio.data()["accounts"] if x["domain"] == "livekit.io")
    assert all(not p["name"].startswith("@") for p in reco.people(a))
    h = c.get("/accounts/livekit.io?tab=people").get_data(as_text=True)
    assert "recommended contact" in h and "Tom Davies" in h and "Internal relationship checks" in h and "Warm-entry" not in h
    assert reco.people(a, False) != reco.people(a)  # scoring inputs stay unenriched


def test_showcase_drafts_follow_the_primary_stakeholder_and_keep_edits(client):
    import reco, content
    c, studio = client
    login(c)
    with studio.app.test_request_context():
        studio.session["ok"] = True
        sc = studio.showcase()
        studio.assets_of("livekit.io")
        d = studio.db()
        r = next(x for x in sc if x["a"]["domain"] == "livekit.io"); a, b = r["a"], r["rec"]["best"]
        old = dict(b, persona=None)  # simulate a draft saved before enrichment, plus one the user edited
        d.execute("UPDATE studio_asset SET text=? WHERE domain='livekit.io' AND channel='email'", (content.build(a, old, "email", "US"),))
        d.execute("UPDATE studio_asset SET text='my edit' WHERE domain='livekit.io' AND channel='linkedin'")
        d.execute("DELETE FROM studio_metric WHERE metric='sync_stakeholder_v1'"); d.commit()
        rows = {x["channel"]: x for x in studio.assets_of("livekit.io")}
    assert "Hi Tom," in rows["email"]["text"] and rows["email"]["state"] == "needs_review"
    assert rows["linkedin"]["text"] == "my edit"
    for dom in ("livekit.io", "vercel.com"):
        name = reco.primary(studio.data()["by"][dom])["name"]
        for path in (f"/accounts/{dom}?tab=people", f"/accounts/{dom}?tab=strategy", f"/accounts/{dom}", f"/playbooks/{dom}", f"/messaging?account={dom}"):
            assert name in c.get(path).get_data(as_text=True), path


def test_activation_addresses_drafts_to_the_primary_stakeholder(client):
    c, studio = client
    login(c)
    t = csrf(c)
    h = c.get("/accounts/tailscale.com?tab=strategy").get_data(as_text=True)
    ang = re.search(r'name="angle"[^>]*value="([a-z_]+)"', h) or re.search(r'<option value="([a-z_]+)"', h)
    r = c.post("/accounts/tailscale.com/activate", data={"csrf": t, "angle": ang.group(1), "region": "US", "channel": ["email", "call"]}, follow_redirects=True)
    assert r.status_code == 200 and "Hi Alex," in r.get_data(as_text=True)


def test_outreach_kits_show_messages_and_quote_figures_only_with_evidence(client):
    c, studio = client
    login(c)
    assert c.get("/kits").status_code == 200
    full = c.get("/kits/livekit.io").get_data(as_text=True)
    assert "2.02M" in full and "Step 4" in full and "livekit-demo.mp4" in full
    kits = studio.kitlib.evidence()
    assert all((studio.HERE / "static" / k["video"]).exists() and (studio.HERE / "static" / k["page"]).exists() and (studio.HERE / "static" / k["pdf"]).exists() and k["link"] for k in kits.values())
    other = next(a["domain"] for a in studio.data()["accounts"] if a["domain"] not in kits)
    plain = c.get(f"/kits/{other}").get_data(as_text=True)
    assert "2.02M" not in plain and "not produced yet" in plain
    assert c.get("/kits/nobody.example").status_code == 404
    assert c.get("/static/outreach/livekit.html").headers["X-Frame-Options"] == "SAMEORIGIN"
