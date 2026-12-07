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
