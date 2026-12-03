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


def test_the_message_is_filled_with_what_is_certain_and_uses_the_regional_tone(client):
    page = client.get("/a/acme-dev").get_data(as_text=True)
    assert "Hi Ann," in page and "Acme" in page and "12,345 GitHub stars" in page or "Congratulations" in page    # a Head of Growth hire picks the new-leader angle
    eu = client.get("/a/acme-dev?region=eu").get_data(as_text=True)
    assert "Dear Ann," in eu or "Hello Ann," in eu


def test_no_message_copy_names_a_competitor_or_the_acquisition():
    M = S.messaging()
    for a in M["angles"]:
        text = json.dumps({"us": a["us"], "eu": a["eu"]})
        assert not re.search(r"common ?room|zoom|acquisition|competitor", text, re.I), a["name"]
    assert not re.search(r"common ?room", json.dumps(M["rules"]), re.I)


def test_events_are_split_and_sorted():
    assert S.events("2025-07: A raised. 2026-11: B launched.") == ["2026-11: B launched", "2025-07: A raised"]


@pytest.mark.parametrize("path", ["/", "/accounts", "/scenarios", "/positioning", "/campaign", "/plan", "/model", "/playbook"])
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
