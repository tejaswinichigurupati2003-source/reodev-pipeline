"""Reo GTM Studio: six-page decision UI over studio/out/studio.json, plus human-approved execution tracking.

    STUDIO_PASSWORD=... python studio/gtm_studio.py        # http://127.0.0.1:5050

Nothing here sends anything. A draft becomes 'approved' by a person and 'sent' only when a person records that they sent it elsewhere.
Own state lives in studio/state.db (STUDIO_STATE_DB), separate from the original app's database.
"""
import hashlib, hmac, json, os, re, secrets, sqlite3, time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, Response, abort, g, jsonify, redirect, render_template, request, session, url_for

import ai, content, kits as kitlib, live, reco

HERE = Path(__file__).resolve().parent
for _f in (HERE.parent / ".env.local", HERE / ".env.local"):  # simple KEY=VALUE loader; real environment variables win
    if _f.exists():
        for _l in _f.read_text(encoding="utf-8").splitlines():
            if "=" in _l and not _l.lstrip().startswith("#"):
                _k, _v = _l.split("=", 1)
                if _v.strip():
                    os.environ.setdefault(_k.strip(), _v.strip().strip('"\''))
PASSWORD = os.getenv("STUDIO_PASSWORD", "")
PUBLIC = os.getenv("STUDIO_PUBLIC") == "1"  # open access, no login: for a private demo link only. AI and web-search spend stay capped.
DB = os.getenv("STUDIO_STATE_DB", str(HERE / "state.db"))
DATABASE_URL = os.getenv("STUDIO_DATABASE_URL", "")  # set on Vercel (Postgres); empty means local SQLite file
STAGES = ["Discovered", "Researched", "Prioritized", "Playbook ready", "Approved", "Engaged", "Responded", "Meeting booked", "Opportunity", "Won", "Lost", "Nurture"]
EVENTS = {"sent": "I sent this (outside the app)", "response": "They responded", "meeting": "Meeting booked", "opportunity": "Opportunity created", "note": "Note"}
STAGE_FROM_EVENT = {"sent": "Engaged", "response": "Responded", "meeting": "Meeting booked", "opportunity": "Opportunity"}
VERDICTS = ("useful", "irrelevant", "inaccurate", "successful")
DIMS = {"icp": "Reo ICP alignment", "intent": "Buying and switching intent", "displacement": "Common Room use and displacement fit",
        "pain": "Pain points and unmet needs", "commercial": "Commercial opportunity", "access": "Stakeholder and channel access"}
CR = {"script_detected": "Common Room script detected", "public_customer_page": "Named on a Common Room page (historical)", "supplied_only": "No Common Room evidence"}

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(16)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.getenv("STUDIO_HTTPS") == "1")
if os.getenv("STUDIO_HTTPS") == "1":  # behind a trusted reverse proxy (Render): use the real client IP and scheme
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
_fails = {}  # shortcut: in-memory login lockout, per process; use a shared store if run on several workers
_data = {}


def data():
    p = HERE / "out" / "studio.json"
    m = p.stat().st_mtime
    if _data.get("m") != m:
        d = json.load(open(p, encoding="utf-8"))
        d["by"] = {a["domain"]: a for a in d["accounts"]}
        d["angles"] = [dict(x, domain=a["domain"], account=a["name"], tier=a["tier"]) for a in d["accounts"] for x in a["angles"]]
        _data.update(m=m, d=d)
    return _data["d"]


def _live():
    p = HERE / "out" / "signals_live.json"
    return json.load(open(p, encoding="utf-8")) if p.exists() else {}


DDL = ["CREATE TABLE IF NOT EXISTS studio_stage(domain TEXT PRIMARY KEY, stage TEXT, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_draft(angle_id TEXT PRIMARY KEY, domain TEXT, text TEXT, state TEXT, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_event(id {pk}, domain TEXT, angle_id TEXT, channel TEXT, kind TEXT, note TEXT, value REAL, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_feedback(angle_id TEXT PRIMARY KEY, domain TEXT, verdict TEXT, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_ai_log(id {pk}, at TEXT, kind TEXT, domain TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_signal(id {pk}, domain TEXT, kind TEXT, skey TEXT, fact TEXT, url TEXT, source TEXT, event_at TEXT, detected_at TEXT, baseline INTEGER DEFAULT 0, UNIQUE(domain, skey))",
       "CREATE TABLE IF NOT EXISTS studio_metric(id {pk}, domain TEXT, metric TEXT, value REAL, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_refresh(domain TEXT PRIMARY KEY, at TEXT, new_count INTEGER)",
       "CREATE TABLE IF NOT EXISTS studio_task(id {pk}, domain TEXT, text TEXT, done INTEGER DEFAULT 0, at TEXT)",
       "CREATE TABLE IF NOT EXISTS studio_asset(id {pk}, domain TEXT, angle TEXT, channel TEXT, region TEXT, persona TEXT, text TEXT, state TEXT, at TEXT, UNIQUE(domain, angle, channel, region))"]
_ready = set()


class PG:
    """Just enough of the sqlite3 connection API for this app, over Postgres (used on Vercel, where files do not persist)."""
    def __init__(self, conn):
        self.c = conn

    def execute(self, sql, params=()):
        cur = self.c.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        return cur

    def commit(self):
        self.c.commit()

    def close(self):
        self.c.close()


def db():
    if "db" not in g:
        if DATABASE_URL:
            import psycopg
            from psycopg.rows import dict_row
            g.db = PG(psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10, prepare_threshold=None))  # no server-side prepared statements: safe behind a connection pooler
            pk = "SERIAL PRIMARY KEY"
        else:
            g.db = sqlite3.connect(DB)
            g.db.row_factory = sqlite3.Row
            pk = "INTEGER PRIMARY KEY"
        if (DATABASE_URL or DB) not in _ready:  # create tables once per process, not per request
            for q in DDL:
                g.db.execute(q.format(pk=pk))
            g.db.commit(); _ready.add(DATABASE_URL or DB)
    return g.db


@app.teardown_appcontext
def close(_):
    c = g.pop("db", None)
    if c:
        c.close()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.before_request
def guard():
    if PUBLIC:
        session["ok"] = True
    elif not PASSWORD:
        return "Studio disabled: set STUDIO_PASSWORD (or STUDIO_PUBLIC=1 for open access).", 503
    if request.endpoint in ("login", "static", "cron_refresh", "cron_reddit"):
        return
    if not session.get("ok"):
        return redirect(url_for("login"))
    if request.method == "POST":
        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(400)


