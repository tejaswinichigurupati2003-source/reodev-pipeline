"""The short research form: three screens, tap answers, optional contact details, honest data-use wording, storage, export, tally."""
import csv
import importlib
import io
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
    for k in ("DATABASE_URL", "DASHBOARD_PASSWORD", "RESEARCH_ONLY", "RESEARCH_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DASHBOARD_PUBLIC", "1")
    monkeypatch.setenv("RESPONSES_KEY", "k")
    import app as appmod
    return importlib.reload(appmod).app.test_client()


def send(c, data, json_mode=True):
    return c.post("/research", data=data, headers={"X-Requested-With": "fetch"} if json_mode else {})


def stored():
    return db.list_responses()


def page(client):
    return client.get("/research").get_data(as_text=True)


# ---------------------------------------------------------------- the page: short, light, honest
def test_the_form_is_a_welcome_and_three_short_screens(client):
    html = page(client)
    assert re.findall(r'<section class="step[^"]*" data-id="([^"]+)"', html) == ["intro", "setup", "working", "finish"]
    assert "Step 1 of 3" in html and "Step 2 of 3" in html and "Step 3 of 3" in html
    assert "<textarea" not in html                                                                 # no long-answer boxes: people will not write essays
    assert html.count('type="text"') <= 9 and 'name="n4"' in html                                   # one optional line of text, plus the contact details
    assert "2</b>" in html and "no essays" not in html and "10 to 15" not in html and "8 minutes" not in html


def test_front_page_is_light_on_text(client):
    intro = page(client).split('data-id="intro"', 1)[1].split("</section>", 1)[0]
    text = re.sub(r"<[^>]+>", " ", re.sub(r"<details.*?</details>", "", intro, flags=re.S))
    assert len(text.split()) < 70, len(text.split())
    assert 'class="facts"' in intro and "not a sales call" in intro and "not Reo.Dev employees" in intro


def test_the_form_says_where_the_answers_go_and_does_not_overpromise(client):
    html = page(client)
    assert "Who sees your answers?" in html and "case company, Reo.Dev" in html and "combined form only" in html
    assert "not passed to anyone, Reo.Dev included" in html and "never to sell to you" in html
    for claim in ("never sell or share", "only used for this class project", "only used for this research project"):
        assert claim not in html, claim                                                            # nothing that the write-up to the case company would contradict
    assert "Results are reported in combined form, not by name." in html


def test_core_questions_are_tool_agnostic_and_never_mention_the_acquisition(client):
    for q in rf.QUESTIONS:
        assert not re.search(r"zoom|acqui", q["title"].lower()), q["id"]
    assert "Common Room" in rf.BY_ID["n2"]["groups"][0]["options"] and "Common Room (used before)" in rf.BY_ID["n2"]["groups"][0]["options"]
    assert all("Common Room" not in q["title"] for q in rf.QUESTIONS)


def test_the_priority_questions_are_there_as_taps(client):
    html = page(client)
    for name in ("p_function", "p_size", "p_sells", "n2_tools", "n13_fit", "n3_loss", "n14_gap", "n6_switched", "n15_when"):
        assert f'name="{name}"' in html, name
    for option in ("Marketing", "51 to 200", "A developer tool or API", "Pocus", "Very disappointed", "Yes, replaced one", "Fairly well", "Data is not accurate", "In the next 3 months"):
        assert f"<span>{option}</span>" in html, option
    assert "type=\"checkbox\" name=\"n2_tools\"" in html and "type=\"radio\" name=\"n3_loss\"" in html
    for gone in ("p_call", "p_window", "p_zone", "p_seniority", "n11_proof", "n12_channels", "short call"):
        assert gone not in html, gone                                                              # deeper questions and the call live in the invitation and the interview


def test_every_other_option_has_a_say_what_box(client):
    html = page(client)
    for name in ("p_function_other", "n2_tools_other", "n14_gap_other"):
        assert f'name="{name}"' in html, name
    assert "syncOther" in html and "(None|Nothing major)" in html


