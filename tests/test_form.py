"""The interactive research form: wording, dropdowns, chips, storage, errors, responses page, CSV, and upgrading old data."""
import importlib
import json
import re
import sqlite3

import pytest

import db
import pipeline_io
import research_form as rf

BASE = {"name": "Sam Ng", "email": "sam@example.com", "company": "Example", "consent": "yes"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    for k in ("DATABASE_URL", "DASHBOARD_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DASHBOARD_PUBLIC", "1")
    monkeypatch.setenv("RESPONSES_KEY", "k")
    import app as appmod
    c = importlib.reload(appmod).app.test_client()
    return c


def send(c, data, json_mode=True):
    return c.post("/research", data=data, headers={"X-Requested-With": "fetch"} if json_mode else {})


def stored():
    return db.list_responses()


# ---------------------------------------------------------------- the page
def test_core_questions_do_not_assume_a_tool_and_common_room_is_a_follow_up(client):
    html = client.get("/research").get_data(as_text=True)
    titles = [q["title"] for q in rf.QUESTIONS]
    core = [q for q in rf.QUESTIONS if not q.get("followup") and not q.get("referrals")]
    assert len(core) == 10 and sorted(q["id"] for q in rf.QUESTIONS) == sorted(f"n{i}" for i in range(1, 13))
    for q in core:
        assert "Common Room" not in q["title"], q["id"]                              # tool-agnostic wording for everyone
    followups = [q for q in rf.QUESTIONS if q.get("followup")]
    assert len(followups) == 1 and "Common Room" in followups[0]["title"] and followups[0]["only_if"] == ["now", "before"]
    for t in titles:
        assert t.replace("’", "’") in html.replace("&#39;", "'") or t in html, t
    assert html.count('class="step q"') == 12 and 'data-id="finish"' in html and 'data-id="intro"' in html
    assert "Question 11 of 11" in html and "Follow-up for Common Room users" in html and "Skip" in html
    assert re.search(r'data-id="n9"[^>]*data-follow="1"[^>]*data-only="now,before"', html)                  # the follow-up only shows to users and past users


def test_other_is_offered_and_open_text_comes_first_on_the_leading_questions(client):
    html = client.get("/research").get_data(as_text=True)
    for qid, group in (("n1", "signals"), ("n2", "tools"), ("n4", "workarounds"), ("n5", "route"), ("n7", "triggers"), ("n7", "blockers")):
        assert "Other" in rf.BY_ID[qid]["groups"][[g["name"] for g in rf.BY_ID[qid]["groups"]].index(group)]["options"], (qid, group)
    for qid in ("n4", "n7"):                                                          # the typed answer is shown before the prompts
        sec = html.split(f'data-id="{qid}"', 1)[1].split("</section>", 1)[0]
        assert sec.index("<textarea") < sec.index('type="checkbox"'), qid


def test_form_tells_the_truth_about_time_and_offers_a_choice(client):
    html = client.get("/research").get_data(as_text=True)
    assert "8 minutes" not in html and "10&ndash;15</b>" in html and "minutes" in html and "not a sales call" in html and "not Reo.Dev employees" in html
    assert "Last step" in html and "🎁" not in html and "&#127873;" not in html          # no reward emoji: nothing is on offer
    assert "How we use your answers" in html and "delete" in html and "private database" in html
    assert "Email" in html and "optional" in html.lower()


def test_new_segmentation_and_history_questions_exist(client):
    html = client.get("/research").get_data(as_text=True)
    assert [g["name"] for g in rf.PROFILE] == ["function", "seniority", "size", "sells"]
    for option in ("A developer tool or API", "Open-source software or services", "Very disappointed", "Yes, replaced one", "Essential", "Pocus"):
        assert option in html, option
    assert 'type="radio" name="n3_loss"' in html and 'type="radio" name="n6_switched"' in html and 'type="radio" name="n8_focus"' in html
    assert html.count('type="checkbox" name="n2_tools"') == 9


def test_short_lists_are_tap_to_pick_rows_and_chips_stay_chips(client):
    html = client.get("/research").get_data(as_text=True)
    for option in ("Salesforce", "HubSpot", "January or February", "Leadership or founders", "Revenue operations", "Hands-on specialist", "51 to 200"):
        assert f'<span class="txt">{option}</span>' in html, option               # a big row with a radio dot, not a hidden dropdown
    for name in ("n5_crm", "n2_decider", "n9_renewal", "p_function", "p_seniority", "p_size", "p_sells", "cr_status"):
        assert f'type="radio" name="{name}"' in html, name
    assert html.count('type="checkbox" name="n7_triggers"') == 8 and html.count('type="checkbox" name="n7_blockers"') == 7
    assert 'name="ref_name_3"' in html and 'name="website"' in html                              # referrals and the bot trap


def test_the_form_has_no_call_questions_and_a_light_front_page(client):
    html = client.get("/research").get_data(as_text=True)
    order = re.findall(r'<section class="step[^"]*" data-id="([^"]+)"', html)
    assert order[:2] == ["intro", "you"] and order[-1] == "finish"
    for gone in ("p_call", "p_window", "p_zone", "set up a call", "short call"):
        assert gone not in html, gone                                                          # any call is arranged in the invitation message
    intro = html.split('data-id="intro"', 1)[1].split("</section>", 1)[0]
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<details.*?</details>", "", intro, flags=re.S))
    assert len(text.split()) < 70, len(text.split())                                           # short on text: headline, one line, three facts, a button
    assert "How we use your answers" in intro and 'class="facts"' in intro


def test_the_form_is_a_stepper_with_named_acts_and_keyboard_help(client):
    html = client.get("/research").get_data(as_text=True)
    for act in ("About you", "How you work", "Gaps and signals", "Change", "Wrap up"):
        assert f'<span class="alabel">' in html and act in html, act
    assert 'id="backbtn"' in html and 'id="pfill"' in html and 'id="acts"' in html
    taps = html.count('data-auto="1"')
    assert taps == html.count("<kbd>1</kbd>") and taps == 11
    assert "press Enter" in html and "Ctrl + Enter" in html and "confetti" in html


def test_works_without_javascript(client):
    html = client.get("/research").get_data(as_text=True)
    assert "document.documentElement.className='js'" in html          # steps only hide themselves once JavaScript has run
    assert re.search(r"\.js \.step\{display:none", html) and ".nav{display:none" in html     # without JS everything is visible and the form still posts
    assert 'method="post"' in html and 'id="send"' in html


def test_non_javascript_error_keeps_everything_they_typed(client):
    r = send(client, {"name": "Sam", "email": "nope", "n1": "daily use", "n1_signals": ["GitHub activity", "Other"], "n5_crm": "HubSpot", "p_size": "51 to 200"}, json_mode=False)
    html = r.get_data(as_text=True)
    assert r.status_code == 400 and "valid email" in html
    assert "daily use" in html and re.search(r'value="GitHub activity"\s+checked', html) and re.search(r'name="n5_crm" value="HubSpot"\s+checked', html)
    assert re.search(r'name="p_size" value="51 to 200"\s+checked', html)


# ---------------------------------------------------------------- saving
def test_full_submission_is_stored_and_shown(client):
    data = {**BASE, "role": "Head of Growth", "cr_status": "I use it now", "p_function": "Marketing", "p_size": "51 to 200", "p_sells": "A developer tool or API",
            "n1": "We check sign-ups every morning", "n1_signals": ["GitHub activity", "Product sign-ups"],
            "n2": "<script>alert(1)</script> found a lead", "n2_tools": ["Common Room", "Spreadsheets"], "n3_loss": "Very disappointed",
            "n5_crm": "HubSpot", "n5_route": ["CSV exports"], "n6_switched": "Yes, replaced one", "n8_focus": "Essential",
            "n7_triggers": ["Missing integration", "Pricing or packaging change"], "n7_blockers": ["Migration effort"], "n9_renewal": "January or February", "n2_decider": "A buying committee", "n11_proof": ["A free pilot on our own data"], "n12_channels": ["Peers or colleagues", "LinkedIn"],
            "ref_name_1": "Ann Lee", "ref_contact_1": "ann@x.com", "availability": "Tue pm", "quote_ok": "yes"}
    r = send(client, data)
    assert r.get_json() == {"ok": True}
    row = stored()[0]
    parsed = rf.loads(row["answers"])
    assert parsed["answers"]["n1"] == {"text": "We check sign-ups every morning", "chips": {"signals": ["GitHub activity", "Product sign-ups"]}}
    assert parsed["answers"]["n7"]["chips"] == {"triggers": ["Missing integration", "Pricing or packaging change"], "blockers": ["Migration effort"]}
    assert parsed["answers"]["n3"]["chips"] == {"loss": ["Very disappointed"]} and parsed["answers"]["n6"]["chips"] == {"switched": ["Yes, replaced one"]}
    assert parsed["answers"]["n10"]["referrals"] == [{"name": "Ann Lee", "contact": "ann@x.com"}]
    assert parsed["profile"] == {"function": "Marketing", "size": "51 to 200", "sells": "A developer tool or API"}
    assert parsed["quote_ok"] is True and row["cr_status"] == "I use it now" and row["consent"] == "yes"
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page and "<script>alert(1)" not in page          # shown as text, never run
    assert "We check sign-ups every morning" in page and "Missing integration" in page and "Ann Lee" in page and "OK to quote anonymously." in page


def test_a_person_can_answer_without_leaving_any_contact_details(client):
    r = send(client, {"n1": "We use GitHub stars", "p_function": "Marketing"})
    assert r.get_json() == {"ok": True}
    row = stored()[0]
    assert row["email"] == "" and row["name"] == "" and row["consent"] == "no"
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "Anonymous" in page and "no email left" in page and "Do not email them." in page


def test_email_is_needed_only_when_they_ask_to_be_contacted(client):
    for bad in ({"n1": "x", "consent": "yes"},):
        r = send(client, bad)
        assert r.status_code == 400 and "add your email" in r.get_json()["error"]
    assert stored() == []
    assert send(client, {"n1": "x"}).get_json() == {"ok": True}
    assert send(client, {"email": "a@b.co", "consent": "yes"}).get_json() == {"ok": True}      # contact only: allowed
    rows = {r["email"]: r for r in stored()}
    assert rows[""]["consent"] == "no" and rows["a@b.co"]["consent"] == "yes"


def test_a_person_can_just_ask_to_be_contacted_with_no_answers(client):
    assert send(client, BASE).get_json() == {"ok": True}
    row = stored()[0]
    assert rf.loads(row["answers"]).get("answers") == {}
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "No written answers" in page and "Do not quote them." in page


def test_made_up_values_are_dropped_and_long_text_is_capped(client):
    send(client, {**BASE, "n1": "x" * 5000, "n1_signals": ["GitHub activity", "Hacker"], "n3_loss": "Forever", "p_zone": "Mars", "n9_renewal": ["Not sure", "Within 3 months"]})
    a = rf.loads(stored()[0]["answers"])
    assert len(a["answers"]["n1"]["text"]) == rf.MAX_TEXT and a["answers"]["n1"]["chips"] == {"signals": ["GitHub activity"]}
    assert "profile" not in a and a["answers"]["n9"]["chips"] == {"renewal": ["Not sure"]}          # single-choice keeps one value


def test_errors_come_back_as_json_the_page_can_show(client):
    for bad, msg in [({**BASE, "email": "nope"}, "valid email"), ({"name": "Sam"}, "at least one question")]:
        r = send(client, bad)
        assert r.status_code == 400 and msg in r.get_json()["error"] and r.get_json()["ok"] is False
    assert stored() == []
    assert send(client, {**BASE, "website": "http://spam"}).get_json() == {"ok": True} and stored() == []      # bots get a fake success


# ---------------------------------------------------------------- CSV and upgrading old data
def test_csv_has_every_answer_as_a_column_and_neutralises_formulas(client):
    send(client, {**BASE, "company": "=HYPERLINK(1)", "n2": "chose it after a trial", "n4_workarounds": ["Spreadsheets", "Custom scripts"], "p_function": "Sales"})
    client.get("/responses?key=k")
    text = client.get("/responses.csv").get_data(as_text=True)
    header = text.splitlines()[0].lstrip("﻿").split(",")
    assert all(q["id"] in header for q in rf.QUESTIONS) and all(i in header for i in rf.LEGACY_IDS)
    assert "p_function" in header and "p_sells" in header and "quote_ok" in header and "consent" in header
    assert "chose it after a trial" in text and "Workarounds you use (tap any): Spreadsheets; Custom scripts" in text
    assert "'=HYPERLINK(1)" in text


def test_answers_saved_by_the_first_version_of_the_form_still_display(client):
    old = {"answers": {"q1": {"text": "old story", "chips": {"who": ["Marketing"]}}}, "profile": {"function": "Sales"}}
    db.add_response({**BASE, "p_function": "Sales", "n1": "x"}, "2026-11-06T10:00:00.000000+00:00")
    with db.connect() as con:
        con.execute("UPDATE research_responses SET answers = ?", [rf.dumps(old)])
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "How does your team use Common Room day to day" in page and "old story" in page and "Marketing" in page


def test_an_existing_table_is_upgraded_without_losing_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    con = sqlite3.connect(tmp_path / "local.db")
    con.execute("CREATE TABLE research_responses (id TEXT PRIMARY KEY, created_at TEXT, name TEXT, email TEXT, company TEXT, role TEXT, "
                "cr_status TEXT, tools TEXT, availability TEXT, consent TEXT)")
    con.execute("INSERT INTO research_responses VALUES ('old1','2026-11-01T00:00:00','Old Person','old@x.com','Old Co','','','','','yes')")
    con.commit(); con.close()
    db._ready.clear()
    rows = db.list_responses()                                   # first use creates the missing column
    assert [r["name"] for r in rows] == ["Old Person"] and rows[0]["answers"] is None
    db.add_response({**BASE, "n1": "new style answer"}, "2026-11-06T10:00:00.000000+00:00")
    assert len(db.list_responses()) == 2


# ---------------------------------------------------------------- the public survey site is separate from the private dashboard
def _app(tmp_path, monkeypatch, **env):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    for k in ("DATABASE_URL", "DASHBOARD_PASSWORD", "RESEARCH_ONLY", "RESEARCH_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("RESPONSES_KEY", "k")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import app as appmod
    return importlib.reload(appmod).app.test_client()


def test_research_only_site_serves_the_form_and_nothing_else(tmp_path, monkeypatch):
    c = _app(tmp_path, monkeypatch, RESEARCH_ONLY="1")
    assert c.get("/research").status_code == 200 and c.get("/research/thanks").status_code == 200
    assert c.get("/").status_code == 302 and c.get("/").headers["Location"].endswith("/research")
    for url in ("/board", "/list", "/lead?key=x", "/export.csv", "/responses", "/responses?key=k", "/responses.csv", "/interview", "/tracker/status", "/login"):
        assert c.get(url).status_code == 404, url
    assert c.post("/contacts/add", data={}).status_code == 404
    assert send(c, {"n1": "answer"}).get_json() == {"ok": True}                      # submitting still works


def test_dashboard_sends_the_form_to_the_neutral_address(tmp_path, monkeypatch):
    c = _app(tmp_path, monkeypatch, DASHBOARD_PUBLIC="1", RESEARCH_URL="https://students.example.org/")
    r = c.get("/research")
    assert r.status_code == 302 and r.headers["Location"] == "https://students.example.org/research"
    assert c.get("/research/thanks").headers["Location"] == "https://students.example.org/research/thanks"
    assert c.get("/list").status_code == 200


# ---------------------------------------------------------------- the questions cover what the problem statement needs
def test_every_workstream_has_a_question_that_feeds_it():
    ids = {q["id"] for q in rf.QUESTIONS}
    groups = {f"{q['id']}_{g['name']}" for q in rf.QUESTIONS for g in q["groups"]}
    # A segmentation: company type, size, current solution, use case.  B switching: history, triggers, barriers, loss test.
    # C positioning and proof: focus-versus-platform, what proof or offer lowers the risk.  D channels and who decides.
    for needed in ("n2_tools", "n1_signals", "n3_loss", "n6_switched", "n7_triggers", "n7_blockers", "n8_focus", "n11_proof", "n12_channels", "n2_decider", "n9_renewal"):
        assert needed in groups, needed
    assert {g["name"] for g in rf.PROFILE} >= {"sells", "size", "function", "seniority"} and {"n11", "n12", "n10"} <= ids
    assert "January or February" in rf.BY_ID["n9"]["groups"][0]["options"]                      # the renewal window the campaign targets
    assert "A time-limited offer" in rf.BY_ID["n11"]["groups"][0]["options"] and "Other" in rf.BY_ID["n11"]["groups"][0]["options"]
    assert not any("zoom" in q["title"].lower() or "acqui" in q["title"].lower() for q in rf.QUESTIONS)   # nothing leads or mentions the acquisition


def test_page_has_the_jump_back_strip(client):
    html = client.get("/research").get_data(as_text=True)
    assert 'id="qnav"' in html and "Jump to" in html and "renderNav" in html
    for qid in ("n1", "n3", "n11", "n12"):
        assert f'data-q="{qid}"' in html, qid
    assert html.count('data-follow="1"') == 2                                              # the follow-up's tap screen and its question screen


def test_csv_has_one_column_per_tap_group_and_per_typed_answer(client):
    send(client, {**BASE, "n3": "the alerts", "n3_loss": "Very disappointed", "n11_proof": ["A side-by-side comparison", "A time-limited offer"],
                  "n12_channels": ["LinkedIn"], "n2_decider": "Me", "n9_renewal": "January or February", "p_sells": "Data or infrastructure"})
    client.get("/responses?key=k")
    text = client.get("/responses.csv").get_data(as_text=True)
    import csv, io
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    r = rows[0]
    assert list(r.keys()) == rf.csv_columns()
    assert r["n3_text"] == "the alerts" and r["n3_loss"] == "Very disappointed" and r["n2_decider"] == "Me"
    assert r["n11_proof"] == "A side-by-side comparison; A time-limited offer" and r["n12_channels"] == "LinkedIn"
    assert r["n9_renewal"] == "January or February" and r["p_sells"] == "Data or infrastructure"


def test_responses_page_tallies_the_tap_answers(client):
    for i, (loss, proof) in enumerate([("Very disappointed", ["A free pilot on our own data"]), ("Very disappointed", ["A free pilot on our own data", "A side-by-side comparison"]), ("Not disappointed", [])]):
        send(client, {"email": f"p{i}@x.co", "consent": "yes", "cr_status": "I use it now", "n3_loss": loss, "n11_proof": proof})
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "Tally of tap answers" in page
    t = {x["label"]: x for x in rf.tally([rf.loads(r["answers"]) for r in stored()], [r["cr_status"] for r in stored()])}
    loss = dict(t["If you could no longer use your main tool for this, how would you feel?"]["counts"])
    assert loss["Very disappointed"] == 2 and loss["Not disappointed"] == 1 and t["If you could no longer use your main tool for this, how would you feel?"]["n"] == 3
    proof = dict(t["What would help most (tap any)"]["counts"])
    assert proof["A free pilot on our own data"] == 2 and proof["A side-by-side comparison"] == 1
    assert dict(t["Have you used Common Room?"]["counts"])["I use it now"] == 3


# ---------------------------------------------------------------- "Other" comes with a box to say what it is
def test_every_other_option_has_a_say_what_box(client):
    html = client.get("/research").get_data(as_text=True)
    chip_groups = [(q["id"], g["name"]) for q in rf.QUESTIONS for g in q["groups"] if "Other" in g["options"] and g.get("kind") != "select"]
    assert len(chip_groups) >= 8
    for qid, name in chip_groups:
        assert f'name="{qid}_{name}_other"' in html, (qid, name)
    assert 'name="p_function_other"' in html and 'class="btn go othernext"' in html                  # the team question's Other, with its own Next button
    assert "syncOther" in html


def test_what_they_typed_for_other_is_saved_shown_and_counted(client):
    send(client, {**BASE, "p_function": "Other", "p_function_other": "Partnerships", "n2_tools": ["Common Room", "Other"], "n2_tools_other": "Our own scripts",
                  "n12_channels": ["Other"], "n12_channels_other": ""})
    a = rf.loads(stored()[0]["answers"])
    assert a["profile"]["function"] == "Other: Partnerships"
    assert a["answers"]["n2"]["chips"]["tools"] == ["Common Room", "Other: Our own scripts"]
    assert a["answers"]["n12"]["chips"]["channels"] == ["Other"]                                    # ticked Other but typed nothing: still counted
    client.get("/responses?key=k")
    page = client.get("/responses").get_data(as_text=True)
    assert "Other: Our own scripts" in page and "Other: Partnerships" in page
    csv_text = client.get("/responses.csv").get_data(as_text=True)
    assert "Common Room; Other: Our own scripts" in csv_text
    t = {x["label"]: dict(x["counts"]) for x in rf.tally([a], [""])}
    assert t["Tools you use today (tap any)"]["Other"] == 1 and t["Which team are you on?"]["Other"] == 1


def test_text_for_other_is_dropped_when_other_is_not_chosen_and_capped(client):
    send(client, {**BASE, "n2_tools": ["Clay"], "n2_tools_other": "ignored", "p_function": "Marketing", "p_function_other": "ignored",
                  "n4_workarounds": ["Other"], "n4_workarounds_other": "x" * 500})
    a = rf.loads(stored()[0]["answers"])
    assert a["answers"]["n2"]["chips"]["tools"] == ["Clay"] and a["profile"]["function"] == "Marketing"
    assert a["answers"]["n4"]["chips"]["workarounds"] == ["Other: " + "x" * 100]


def test_thank_you_does_not_promise_a_call_and_none_is_exclusive(client):
    html = client.get("/research").get_data(as_text=True)
    assert "confirm a time" not in html and "asked for a call" not in html and "ticked the box to be contacted" in html
    assert "Another CRM" not in html and 'name="n5_crm_other"' in html                       # an unlisted CRM can be named
    assert "(None|Nothing major)" in html                                                      # ticking None clears the other chips, and the reverse
