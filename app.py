"""Lead dashboard (Flask). Runs locally (`python app.py`) and on Vercel (it exports `app`).

Reads leads from Neon (DATABASE_URL). You can open a lead, edit its contact details, change its stage, keep notes, add contacts of
your own and archive leads. It cannot send email, run the pipeline, or change scores.

Access: set DASHBOARD_PASSWORD to require a sign-in, or DASHBOARD_PUBLIC=1 to open the dashboard to anyone with the link (they can
then view AND edit). With neither it refuses to serve. The research form is always public; its answers need RESPONSES_KEY.
"""
import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import (Flask, abort, flash, g, get_flashed_messages, jsonify, redirect, render_template, request, session,
                   url_for)
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

import db
import intel_views
import interview
import research_form

load_dotenv()

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)  # behind Vercel: build correct https links
app.register_blueprint(intel_views.bp)
PASSWORD = os.getenv("DASHBOARD_PASSWORD") or ""
PUBLIC = os.getenv("DASHBOARD_PUBLIC") == "1"
STUDENT_TOOLS = os.getenv("STUDENT_TOOLS") == "1"   # the student-outreach workspace (interview guides, survey links, form responses, LinkedIn requests). Off on the shared management site; on in the private research desk.
STUDENT_ENDPOINTS = ("interview_home", "interview_marketing", "interview_guide", "responses", "responses_csv", "intel.linkedin_sheet", "intel.linkedin_mark",
                     "intel.outreach", "intel.contact_outreach", "intel.contact_stage", "intel.save_contact", "intel.contacts_page", "intel.contacts_csv", "intel.outreach_list", "intel.outreach_list_csv", "intel.primary")
EDIT_PASSWORD = os.getenv("DASHBOARD_EDIT_PASSWORD") or ""   # optional: with DASHBOARD_PUBLIC=1 the link is a read-only shared view and only a signed-in editor can change anything
app.secret_key = os.getenv("SECRET_KEY") or hashlib.sha256(("dash:" + PASSWORD).encode()).hexdigest()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.getenv("VERCEL")))
PUBLIC_ENDPOINTS = ("login", "static", "research", "research_thanks", "research_marketing", "research_marketing_thanks", "favicon")


_last_stamp = [None]


def now_iso():
    """Also used as a version stamp, so it must never repeat within a process (a coarse clock could give two saves the same value)."""
    t = datetime.now(timezone.utc)
    if _last_stamp[0] is not None and t <= _last_stamp[0]:
        t = _last_stamp[0] + timedelta(microseconds=1)
    _last_stamp[0] = t
    return t.isoformat(timespec="microseconds")


@app.before_request
def start_timer():
    g.t0 = time.perf_counter()
    db.reset_timing()


@app.after_request
def headers(resp):
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    resp.headers["Cache-Control"] = "no-store"  # lead data must never be shown stale
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Vary"] = "X-Requested-With"
    ms, n = db.timing()
    resp.headers["Server-Timing"] = f"db;dur={ms:.1f};desc=\"{n} queries\", app;dur={(time.perf_counter() - getattr(g, 't0', time.perf_counter())) * 1000:.1f}"
    return resp


RESEARCH_ONLY = os.getenv("RESEARCH_ONLY") == "1"          # the public survey site: serves the form and nothing else
RESEARCH_URL = (os.getenv("RESEARCH_URL") or "").rstrip("/")  # on the private dashboard: where the form now lives
FORM_ENDPOINTS = ("research", "research_thanks", "research_marketing", "research_marketing_thanks", "favicon", "static")


@app.before_request
def gate():
    if RESEARCH_ONLY:  # no dashboard, leads, responses or exports exist on this address
        if request.endpoint in FORM_ENDPOINTS:
            return None
        if request.path == "/":
            return redirect(url_for("research"))
        abort(404)
    if RESEARCH_URL and request.method == "GET" and request.endpoint in ("research", "research_thanks", "research_marketing", "research_marketing_thanks"):
        return redirect(RESEARCH_URL + request.path, 302)
    if PUBLIC:  # explicitly opened by the owner: no sign-in at all
        return None
    if not PASSWORD:
        return "Dashboard disabled: set DASHBOARD_PASSWORD (or DASHBOARD_PUBLIC=1) in the environment.", 503
    if request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if not session.get("ok"):
        return redirect(url_for("login"))
    return None


def _csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf"] = _csrf