def test_works_without_javascript(client):
    html = page(client)
    assert "document.documentElement.className='js'" in html
    assert re.search(r"\.js \.step\{display:none", html) and ".nav{display:none" in html
    assert 'method="post"' in html and 'id="send"' in html


def test_thank_you_does_not_promise_a_call(client):
    html = page(client)
    assert "confirm a time" not in html and "asked for a call" not in html and "ticked the box to be contacted" in html


def test_non_javascript_error_keeps_everything_they_typed(client):
    r = send(client, {"email": "nope", "n4": "better alerts", "n2_tools": ["Pocus", "Other"], "n2_tools_other": "In-house", "p_size": "51 to 200"}, json_mode=False)
    html = r.get_data(as_text=True)
    assert r.status_code == 400 and "valid email" in html
    assert "better alerts" in html and re.search(r'value="Pocus"\s+checked', html) and "In-house" in html and re.search(r'name="p_size" value="51 to 200"\s+checked', html)


# ---------------------------------------------------------------- saving
def test_full_submission_is_stored_and_shown(client):
    data = {**BASE, "p_function": "Marketing", "p_size": "51 to 200", "p_sells": "A developer tool or API",
            "n2_tools": ["Common Room", "Spreadsheets"], "n3_loss": "Very disappointed", "n6_switched": "Yes, replaced one",
            "n13_fit": "Not very well", "n14_gap": ["Missing integrations", "Too much manual work"], "n15_when": "In the next 3 months", "n4": "<script>alert(1)</script> better exports",
            "ref_name_1": "Ann Lee", "quote_ok": "yes"}
    assert send(client, data).get_json() == {"ok": True}
    row = stored()[0]
    parsed = rf.loads(row["answers"])
    assert parsed["answers"]["n2"]["chips"] == {"tools": ["Common Room", "Spreadsheets"]}
    assert parsed["answers"]["n3"]["chips"] == {"loss": ["Very disappointed"]} and parsed["answers"]["n6"]["chips"] == {"switched": ["Yes, replaced one"]}
    assert parsed["answers"]["n13"]["chips"] == {"fit": ["Not very well"]} and parsed["answers"]["n14"]["chips"] == {"gap": ["Missing integrations", "Too much manual work"]}
    assert parsed["answers"]["n15"]["chips"] == {"when": ["In the next 3 months"]}
    assert parsed["answers"]["n10"]["referrals"] == [{"name": "Ann Lee", "contact": ""}]
    assert parsed["profile"] == {"function": "Marketing", "size": "51 to 200", "sells": "A developer tool or API"}
    assert parsed["quote_ok"] is True and row["consent"] == "yes"
    assert row["cr_status"] == "I use it now"                                                      # worked out from the tools they ticked
    client.get("/responses?key=k")
    html = client.get("/responses").get_data(as_text=True)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "<script>alert(1)" not in html and "Ann Lee" in html and "OK to quote anonymously." in html


def test_common_room_status_is_read_from_the_tools_ticked(client):
    send(client, {"email": "a@b.co", "consent": "yes", "n2_tools": ["Common Room (used before)"]})
    send(client, {"email": "c@d.co", "consent": "yes", "n2_tools": ["Pocus"]})
    got = {r["email"]: r["cr_status"] for r in stored()}
    assert got == {"a@b.co": "I used it before", "c@d.co": ""}


def test_a_person_can_answer_without_leaving_any_contact_details(client):
    assert send(client, {"n3_loss": "Not disappointed", "p_function": "Marketing"}).get_json() == {"ok": True}
    row = stored()[0]
    assert row["email"] == "" and row["name"] == "" and row["consent"] == "no"
    client.get("/responses?key=k")
    html = client.get("/responses").get_data(as_text=True)
    assert "Anonymous" in html and "no email left" in html and "Do not email them." in html


