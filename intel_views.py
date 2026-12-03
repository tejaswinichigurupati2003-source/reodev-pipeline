"""Pages for the secondary-research workspace (Common Room customer intelligence). Registered on the Flask app in app.py.

Order of the workflow: import -> verify -> enrich -> compare products -> customer health -> switching signals -> prioritise -> primary research.
Primary research is only opened for an account that is a verified customer with enough secondary research behind it.
"""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import contacts
import custclass
import deliverables
import execution_store
import strategy
import db
import health
import intel
import ra_common
import gtm
import gtm_export
import intros
import network
import playbook
import reo_customers
import reo_list
import reo_inputs
import toolkit
import toolkit_auto
import toolkit_store
import tenure
import usecases

bp = Blueprint("intel", __name__, url_prefix="/intel")

SORTS = {"priority": "Priority", "name": "Company A-Z", "size": "Company size (largest first)", "geo": "Headquarters", "industry": "Industry",
         "status": "Verification", "complete": "Profile completeness"}


def _csrf_ok():
    from app import _check_csrf
    _check_csrf()


def _on_list(accounts):
    """Only the accounts Reo.Dev sent in its official list (people quoted on Common Room's page and companies we found elsewhere are not part of the site)."""
    return [a for a in accounts if not a.get("looks_like_person") and reo_list.listed(a.get("domain"))]


def _accounts():
    with db.connect() as conn:
        return _on_list(intel.load_all(conn))


def _one(key):
    for a in _accounts():
        if a["key"] == key:
            return a
    abort(404, "We could not find that company.")


def account_for(key):
    """One company's full research record for other pages (the interview guide), or None when the key is unknown."""
    for a in _accounts():
        if a["key"] == key:
            return a
    return None


def _sort(rows, how):
    keys = {"name": lambda a: a["name"].lower(), "size": lambda a: -(a["size"] or 0), "geo": lambda a: (a["geo"] or "~").lower(),
            "industry": lambda a: (a["industry"] or "~").lower(), "status": lambda a: (intel.STATUS_ORDER[a["status"]], a["name"].lower()),
            "complete": lambda a: (-a["known"], a["name"].lower()),
            "priority": lambda a: (intel.PRIORITY_ORDER[a["category"]], -(a["size"] or 0), a["name"].lower())}
    return sorted(rows, key=keys.get(how, keys["priority"]))


@bp.route("/")
def overview():
    accounts = _accounts()
    ver = [a for a in accounts if a["confirmed"]]
    stages = intel.funnel(accounts)
    top = _sort([a for a in accounts if a["category"] != "Insufficient evidence"], "priority")[:10]
    queue = [a for a in accounts if not a["confirmed"]]
    g = _gtm()
    byclass = {}
    for r in g["all"]:
        byclass[r["cust"]["label"]] = byclass.get(r["cust"]["label"], 0) + 1
    neg = sum(1 for r in g["all"] for s in r["a"].get("signals", []) if s.get("about") == "common_room" and s.get("polarity") == "negative")
    paths = sum(1 for r in g["all"] for i in r["a"].get("intros", []) if i["kind"] == "affiliation")
    ntk = sum(1 for r in g["tier1"] + g["tier2"] + g["tier3"] if toolkit.bespoke(r["key"]))
    lst = g["tier1"] + g["tier2"] + g["tier3"]
    cov = {k: sum(1 for r in lst if (r["a"].get("live", {}).get(k) or {}).get("value")) for k in ("headquarters", "employee_count", "industry", "core_product", "revenue")}
    return render_template("intel_overview.html", g=g, lst=lst, cov=cov, byclass=byclass, neg=neg, paths=paths, ntk=ntk, stages=stages, total=len(accounts), verified=len(ver), queue=len(queue),
                           current=sum(1 for a in accounts if a["status"] == intel.CURRENT), historical=sum(1 for a in accounts if a["status"] == intel.HISTORICAL),
                           conflicting=sum(1 for a in accounts if a["status"] == intel.CONFLICT),
                           people=sum(1 for a in queue if a.get("looks_like_person")), top=top, active="overview",
                           last_scraped=max([a.get("last_scraped_at") or "" for a in accounts] or [""]),
                           assessed=sum(1 for a in ver if a["category"] != "Insufficient evidence"))


@bp.route("/companies")
def companies():
    accounts = _accounts()
    q = (request.args.get("q") or "").strip().lower()[:80]
    view = request.args.get("view") if request.args.get("view") in ("verified", "queue", "all") else "verified"
    sort = request.args.get("sort") if request.args.get("sort") in SORTS else "priority"
    ready = request.args.get("ready") == "1"
    rows = [a for a in accounts if (view == "all" or (view == "verified" and a["confirmed"]) or (view == "queue" and not a["confirmed"]))]
    if q:
        rows = [a for a in rows if q in " ".join([a["name"], a["domain"] or "", a["industry"], a["geo"]]).lower()]
    if request.args.get("geo"):
        rows = [a for a in rows if request.args["geo"].lower() in a["geo"].lower()]
    if request.args.get("industry"):
        rows = [a for a in rows if request.args["industry"].lower() in a["industry"].lower()]
    if ready:
        rows = [a for a in rows if a["readiness"]["ready"]]
    f = {k: request.args.get(k, "") for k in ("tenure", "conf", "health", "switching", "seniority", "function", "involvement", "size")}
    if f["tenure"]:
        rows = [a for a in rows if a["tenure"]["bucket"] == f["tenure"]]
    if f["conf"]:
        rows = [a for a in rows if a["status_confidence"] == f["conf"]]
    if f["health"]:
        rows = [a for a in rows if a["product_health"]["label"] == f["health"]]
    if f["switching"]:
        rows = [a for a in rows if a["switching"]["category"] == f["switching"]]
    if f["seniority"]:
        rows = [a for a in rows if any(c["role"]["seniority"] == f["seniority"] for c in a["contacts"])]
    if f["function"]:
        rows = [a for a in rows if any(f["function"].lower() in c["role"]["function"].lower() for c in a["contacts"])]
    if f["involvement"]:
        rows = [a for a in rows if any(c["involvement"] == f["involvement"] for c in a["contacts"])]
    if f["size"]:
        lo, hi = {"small": (0, 200), "mid": (200, 1000), "large": (1000, 10 ** 9)}.get(f["size"], (0, 10 ** 9))
        rows = [a for a in rows if a["size"] and lo <= a["size"] < hi]
    counts = {"verified": sum(1 for a in accounts if a["confirmed"]), "queue": sum(1 for a in accounts if not a["confirmed"]), "all": len(accounts)}
    return render_template("intel_companies.html", rows=_sort(rows, sort), view=view, sort=sort, sorts=SORTS, q=q, ready=ready, counts=counts,
                           geo=request.args.get("geo", ""), industry=request.args.get("industry", ""), active="companies", f=f,
                           tenure_buckets=list(tenure.BUCKETS), involvement=contacts.INVOLVEMENT)