def _check_csrf():
    if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        abort(400, "Your page was out of date. Please reload it and try again.")


app.jinja_env.globals["flashes"] = lambda: get_flashed_messages(with_categories=True)


@app.context_processor
def basics():
    locked = bool(PUBLIC and EDIT_PASSWORD)
    return {"public": PUBLIC, "student_tools": STUDENT_TOOLS, "edit_locked": locked, "can_edit": (not locked) or bool(session.get("edit"))}


@app.before_request
def student_tools_gate():
    if not STUDENT_TOOLS and request.endpoint in STUDENT_ENDPOINTS:
        abort(404, "This page is not part of the shared site.")


@app.before_request
def edit_lock():
    """Shared view: anyone with the link can read everything, but only a signed-in editor can save, approve or mark anything. The survey forms stay open to respondents."""
    if not (PUBLIC and EDIT_PASSWORD) or request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    if request.endpoint in PUBLIC_ENDPOINTS or request.endpoint in ("edit_login", "edit_logout") or session.get("edit"):
        return None
    abort(403, "This is the shared read-only view. Sign in as an editor (link at the top of the page) to make changes.")


@app.route("/edit-login", methods=["GET", "POST"])
def edit_login():
    if not (PUBLIC and EDIT_PASSWORD):
        return redirect(url_for("intel.overview"))
    error = None
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", "").encode(), EDIT_PASSWORD.encode()):
            session["edit"] = True
            return redirect(url_for("intel.overview"))
        error = "Wrong password."
    return render_template("login.html", error=error, edit=True)


@app.post("/edit-logout")
def edit_logout():
    session.pop("edit", None)
    return redirect(url_for("intel.overview"))


@app.template_filter("safe_url")
def safe_url(value):
    """Only http(s) links are clickable: a seed CSV could hold javascript: links."""
    return value if str(value or "").lower().startswith(("http://", "https://")) else ""


def _wants_json():
    return request.headers.get("X-Requested-With") == "fetch" or request.path == "/tracker/status"


def _back(default="intel.outreach"):
    """Where to return after a form: the page the form was on, but only if it is on this site."""
    target = request.form.get("next") or request.referrer or ""
    p = urlparse(target)
    if p.netloc and p.netloc != request.host:
        return url_for(default)
    path = (p.path + ("?" + p.query if p.query else "")) if (p.path.startswith("/") and not p.path.startswith("//")) else ""
    return path or url_for(default)


@app.errorhandler(HTTPException)
def http_error(e):
    msg = e.description if e.code in (400, 403, 404, 405, 409) else "Something went wrong on our side."
    if _wants_json():
        return jsonify({"ok": False, "error": msg}), e.code
    return render_template("error.html", code=e.code, title=e.name, message=msg), e.code


@app.errorhandler(Exception)
def crash(e):
    app.logger.exception("unhandled error")
    if _wants_json():
        return jsonify({"ok": False, "error": "Something went wrong on our side. Please try again."}), 500
    return render_template("error.html", code=500, title="Something went wrong",
                           message="We could not load that page. Please try again in a moment."), 500


@app.route("/favicon.ico")
def favicon():
    return "", 204


# ---------------------------------------------------------------- sign in
@app.route("/login", methods=["GET", "POST"])
def login():
    if PUBLIC:
        return redirect(url_for("intel.outreach" if STUDENT_TOOLS else "intel.overview"))
    error = None
    if request.method == "POST":
        if PASSWORD and hmac.compare_digest(request.form.get("password", "").encode(), PASSWORD.encode()):
            session.clear()
            session["ok"] = True
            return redirect(url_for("intel.outreach" if STUDENT_TOOLS else "intel.overview"))
        error = "Wrong password."
    return render_template("login.html", error=error)


@app.post("/logout")
def logout():
    _check_csrf()
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- pages
@app.route("/")
def home():
    return redirect(url_for("intel.overview"))


@app.route("/board")
@app.route("/list")
def legacy_board():
    """The earlier person-first board and list are gone. Old links and bookmarks land on the one board."""
    return redirect(url_for("intel.outreach"), 301)


@app.route("/lead")
def lead():
    key = request.args.get("key", "")
    l = db.get_lead(key)
    if not l:
        abort(404, "We could not find that lead. It may have been removed.")
    return render_template("lead.html", l=l, statuses=db.STATUSES)


