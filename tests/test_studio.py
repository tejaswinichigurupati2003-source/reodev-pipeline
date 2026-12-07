import json, re, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "studio"))
OUT = ROOT / "studio" / "out" / "studio.json"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_STATE_DB", str(tmp_path / "s.db"))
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
