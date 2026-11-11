"""Pages for the secondary-research workspace (Common Room customer intelligence). Registered on the Flask app in app.py.

Order of the workflow: import -> verify -> enrich -> compare products -> customer health -> switching signals -> prioritise -> primary research.
Primary research is only opened for an account that is a verified customer with enough secondary research behind it.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import contacts
import db
import health
import intel
import tenure

bp = Blueprint("intel", __name__, url_prefix="/intel")

SORTS = {"priority": "Priority", "name": "Company A-Z", "size": "Company size (largest first)", "geo": "Headquarters", "industry": "Industry",
         "status": "Verification", "complete": "Profile completeness"}


def _csrf_ok():
    from app import _check_csrf
    _check_csrf()


def _accounts():
    with db.connect() as conn:
        return intel.load_all(conn)


def _one(key):
    for a in _accounts():
        if a["key"] == key:
            return a
    abort(404, "We could not find that company.")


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
    return render_template("intel_overview.html", stages=stages, total=len(accounts), verified=len(ver), queue=len(queue),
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
    accounts = _sort(_accounts(), "priority")
    groups = {}
    for a in accounts:
        groups.setdefault(a["category"], []).append(a)
    return render_template("intel_priority.html", groups=groups, order=list(intel.PRIORITY_ORDER), active="priority")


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


@bp.route("/outreach")
def outreach():
    accounts = _accounts()
    cols = {s: [] for s, _ in contacts.STAGES}
    for a in accounts:
        if not a["readiness"]["qualified"]:
            continue
        live = [c for c in a["contacts"] if c["stage"] != "disqualified"]
        if not live:
            cols["research_qualified"].append({"kind": "company", "a": a})
        elif len(a["relevant_contacts"]) < 2:
            cols["contact_discovery"].append({"kind": "company", "a": a})
    for a in accounts:
        if not a["confirmed"]:
            continue
        for c in a["contacts"]:
            cols[c["stage"] if c["stage"] in cols else "contact_qualification"].append({"kind": "contact", "c": c, "a": a, "draft": contacts.draft(c, a["name"])})
    return render_template("intel_outreach.html", cols=cols, stages=contacts.STAGES, stage_keys=contacts.CONTACT_STAGES, active="outreach",
                           blocked=[a for a in accounts if a["confirmed"] and not a["readiness"]["qualified"]])