def test_email_is_needed_only_when_they_ask_to_be_contacted(client):
    r = send(client, {"n4": "x", "consent": "yes"})
    assert r.status_code == 400 and "add your email" in r.get_json()["error"] and stored() == []
    assert send(client, {"n4": "x"}).get_json() == {"ok": True}
    assert send(client, {"email": "a@b.co", "consent": "yes"}).get_json() == {"ok": True}          # contact only: allowed
    assert {r["email"]: r["consent"] for r in stored()} == {"": "no", "a@b.co": "yes"}


def test_made_up_values_are_dropped_and_long_text_is_capped(client):
    send(client, {**BASE, "n4": "x" * 5000, "n2_tools": ["Pocus", "Hacker"], "n3_loss": "Forever", "p_size": "Mars"})
    a = rf.loads(stored()[0]["answers"])
    assert len(a["answers"]["n4"]["text"]) == rf.MAX_TEXT and a["answers"]["n2"]["chips"] == {"tools": ["Pocus"]}
    assert "n3" not in a["answers"] and "profile" not in a


def test_what_they_typed_for_other_is_saved_shown_and_counted(client):
    send(client, {**BASE, "p_function": "Other", "p_function_other": "Partnerships", "n2_tools": ["Common Room", "Other"], "n2_tools_other": "Our own scripts",
                  "n14_gap": ["Other"], "n14_gap_other": ""})
    a = rf.loads(stored()[0]["answers"])
    assert a["profile"]["function"] == "Other: Partnerships" and a["answers"]["n2"]["chips"]["tools"] == ["Common Room", "Other: Our own scripts"]
    assert a["answers"]["n14"]["chips"]["gap"] == ["Other"]                                    # ticked Other but typed nothing: still counted
    client.get("/responses?key=k")
    html = client.get("/responses").get_data(as_text=True)
    assert "Other: Our own scripts" in html and "Other: Partnerships" in html
    assert "Common Room; Other: Our own scripts" in client.get("/responses.csv").get_data(as_text=True)
    t = {x["label"]: dict(x["counts"]) for x in rf.tally([a], [""])}
    assert t["Tools you use today (tap any)"]["Other"] == 1 and t["Which team are you on?"]["Other"] == 1


def test_text_for_other_is_dropped_when_other_is_not_chosen_and_capped(client):
    send(client, {**BASE, "n2_tools": ["Clay"], "n2_tools_other": "ignored", "p_function": "Marketing", "p_function_other": "ignored",
                  "n14_gap": ["Other"], "n14_gap_other": "x" * 500})
    a = rf.loads(stored()[0]["answers"])
    assert a["answers"]["n2"]["chips"]["tools"] == ["Clay"] and a["profile"]["function"] == "Marketing"
    assert a["answers"]["n14"]["chips"]["gap"] == ["Other: " + "x" * 100]


def test_errors_come_back_as_json_the_page_can_show(client):
    for bad, msg in [({**BASE, "email": "nope"}, "valid email"), ({"name": "Sam"}, "at least one question")]:
        r = send(client, bad)
        assert r.status_code == 400 and msg in r.get_json()["error"] and r.get_json()["ok"] is False
    assert stored() == []
    assert send(client, {**BASE, "website": "http://spam"}).get_json() == {"ok": True} and stored() == []      # bots get a fake success


# ---------------------------------------------------------------- export, tally, and older data
def test_csv_has_one_column_per_tap_group_and_neutralises_formulas(client):
    send(client, {**BASE, "company": "=HYPERLINK(1)", "n3_loss": "Very disappointed", "n2_tools": ["Pocus", "Clay"], "n4": "faster sync",
                  "p_sells": "Data or infrastructure", "n14_gap": ["Poor support"]})
    client.get("/responses?key=k")
    text = client.get("/responses.csv").get_data(as_text=True)
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    r = rows[0]
    assert list(r.keys()) == rf.csv_columns()
    assert r["n3_loss"] == "Very disappointed" and r["n2_tools"] == "Pocus; Clay" and r["n4_text"] == "faster sync" and r["n14_gap"] == "Poor support"
    assert r["p_sells"] == "Data or infrastructure" and "'=HYPERLINK(1)" in text