@bp.route("/company")
def company():
    a = _one(request.args.get("key", ""))
    leads = [l for l in db.all_leads(light=True) if a["domain"] and l.get("domain") == a["domain"] and not l.get("archived")]
    for l in leads:
        l["target"], l["target_why"] = intel.target_role(l.get("contact_title"))
    for c in a["contacts"]:
        c["draft"] = contacts.draft(c, a["name"])
    with db.connect() as conn:
        history = conn.rows("SELECT * FROM ra_status_history WHERE account_key = ? ORDER BY at DESC", [a["key"]])
    return render_template("intel_company.html", a=a, leads=leads, fields=intel.FIELDS, kinds=intel.KIND_LABEL, evidence_types=intel.EVIDENCE_TYPES, active="companies",
                           tclasses=tenure.CLASSES, ttypes=tenure.EVIDENCE_TYPES, ptypes=health.PRODUCT_TYPES, stypes=health.SWITCH_TYPES, ctypes=health.CONTEXT_TYPES,
                           polarity=health.POLARITY, basis=health.BASIS, involvement=contacts.INVOLVEMENT, stages=contacts.STAGES, all_types=health.ALL_TYPES, history=history,
                           about=health.ABOUT, classes=health.CLASS_OF, coverage_dims=health.COVERAGE_DIMS, date_bases=tenure.DATE_BASES)


def _back(key):
    return redirect(url_for("intel.company", key=key))