# ---------------------------------------------------------------- changes
@app.post("/lead/edit")
def lead_edit():
    _check_csrf()
    key = request.form.get("key", "")
    try:
        db.save_lead_edit(key, request.form, now_iso(), expected=request.form.get("v"))
        flash("Contact details saved.", "ok")
    except (ValueError, db.Conflict) as exc:
        flash(str(exc), "error")
    except KeyError:
        abort(404, "We could not find that lead.")
    return redirect(url_for("lead", key=key))


@app.post("/lead/archive")
def lead_archive():
    _check_csrf()
    key, flag = request.form.get("key", ""), request.form.get("archive") == "1"
    try:
        db.set_archived(key, flag, now_iso())
    except KeyError:
        abort(404, "We could not find that lead.")
    flash("Lead archived. You can restore it from the list view." if flag else "Lead restored.", "ok")
    return redirect(url_for("intel.outreach") if flag else url_for("lead", key=key))


@app.post("/contacts/add")
def contacts_add():
    """Add a contact you found yourself (it stays across syncs). Answers JSON to the board's form, a redirect otherwise."""
    _check_csrf()
    try:
        key = db.add_manual(request.form, now_iso())
    except ValueError as exc:
        if _wants_json():
            return jsonify({"ok": False, "error": str(exc)}), 400
        flash(str(exc), "error")
        return redirect(url_for("intel.outreach"))
    flash("Contact added.", "ok")
    if _wants_json():
        return jsonify({"ok": True, "key": key})
    return redirect(url_for("intel.outreach"))


@app.post("/contacts/delete")
def contacts_delete():
    _check_csrf()
    try:
        db.delete_manual(request.form.get("key", ""))
    except KeyError:
        abort(404, "Only contacts you added yourself can be deleted. Synced leads can be archived instead.")
    flash("Contact removed.", "ok")
    return redirect(url_for("intel.outreach"))


@app.post("/tracker")
def tracker():
    """Save stage, channel, last touch, reply, interview and notes for one lead."""
    _check_csrf()
    try:
        db.update_tracker(request.form.get("key", ""), request.form, now_iso(), expected=request.form.get("v"))
        flash("Saved.", "ok")
    except (ValueError, db.Conflict) as exc:
        flash(str(exc), "error")
    except KeyError:
        abort(404, "We could not find that lead.")
    return redirect(_back("intel.outreach"))


# ---------------------------------------------------------------- interview + research
def _find_lead(key):
    l = db.get_lead(key)
    if not l:
        abort(404, "We could not find that lead.")
    return l


@app.route("/interview")
def interview_home():
    return render_template("interview.html", core=interview.CORE, usage=interview.USAGE, persona=interview.PERSONA)


@app.route("/interview/marketing")
def interview_marketing():
    """The primary interview guide, for marketing operations and growth people. Add ?company=<key> to fill it in from that company's research."""
    account = None
    key = request.args.get("company", "")
    if key:
        account = intel_views.account_for(key)
    return render_template("interview_marketing.html", g=interview.build_marketing_guide(account), account=account, rf_path="/research/marketing")


@app.route("/interview/guide")
def interview_guide():
    lead = _find_lead(request.args.get("key", ""))
    guide = interview.build_guide(lead)
    sender = os.getenv("SENDER_NAME") or "[Your name]"
    subject, body, linkedin = interview.invite(lead, (RESEARCH_URL + "/research") if RESEARCH_URL else url_for("research", _external=True), sender)
    if request.args.get("format") == "md":
        name = "".join(ch for ch in guide["name"] if ch.isalnum()) or "guide"
        return app.response_class(interview.to_markdown(guide), mimetype="text/markdown",
                                  headers={"Content-Disposition": f"attachment; filename=interview-{name}.md"})
    return render_template("guide.html", g=guide, lead=lead, subject=subject, body=body, linkedin=linkedin)


def _research_context(form, error=None, thanks=False, variant="developers"):
    V = research_form.VARIANTS[variant]
    return dict(form=form, error=error, thanks=thanks, screens=research_form.build_screens(variant), acts=research_form.ACTS,
                refs=research_form.REFERRALS, opt_out=research_form.OPT_OUT, total_q=sum(1 for q in V["questions"] if not q.get("followup")),
                contact=os.getenv("RESEARCH_CONTACT_EMAIL") or "", copy=research_form.COPY[variant], action=V["path"], draft_key=V["ticket"], variant=variant)