def test_responses_page_tallies_the_tap_answers(client):
    for i, (loss, tools) in enumerate([("Very disappointed", ["Common Room", "Pocus"]), ("Very disappointed", ["Common Room"]), ("Not disappointed", [])]):
        send(client, {"email": f"p{i}@x.co", "consent": "yes", "n3_loss": loss, "n2_tools": tools})
    client.get("/responses?key=k")
    assert "Tally of tap answers" in client.get("/responses").get_data(as_text=True)
    rows = stored()
    t = {x["label"]: x for x in rf.tally([rf.loads(r["answers"]) for r in rows], [r["cr_status"] for r in rows])}
    loss = t["If you could no longer use your main tool for this, how would you feel?"]
    assert dict(loss["counts"])["Very disappointed"] == 2 and dict(loss["counts"])["Not disappointed"] == 1 and loss["n"] == 3
    assert dict(t["Tools you use today (tap any)"]["counts"])["Common Room"] == 2 and dict(t["Have you used Common Room?"]["counts"])["I use it now"] == 2


def test_answers_saved_by_earlier_versions_of_the_form_still_display(client):
    send(client, {**BASE, "p_function": "Sales", "n4": "x"})
    old = {"answers": {"q1": {"text": "old story", "chips": {"who": ["Marketing"]}},
                       "n11": {"text": "we would need a pilot", "chips": {"proof": ["A free pilot on our own data"]}},
                       "n7": {"chips": {"triggers": ["Contract renewal"]}}}, "profile": {"function": "Sales", "call": rf.CALL_YES}}
    with db.connect() as con:
        con.execute("UPDATE research_responses SET answers = ?", [rf.dumps(old)])
    client.get("/responses?key=k")
    html = client.get("/responses").get_data(as_text=True)
    assert "How does your team use Common Room day to day" in html and "old story" in html
    assert "If you did look at another tool, what would you need to see" in html and "we would need a pilot" in html and "A free pilot on our own data" in html
    assert "What would make you look at an alternative in the next year?" in html and "Contract renewal" in html          # the triggers question that was replaced


def test_an_existing_table_is_upgraded_without_losing_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    con = sqlite3.connect(tmp_path / "local.db")
    con.execute("CREATE TABLE research_responses (id TEXT PRIMARY KEY, created_at TEXT, name TEXT, email TEXT, company TEXT, role TEXT, "
                "cr_status TEXT, tools TEXT, availability TEXT, consent TEXT)")
    con.execute("INSERT INTO research_responses VALUES ('old1','2026-11-01T00:00:00','Old Person','old@x.com','Old Co','','','','','yes')")
    con.commit(); con.close()
    db._ready.clear()
    rows = db.list_responses()
    assert [r["name"] for r in rows] == ["Old Person"] and rows[0]["answers"] is None
    db.add_response({**BASE, "n4": "new style answer"}, "2026-11-06T10:00:00.000000+00:00")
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
    assert send(c, {"n4": "answer"}).get_json() == {"ok": True}


def test_dashboard_sends_the_form_to_the_neutral_address(tmp_path, monkeypatch):
    c = _app(tmp_path, monkeypatch, DASHBOARD_PUBLIC="1", RESEARCH_URL="https://students.example.org/")
    r = c.get("/research")
    assert r.status_code == 302 and r.headers["Location"] == "https://students.example.org/research"
    assert c.get("/research/thanks").headers["Location"] == "https://students.example.org/research/thanks"
    assert c.get("/intel/").status_code == 200