@bp.post("/company/fact")
def save_fact():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.add_fact(conn, key, request.form.get("field", ""), request.form.get("value", ""), request.form.get("source_url", ""),
                           request.form.get("source_date", ""), request.form.get("confidence", "low"), request.form.get("kind", "fact"), "manual")
        flash("Saved. The earlier value stays in the history.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


@bp.post("/company/evidence")
def save_evidence():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.add_evidence(conn, key, request.form.get("url", ""), request.form.get("evidence_type", ""), request.form.get("evidence_date", ""),
                               request.form.get("confidence", "low"), request.form.get("stance", ""), request.form.get("note", ""), "manual", request.form.get("usage_date") or None)
        flash("Evidence added. The verification status was recalculated.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


@bp.post("/company/signal")
def save_signal():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            health.add_signal(conn, key, request.form.get("signal_type", ""), request.form.get("summary", ""), request.form.get("source_url", ""),
                              request.form.get("published", ""), request.form.get("polarity", "neutral"), request.form.get("basis", "inference"),
                              request.form.get("confidence", "low"), request.form.get("relevance", ""), request.form.get("interpretation", ""),
                              request.form.get("retrieved_at", ""), "manual", request.form.get("about", ""), request.form.get("workflow", ""), request.form.get("validate_question", ""))
        flash("Signal added.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


@bp.post("/company/tenure")
def save_tenure():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            months = request.form.get("stated_duration_months", "").strip()
            tenure.add(conn, key, request.form.get("classification", ""), request.form.get("source_url", ""), request.form.get("adoption_date", ""),
                       request.form.get("usage_date", ""), request.form.get("source_published", ""), int(months) if months.isdigit() else None,
                       request.form.get("evidence_type", "other"), request.form.get("quote", ""), request.form.get("confidence", "low"), request.form.get("retrieved_at", ""), "manual",
                       request.form.get("date_basis", ""))
        flash("Tenure evidence saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


@bp.post("/company/contact")
def save_contact():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            if request.form.get("id"):
                contacts.update_contact(conn, request.form["id"], request.form)
            else:
                f = request.form
                contacts.add_contact(conn, key, f.get("name"), f.get("title"), f.get("linkedin", ""), f.get("email", ""), f.get("email_source", ""), f.get("employment_verification", ""),
                                     f.get("involvement", "unknown"), f.get("involvement_evidence", ""), f.get("evidence_url", ""), f.get("workflows", ""), f.get("interview_relevance", ""),
                                     origin="manual")
        flash("Contact saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(request.form.get("next") or url_for("intel.company", key=key))


@bp.post("/contact/stage")
def contact_stage():
    _csrf_ok()
    try:
        with db.connect() as conn:
            intel.init(conn)
            contacts.set_stage(conn, request.form.get("id", ""), request.form.get("stage", ""))
    except ValueError as e:
        flash(str(e), "error")
    return redirect(request.form.get("next") or url_for("intel.outreach"))


@bp.post("/company/coverage")
def save_coverage():
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            health.log_coverage(conn, key, request.form.get("dimension", ""), request.form.get("outcome", ""), request.form.get("sources", ""), request.form.get("note", ""), "manual")
        flash("Research angle recorded.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


@bp.post("/theme")
def save_theme():
    _csrf_ok()
    try:
        f = request.form
        with db.connect() as conn:
            intel.init(conn)
            health.add_theme(conn, f.get("area"), f.get("theme"), f.get("polarity", "neutral"), f.get("summary"), f.get("source_url"), f.get("source_type", "review_site"),
                             f.get("published", ""), f.get("confidence", "low"), f.get("basis", "inference"), f.get("workflow", ""), f.get("relevance", ""),
                             f.get("validate_question", ""), int(f.get("evidence_count") or 1), "", "manual")
        flash("Product finding saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.health"))


@bp.post("/company/health")
def save_health():
    _csrf_ok()
    key = request.form.get("key", "")
    with db.connect() as conn:
        intel.init(conn)
        intel.set_health_researched(conn, key, request.form.get("done") == "1")
    flash("Customer health research marked " + ("complete." if request.form.get("done") == "1" else "incomplete."), "ok")
    return _back(key)


@bp.route("/compare", methods=["GET", "POST"])
def compare():
    if request.method == "POST":
        _csrf_ok()
        try:
            with db.connect() as conn:
                intel.add_compare(conn, request.form.get("dimension", ""), request.form.get("common_room", ""), request.form.get("reodev", ""),
                                  request.form.get("cr_source", ""), request.form.get("reo_source", ""), request.form.get("confidence", "low"),
                                  request.form.get("kind", "fact"), "manual")
            flash("Comparison row saved.", "ok")
        except ValueError as e:
            flash(str(e), "error")
        return redirect(url_for("intel.compare"))
    with db.connect() as conn:
        intel.init(conn)
        rows = conn.rows("SELECT * FROM ra_compare WHERE COALESCE(superseded, 0) = 0 ORDER BY dimension")
    return render_template("intel_compare.html", rows=rows, kinds=intel.KIND_LABEL, active="compare", dimensions=COMPARE_DIMENSIONS)


COMPARE_DIMENSIONS = ["Product capabilities", "Feature differences", "Customer base and segments", "Company size and geographic presence", "Primary buyer personas and end users",
                      "Industry focus and use cases", "Pricing and packaging", "Customer reviews and ratings", "Recurring complaints", "Analyst coverage (Gartner, IDC and others)",
                      "Positioning and differentiation"]


@bp.route("/health", endpoint="health")
def health_page():
    accounts = [a for a in _accounts() if a["confirmed"]]
    rows = sorted(accounts, key=lambda a: (not a["signals"], a["name"].lower()))
    with db.connect() as conn:
        intel.init(conn)
        themes = conn.rows("SELECT * FROM ra_themes ORDER BY independent DESC, area, created_at DESC")
    return render_template("intel_health.html", rows=rows, types=health.ALL_TYPES, active="health", weights=health.WEIGHTS, labels=health.WEIGHT_LABEL,
                           researched=sum(1 for a in accounts if a["health_done"]), polarity=health.POLARITY, basis=health.BASIS, themes=themes, areas=health.THEME_AREAS,
                           classes=health.CLASS_OF)


@bp.route("/priority")
def priority():
    return redirect(url_for("intel.outreach"))


@bp.route("/usecases")
def usecases_page():
    """Per company: what they use Common Room for, which team, and who on that team to talk to."""
    team = request.args.get("team", "").strip()
    only = request.args.get("show", "")
    rows = []
    for a in board_rows(_accounts()):
        ucs = a.get("usecases", [])
        tm = usecases.teams(ucs)
        people = [c for c in a["contacts"] if c.get("team") and c["stage"] != "disqualified"]
        people.sort(key=lambda c: ({"Strong": 0, "Possible": 1}.get(c["interview_fit"], 2), {"junior": 0, "mid": 1, "senior": 2}.get(c.get("seniority_band") or "", 1)))
        row = dict(a, uc_teams=tm, uc_people=people, uc_documented=[u for u in ucs if u["status"] == "documented"], uc_hyp=[u for u in ucs if u["status"] == "hypothesis"])
        if team and team.lower() not in [t[0].lower() for t in tm]:
            continue
        if only == "people" and not people:
            continue
        if only == "documented" and not row["uc_documented"]:
            continue
        rows.append(row)
    all_teams = sorted({t[0] for a in board_rows(_accounts()) for t in usecases.teams(a.get("usecases", []))})
    rows.sort(key=lambda a: (not a["uc_people"], not a["uc_documented"], a["name"].lower()))
    researched = sum(1 for a in rows if a["usecases"] or a.get("uc_notes"))
    return render_template("intel_usecases.html", rows=rows, all_teams=all_teams, team=team, show=only, active="usecases", bands=usecases._BAND, types=usecases.SOURCE_TYPES, researched=researched)


@bp.route("/usecases.csv")
def usecases_csv():
    import app as app_module
    rows = []
    for a in board_rows(_accounts()):
        for u in a.get("usecases", []):
            rows.append({"company": a["name"], "use_case": u["use_case"], "status": u["status"], "team": u["team"], "team_basis": u["team_basis"], "workflow": u["workflow"],
                         "independent_source": "yes" if u["independent"] else "no (vendor self-reported)", "confidence": u["confidence"], "source": u["source_url"], "published": u["published"],
                         "quote": u["quote"], "validate_question": u["validate_question"]})
    return app_module._csv(rows, ["company", "use_case", "status", "team", "team_basis", "workflow", "independent_source", "confidence", "source", "published", "quote", "validate_question"], "common-room-use-cases.csv")


@bp.route("/linkedin")
def linkedin_sheet():
    """Junior and mid-level people on the team that uses the tool, with the connection note to paste. Nothing is sent from here."""
    rows = []
    for a in board_rows(_accounts()):
        for c in a["contacts"]:
            if c.get("team") and c.get("seniority_band") in ("junior", "mid") and c["stage"] != "disqualified":
                rows.append({"company": a["name"], "c": c, "note": contacts.draft(c, a["name"])["linkedin_note"]})
    rows.sort(key=lambda r: (not (r["c"].get("location") or "").lower().count("india"), {"Strong": 0, "Possible": 1}.get(r["c"]["interview_fit"], 2), r["company"].lower()))
    counts = {k: sum(1 for r in rows if (r["c"].get("linkedin_status") or "") == k) for k in contacts.LINKEDIN_STATUS}
    show = request.args.get("show", "send")
    want = {"send": "", "requested": "requested", "accepted": "accepted", "skipped": "skipped"}.get(show, "")
    rows = [r for r in rows if (r["c"].get("linkedin_status") or "") == want]
    return render_template("intel_linkedin.html", rows=rows, active="linkedin", counts=counts, show=show, labels=contacts.LINKEDIN_STATUS)


@bp.post("/linkedin/mark")
def linkedin_mark():
    """Record a connection request as sent, accepted or skipped (or back to 'to send'). Used by the buttons on the sheet; nothing is sent to LinkedIn."""
    _csrf_ok()
    try:
        with db.connect() as conn:
            intel.init(conn)
            contacts.set_linkedin(conn, request.form.get("id", ""), request.form.get("status", ""))
    except ValueError as e:
        return {"ok": False, "error": str(e)}, 400
    return {"ok": True}


@bp.route("/reo-inputs")
def reo_inputs_page():
    return render_template("intel_reo_inputs.html", items=reo_inputs.ITEMS, effects=reo_inputs.EFFECTS, received=reo_inputs.RECEIVED, source=reo_inputs.SOURCE, items2=reo_inputs.ITEMS_2, effects2=reo_inputs.EFFECTS_2, received2=reo_inputs.RECEIVED_2, source2=reo_inputs.SOURCE_2, active="reo")


_GTM_CACHE = {"t": 0.0, "g": None}
GTM_TTL = 20.0   # seconds: pages that all need the full ranking reuse one computation; any save clears it


@bp.after_request
def _clear_cache_after_write(resp):
    from flask import request as _rq
    if _rq.method not in ("GET", "HEAD", "OPTIONS"):
        _GTM_CACHE["g"] = None
    return resp


def _gtm():
    import time
    import os
    import pipeline_io
    ident = (os.getenv("DATABASE_URL") or str(pipeline_io.DATA_DIR))   # a different database is a different cache
    if _GTM_CACHE["g"] is not None and _GTM_CACHE.get("id") == ident and time.monotonic() - _GTM_CACHE["t"] < GTM_TTL:
        return _GTM_CACHE["g"]
    g = _gtm_fresh()
    _GTM_CACHE.update(t=time.monotonic(), g=g, id=ident)
    return g


def _gtm_fresh():
    """The universe is Reo.Dev's official account list. Every listed organisation is ranked; a Common Room customer we found that is not on the list is shown apart,
    and nothing else is silently dropped (people, duplicates and unlisted weak candidates are listed with the reason)."""
    with db.connect() as conn:
        intel.init(conn)
        accounts = _on_list(intel.load_all(conn))
        man = reo_customers.manual(conn)
        toolkit.set_auto(toolkit_auto.load_all(conn))
    other, rows = [], []
    for a in board_rows(accounts, all_rows=True):
        for x in a.get("also", []):
            other.append({"name": x["name"], "domain": x["domain"], "type": "Duplicate record", "reason": f"Same organisation as {a['name']}; folded into one row", "source": ""})
        rows.append(a)
    return gtm.build(rows, man, other_records=other)


@bp.route("/gtm")
def gtm_page():
    """Acquisition-eligible ranked accounts by tier, the existing-customer and overlap views, and the score breakdown for one company."""
    g = _gtm()
    show = request.args.get("show", "tier1")
    groups = {"tier1": g["tier1"], "tier2": g["tier2"], "tier3": g["tier3"], "queue": g["queue"], "review": g["review"], "excluded": g["excluded"], "intros": g["tier1"] + g["tier2"] + g["tier3"]}
    rows = groups.get(show, g["tier1"])
    open_key = request.args.get("open", "")
    detail = next((r for r in g["all"] if r["key"] == open_key), None)
    tk, gate = None, []
    if detail:
        with db.connect() as conn:
            toolkit_store.init(conn)
            tk = toolkit_store.latest(conn, detail["key"])
            gate = toolkit_store.send_gate(conn, tk["id"], detail) if tk else []
    block = toolkit.blockers(detail) if detail else []
    return render_template("intel_gtm.html", g=g, rows=rows, show=show, detail=detail, intro_status=intros.path_status, tk=tk, gate=gate, block=block, tk_labels=toolkit_store.LABEL, active="gtm", tier_sizes=(gtm.TIER1, gtm.TIER2_MAX), weights=gtm.WEIGHTS, statuses=reo_customers.STATUS, label_excluded=reo_customers.LABEL_EXCLUDED)


def _net(conn, r):
    """Everything the playbook needs for one ranked company row: leaders, stakeholders, candidate and stored paths, ranked routes and logged activity."""
    network.init(conn)
    network.seed_supplied(conn)
    leaders_ = network.leaders(conn)
    committee_ = network.committee(conn, r["key"])
    pf = network.person_facts(conn, r["key"])
    cands = network.find_edges(leaders_, pf, committee_)
    stored = [dict(e) for e in conn.rows("SELECT * FROM ra_network_edges WHERE account_key = ? AND superseded = 0 ORDER BY created_at", [r["key"]])]
    names = {l["id"]: l["name"] for l in leaders_}
    for e in stored:
        e["leader"] = names.get(e["leader_id"], "")
        e["person"] = e["target_person"]
        e["label"] = network.label_for(e)
    routes = network.rank_routes(r["key"], committee_, cands, stored, names)
    for rt in routes:
        rt["score_dims"] = [(network.ROUTE_LABELS[k], round(v * 100), network.ROUTE_WEIGHTS[k]) for k, v in rt["dims"].items()]
    return {"leaders": leaders_, "committee": committee_, "pfacts": pf, "candidates": cands, "stored": stored, "routes": routes, "activity": network.activity(conn, r["key"])}


@bp.route("/playbook/<key>")
def playbook_page(key):
    """The founder-led playbook for one company: best route, who to approach, what to say and the four-week plan."""
    g = _gtm()
    r = _row(g, key)
    with db.connect() as conn:
        net = _net(conn, r)
        tk = toolkit_store.latest(conn, key)
    pb = playbook.build(r, net)
    return render_template("intel_playbook.html", r=r, pb=pb, net=net, tk=tk, active="gtm", rel_types=network.REL_TYPES, kinds=network.LEADER_KINDS, steps=network.ACTIVITY, step_label=network.ACTIVITY_LABEL, labels=network.LABELS)


@bp.post("/playbook/<key>/<action>")
def playbook_action(key, action):
    """log | leader-fact | edge | confirm | stakeholder. Everything needs a source or a named confirmer; nothing is sent."""
    _csrf_ok()
    f = request.form
    try:
        with db.connect() as conn:
            network.init(conn)
            if action == "log":
                network.log(conn, key, f.get("step", ""), f.get("person", ""), f.get("note", ""), "dashboard user")
            elif action == "leader-fact":
                network.add_fact(conn, f.get("leader_id", ""), f.get("kind", ""), f.get("org", ""), f.get("detail", ""), f.get("start", ""), f.get("end", ""), f.get("source_url", ""), f.get("quote", ""),
                                 f.get("status", "unverified"), f.get("note", ""), "dashboard user")
            elif action == "edge":
                network.add_edge(conn, key, f.get("leader_id", ""), f.get("target_person", ""), f.get("relationship_type", ""), f.get("via_person", ""), f.get("via_org", ""), f.get("source_url", ""),
                                 f.get("evidence", ""), f.get("dates", ""), "potential", f.get("confidence", "low"), "dashboard user")
            elif action == "confirm":
                network.confirm_access(conn, f.get("edge_id", ""), f.get("who", ""), f.get("note", ""))
            elif action == "stakeholder":
                network.add_committee(conn, key, f.get("name", ""), f.get("title", ""), f.get("role_in_buying", ""), f.get("why", ""), f.get("source_url", ""), f.get("quote", ""), f.get("published", ""), "unknown", "dashboard user")
            else:
                abort(404)
        flash("Saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.playbook_page", key=key) + "#" + ("log" if action == "log" else "net"))


@bp.post("/intro/reo")
def intro_reo():
    """Record which Reo.Dev leader shares a verified affiliation, with where you confirmed it. That is what turns a potential path into a verified one."""
    _csrf_ok()
    try:
        with db.connect() as conn:
            intel.init(conn)
            intros.set_reo_contact(conn, request.form.get("id", ""), request.form.get("name", ""), request.form.get("source", ""))
        flash("Saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.gtm_page", show="intros", open=request.form.get("key", "")) + "#d")


@bp.post("/overlap/mark")
def overlap_mark():
    """Record a person's finding about whether a company is already a Reo.Dev customer. A source is required."""
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            reo_customers.mark(conn, key, request.form.get("status", ""), request.form.get("source", ""), request.form.get("note", ""), "dashboard")
        flash("Saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.gtm_page", open=key, show=request.form.get("show", "tier1")))


def _row(g, key):
    r = next((x for x in g["all"] if x["key"] == key), None)
    if not r:
        abort(404, "We could not find that company.")
    return r


@bp.post("/toolkit/<action>")
def toolkit_action(action):
    """generate | save | approve | send | outcome. Human approval is required; send never simulates delivery."""
    _csrf_ok()
    key = request.form.get("key", "")
    g = _gtm()
    r = _row(g, key)
    show = request.form.get("show", "tier1")
    try:
        with db.connect() as conn:
            toolkit_store.init(conn)
            t = toolkit_store.latest(conn, key)
            if action == "generate":
                toolkit_store.generate(conn, r)
                flash("Toolkit draft created. Pick the reader you will write to, fill the highlighted placeholders, then approve it.", "ok")
            elif t is None:
                raise ValueError("Create the toolkit draft first")
            elif action == "use":
                b = toolkit.bespoke(key)
                idx = int(request.form.get("idx", "0") or 0)
                if not b or not (0 <= idx < len(b["emails"])):
                    raise ValueError("That email does not exist")
                e = b["emails"][idx]
                toolkit_store.edit(conn, t["id"], e["subject"], e["body"], e["to_name"], "", "")
                flash(f"Draft now addresses {e['to_name']}. Fill the highlighted placeholders and add a recipient address from a public source.", "ok")
            elif action == "save":
                toolkit_store.edit(conn, t["id"], request.form.get("subject", ""), request.form.get("body", ""), request.form.get("recipient_name", ""),
                                   request.form.get("recipient_email", ""), request.form.get("recipient_source", ""))
                flash("Saved. An edited toolkit must be approved again.", "ok")
            elif action == "approve":
                toolkit_store.approve(conn, t["id"], "dashboard user")
                flash("Approved. Sending still requires every check to pass.", "ok")
            elif action == "send":
                why = toolkit_store.send_gate(conn, t["id"], r)
                if why:
                    raise ValueError("Not sent. " + "; ".join(why) + ".")
                raise ValueError("Not sent: no email integration is wired in yet.")   # unreachable until an integration exists; never reports a delivery that did not happen
            elif action == "outcome":
                toolkit_store.set_outcome(conn, t["id"], request.form.get("status", ""), request.form.get("note", ""))
                flash("Outcome recorded.", "ok")
            else:
                abort(404)
    except ValueError as e:
        flash(str(e), "error")
    if request.form.get("back") == "toolkit":
        return redirect(url_for("intel.toolkit_page", key=key) + "#approve")
    return redirect(url_for("intel.gtm_page", open=key, show=show) + "#t")


def _md(text):
    """Render the internal brief (our own markdown) as HTML. Text from web pages is escaped first so nothing in it can run."""
    import markdown
    from markupsafe import Markup
    safe = (text or "").replace("&", "&amp;").replace("<", "&lt;")
    return Markup(markdown.markdown(safe, extensions=["extra", "sane_lists"]))


def _email_html(body):
    """An email as readable paragraphs, with every [placeholder] highlighted so nothing is sent unfilled."""
    import re
    from markupsafe import Markup, escape
    paras = [p for p in (body or "").replace("\r", "").split("\n\n") if p.strip()]
    out = []
    for p in paras:
        t = str(escape(p)).replace("\n", "<br>")
        out.append("<p>" + re.sub(r"\[([^\]]+)\]", r"<mark>[\1]</mark>", t) + "</p>")
    return Markup("".join(out))


@bp.route("/messaging")
def messaging_page():
    """Messaging patterns that work in this market and the angles to use (email, LinkedIn, ads), by persona and region. The text is in messaging_research.json: sourced patterns, and angles drafted by us from them
    and from what Reo.Dev told us. Nothing here is sent; figures Reo.Dev has not confirmed are shown as [placeholders]."""
    try:
        M = json.loads((Path(__file__).resolve().parent / "messaging_research.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        M = {}
    blank = lambda x: {k: blank(v) for k, v in x.items()} if isinstance(x, dict) else [blank(v) for v in x] if isinstance(x, list) else ("" if x is None else x)
    return render_template("intel_messaging.html", active="messaging", M=blank(M))


@bp.route("/market")
def market_page():
    """Positioning of Reo.Dev against Common Room, the market, and what the 213 listed accounts look like (region, industry, developer footprint). The researched text is in market_research.json
    (sourced, with vendor claims marked); the account figures are computed live from the research record."""
    import market_regions
    g = _gtm()
    rows = g["tier1"] + g["tier2"] + g["tier3"]
    fact = lambda r, k: ((r["a"].get("live") or {}).get(k) or {}).get("value") or ""
    ind = {}
    for r in rows:
        v = fact(r, "industry").split(",")[0].split("/")[0].strip().title()
        ind[v or "Unknown"] = ind.get(v or "Unknown", 0) + 1
    has = lambda pat, k: sum(1 for r in rows if re.search(pat, fact(r, k), re.I))
    footprint = [("Public docs or developer pages", has(r"docs", "developer_product")), ("Packages with 100k+ weekly downloads", has(r"(npm|PyPI) [\d,]{7,}", "developer_product")),
                 ("Community channel linked (Discord, Slack, forum, Discussions)", has(r"Discord|Slack|Forum|Discussions", "community_footprint")), ("GitHub organisation found", has(r".", "github_presence")),
                 ("Hiring DevRel or community roles now", has(r"DevRel/community roles: [1-9]", "hiring_signals")), ("Runs visitor-identification or intent tools", has(r"intent tools", "gtm_stack")),
                 ("Recent funding or leadership change on record", has(r"raised|series [a-z]|funding|appointed", "why_now"))]
    try:
        research = json.loads((Path(__file__).resolve().parent / "market_research.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        research = {}
    blank = lambda x: {k: blank(v) for k, v in x.items()} if isinstance(x, dict) else [blank(v) for v in x] if isinstance(x, list) else ("" if x is None else x)
    research = blank(research)   # a missing figure shows as blank, never as the word None
    return render_template("intel_market.html", active="market", research=research, regions=market_regions.breakdown(rows), industries=sorted(ind.items(), key=lambda kv: -kv[1])[:12], footprint=footprint, total=len(rows))



@bp.route("/toolkits")
def toolkits_index():
    """Every account that has a sales toolkit, with where it stands: not started, draft, approved, sent."""
    g = _gtm()
    with db.connect() as conn:
        toolkit_store.init(conn)
        saved = {r["account_key"]: dict(r) for r in conn.rows("SELECT * FROM ra_toolkits WHERE superseded = 0")}
    rows = []
    for r in g["tier1"] + g["tier2"] + g["tier3"]:
        b = toolkit.bespoke(r["key"])
        if not b:
            continue
        rows.append({"r": r, "b": b, "t": saved.get(r["key"])})
    return render_template("intel_toolkits.html", rows=rows, g=g, labels=toolkit_store.LABEL, active="toolkits")


@bp.post("/toolkit-write")
def toolkit_write():
    """Write this account's toolkit automatically (needs a model key on this deployment). The draft is checked in code and refused, not saved, if it fails."""
    import llm
    _csrf_ok()
    key = request.form.get("key", "")
    r = _row(_gtm(), key)
    try:
        if llm.provider() == "gemini" and not os.getenv("GEMINI_API_KEY") or (llm.provider() == "openrouter" and not os.getenv("OPENROUTER_API_KEY")):
            raise ValueError("This site has no model key. Run `python make_toolkits.py --key " + key + "` on a computer with GEMINI_API_KEY in .env, or add the key to this deployment.")
        d = toolkit_auto.generate(r)
        with db.connect() as conn:
            toolkit_auto.save(conn, key, d, llm.provider())
        flash("The toolkit was written and checked. Read it before you use it.", "ok")
    except (ValueError, RuntimeError) as e:
        flash(str(e), "error")
    return redirect(url_for("intel.toolkit_page", key=key))


@bp.route("/sales-toolkit/<key>")
def toolkit_page(key):
    """One account's sales toolkit on a single readable page: the argument, an email per reader, the brief the prospect gets, the approval steps and the internal brief."""
    from urllib.parse import quote
    g = _gtm()
    r = _row(g, key)
    b = toolkit.bespoke(key)
    block = toolkit.blockers(r)
    with db.connect() as conn:
        toolkit_store.init(conn)
        tk = toolkit_store.latest(conn, key)
        gate = toolkit_store.send_gate(conn, tk["id"], r) if tk else []
    sections = []
    if not block:
        try:
            sections = toolkit.external_sections(r)
        except ValueError as e:
            block = block + [str(e)]
    emails = []
    for i, e in enumerate((b or {}).get("emails", [])):
        emails.append(dict(e, i=i, html=_email_html(e["body"]), mailto="mailto:?subject=" + quote(e["subject"]) + "&body=" + quote(e["body"])))
    draft_html = _email_html(tk["email_body"]) if tk else ""
    return render_template("intel_toolkit.html", r=r, b=b, block=block, tk=tk, gate=gate, sections=sections, emails=emails, draft_html=draft_html,
                           internal=_md(toolkit.internal_brief(r)), labels=toolkit_store.LABEL, active="toolkits")


@bp.route("/toolkit/<key>/<what>")
def toolkit_view(key, what):
    """Preview the internal brief or the external toolkit, or download the PDF."""
    from flask import Response
    g = _gtm()
    r = _row(g, key)
    if what == "internal":
        return Response(toolkit.internal_brief(r), mimetype="text/plain; charset=utf-8")
    if what == "external.pdf":
        try:
            return Response(toolkit.pdf_bytes(r), mimetype="application/pdf", headers={"Content-Disposition": f"inline; filename={key}-toolkit.pdf"})
        except ValueError as e:
            abort(409, "External toolkit blocked: " + str(e))
    abort(404)


def _ev_rows(g):
    ev = []
    for r in g["all"]:
        a = r["a"]
        for e in a["evidence"]:
            ev.append([r["name"], "Customer evidence: " + (e.get("evidence_type") or ""), e.get("note") or "", e.get("url"), e.get("evidence_date") or "", "", e.get("confidence") or ""])
        for u in a.get("usecases", []):
            ev.append([r["name"], "Use case (" + u["status"] + "): " + u["use_case"], u["quote"] or u["validate_question"], u["source_url"], u["published"] or "undated", "yes" if u["independent"] else "no (vendor self-reported)", u["confidence"]])
        for f in a["facts_all"]:
            if not f.get("superseded") and f.get("source_url"):
                ev.append([r["name"], "Profile fact: " + f["field"], f["value"], f["source_url"], f.get("source_date") or "", "", f.get("confidence") or ""])
    return ev


def _xlsx(which, name):
    from flask import Response
    g = _gtm()
    data = gtm_export.build(g, _ev_rows(g), ra_common.today(), which)
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename={name}"})


@bp.route("/gtm.xlsx")
def gtm_xlsx():
    return _xlsx("all", "reo-gtm-prospects.xlsx")


@bp.route("/customer-universe.xlsx")
def customer_universe_xlsx():
    """Every discovered record with its Common Room evidence, confidence and research status."""
    return _xlsx("universe", "Customer-Universe.xlsx")


@bp.route("/target-accounts.xlsx")
def target_accounts_xlsx():
    """ICP scoring, Tier 1, Tier 2, Tier 3, overlap, signals and contacts."""
    return _xlsx("targets", "Prioritized-Target-Accounts.xlsx")


@bp.route("/top5.pdf")
def top5_pdf():
    from flask import Response
    return Response(deliverables.top5_pdf(_gtm()), mimetype="application/pdf", headers={"Content-Disposition": "inline; filename=Top-5-Opportunity-Brief.pdf"})


@bp.route("/execution-playbook.pdf")
def execution_playbook_pdf():
    from flask import Response
    return Response(deliverables.playbook_pdf(_gtm()), mimetype="application/pdf", headers={"Content-Disposition": "inline; filename=GTM-Execution-Playbook.pdf"})


@bp.route("/execution")
def execution_page():
    """The campaign view: funnel, a play for each tier, the eight-week timeline, and the tracker of owner, next action, status and results."""
    g = _gtm()
    with db.connect() as conn:
        execution_store.init(conn)
        rows = execution_store.load(conn)
    pool = g["tier1"] + g["tier2"] + g["tier3"]
    for r in pool:
        r["segment"] = strategy.segment_of(r)
    tier_open = request.args.get("tier", "1")
    shown = {"1": g["tier1"], "2": g["tier2"], "3": g["tier3"]}.get(tier_open, g["tier1"])
    segs = {}
    for r in g["tier2"]:
        segs.setdefault(r["segment"], []).append(r["name"])
    return render_template("intel_execution.html", g=g, rows=rows, shown=shown, tier_open=tier_open, kp=execution_store.kpis(rows), strategy=strategy, store=execution_store,
                           seqs=[strategy.sequence(s) for s in [x for x, _ in strategy.SEGMENTS] + ["Other"] if s in segs], segs=segs, active="execution")


@bp.post("/execution/save")
def execution_save():
    _csrf_ok()
    f = request.form
    key = f.get("key", "")
    try:
        g = _gtm()
        _row(g, key)
        with db.connect() as conn:
            execution_store.save(conn, key, f.get("owner", ""), f.get("next_action", ""), f.get("due_date", ""), f.get("outreach_status", "not_started"), f.get("response", ""),
                                 f.get("meeting_outcome", "none"), f.get("opp_stage", "none"), f.get("value", ""), f.get("value_kind", "assumed"), f.get("reason", ""), f.get("reason_source", ""))
        flash("Saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.execution_page", tier=f.get("tier", "1")) + "#" + key)


@bp.route("/primary")
def primary():
    return redirect(url_for("intel.outreach"))


@bp.route("/export.csv")
def export_csv():
    import app as app_module
    accounts = _sort(_accounts(), "priority")
    view = request.args.get("view")
    if view == "verified":
        accounts = [a for a in accounts if a["confirmed"]]
    elif view == "queue":
        accounts = [a for a in accounts if not a["confirmed"]]
    return app_module._csv(list(intel.csv_rows(accounts)), intel.csv_columns(), "common-room-customers.csv")


@bp.route("/verification")
def verification():
    accounts = _sort(_accounts(), "status")
    return render_template("intel_verification.html", rows=accounts, active="verification",
                           counts={k: sum(1 for a in accounts if a["status"] == k) for k in intel.STATUS_ORDER})


@bp.route("/tenure")
def tenure_page():
    accounts = [a for a in _accounts() if a["confirmed"]]
    bucket = request.args.get("bucket", "")
    cls = request.args.get("classification", "")
    rows = [a for a in accounts if (not bucket or a["tenure"]["bucket"] == bucket) and (not cls or a["tenure"]["classification"] == cls)]
    rows.sort(key=lambda a: (a["tenure"]["classification"] == "Unknown", -(a["tenure"].get("years_since") or 0), a["name"].lower()))
    return render_template("intel_tenure.html", rows=rows, active="tenure", buckets=list(tenure.BUCKETS), classes=list(tenure.CLASSES.values()) + ["Unknown"], bucket=bucket, cls=cls,
                           found=sum(1 for a in accounts if a["tenure"]["classification"] != "Unknown"), total=len(accounts), hypotheses=tenure.BUCKETS)


def _outreach_rows(only_junior, q):
    rank = {r["key"]: r["rank"] for r in _gtm()["all"]}
    rows = []
    for a in _accounts():
        for c in a["contacts"]:
            if c.get("stage") == "disqualified" or (only_junior and c.get("seniority_band") != "junior"):
                continue
            if q and q.lower() not in (c["name"] + " " + (c["title"] or "") + " " + a["name"]).lower():
                continue
            rows.append({"rank": rank.get(a["key"]) or 9999, "company": a["name"], "key": a["key"], "name": c["name"], "title": c["title"] or "", "team": c.get("team") or "", "level": c.get("seniority_band") or "",
                         "linkedin": c.get("linkedin") or "", "email": c.get("email") or "", "email_source": c.get("email_source") or "", "source": c.get("evidence_url") or "", "found_by": c.get("origin") or ""})
    rows.sort(key=lambda r: (r["rank"], r["level"] != "junior", r["name"]))
    return rows


@bp.route("/outreach-list")
def outreach_list():
    """Every contact in one list, junior people first within a company, with LinkedIn link, email when one has a public source, and the page the person was found on."""
    f = {"junior": request.args.get("junior", "1"), "q": request.args.get("q", "")}
    rows = _outreach_rows(f["junior"] == "1", f["q"])
    return render_template("intel_outreach_list.html", rows=rows, f=f, active="outreach_list", with_email=sum(1 for r in rows if r["email"]), with_li=sum(1 for r in rows if r["linkedin"]))


@bp.route("/outreach-list.csv")
def outreach_list_csv():
    import app as app_module
    rows = _outreach_rows(request.args.get("junior", "1") == "1", request.args.get("q", ""))
    return app_module._csv(rows, ["rank", "company", "name", "title", "team", "level", "linkedin", "email", "email_source", "source", "found_by"], "outreach-list.csv")


@bp.route("/contacts")
def contacts_page():
    accounts = [a for a in _accounts() if a["confirmed"]]
    f = {k: request.args.get(k, "") for k in ("priority", "seniority", "involvement", "q")}
    rows = []
    for a in accounts:
        for c in a["contacts"]:
            c = dict(c, company=a["name"], company_key=a["key"], qualified=a["readiness"]["qualified"])
            if f["priority"] and str(c["role"]["priority"]) != f["priority"]:
                continue
            if f["seniority"] and c["role"]["seniority"] != f["seniority"]:
                continue
            if f["involvement"] and c["involvement"] != f["involvement"]:
                continue
            if f["q"] and f["q"].lower() not in (c["name"] + " " + (c["title"] or "") + " " + a["name"]).lower():
                continue
            rows.append(c)
    rows.sort(key=lambda c: ({1: 0, 2: 1, 3: 2, None: 3, 0: 4}[c["role"]["priority"]], c["company"].lower()))
    need = [a for a in accounts if a["readiness"]["qualified"] and len(a["relevant_contacts"]) < 2]
    return render_template("intel_contacts.html", rows=rows, need=need, f=f, active="contacts", involvement=contacts.INVOLVEMENT,
                           seniorities=["Individual contributor", "Manager", "Senior leader", "Executive or founder", "Unknown"])


ALIASES = {"grammarly-com": "superhuman-com", "semgrep-com": "semgrep-dev"}   # Grammarly renamed itself Superhuman (Engadget, 2025-10-29): one organisation, two scraped rows
BOARD_SORTS = {"priority": "Reo.Dev GTM rank", "evidence": "Customer evidence", "tenure": "Tenure evidence", "readiness": "Interview readiness"}


def _canonical(a):
    if a["key"] in ALIASES:
        return ALIASES[a["key"]]
    if a["key"] in ALIASES.values():
        return a["key"]
    d = (a.get("domain") or "").lower()
    if d:   # the same company under two keys or two domains is one organisation
        return "domain:" + reo_list.ALIASES.get(d, d)
    return discover_stem(a["name"])


def discover_stem(name):
    return "stem:" + ra_common.stem(name)


def board_rows(accounts, all_rows=False):
    """Confirmed companies only (the review queue is separate) or, with all_rows, every company, with duplicate rows of one organisation folded into a single row. The row kept is the one with
    the better score; the others are listed on it as 'also recorded as' and stay in the database."""
    groups = {}
    for a in accounts:
        if a["confirmed"] or all_rows:
            groups.setdefault(_canonical(a), []).append(a)
    rows = []
    for g in groups.values():
        g.sort(key=lambda a: (a["key"] not in ALIASES, a["score"], len(a["facts_all"])), reverse=True)   # an alias row never leads its own organisation
        top = dict(g[0])
        top["also"] = [{"key": x["key"], "name": x["name"], "domain": x["domain"]} for x in g[1:]]
        if top["also"]:
            top["contacts"] = list(g[0]["contacts"]) + [c for x in g[1:] for c in x["contacts"]]
            top["relevant_contacts"] = [c for c in top["contacts"] if contacts.relevant(c) and c["stage"] != "disqualified"]
            top["mops_contacts"] = [c for c in top["relevant_contacts"] if c["role"]["priority"] == 1]
            top["growth_contacts"] = [c for c in top["relevant_contacts"] if c["role"]["priority"] == 2]
            top["readiness"] = dict(g[0]["readiness"], qualified=any(x["readiness"]["qualified"] for x in g))
            top["outreach_stage"] = intel.company_stage(top)
        rows.append(top)
    return rows


def _filter_rows(rows, f):
    out = []
    for a in rows:
        if f["status"] == "current" and a["status"] != intel.CURRENT:
            continue
        if f["status"] == "historical" and a["status"] != intel.HISTORICAL:
            continue
        if f["category"] and a["category"] != f["category"]:
            continue
        if f["gaps"] and not next(d for d in a["priority"]["dims"] if d["key"] == "gaps")["known"]:
            continue
        if f["mops"] and not a["mops_contacts"]:
            continue
        if f["growth"] and not a["growth_contacts"]:
            continue
        if f["incomplete"] and not (a["known"] < intel.ENRICH_MIN or len(a["priority"]["unknown"]) >= 3):
            continue
        if f["stage"] and a["outreach_stage"] != f["stage"]:
            continue
        if f["q"] and f["q"].lower() not in " ".join([a["name"], a["domain"] or "", a["industry"], a["geo"]]).lower():
            continue
        out.append(a)
    return out


def _board_sort(rows, how):
    keys = {"priority": lambda a: (a.get("gtm_rank", 10**6), a["name"].lower()),
            "evidence": lambda a: (intel.STATUS_ORDER[a["status"]], not a["rel"]["independent"], -next(d for d in a["priority"]["dims"] if d["key"] == "usage")["points"], a["name"].lower()),
            "tenure": lambda a: (a["tenure"]["bucket"] == "Unknown", -(a["tenure"].get("years_since") or 0), -a["score"]),
            "readiness": lambda a: (-a["readiness_rank"], -a["score"], a["name"].lower())}
    return sorted(rows, key=keys.get(how, keys["priority"]))


def _sources(a):
    """Every source behind a company's profile, with who published it, so a reader can see how much rests on Common Room's own pages."""
    seen, out = set(), []
    def add(url, kind, date):
        if url and url not in seen and url.lower().startswith("http"):
            seen.add(url)
            out.append({"url": url, "kind": kind, "date": date or "", "vendor": ra_common.vendor_hosted(url), "host": ra_common.host(url)})
    for e in a["evidence"]:
        add(e["url"], "customer evidence: " + e["evidence_type"].replace("_", " "), e.get("published_at"))
    for t in a["tenure_records"]:
        add(t["source_url"], "tenure: " + t["classification"].replace("_", " "), t.get("source_published"))
    for s in a["signals"]:
        add(s["source_url"], "signal: " + (s.get("signal_type") or "").replace("_", " "), s.get("signal_date"))
    for f in a["live"].values():
        add(f.get("source_url"), "profile: " + f["field"].replace("_", " "), f.get("source_date"))
    return out


@bp.route("/outreach")
def outreach():
    """The one board. Companies, ranked by secondary research; contacts and outreach sit inside each company."""
    accounts = _accounts()
    rows = board_rows(accounts, all_rows=True)   # all listed accounts, not only confirmed ones
    rank = {r["key"]: r["rank"] for r in _gtm()["all"]}
    for a in rows:
        a["gtm_rank"] = rank.get(a["key"]) or 10**6
    f = {k: request.args.get(k, "") for k in ("status", "category", "stage", "q")}
    for k in ("gaps", "mops", "growth", "incomplete"):
        f[k] = request.args.get(k) == "1"
    sort = request.args.get("sort") if request.args.get("sort") in BOARD_SORTS else "priority"
    shown = _board_sort(_filter_rows(rows, f), sort)
    by_key = {a["key"]: a for a in rows}
    for a in rows:
        for x in a.get("also", []):
            by_key.setdefault(x["key"], a)
    open_key = request.args.get("open", "")
    sel = by_key.get(open_key) or (shown[0] if shown else None)
    detail = None
    if sel:
        sel = dict(sel)
        for c in sel["contacts"]:
            c["draft"] = contacts.draft(c, sel["name"])
        detail = {"a": sel, "sources": _sources(sel), "alternatives": [s for s in sel["signals"] if s["signal_type"] in ("evaluating_alternatives", "tooling_change")],
                  "reo_relevance": [s for s in sel["signals"] if s.get("relevance")]}
    counts = {"all": len(rows), "current": sum(1 for a in rows if a["status"] == intel.CURRENT), "historical": sum(1 for a in rows if a["status"] == intel.HISTORICAL),
              "mops": sum(1 for a in rows if a["mops_contacts"]), "growth": sum(1 for a in rows if a["growth_contacts"]),
              "gaps": sum(1 for a in rows if next(d for d in a["priority"]["dims"] if d["key"] == "gaps")["known"]),
              "incomplete": sum(1 for a in rows if a["known"] < intel.ENRICH_MIN or len(a["priority"]["unknown"]) >= 3),
              "queue": sum(1 for a in accounts if not a["confirmed"]), "cats": {c: sum(1 for a in rows if a["category"] == c) for c in intel.PRIORITY_ORDER}}
    keep = {k: v for k, v in {**{k: f[k] for k in ("status", "category", "stage", "q")}, **{k: "1" for k in ("gaps", "mops", "growth", "incomplete") if f[k]}, "sort": sort if sort != "priority" else ""}.items() if v}
    def qs_with(k, v):
        d = dict(keep)
        d[k] = v
        return urlencode(d)

    def qs_without(k):
        return urlencode({x: y for x, y in keep.items() if x != k})

    def qs_toggle(k):
        d = dict(keep)
        d.pop(k) if k in d else d.__setitem__(k, "1")
        return urlencode(d)

    return render_template("intel_outreach.html", qs_with=qs_with, qs_without=qs_without, qs_toggle=qs_toggle, shown=shown, total=len(rows), f=f, sort=sort, sorts=BOARD_SORTS, counts=counts, detail=detail, keep=keep, active="outreach",
                           categories=list(intel.PRIORITY_ORDER), stages=contacts.COMPANY_STAGES, stage_label=contacts.COMPANY_STAGE_LABEL, contact_stages=contacts.STAGES[2:],
                           involvement=contacts.INVOLVEMENT, open_key=sel["key"] if sel else "", weights=intel.RANK_WEIGHTS, thresholds=(intel.HIGH_SCORE, intel.USEFUL_SCORE, intel.MIN_CONFIDENCE),
                           kinds=intel.KIND_LABEL)


@bp.post("/contact/outreach")
def contact_outreach():
    """Qualification, message, response and interview notes for one contact, plus its outreach stage. Nothing is sent from here."""
    _csrf_ok()
    key = request.form.get("key", "")
    try:
        with db.connect() as conn:
            intel.init(conn)
            cid = request.form.get("id", "")
            contacts.update_contact(conn, cid, {k: request.form.get(k, "") for k in ("involvement", "involvement_evidence", "evidence_url", "outreach_message", "response", "interview_notes", "notes")})
            if request.form.get("stage"):
                contacts.set_stage(conn, cid, request.form["stage"])
        flash("Saved.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return redirect(url_for("intel.outreach", open=key, **{k: v for k, v in request.args.items() if k != "open"}) + "#panel")


@bp.route("/contacts.csv")
def contacts_csv():
    import app as app_module
    rows = []
    for a in _accounts():
        if not a["confirmed"]:
            continue
        for c in a["contacts"]:
            rows.append({"company": a["name"], "company_status": a["status"], "name": c["name"], "title": c["title"], "department": c["department"], "seniority": c["role"]["seniority"],
                         "role_priority": c["priority_label"], "interview_fit": c["interview_fit"], "involvement": c["involvement_label"], "involvement_evidence": c["involvement_evidence"],
                         "evidence_url": c["evidence_url"], "linkedin": c["linkedin"], "employment_verification": c["employment_verification"], "stage": c["stage_label"],
                         "team": c.get("team") or "", "level": c.get("seniority_band") or "", "why_this_person": c.get("why_this_person") or "", "workflows": c["workflows"], "why_interview": c["interview_relevance"], "response": c.get("response") or "", "interview_notes": c.get("interview_notes") or ""})
    cols = ["company", "company_status", "name", "title", "team", "level", "why_this_person", "department", "seniority", "role_priority", "interview_fit", "involvement", "involvement_evidence", "evidence_url",
            "linkedin", "employment_verification", "stage", "workflows", "why_interview", "response", "interview_notes"]
    return app_module._csv(rows, cols, "research-contacts.csv")