def _research_form(variant, thanks_endpoint):
    """Public, interactive form we send to the people we want to interview. No sign-in. Works without JavaScript too."""
    from werkzeug.datastructures import ImmutableMultiDict
    if request.method == "GET":
        return render_template("research.html", **_research_context(ImmutableMultiDict(), variant=variant))
    form, error = request.form, None
    if form.get("website"):  # hidden field: only bots fill it. Pretend it worked.
        return jsonify({"ok": True}) if _wants_json() else redirect(url_for(thanks_endpoint))
    try:
        db.add_response(form, now_iso(), variant)
        return jsonify({"ok": True}) if _wants_json() else redirect(url_for(thanks_endpoint))
    except ValueError as exc:
        error = str(exc)
    if _wants_json():
        return jsonify({"ok": False, "error": error}), 400
    return render_template("research.html", **_research_context(form, error, variant=variant)), 400


@app.route("/research", methods=["GET", "POST"])
def research():
    """The form written for developer teams (the address already sent to people stays the same)."""
    return _research_form("developers", "research_thanks")


@app.route("/research/thanks")
def research_thanks():
    from werkzeug.datastructures import ImmutableMultiDict
    return render_template("research.html", **_research_context(ImmutableMultiDict(), thanks=True))


@app.route("/research/marketing", methods=["GET", "POST"])
def research_marketing():
    """The form for marketing operations and growth people, who run, measure and buy customer-signal tools."""
    return _research_form("marketing", "research_marketing_thanks")


@app.route("/research/marketing/thanks")
def research_marketing_thanks():
    from werkzeug.datastructures import ImmutableMultiDict
    return render_template("research.html", **_research_context(ImmutableMultiDict(), thanks=True, variant="marketing"))


def _responses_allowed():
    """Respondents' details are personal data: even in public mode they need the secret RESPONSES_KEY."""
    key = os.getenv("RESPONSES_KEY") or ""
    if not key:
        return False
    if session.get("resp_ok"):
        return True
    if hmac.compare_digest(request.args.get("key", "").encode(), key.encode()):
        session["resp_ok"] = True
        return True
    return False


@app.route("/responses")
def responses():
    if not os.getenv("RESPONSES_KEY"):
        abort(404, "The responses page is not set up. Add RESPONSES_KEY to the environment to turn it on.")
    if not _responses_allowed():  # configured, but no (or a wrong) key: ask for it instead of a dead end
        return render_template("responses_locked.html", wrong=bool(request.args.get("key"))), (403 if request.args.get("key") else 200)
    if request.args.get("key"):
        return redirect(url_for("responses"))  # drop the key from the address bar
    rows = db.list_responses()
    for r in rows:
        parsed = research_form.loads(r.get("answers"))
        r["qa"], r["profile"], r["quote_ok"] = research_form.qa_list(parsed), research_form.profile_list(parsed), bool(parsed.get("quote_ok"))
        r["variant"] = research_form.variant_of(parsed)
        r["variant_label"] = research_form.VARIANTS[r["variant"]]["label"]
    parsed_all = [research_form.loads(r.get("answers")) for r in rows]
    tallies = [(research_form.VARIANTS[v]["label"], research_form.tally(parsed_all, [r.get("cr_status") for r in rows], v), sum(1 for r in rows if r["variant"] == v))
               for v in research_form.VARIANTS]
    return render_template("responses.html", rows=rows, tallies=[t for t in tallies if t[2]])


def _csv(rows, cols, filename):
    import csv
    import io as _io

    import export as _export
    buf = _io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({c: _export._safe(r.get(c)) for c in cols})
    return app.response_class("﻿" + buf.getvalue(), mimetype="text/csv",
                              headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.route("/responses.csv")
def responses_csv():
    if not _responses_allowed():
        abort(404)
    rows = db.list_responses()
    for r in rows:
        r.update(research_form.flatten(research_form.loads(r.get("answers"))))
    cols = research_form.csv_columns()
    return _csv(rows, cols, "research-responses.csv")


@app.route("/export.csv")
def export_csv():
    """Download what is currently filtered, as CSV (text that a spreadsheet could run as a formula is neutralised)."""
    import export as _export
    return _csv(db.filter_leads(db.all_leads(light=False), tier=None, search=None, only_email=False, status=None, archived="all", sort="rank", fit=None),
                list(_export.COLUMNS) + ["archived"], "reodev-leads.csv")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
