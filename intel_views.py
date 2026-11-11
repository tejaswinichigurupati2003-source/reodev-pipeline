"""Pages for the secondary-research workspace (Common Room customer intelligence). Registered on the Flask app in app.py.

Order of the workflow: import -> verify -> enrich -> compare products -> customer health -> switching signals -> prioritise -> primary research.
Primary research is only opened for an account that is a verified customer with enough secondary research behind it.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import db
import intel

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
    ver = [a for a in accounts if a["status"] == "Verified"]
    stages = intel.funnel(accounts)
    top = _sort([a for a in accounts if a["category"] in ("Priority 1", "Priority 2")], "priority")[:8]
    queue = [a for a in accounts if a["status"] != "Verified"]
    return render_template("intel_overview.html", stages=stages, total=len(accounts), verified=len(ver), queue=len(queue),
                           conflicting=sum(1 for a in accounts if a["status"] == "Conflicting Evidence"),
                           people=sum(1 for a in queue if a.get("looks_like_person")), top=top, active="overview",
                           last_scraped=max([a.get("last_scraped_at") or "" for a in accounts] or [""]),
                           assessed=sum(1 for a in ver if a["category"] not in ("Needs more research", "Not assessable")))


@bp.route("/companies")
def companies():
    accounts = _accounts()
    q = (request.args.get("q") or "").strip().lower()[:80]
    view = request.args.get("view") if request.args.get("view") in ("verified", "queue", "all") else "verified"
    sort = request.args.get("sort") if request.args.get("sort") in SORTS else "priority"
    ready = request.args.get("ready") == "1"
    rows = [a for a in accounts if (view == "all" or (view == "verified" and a["status"] == "Verified") or (view == "queue" and a["status"] != "Verified"))]
    if q:
        rows = [a for a in rows if q in " ".join([a["name"], a["domain"] or "", a["industry"], a["geo"]]).lower()]
    if request.args.get("geo"):
        rows = [a for a in rows if request.args["geo"].lower() in a["geo"].lower()]
    if request.args.get("industry"):
        rows = [a for a in rows if request.args["industry"].lower() in a["industry"].lower()]
    if ready:
        rows = [a for a in rows if a["readiness"]["ready"]]
    counts = {"verified": sum(1 for a in accounts if a["status"] == "Verified"), "queue": sum(1 for a in accounts if a["status"] != "Verified"), "all": len(accounts)}
    return render_template("intel_companies.html", rows=_sort(rows, sort), view=view, sort=sort, sorts=SORTS, q=q, ready=ready, counts=counts,
                           geo=request.args.get("geo", ""), industry=request.args.get("industry", ""), active="companies")


@bp.route("/company")
def company():
    a = _one(request.args.get("key", ""))
    leads = [l for l in db.all_leads(light=True) if a["domain"] and l.get("domain") == a["domain"] and not l.get("archived")]
    for l in leads:
        l["target"], l["target_why"] = intel.target_role(l.get("contact_title"))
    return render_template("intel_company.html", a=a, leads=leads, fields=intel.FIELDS, kinds=intel.KIND_LABEL, signal_categories=intel.SIGNAL_CATEGORIES,
                           directions=intel.DIRECTIONS, evidence_types=intel.EVIDENCE_TYPES, active="companies")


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
                               request.form.get("confidence", "low"), request.form.get("stance", ""), request.form.get("note", ""), "manual")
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
            intel.add_signal(conn, key, request.form.get("category", ""), request.form.get("summary", ""), request.form.get("source_url", ""),
                             request.form.get("signal_date", ""), request.form.get("interpretation", ""), request.form.get("confidence", "low"),
                             request.form.get("direction", "neutral"), "manual")
        flash("Signal added.", "ok")
    except ValueError as e:
        flash(str(e), "error")
    return _back(key)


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


@bp.route("/health")
def health():
    accounts = [a for a in _accounts() if a["status"] == "Verified"]
    rows = sorted(accounts, key=lambda a: (not a["signals"], a["name"].lower()))
    cats = {}
    for a in accounts:
        for s in a["signals"]:
            cats[s["category"]] = cats.get(s["category"], 0) + 1
    return render_template("intel_health.html", rows=rows, cats=cats, categories=intel.SIGNAL_CATEGORIES, directions=intel.DIRECTIONS, active="health",
                           researched=sum(1 for a in accounts if a["health_done"]))


@bp.route("/priority")
def priority():
    accounts = _sort(_accounts(), "priority")
    groups = {}
    for a in accounts:
        groups.setdefault(a["category"], []).append(a)
    return render_template("intel_priority.html", groups=groups, order=list(intel.PRIORITY_ORDER), active="priority")


@bp.route("/primary")
def primary():
    accounts = _accounts()
    ready = [a for a in accounts if a["readiness"]["ready"]]
    blocked = [a for a in accounts if a["status"] == "Verified" and not a["readiness"]["ready"]]
    leads = db.all_leads(light=True)
    by_domain = {}
    for l in leads:
        if not l.get("archived") and (l.get("contact_name") or l.get("email")):
            l["target"], l["target_why"] = intel.target_role(l.get("contact_title"))
            by_domain.setdefault(l.get("domain"), []).append(l)
    for a in ready:
        a["contacts"] = sorted(by_domain.get(a["domain"], []), key=lambda l: {"target": 0, "possible": 1, "other": 2, "unknown": 3, "avoid": 4}[l["target"]])
    return render_template("intel_primary.html", ready=ready, blocked=blocked, statuses=db.STATUSES, active="primary")


@bp.route("/export.csv")
def export_csv():
    import app as app_module
    accounts = _sort(_accounts(), "priority")
    view = request.args.get("view")
    if view == "verified":
        accounts = [a for a in accounts if a["status"] == "Verified"]
    elif view == "queue":
        accounts = [a for a in accounts if a["status"] != "Verified"]
    return app_module._csv(list(intel.csv_rows(accounts)), intel.csv_columns(), "common-room-customers.csv")