@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "SAMEORIGIN" if request.path.startswith("/static/outreach/") else "DENY"   # the kit page previews the one-pager
    r.headers["Cache-Control"] = "public, max-age=86400" if request.path.startswith("/static/") else "no-store"  # CSS is versioned by ?v=, pages are never cached
    return r


CSS_V = hashlib.md5((HERE / "static" / "studio.css").read_bytes()).hexdigest()[:10]  # content hash: file times are not reliable on Vercel


@app.context_processor
def ctx():
    session.setdefault("csrf", secrets.token_hex(16))
    return dict(public=PUBLIC, csrf=session["csrf"], ai_on=ai.enabled(), css_v=CSS_V, nav=[("overview", "Overview"), ("accounts", "Accounts"), ("signals", "Signals"), ("messaging", "Messaging"),
                                            ("channels", "Channels"), ("playbooks", "Playbooks"), ("kits", "Outreach kits")], DIMS=DIMS, CR=CR, STAGES=STAGES, EVENTS=EVENTS, reco=reco, K=reco.K, CRC=reco.CR_CLASSES, CHANNELS=content.CHANNELS, COMP=reco.COMP, W=reco.W)


@app.route("/login", methods=["GET", "POST"])
def login():
    if PUBLIC:
        return redirect(url_for("overview"))
    err = None
    if request.method == "POST":
        ip, t = request.remote_addr, time.time()
        _fails[ip] = [x for x in _fails.get(ip, []) if t - x < 600]
        if len(_fails[ip]) >= 5:
            return render_template("login.html", err="Too many attempts. Try again in 10 minutes."), 429
        if hmac.compare_digest(request.form.get("password", ""), PASSWORD):
            session.clear(); session["ok"] = True
            return redirect(url_for("overview"))
        _fails[ip].append(t)
        err = "Incorrect password."
    return render_template("login.html", err=err)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def stages():
    """All saved stages in one query (was one query per account: 213 round trips on the overview)."""
    return {r["domain"]: r["stage"] for r in db().execute("SELECT domain, stage FROM studio_stage")}


def stage_of(a, saved=None):
    saved = stages() if saved is None else saved
    if a["domain"] in saved:
        return saved[a["domain"]]
    if a["evidence_gap"] and not a["angles"]:
        return "Discovered"
    return "Playbook ready" if a["angles"] and a["tier"] < 3 else ("Prioritized" if a["tier"] < 3 else "Researched")


def set_stage(domain, stage):
    db().execute("INSERT INTO studio_stage VALUES(?,?,?) ON CONFLICT(domain) DO UPDATE SET stage=excluded.stage, at=excluded.at", (domain, stage, now()))