def test_the_header_bar_does_not_overflow_the_screen_on_a_phone(client):
    html = page(client)
    css = html.split("</style>", 1)[0]
    # a negative side margin on the full-width header made every question screen scroll sideways by 18px
    assert not re.search(r"\.bar\{[^}]*margin:0 -18px", css)
    assert re.search(r"\.bar\{[^}]*margin:0 0 22px", css)


def test_the_working_screen_asks_how_well_it_works_the_biggest_gap_and_what_they_would_change(client):
    html = page(client)
    sec = html.split('data-id="working"', 1)[1].split("</section>", 1)[0]
    order = [n for n in re.findall(r'name="([a-z0-9_]+)"', sec) if not n.endswith("_other")]
    firsts = list(dict.fromkeys(order))
    assert firsts == ["n13_fit", "n3_loss", "n14_gap", "n6_switched", "n15_when", "n4"], firsts   # fit, loss test, gap, behaviour, timing, one line
    assert "How well does your current setup show you which developers or companies are ready to buy?" in sec
    assert "If you could change one thing about how you find and act on developer interest" in sec
    assert "n7_triggers" not in html                                                              # the overlapping triggers list is gone; that is asked in a call


def test_the_timing_question_is_a_single_choice_and_counted(client):
    assert rf.BY_ID["n15"]["title"] == "When would you think about changing your current tool?"
    send(client, {"email": "a@b.co", "consent": "yes", "n15_when": ["In the next 3 months", "Not sure"]})        # single choice keeps one value
    send(client, {"email": "c@d.co", "consent": "yes", "n15_when": "In the next year"})
    send(client, {"email": "e@f.co", "consent": "yes", "n15_when": "Tomorrow"})                                  # not an option: dropped
    rows = stored()
    got = [rf.loads(r["answers"]).get("answers", {}).get("n15", {}).get("chips", {}).get("when") for r in rows]
    assert sorted(g for g in got if g) == [["In the next 3 months"], ["In the next year"]]
    t = {x["label"]: dict(x["counts"]) for x in rf.tally([rf.loads(r["answers"]) for r in rows], [r["cr_status"] for r in rows])}
    assert t["When would you think about changing your current tool?"]["In the next 3 months"] == 1


def test_questions_are_numbered_ticked_when_answered_and_the_next_one_is_highlighted(client):
    html = page(client)
    css = html.split("</style>", 1)[0]
    assert "counter-increment:q" in css and ".grp.answered:before" in css and ".grp.next:before" in css       # numbered badge, green tick, highlighted next question
    assert re.search(r"\.step \.qcard \.nav\{[^}]*position:sticky", css)                                  # the Next button stays in view
    assert "markGroups" in html and "scrollNext" in html                                                  # tapping an answer moves on to the next question
    assert "overflow:visible" in css                                                                      # a clipped card would break the pinned button


# ================================================================ the second form: marketing operations and growth
def send_mkt(c, data):
    return c.post("/research/marketing", data=data, headers={"X-Requested-With": "fetch"})


def test_two_forms_two_addresses_and_the_developer_form_is_unchanged(client):
    dev = client.get("/research").get_data(as_text=True)
    mkt = client.get("/research/marketing").get_data(as_text=True)
    assert "How do you find your next developer customer?" in dev and 'action="/research"' in dev and 'name="n2_tools"' in dev
    assert "How does your team decide which accounts to go after?" in mkt and 'action="/research/marketing"' in mkt
    assert re.findall(r'<section class="step[^"]*" data-id="([^"]+)"', mkt) == ["intro", "setup", "working", "finish"]
    assert "<textarea" not in mkt and 'name="m1_tools"' in mkt and 'name="m9"' in mkt and 'name="n2_tools"' not in mkt
    assert "Zoom" not in mkt.replace("ZoomInfo", "") and "acquisition" not in mkt.lower() and "acquired" not in mkt.lower()                  # people are asked about change in general, not led
    assert "reodev-research-draft-mkt-v1" in mkt and "reodev-research-draft-v3" in dev                             # drafts are saved separately
    assert client.get("/research/marketing/thanks").status_code == 200