@app.route("/")
@app.route("/overview")
def overview():
    d = data(); A = d["accounts"]
    sv = stages()
    st = Counter(stage_of(a, sv) for a in A)
    ev = db().execute("SELECT kind, COUNT(*) n FROM studio_event GROUP BY kind").fetchall()
    rk = ranked()
    top = [r for r in rk if r["a"]["tier"] <= 2 and r["ready"] != "Hold"][:6]
    crc = Counter(r["cr"][0] for r in rk)
    rdy = Counter(r["ready"] for r in rk)
    opps = showcase()[:4]
    sig = recent_signals(d)[:5]
    hist = [0] * 10
    for a in A:
        hist[min(int(a["score"] // 10), 9)] += 1
    return render_template("overview.html", last=last_refresh(), new24=len(live.recent(db(), 1)), feed=enrich(live.recent(db(), 14, limit=5)), d=d, hist=hist, hmax=max(hist), top=top, opps=opps, sig=sig, tiers=Counter(a["tier"] for a in A), st=st, events={r["kind"]: r["n"] for r in ev},
                           gaps=sum(a["evidence_gap"] for a in A), with_angle=sum(1 for r in rk if r["rec"]["best"] and r["rec"]["best"]["score"] >= 55), cr=Counter(a["cr_status"] for a in A), crc=crc, rdy=rdy)


def fresh_map():
    """Fresh, commercially relevant live signal texts per domain in the last 30 days (one query)."""
    m = {}
    for r in live.recent(db(), 30, limit=3000):
        m.setdefault(r["domain"], []).append(r["fact"])
    return m


def ranked(fm=None):
    """All accounts in Muni's priority order (active need, warm connection, referral, intent), with recommendation and readiness attached.
    Opportunity, evidence confidence and outreach readiness stay three separate fields."""
    fm = fresh_map() if fm is None else fm
    out = []
    for a in data()["accounts"]:
        rec = reco.recommend(a, fm.get(a["domain"], []))
        rd_, rwhy = reco.readiness(a, rec)
        out.append(dict(a=a, rec=rec, ready=rd_, ready_why=rwhy, need=reco.need(a, fm.get(a["domain"], [])), warm=reco.warm(a), cr=reco.cr_class(a), key=reco.priority_key(a, fm.get(a["domain"], []))))
    out.sort(key=lambda r: r["key"])
    return out


def showcase():
    """The eight showcase accounts: top of the priority order using static evidence only (no live signals), so the list is stable between visits."""
    return [r for r in ranked({}) if r["ready"] != "Hold" and r["rec"]["best"] and r["rec"]["best"]["score"] >= 55][:8]


def seed_showcase():
    """Save email, LinkedIn and ad drafts for the showcase accounts once, so an evaluator opens finished, editable work instead of an empty pack."""
    d = db()
    if d.execute("SELECT 1 FROM studio_metric WHERE metric='seed_showcase_v1'").fetchone():
        return
    for r in showcase():
        for ch in ("email", "linkedin", "ad"):
            d.execute("INSERT INTO studio_asset(domain,angle,channel,region,persona,text,state,at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(domain,angle,channel,region) DO NOTHING",
                      (r["a"]["domain"], r["rec"]["best"]["angle"], ch, "US", (r["rec"]["best"]["persona"] or {}).get("name", ""), content.build(r["a"], r["rec"]["best"], ch, "US"), "needs_review", now()))
    d.execute("INSERT INTO studio_metric(domain,metric,value,at) VALUES('','seed_showcase_v1',1,?)", (now(),))
    d.commit()


def fix_handle_greeting():
    """One-time repair of drafts saved before handles were excluded from greetings ('Hi @handle,' became 'Hi,')."""
    d = db()
    if not d.execute("SELECT 1 FROM studio_metric WHERE metric='fix_handle_greeting_v1'").fetchone():
        d.execute("UPDATE studio_asset SET text=REPLACE(text, 'Hi @shayneparlo,', 'Hi,') WHERE domain='livekit.io'")
        d.execute("INSERT INTO studio_metric(domain,metric,value,at) VALUES('','fix_handle_greeting_v1',1,?)", (now(),))
        d.commit()


def sync_stakeholder_drafts():
    """One-time: re-address saved showcase drafts to the researched primary contact. Only drafts still identical to what we generated (never edited or approved) are rewritten, and they stay 'needs_review'."""
    d = db()
    if d.execute("SELECT 1 FROM studio_metric WHERE metric='sync_stakeholder_v1'").fetchone():
        return
    for r in showcase():
        b = r["rec"]["best"]; a = r["a"]
        if not reco.primary(a):
            continue
        ang = reco.ANGLES[b["angle"]]
        old = next((p for p in reco.people(a, False) if p["persona"] in ang["personas"]), None)
        for ch in ("email", "linkedin", "ad"):
            row = d.execute("SELECT id,text,state FROM studio_asset WHERE domain=? AND angle=? AND channel=? AND region='US'", (a["domain"], b["angle"], ch)).fetchone()
            if row and row["state"] == "needs_review" and row["text"] == content.build(a, dict(b, persona=old), ch, "US"):
                d.execute("UPDATE studio_asset SET text=?, persona=?, at=? WHERE id=?", (content.build(a, b, ch, "US"), b["persona"]["name"], now(), row["id"]))
    d.execute("INSERT INTO studio_metric(domain,metric,value,at) VALUES('','sync_stakeholder_v1',1,?)", (now(),))
    d.commit()


def one(domain):
    fm = fresh_map()
    a = data()["by"].get(domain) or abort(404)
    rec = reco.recommend(a, fm.get(domain, []))
    rd_, rwhy = reco.readiness(a, rec)
    return dict(a=a, rec=rec, ready=rd_, ready_why=rwhy, need=reco.need(a, fm.get(domain, [])), warm=reco.warm(a), cr=reco.cr_class(a))


def assets_of(domain):
    seed_showcase()
    fix_handle_greeting()
    sync_stakeholder_drafts()
    return db().execute("SELECT * FROM studio_asset WHERE domain=? ORDER BY id", (domain,)).fetchall()


@app.route("/accounts/<domain>/activate", methods=["POST"])
def activate(domain):
    """The one content workflow: generate drafts for the chosen angle. Core channels by default; article, Reddit, X and Slack/Discord on request."""
    v = one(domain); a = v["a"]
    aid, region = request.form.get("angle", ""), request.form.get("region", "US")
    region = region if region in reco.K["regions"] else "US"
    cands = ([v["rec"]["best"]] if v["rec"]["best"] else []) + v["rec"]["alternatives"] + v["rec"]["others"]
    rec = next((r for r in cands if r["angle"] == aid), None) or abort(400)
    chans = [c for c in request.form.getlist("channel") if c in content.CHANNELS] or list(content.CORE)
    if db().execute("SELECT COUNT(*) AS n FROM studio_asset").fetchone()["n"] > 5000:
        abort(400)  # shortcut: a hard cap stops anyone filling the table; raise it or add per-user limits if this ever has real users
    for ch in chans:
        txt = content.build(a, rec, ch, region)
        db().execute("INSERT INTO studio_asset(domain,angle,channel,region,persona,text,state,at) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(domain,angle,channel,region) DO NOTHING",
                     (domain, aid, ch, region, (rec["persona"] or {}).get("name", ""), txt, "draft", now()))
    db().commit()
    return redirect(url_for("account", domain=domain, tab="strategy") + "#assets")


@app.route("/assets/<int:aid>", methods=["POST"])
def asset_action(aid):
    r = db().execute("SELECT * FROM studio_asset WHERE id=?", (aid,)).fetchone() or abort(404)
    st = request.form.get("state", r["state"])
    if st not in content.STATES:
        abort(400)
    text = request.form.get("text", r["text"])[:8000]
    db().execute("UPDATE studio_asset SET text=?, state=?, at=? WHERE id=?", (text, st, now(), aid))
    db().commit()
    return redirect(url_for("account", domain=r["domain"], tab="strategy") + "#assets")


@app.route("/accounts/<domain>/assets.md")
def assets_export(domain):
    a = data()["by"].get(domain) or abort(404)
    return Response(content.markdown(a, assets_of(domain)), mimetype="text/markdown", headers={"Content-Disposition": f"attachment; filename={re.sub('[^a-z0-9.-]', '', domain)}-content.md"})


@app.route("/campaigns/<cid>.md")
def campaign_export(cid):
    c = next((x for x in campaigns()["campaigns"] if x["id"] == cid), None) or abort(404)
    L = [f"# {c['title']}", "", f"Audience: {c['audience']}", f"Thesis: {c['thesis']}", "", "Drafts for review. Nothing is published automatically.", "", "## Article", "", c["article"], "", "## LinkedIn post", "", c["linkedin"], "",
         "## X thread", ""] + c["x"] + ["", "## Reddit draft", "", "Title: " + c["reddit"]["title"], "", c["reddit"]["body"], "", "Before posting: " + c["reddit"]["rules"], "", "## Slack or Discord contribution", "", c["community"], ""]
    return Response("\n".join(L), mimetype="text/markdown", headers={"Content-Disposition": f"attachment; filename={cid}.md"})


def campaigns():
    return json.load(open(HERE / "campaigns.json", encoding="utf-8"))


@app.route("/accounts")
def accounts():
    d = data(); q = request.args.get("q", "").lower(); tier = request.args.get("tier", ""); gap = request.args.get("gap", "")
    angle, cr, lo, hi = request.args.get("angle", ""), request.args.get("cr", ""), request.args.get("min", ""), request.args.get("max", "")
    acted = {r["domain"] for r in db().execute("SELECT DISTINCT domain FROM studio_event")} if request.args.get("acted") else None
    lo, hi = (int(lo) if lo.isdigit() else None), (int(hi) if hi.isdigit() else None)  # score band, from the Overview histogram
    pr = {r["a"]["domain"]: r for r in ranked()}
    has = lambda a: bool(pr[a["domain"]]["rec"]["best"] and pr[a["domain"]]["rec"]["best"]["score"] >= 55)  # one definition of "has a recommended angle", shared with the Overview
    rows = [a for a in d["accounts"] if (not q or q in a["name"].lower() or q in a["domain"]) and (not tier or str(a["tier"]) == tier) and (not gap or a["evidence_gap"])
            and (not angle or has(a)) and (not cr or a["cr_status"] == cr) and (acted is None or a["domain"] in acted)
            and (lo is None or a["score"] >= lo) and (hi is None or a["score"] < hi)]
    rows = sorted(rows, key=lambda a: pr[a["domain"]]["key"]) if request.args.get("sort", "priority") == "priority" else rows
    chips = [x for x in (angle and "has a recommended angle", cr and "Common Room script detected", acted is not None and "has logged activity",
                         lo is not None and f"score {lo} to {min((hi or 101) - 1, 100)}") if x]
    return render_template("accounts.html", rows=rows, q=q, tier=tier, gap=gap, chips=chips, pr=pr, sort=request.args.get("sort", "priority"), stage_of=lambda a, sv=stages(): stage_of(a, sv))


@app.route("/live/pulse")
def live_pulse():
    """Small JSON for the Overview: when the last check ran, how many signals arrived in 24 h, and the newest few."""
    return jsonify(last=last_refresh(), new24=len(live.recent(db(), 1)), feed=[dict(account=x["account"], domain=x["domain"], fact=x["fact"], ago=x["ago"]) for x in enrich(live.recent(db(), 14, limit=5))])


@app.route("/accounts/<domain>")
def account(domain):
    a = data()["by"].get(domain) or abort(404)
    d = db()
    drafts = {r["angle_id"]: r for r in d.execute("SELECT * FROM studio_draft WHERE domain=?", (domain,))}
    fb = {r["angle_id"]: r["verdict"] for r in d.execute("SELECT * FROM studio_feedback WHERE domain=?", (domain,))}
    ev = d.execute("SELECT * FROM studio_event WHERE domain=? ORDER BY id DESC", (domain,)).fetchall()
    tasks = d.execute("SELECT * FROM studio_task WHERE domain=? ORDER BY id", (domain,)).fetchall()
    _live_old = (_live().get("accounts") or {}).get(domain, [])
    return render_template("account.html", v=one(domain), assets=assets_of(domain), tab=request.args.get("tab", "summary"), regions=list(reco.K["regions"]), fresh=enrich(live.recent(db(), 30, domain)), last=(lambda r: ago(r["at"]) if r else None)(db().execute("SELECT at FROM studio_refresh WHERE domain=?", (domain,)).fetchone()), fc=fc_left(), live=_live_old, a=a, drafts=drafts, fb=fb, ev=ev, tasks=tasks, stage=stage_of(a), channels=account_channels(a))


@app.route("/accounts/<domain>/angle", methods=["POST"])
def angle_action(domain):
    a = data()["by"].get(domain) or abort(404)
    aid = request.form["angle"]
    ang = next((x for x in a["angles"] if x["id"] == aid), None) or abort(404)
    act, d = request.form["act"], db()
    text = request.form.get("text") or ang["message"]
    if act in ("save", "approve"):
        d.execute("INSERT INTO studio_draft VALUES(?,?,?,?,?) ON CONFLICT(angle_id) DO UPDATE SET text=excluded.text, state=excluded.state, at=excluded.at",
                  (aid, domain, text, "approved" if act == "approve" else "draft", now()))
        if act == "approve":
            set_stage(domain, "Approved")
    elif act == "feedback" and request.form.get("verdict") in VERDICTS:
        d.execute("INSERT INTO studio_feedback VALUES(?,?,?,?) ON CONFLICT(angle_id) DO UPDATE SET verdict=excluded.verdict, at=excluded.at", (aid, domain, request.form["verdict"], now()))
    d.commit()
    return redirect(url_for("account", domain=domain) + "#angles")


@app.route("/accounts/<domain>/event", methods=["POST"])
def add_event(domain):
    data()["by"].get(domain) or abort(404)
    kind = request.form["kind"]
    if kind not in EVENTS:
        abort(400)
    aid = request.form.get("angle") or None
    if kind == "sent":  # only an approved draft can be recorded as sent
        r = db().execute("SELECT state FROM studio_draft WHERE angle_id=?", (aid,)).fetchone()
        if not r or r["state"] not in ("approved", "sent"):
            return "Approve the draft before recording it as sent.", 400
        db().execute("UPDATE studio_draft SET state='sent' WHERE angle_id=?", (aid,))
    try:
        val = float(request.form.get("value") or 0) or None
    except ValueError:
        val = None
    db().execute("INSERT INTO studio_event(domain,angle_id,channel,kind,note,value,at) VALUES(?,?,?,?,?,?,?)",
                 (domain, aid, request.form.get("channel", "")[:60], kind, request.form.get("note", "")[:500], val, now()))
    if kind in STAGE_FROM_EVENT:
        set_stage(domain, STAGE_FROM_EVENT[kind])
    db().commit()
    return redirect(url_for("account", domain=domain) + "#log")


@app.route("/accounts/<domain>/stage", methods=["POST"])
def stage_action(domain):
    data()["by"].get(domain) or abort(404)
    if request.form["stage"] in STAGES:
        set_stage(domain, request.form["stage"]); db().commit()
    return redirect(url_for("account", domain=domain))


@app.route("/accounts/<domain>/task", methods=["POST"])
def task_action(domain):
    data()["by"].get(domain) or abort(404)
    if request.form.get("done"):
        db().execute("UPDATE studio_task SET done=1-done WHERE id=? AND domain=?", (request.form["done"], domain))
    elif request.form.get("text", "").strip():
        db().execute("INSERT INTO studio_task(domain,text,at) VALUES(?,?,?)", (domain, request.form["text"][:300], now()))
    db().commit()
    return redirect(url_for("account", domain=domain) + "#tasks")


def recent_signals(d):
    out = []
    for a in d["accounts"]:
        if a["reo_detected"]:
            continue
        j = a["jobs"] or {}
        if a["recent_round"]:
            out.append(dict(domain=a["domain"], account=a["name"], type="Funding", fact=f"{a['stage']} round, last round {a['last_round']} (Tracxn)", kind="fact",
                            why="New budget often follows a raise; a go-to-market build-out is plausible but not confirmed.", alt="Round may be small or for a non-GTM purpose.",
                            action="Angle: A new budget is a decision point", conf="medium", weight=3, url="", src="Tracxn (third-party funding data)", date=a["last_round"]))
        if j.get("devrel"):
            out.append(dict(domain=a["domain"], account=a["name"], type="Hiring", fact=f"Open DevRel/community roles: {', '.join(x.strip() for x in j['devrel'][:2])}", kind="fact",
                            why="A DevRel program is being built and will have to show pipeline impact.", alt="Backfill of an existing role, or a stale posting.",
                            action="Angle: Prove what community and DevRel produce", conf="medium", weight=3, url=j.get("board", ""), src=f"Public job board ({j.get('ats', 'unknown')})", date=d["built"][:10]))
        if a["cr_status"] == "script_detected":
            out.append(dict(domain=a["domain"], account=a["name"], type="Common Room", fact="Common Room tracking script found on the site", kind="fact",
                            why="Strongest available evidence of current Common Room use for this account.", alt="A script can outlive the contract; use is unconfirmed.",
                            action="Angle: Run a second source next to what you have (confirm who owns Common Room first)", conf="medium", weight=4, url=a["cr_source"], src="First-hand scan of the company's own site", date=d["built"][:10]))
        if j.get("gtm") and len(j["gtm"]) >= 3:
            out.append(dict(domain=a["domain"], account=a["name"], type="Sales build-out", fact=f"{len(j['gtm'])} sales roles open on {j.get('ats', 'job board')}", kind="fact",
                            why="Sales capacity growing alongside self-serve developer signups.", alt="Normal growth hiring.",
                            action="Angle: From sign-up to sales conversation", conf="low", weight=2, url=j.get("board", ""), src=f"Public job board ({j.get('ats', 'unknown')})", date=d["built"][:10]))
    return sorted(out, key=lambda s: (-s["weight"], s["account"]))


def ago(ts):
    secs = (datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds()
    return "just now" if secs < 90 else f"{int(secs // 60)} min ago" if secs < 3600 else f"{int(secs // 3600)} h ago" if secs < 172800 else f"{int(secs // 86400)} days ago"


def enrich(rows):
    d, out = data(), []
    for r in rows:
        a = d["by"].get(r["domain"])
        if not a:
            continue
        ang = next((x for x in a["angles"] if x["key"] == live.KIND_ANGLE.get(r["kind"])), None)
        out.append(dict(r, account=a["name"], tier=a["tier"], ago=ago(r["detected_at"]), angle=ang["title"] if ang else None,
                        angle_id=(ang or (a["angles"] or [{}])[0]).get("id")))
    return out


def last_refresh():
    r = db().execute("SELECT MAX(at) AS at FROM studio_refresh").fetchone()
    return ago(r["at"]) if r and r["at"] else None


def fc_left():
    cap = int(os.getenv("FIRECRAWL_DAILY_CAP", "25"))
    used = db().execute("SELECT COUNT(*) AS n FROM studio_ai_log WHERE kind='firecrawl' AND at>=?", (now()[:10],)).fetchone()["n"]
    return max(0, cap - used) if os.getenv("FIRECRAWL_API_KEY") else 0


@app.route("/signals/refresh", methods=["POST"])
def signals_refresh():
    t1 = [a for a in data()["accounts"] if a["tier"] == 1 and not a["reo_detected"]]
    res = live.refresh_many(db(), live.oldest(db(), t1, 8))
    return jsonify(ok=True, refreshed=len(res), new=sum(res.values()))


@app.route("/accounts/<domain>/refresh", methods=["POST"])
def account_refresh(domain):
    a = data()["by"].get(domain) or abort(404)
    deep = bool(request.form.get("deep")) and fc_left() > 0
    if deep:
        db().execute("INSERT INTO studio_ai_log(at,kind,domain) VALUES(?,?,?)", (now(), "firecrawl", domain)); db().commit()
    res = live.refresh_many(db(), [a], deep=deep)
    return jsonify(ok=True, new=res[domain], deep=deep)


def run_reddit_scan():
    found, checked = live.reddit_scan(data()["accounts"])
    return dict(ok=True, new=live.store_found(db(), found), communities=checked, total=len(live.SCAN_SUBS))


@app.route("/signals/reddit", methods=["POST"])
def signals_reddit():
    return jsonify(run_reddit_scan())


@app.route("/cron/reddit")
def cron_reddit():
    secret = os.getenv("CRON_SECRET", "")
    if not secret or not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {secret}"):
        abort(404)
    return jsonify(run_reddit_scan())


@app.route("/cron/refresh")
def cron_refresh():
    secret = os.getenv("CRON_SECRET", "")
    if not secret or not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {secret}"):
        abort(404)
    t1 = [a for a in data()["accounts"] if a["tier"] == 1 and not a["reo_detected"]]
    res = live.refresh_many(db(), live.oldest(db(), t1, 12))
    return jsonify(ok=True, refreshed=len(res), new=sum(res.values()))


@app.route("/signals")
def signals():
    d = data(); s = recent_signals(d)
    show_all = bool(request.args.get("all"))
    lv = enrich(live.recent(db(), 30, only_relevant=not show_all))
    hidden = len(live.recent(db(), 30, only_relevant=False)) - len(live.recent(db(), 30))
    lk = Counter(x["kind"] for x in lv)
    typ, conf, q = request.args.get("type", ""), request.args.get("conf", ""), request.args.get("q", "").lower()
    s = [x for x in s if (not typ or x["type"] == typ) and (not conf or x["conf"] == conf) and (not q or q in x["account"].lower())]
    return render_template("signals.html", show_all=show_all, hidden=hidden, lv=lv, lk=lk.most_common(), last=last_refresh(), s=s, built=d["built"], tc=Counter(x["type"] for x in recent_signals(d)).most_common(), types=sorted({x["type"] for x in recent_signals(d)}), typ=typ, conf=conf, q=q)


@app.route("/messaging")
def messaging():
    rk = ranked(); by = {r["a"]["domain"]: r for r in rk}
    view, dom, ang = request.args.get("view", "account"), request.args.get("account", ""), request.args.get("angle", "")
    cur = by.get(dom)
    rows = []
    if view == "angle" and ang in reco.ANGLES:  # angle-first: who fits this angle, best first
        for r in rk:
            x = next((y for y in ([r["rec"]["best"]] if r["rec"]["best"] else []) + r["rec"]["alternatives"] + r["rec"]["others"] if y["angle"] == ang), None)
            if x:
                rows.append(dict(r=r, x=x))
        rows.sort(key=lambda z: -z["x"]["score"])
    n_el = {k: sum(1 for r in rk if any(y["angle"] == k for y in ([r["rec"]["best"]] if r["rec"]["best"] else []) + r["rec"]["alternatives"] + r["rec"]["others"])) for k in reco.ANGLES}
    fb = db().execute("SELECT verdict, COUNT(*) n FROM studio_feedback GROUP BY verdict").fetchall()
    return render_template("messaging.html", view=view, cur=cur, dom=dom, ang=ang, rows=rows[:40], n_rows=len(rows), n_el=n_el, accts=[(r["a"]["domain"], r["a"]["name"]) for r in sorted(rk, key=lambda r: r["a"]["name"].lower())],
                           fb={r["verdict"]: r["n"] for r in fb}, K=reco.K, d=data())


def account_channels(a):
    """Only channels evidenced for this account (links found on its own site) plus route-level channels from its angles."""
    ch = [dict(platform=k, url=u, evidence="Linked from the company's own site") for k, u in (a["community"] or {}).items()]
    return ch


@app.route("/channels")
def channels():
    d = data(); dirs = {}
    for a in d["accounts"]:
        for k, u in (a["community"] or {}).items():
            dirs.setdefault((k, u), []).append(a["name"])
    plat = Counter(k for (k, _u) in dirs)
    rows = sorted(({"platform": k, "url": u, "accounts": v} for (k, u), v in dirs.items()), key=lambda r: (r["platform"], r["url"]))
    pq = request.args.get("p", "")
    rows = [r for r in rows if not pq or r["platform"] == pq]
    rd = json.load(open(HERE / "out" / "signals_reddit.json", encoding="utf-8")) if (HERE / "out" / "signals_reddit.json").exists() else None
    return render_template("channels.html", camp=campaigns(), reddit=rd, rows=rows, plat=plat, pq=pq, init=d["initiatives"], d=d)


@app.route("/kits")
def kits():
    ev = kitlib.evidence()
    rows = sorted(data()["accounts"], key=lambda a: (a["domain"] not in ev, a["tier"], a["name"].lower()))
    return render_template("kits.html", rows=rows, ev=ev)


@app.route("/kits/<domain>")
def kit(domain):
    a = data()["by"].get(domain) or abort(404)
    ev = kitlib.evidence().get(domain)
    if ev:   # static files are cached for a day: the version changes when the video or the sheet is remade
        ev["ver"] = hashlib.md5(b"".join((HERE / "static" / ev[k]).read_bytes() for k in ("video", "pdf"))).hexdigest()[:8]
    found = reco.stakeholders(a) or reco.people(a)
    to = next((p for p in found if p.get("rank") == "primary"), found[0] if found else None)
    cc = next((p for p in found if kitlib.OPS.search(p.get("title") or "") and p is not to), None)
    return render_template("kit.html", a=a, ev=ev, to=to, cc=cc, steps=kitlib.messages(a["name"], to and to["name"], cc and cc["name"], ev))


@app.route("/playbooks")
def playbooks():
    d = data()
    tk = showcase(); seed_showcase(); fix_handle_greeting(); sync_stakeholder_drafts()
    return render_template("playbooks.html", tk=tk, t1=[a for a in d["accounts"] if a["tier"] == 1], t2=[a for a in d["accounts"] if a["tier"] == 2], t3=[a for a in d["accounts"] if a["tier"] == 3], init=d["initiatives"])


def two_week(v):
    """Two-week ABM blitz (Muni: short, focused bursts). Dates are relative; nothing is scheduled or sent."""
    b = v["rec"]["best"]; a = v["a"]
    who = (b["persona"]["name"] + ", " + b["persona"]["title"]) if b and b["persona"] else "the target persona (find a named person first)"
    return [("Days 1-2", f"Verify before writing: Common Room status ({v['cr'][1]}), the contact ({who}), and any warm route (none is confirmed)."),
            ("Day 3", "Generate and review the content pack (email, LinkedIn, ad, call). Edit and approve; nothing sends itself."),
            ("Days 4-5", "Touch 1: LinkedIn note and a first email to the primary contact. Log it on the account page."),
            ("Days 6-7", "Contribute once where this team already is (community or thread), following its rules. No pitch."),
            ("Days 8-9", "Touch 2: follow-up email with the offer; a second contact in the same account if one exists."),
            ("Days 10-11", "Call attempt using the call opener; record the response."),
            ("Day 12", "Touch 3: a short follow-up with one new fact (a fresh signal if any)."),
            ("Days 13-14", "Review: replies, meetings, objections heard. Promote, revise the angle, or park. Record the outcome.")]


def playbook_md(a):
    v = one(a["domain"]); b = v["rec"]["best"]
    L = [f"# {a['name']} ({a['domain']}): Tier {a['tier']} playbook", "",
         f"Opportunity score {a['score']}/100 (rubric {a['rubric']}). Evidence confidence {a['confidence']}%. Outreach readiness: {v['ready']} ({v['ready_why']}).",
         f"Common Room: {v['cr'][1]} ({reco.CR_CLASSES[v['cr'][0]]}).", "", "## Why this account"]
    L += [f"- {DIMS[k]} {x['score']}/{x['max']}: {x['why']}" for k, x in a["dims"].items()]
    L += ["", "## Active need (public proxies)"] + ([f"- {x}" for x in v["need"]] or ["- None found"]) + ["", "## Next action", a["next_action"], ""]
    if b:
        L += [f"## Recommended angle: {b['title']} ({b['label']}, {b['score']}/100, confidence {b['confidence']})", "- Evidence: " + "; ".join(b["evidence"]),
              f"- Offer: {b['offer']['title']}: {b['offer']['what']}", "- Missing: " + "; ".join(b["missing"]), "- Contradictory or risky: " + ("; ".join(b["contradictions"]) or "none found"), ""]
        L += ["## Likely objections (G2 review themes; deck excerpts, original links unavailable)"] + [f"- {o['theme']}: {o['answer']}" for o in b["objections"][:4]] + [""]
    else:
        L += ["## Evidence gap", "No angle is eligible. Research action: " + ", ".join(a["missing"][:4] or ["find a hiring, community or Common Room signal"]), ""]
    L += ["## Two-week ABM plan"] + [f"- {w}: {t}" for w, t in two_week(v)] + ["", "Success: a reply from the target persona and a meeting booked. Pipeline value is recorded only when an opportunity is actually created.", ""]
    L += ["## People"] + ([f"- {p['name']}, {p['title']} ({p['src']}{'' if p.get('verified_on') else '; current role unverified'})" for p in reco.people(a)] or ["- None found yet"])
    L += ["", "Internal relationship checks can be performed by Reo.Dev."]
    return "\n".join(L)


@app.route("/toolkits/<domain>.md")
def toolkit_export(domain):
    """Playbook plus a generated content pack for one priority account."""
    v = one(domain); a = v["a"]; b = v["rec"]["best"] or abort(404)
    pack = [dict(angle=b["angle"], region="US", state="draft", channel=c, text=content.build(a, b, c, "US")) for c in content.CORE]
    return Response(playbook_md(a) + "\n\n---\n\n" + content.markdown(a, pack), mimetype="text/markdown", headers={"Content-Disposition": f"attachment; filename={re.sub('[^a-z0-9.-]', '', domain)}-toolkit.md"})


@app.route("/playbooks/<domain>.md")
def playbook_export(domain):
    a = data()["by"].get(domain) or abort(404)
    return Response(playbook_md(a), mimetype="text/markdown", headers={"Content-Disposition": f"attachment; filename={re.sub('[^a-z0-9.-]', '', domain)}-playbook.md"})


@app.route("/playbooks/<domain>")
def playbook(domain):
    a = data()["by"].get(domain) or abort(404)
    v = one(domain)
    plan = two_week(v) if v["rec"]["best"] and v["ready"] != "Hold" else []
    return render_template("playbook.html", a=a, v=v, plan=plan, stage=stage_of(a), channels=account_channels(a), fresh=enrich(live.recent(db(), 30, domain)),
                           tasks=db().execute("SELECT * FROM studio_task WHERE domain=?", (domain,)).fetchall())


def ai_gate():
    """Shared AI limits: 6 calls a minute and a daily cap. Returns an error response, or None when a call may go ahead."""
    d = db()
    minute = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat(timespec="seconds")
    recent = d.execute("SELECT COUNT(*) AS n FROM studio_ai_log WHERE kind!='firecrawl' AND at>?", (minute,)).fetchone()["n"]
    today = d.execute("SELECT COUNT(*) AS n FROM studio_ai_log WHERE kind!='firecrawl' AND at>=?", (now()[:10],)).fetchone()["n"]
    if recent >= 6 or today >= int(os.getenv("AI_DAILY_CAP", "60")):
        return jsonify(ok=False, error="AI limit reached (6 a minute, daily cap). Try again shortly."), 429


def acct_facts(a, full=True):
    L = [f"{a['name']} ({a['domain']}): Tier {a['tier']}, score {round(a['score'])}/100, stage {stage_of(a)}. {(a.get('summary') or '')[:220]}", f"Next action: {a['next_action']}"]
    if not full:
        b = a["angles"][0] if a["angles"] else None
        return " ".join(L) + (f" Best angle: '{b['title']}' for {b['persona']}." if b else "")
    v = one(a["domain"]); b = v["rec"]["best"]
    L.append(f"Common Room: {v['cr'][1]}. Outreach readiness: {v['ready']} ({v['ready_why']}).")
    if b:
        L.append(f"Recommended canonical angle: {b['title']} ({b['label']}, confidence {b['confidence']}). Offer: {b['offer']['title']}. Missing: {'; '.join(b['missing'])}.")
    if v["need"]:
        L.append("Growth signals (not buying intent; none verified): " + "; ".join(v["need"]))
    L.append("Named people (public pages, current role unverified): " + ("; ".join(f"{p['name']}, {p['title']}" for p in reco.people(a)[:4]) or "none found"))
    ang = a["angles"][:3]
    if ang:
        L.append("Why now: " + ang[0]["why_now"])
    L += [f"Score part {DIMS.get(k, k)}: {v['score']}/{v['max']} ({v['why'][:140]})" for k, v in (a.get("dims") or {}).items()]
    L += [f"Angle '{x['title']}' for {x['persona']} ({x['confidence']} confidence): " + "; ".join(e for e in x["evidence"][:2] if e)[:260] for x in ang]
    L += ["Fresh signal: " + f"{r['fact']} ({r['source']}, {r['detected_at'][:10]})" for r in live.recent(db(), 30, a["domain"], 5)]
    L += ["Open task: " + t["text"] for t in db().execute("SELECT * FROM studio_task WHERE domain=? AND done=0", (a["domain"],)).fetchall()][:5]
    return "\n".join(L)


def mentioned(text):
    t = text.lower()
    return [a for a in data()["accounts"] if re.search(r"\b" + re.escape(a["name"].lower()) + r"\b", t) or a["domain"] in t]


@app.route("/search")
def search():
    q = request.args.get("q", "").strip().lower()[:60]
    hits = [a for a in data()["accounts"] if q and (q in a["name"].lower() or q in a["domain"])] if len(q) >= 2 else []
    hits.sort(key=lambda a: (not a["name"].lower().startswith(q), -a["score"]))
    return jsonify([dict(name=a["name"], domain=a["domain"], tier=a["tier"], score=round(a["score"])) for a in hits[:6]])


@app.route("/assistant", methods=["POST"])
def assistant():
    q = request.form.get("q", "").strip()[:400]
    if len(q) < 3:
        return jsonify(ok=False, error="Ask a question, for example: which accounts should I work first?"), 400
    if not ai.enabled():
        return jsonify(ok=False, error="Scout is switched off: no AI key is configured."), 503
    if (lim := ai_gate()):
        return lim
    d, A = data(), data()["accounts"]
    cur = d["by"].get(request.form.get("domain", ""))
    picked = ([cur] if cur else []) + [a for a in mentioned(q) if a is not cur][:2]
    top = sorted((a for a in A if a["tier"] == 1 and not a["reo_detected"]), key=lambda a: -a["score"])[:8]
    facts = [f"Studio: {len(A)} accounts; Tier 1 {sum(a['tier'] == 1 for a in A)}, Tier 2 {sum(a['tier'] == 2 for a in A)}, Tier 3 {sum(a['tier'] == 3 for a in A)}. Scores are from public evidence, Common Room status is only 'script detected' or unknown.",
             "Top Tier 1 accounts:"] + ["- " + acct_facts(a, False) for a in top]
    facts += ["Latest live signals:"] + [f"- {x['account']}: {x['fact']} ({x['source']}, {x['detected_at'][:10]})" for x in enrich(live.recent(db(), 14, limit=6))]
    facts += ["", "Focus account details:" if picked else ""] + [acct_facts(a) + "\n" for a in picked]
    try:
        hist = [(("User" if h.get("r") == "u" else "Scout"), str(h.get("t", ""))) for h in json.loads(request.form.get("hist") or "[]")[-4:]]
    except Exception:
        hist = []
    db().execute("INSERT INTO studio_ai_log(at,kind,domain) VALUES(?,?,?)", (now(), "assist", (cur or {}).get("domain", ""))); db().commit()
    try:
        res = ai.assist(q, "\n".join(facts), hist)
    except ai.AIError as e:
        res = dict(ok=False, error=str(e))
    if res.get("ok"):
        res["accounts"] = [dict(name=a["name"], domain=a["domain"]) for a in mentioned(res["text"])[:4]]
    return jsonify(res)


@app.route("/accounts/<domain>/ai/<kind>", methods=["POST"])
def ai_action(domain, kind):
    a = data()["by"].get(domain) or abort(404)
    if kind not in ("rewrite", "test", "triage", "timely"):
        abort(404)
    if not ai.enabled():
        return jsonify(ok=False, error="AI assist is switched off: no key is configured."), 503
    d = db()
    if (lim := ai_gate()):
        return lim
    ang = next((x for x in a["angles"] if x["id"] == request.form.get("angle")), None)
    mode, reply = request.form.get("mode", ""), request.form.get("reply", "").strip()
    sg = None
    if kind == "timely":  # the event comes from our own stored signal, never from the browser
        row = d.execute("SELECT * FROM studio_signal WHERE id=? AND domain=? AND baseline=0", (request.form.get("signal", "0"), domain)).fetchone() if request.form.get("signal", "").isdigit() else None
        sg = row and f"{row['fact']} (source: {row['source']}, seen {row['detected_at'][:10]})"
        ang = ang or next(iter(a["angles"]), None)
    if (kind not in ("triage",) and not ang) or (kind == "rewrite" and mode not in ai.MODES) or (kind == "triage" and len(reply) < 5) or (kind == "timely" and not sg):
        return jsonify(ok=False, error="Missing or invalid input."), 400
    d.execute("INSERT INTO studio_ai_log(at,kind,domain) VALUES(?,?,?)", (now(), kind, domain)); d.commit()  # counted before the call; no content is stored
    draft = (request.form.get("text") or (ang or {}).get("message", ""))[:1500]
    try:
        res = (ai.triage(reply) if kind == "triage" else ai.rewrite(ang, a, "timely", ang["message"], sg) if kind == "timely"
               else ai.rewrite(ang, a, mode, draft) if kind == "rewrite" else ai.pressure_test(ang, a, draft))
        if kind == "timely" and res.get("ok"):
            res["angle"] = ang["id"]
    except ai.AIError as e:
        res = dict(ok=False, error=str(e))
    return jsonify(res)


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(500)
def oops(e):
    code = getattr(e, "code", 500)
    msg = {400: "That request could not be processed. Go back and try again.", 404: "That page or account does not exist."}.get(code, "Something went wrong on our side. Nothing was lost.")
    return render_template("error.html", code=code, msg=msg), code


@app.route("/findings")
def findings():
    d = data(); A = d["accounts"]
    cr = Counter(a["cr_status"] for a in A)
    rd = json.load(open(HERE / "out" / "signals_reddit.json", encoding="utf-8")) if (HERE / "out" / "signals_reddit.json").exists() else {}
    live = _live()
    hn_cr = sum(h.get("mentions_common_room", False) for v in (live.get("accounts") or {}).values() for h in v)
    scripted = [a for a in A if a["cr_status"] == "script_detected" and not a["reo_detected"]]
    return render_template("findings.html", cr=cr, n=len(A), hn_cr=hn_cr, live_n=sum(len(v) for v in (live.get("accounts") or {}).values()), live_glob=len(live.get("global") or []),
                           reddit_n=len(rd.get("threads") or []), crc=Counter(reco.cr_class(a)[0] for a in A), show=showcase(), rec=d["reconciliation"], cr_sales=len(reco.CRX), scripted=scripted, curated=[a for a in A if a["angles"] and a["angles"][0].get("curated")])


@app.route("/demo")
def demo():
    m = json.load(open(HERE / "static" / "demo" / "manifest.json", encoding="utf-8")); t = 0.0; sc = []
    for s in m["scenes"]:
        sc.append(dict(label=s["label"], start=round(t, 2))); t += s["dur"]
    return render_template("demo.html", scenes=sc, checks=[s["check"] for s in m["scenes"]], total=f"{int(t // 60)}:{int(t % 60):02d}")


@app.route("/methodology")
def methodology():
    d = data(); A = d["accounts"]
    cov = dict(accounts=len(A), jobs=sum(a["jobs"] is not None for a in A), community=sum(bool(a["community"]) for a in A), packages=sum(bool(a["packages"]) for a in A),
               funding=sum(bool(a["stage"]) for a in A), contacts=sum(bool(a["contacts"]) for a in A), people=sum(bool(reco.people(a)) for a in A), researched=sum(bool(reco.stakeholders(a)) for a in A), current=sum(any(x['status']=='current' for x in reco.stakeholders(a)) for a in A), angles=sum(1 for r in ranked() if r["rec"]["best"] and r["rec"]["best"]["score"] >= 55))
    icp = json.load(open(HERE / "icp.json"))
    return render_template("methodology.html", d=d, cov=cov, icp=icp, W=reco.W)


if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", 5050)))