def test_marketing_answers_are_stored_with_their_variant_and_read_back(client):
    r = send_mkt(client, {**BASE, "p_function": "Marketing operations", "p_seniority": "Hands-on specialist", "m1_tools": ["Common Room", "Clay"], "m2_tenure": "1 to 2 years",
                          "m4_roi": "Hard", "m5_gap": ["Missing integrations", "Other"], "m5_gap_other": "Slack alerts", "m7_trigger": ["A price rise at renewal"], "m9": "Better reporting"})
    assert r.get_json() == {"ok": True}
    row = stored()[0]
    parsed = rf.loads(row["answers"])
    assert parsed["variant"] == "marketing" and parsed["answers"]["m2"]["chips"]["tenure"] == ["1 to 2 years"]
    assert parsed["answers"]["m5"]["chips"]["gap"] == ["Missing integrations", "Other: Slack alerts"] and parsed["answers"]["m9"]["text"] == "Better reporting"
    assert row["cr_status"] == "I use it now"                                                                       # read from the tools they ticked, as in the first form
    assert [x["id"] for x in rf.qa_list(parsed)] == ["m1", "m2", "m4", "m5", "m7", "m9"] and rf.profile_list(parsed)[0] == ("Which team are you on?", "Marketing operations")
    send(client, {**BASE, "email": "dev@example.com", "n4": "faster sync"})
    assert {rf.variant_of(rf.loads(r["answers"])) for r in stored()} == {"marketing", "developers"}                 # older answers count as the developer form
    assert rf.parse({"n4": "x"}, "developers")["variant"] == "developers" and "m1" not in rf.parse({"m9": "x"}, "developers")["answers"]


def test_unknown_options_and_questions_from_the_other_form_are_dropped(client):
    send_mkt(client, {**BASE, "m2_tenure": "Forever", "m1_tools": ["Nonsense", "Pocus"], "n4": "belongs to the developer form"})
    parsed = rf.loads(stored()[0]["answers"])
    assert "m2" not in parsed["answers"] and parsed["answers"]["m1"]["chips"]["tools"] == ["Pocus"] and "n4" not in parsed["answers"]


def test_responses_page_and_csv_cover_both_forms_with_a_tally_each(client):
    send_mkt(client, {**BASE, "m1_tools": ["Common Room"], "m4_roi": "Hard"})
    send(client, {**BASE, "email": "dev@example.com", "n3_loss": "Very disappointed"})
    client.get("/responses?key=k")                                                                                 # the key opens the page for this session
    page = client.get("/responses").get_data(as_text=True)
    assert "Tally of tap answers: For marketing operations and growth" in page and "Tally of tap answers: For developers" in page
    body = client.get("/responses.csv").get_data(as_text=True).lstrip("﻿")
    rows = list(csv.DictReader(body.splitlines()))
    assert {r["variant"] for r in rows} == {"marketing", "developers"}
    by = {r["variant"]: r for r in rows}
    assert by["marketing"]["m4_roi"] == "Hard" and by["developers"]["n3_loss"] == "Very disappointed"
    t = rf.tally([rf.loads(r["answers"]) for r in stored()], [r["cr_status"] for r in stored()], "marketing")
    assert any(x["label"].startswith("How easy is it to show the return") and dict(x["counts"])["Hard"] == 1 for x in t)


def test_marketing_form_is_served_by_the_public_survey_site_too(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_io, "DATA_DIR", tmp_path)
    for k in ("DATABASE_URL", "DASHBOARD_PASSWORD", "RESEARCH_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("RESEARCH_ONLY", "1")
    import app as appmod
    c = importlib.reload(appmod).app.test_client()
    assert c.get("/research/marketing").status_code == 200 and c.get("/research/marketing/thanks").status_code == 200 and c.get("/research").status_code == 200
    assert c.get("/interview/marketing").status_code == 404 and c.get("/intel/outreach").status_code == 404           # nothing private is on that address
