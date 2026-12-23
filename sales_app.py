"""The Reo.Dev sales app: a short, focused tool for the sales team, separate from the research workspace.

A ranked list of the target accounts with the one reason to call each now, the people to contact, a ready-to-edit message for each (email, LinkedIn), and a place to log what happened.
Everything shown is read from the same research record the private workspace uses; the only thing this app writes is the activity log (status, owner, flag, note).
Deployed as its own site: the deploy copies this file over app.py. Optional SALES_PASSWORD puts a single shared password in front of it. Nothing is ever sent from here.
"""
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, url_for

import campaign_model as cm
import db
import intel_views
import market_regions
import sales_ai
import sales_growth
import sales_journey
import sales_kit
import sales_toolkit

HERE = Path(__file__).resolve().parent
PASSWORD = os.getenv("SALES_PASSWORD", "")
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or hashlib.sha256(("sales:" + PASSWORD + os.getenv("DATABASE_URL", "")).encode()).hexdigest()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.getenv("VERCEL")))

STATUSES = [("new", "Not started"), ("contacted", "Contacted"), ("replied", "Replied"), ("meeting", "Meeting booked"), ("won", "Won"), ("lost", "Lost"), ("not_now", "Not now")]
STATUS_LABEL = dict(STATUSES)
FLAGS = [("", "No flag"), ("in_pipeline", "Already in Reo.Dev's pipeline"), ("contacted_before", "Contacted before by Reo.Dev")]
FLAG_LABEL = dict(FLAGS)
SIGNALS = [("why_now", "Recent event"), ("hiring_signals", "Hiring"), ("developer_product", "Developer product"), ("github_presence", "GitHub"), ("community_footprint", "Community"), ("gtm_stack", "Tools on its site")]
FOLLOW_UP = {"contacted": 3, "replied": 1, "not_now": 45}   # days until the next touch when the status changes
ANGLE_OSS, ANGLE_LEADER, ANGLE_SAMPLE = "Who is behind your open-source installs", "A new leader or a known contact has moved", "A sample on your own traffic"


def messaging():
    try:
        return json.loads((HERE / "messaging_research.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def content(name):
    """A researched or drafted content file from content/<name>.json ({} when absent). Every file marks what is sourced, vendor-claimed, assumed or a target."""
    try:
        return json.loads((HERE / "content" / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------- gate and CSRF ----------
@app.before_request
def gate():
    if request.endpoint in ("static", "login", "landing", "thanks", "refer", "referral_link") or not PASSWORD or session.get("ok"):
        return None
    return redirect(url_for("login", next=request.path))


def token():
    session.setdefault("csrf", secrets.token_hex(16))
    return session["csrf"]


def check_csrf():
    if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        abort(400)


@app.context_processor
def _ctx():
    return {"embed": request.args.get("embed") == "1"}   # the account page is shown inside the drawer with no sidebar


app.jinja_env.globals.update(csrf=token, STATUSES=STATUSES, FLAGS=FLAGS, STATUS_LABEL=STATUS_LABEL, FLAG_LABEL=FLAG_LABEL)


@app.route("/login", methods=["GET", "POST"])
def login():
    err = ""
    if request.method == "POST":
        if PASSWORD and hmac.compare_digest(request.form.get("password", ""), PASSWORD):
            session["ok"] = True
            return redirect(request.args.get("next") or url_for("overview"))
        err = "That password is not right."
    return render_template("sales/login.html", err=err)


# ---------- data ----------
def init(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS sales_activity (account_key TEXT PRIMARY KEY, status TEXT, owner TEXT, flag TEXT, note TEXT, updated_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_log (id TEXT PRIMARY KEY, account_key TEXT, at TEXT, who TEXT, what TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_due (account_key TEXT PRIMARY KEY, due TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_ai_cache (k TEXT PRIMARY KEY, body TEXT, day TEXT)")


def fact(r, k):
    return (((r["a"].get("live") or {}).get(k)) or {}).get("value") or ""


def fact_url(r, k):
    return (((r["a"].get("live") or {}).get(k)) or {}).get("source_url") or ""


def first_sentence(t, n=190):
    t = re.sub(r"\s+", " ", t or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    s = m.group(1) if m else t
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def events(t):
    """The dated events in a 'why now' fact, ['2026-11: E2B launched ...', ...]."""
    parts = re.split(r"\.{1,2}\s+(?=(?:19|20)\d\d-\d\d:)", re.sub(r"\s+", " ", t or "").strip())
    ev = [p.strip().rstrip(".") for p in parts if p.strip()]
    return sorted(ev, key=lambda e: e[:7] if re.match(r"\d{4}-\d{2}", e) else "", reverse=True)   # newest first


def why_now(r):
    """The reasons to approach now, strongest first, each with its source."""
    out = []
    for k, label in SIGNALS:
        v = fact(r, k)
        if not v:
            continue
        if k == "hiring_signals" and not re.search(r"roles: [1-9]", v):
            continue
        if k == "gtm_stack" and "intent tools" not in v:
            continue
        if k == "why_now":
            out += [{"label": label, "text": first_sentence(e, 200), "url": fact_url(r, k)} for e in events(v)[:3]]
        else:
            out.append({"label": label, "text": first_sentence(v, 230), "url": fact_url(r, k)})
    return out


def contacts_for(r):
    cs = [c for c in (r["a"].get("relevant_contacts") or r["a"].get("contacts") or []) if c.get("stage") != "disqualified"]
    cs.sort(key=lambda c: (c.get("role") or {}).get("priority") or 9)
    return [{"name": c["name"], "title": c.get("title") or "", "link": c.get("linkedin") or c.get("evidence_url") or "", "confirm": c.get("origin") == "gemini-search"} for c in cs[:4]]


def view(r, act):
    hq = fact(r, "headquarters")
    reg = market_regions.region(market_regions.country(hq))
    cs = contacts_for(r)
    why = why_now(r)
    return {"key": r["key"], "name": r["name"], "rank": r["rank"], "tier": r["tier"], "domain": r["a"].get("domain") or "", "hq": hq, "region": reg, "size": first_sentence(fact(r, "employee_count"), 60),
            "does": first_sentence(fact(r, "core_product"), 220), "industry": fact(r, "sub_industry") or fact(r, "industry"), "why": why, "one": (why[0]["text"] if why else ""), "contacts": cs,
            "seg": cm.segment(r), "band": cm.band(cm.headcount(r)), "acv": cm.acv(cm.headcount(r)), "f": cm.factors(r), "trigger": bool(fact(r, "why_now")),
            "status": act.get("status") or "new", "owner": act.get("owner") or "", "flag": act.get("flag") or "", "note": act.get("note") or "", "updated": act.get("updated_at") or ""}


def load():
    g = intel_views._gtm()
    rows = g["tier1"] + g["tier2"] + g["tier3"]
    with db.connect() as conn:
        init(conn)
        acts = {a["account_key"]: dict(a) for a in conn.rows("SELECT * FROM sales_activity")}
        dues = {a["account_key"]: a["due"] for a in conn.rows("SELECT * FROM sales_due")}
        vs = [view(r, acts.get(r["key"], {})) for r in rows]
        for v in vs:
            v["due"] = dues.get(v["key"]) or ""
        sales_journey.attach(vs, conn)
    return vs, {r["key"]: r for r in rows}


def tone(region):
    return "eu" if region in ("Europe", "Israel / Middle East") else "us"


def repo_name(r):
    m = re.search(r"top repository ([\w.-]+)", fact(r, "github_presence"))
    return m.group(1) if m else ""


def pick_angle(r):
    if re.search(r"appointed|joins as|joined as|hired|head of|chief|\bvp\b", fact(r, "why_now"), re.I):
        return ANGLE_LEADER
    if fact(r, "github_presence") or re.search(r"(npm|PyPI) [\d,]{5,}", fact(r, "developer_product")) or "open source: yes" in fact(r, "developer_ecosystem").lower():
        return ANGLE_OSS
    return ANGLE_SAMPLE


def fact_phrase(r):
    """A true, sourced usage fact for the 'has ...' slot: GitHub stars or weekly downloads, else empty."""
    m = re.search(r"([\d,]{4,}) stars", fact(r, "github_presence"))
    if m:
        return f"{m.group(1)} GitHub stars across its repositories"
    m = re.search(r"(npm|PyPI) ([\d,]{5,}) downloads a week", fact(r, "developer_product"))
    return f"about {m.group(2)} downloads a week on {m.group(1)}" if m else ""


def fill(text, v, r, contact):
    """Fill what is certain (name, company, first name, project); leave the rest in [brackets] for the rep."""
    first = (contact["name"].split()[0] if contact else "")
    ph = fact_phrase(r)
    if ph:
        text = re.sub(r"has \[a true fact from the record[^\]]*\]", "has " + ph, text)
    proj = repo_name(r) or v["name"]
    for a, b in (("[Company]", v["name"]), ("[project]", proj), ("[Project]", proj), ("[first name]", first)):
        if b:
            text = text.replace(a, b)
    return text


def kit(r, v, angle_name=None, region=None):
    M = messaging()
    angles = M.get("angles") or []
    name = angle_name or pick_angle(r)
    a = next((x for x in angles if x["name"] == name), angles[0] if angles else None)
    if not a:
        return None
    reg = region or tone(v["region"])
    c = v["contacts"][0] if v["contacts"] else None
    part = a.get(reg) or {}
    out = {"angle": a["name"], "when": a.get("when", ""), "why": a.get("why", ""), "needs": a.get("proof_needed", ""), "region": reg, "pieces": []}
    for label, key in (("Email", "email"), ("LinkedIn connection note", "linkedin_note"), ("LinkedIn follow-up", "linkedin_followup")):
        p = part.get(key)
        if p:
            body = fill(p.get("body") or p.get("text") or "", v, r, c)
            out["pieces"].append({"label": label, "subject": fill(p.get("subject", ""), v, r, c), "body": body})
    return out


# ---------- pages ----------
@app.route("/engage")
def engage():
    """Sales engagement: what is due, who to approach next, and a box to ask the list a question."""
    vs, _ = load()
    today = date.today().isoformat()
    counts = {k: sum(1 for v in vs if v["status"] == k) for k, _ in STATUSES}
    due = sorted([v for v in vs if v["due"] and v["due"] <= today and v["status"] in ("contacted", "replied", "not_now")], key=lambda v: v["due"])
    nxt = [v for v in vs if v["status"] == "new" and not v["flag"]][:5]
    with db.connect() as conn:
        sales_growth.init(conn)
        inbound = conn.rows("SELECT count(*) AS n FROM sales_leads WHERE status = 'new'")[0]["n"]
        custs = [dict(r) for r in conn.rows("SELECT * FROM sales_customer")]
    behind = 0
    for c in custs:
        st, done = date.fromisoformat(c["started"]), set(filter(None, (c["done"] or "").split(",")))
        behind += any(k not in done and st + timedelta(days=d) < date.today() for k, _l, d in sales_growth.MILESTONES)
    return render_template("sales/engage.html", inbound=inbound, customers=len(custs), behind=behind, counts=counts, due=due, nxt=nxt, total=len(vs), today=today, renew=max((date(2027, 1, 1) - date.today()).days, 0),
                           examples=["Which Priority accounts in Europe have a hiring signal?", "Open-source companies with a named contact and no outreach yet", "Which accounts raised money recently?"])


@app.route("/accounts")
def accounts():
    vs, _ = load()
    today = date.today().isoformat()
    rows = [{"key": v["key"], "name": v["name"], "one": first_sentence(v["one"], 110), "region": v["region"], "seg": v["seg"], "f": v["f"], "status": v["status"], "flag": v["flag"], "due": v["due"], "tier": v["tier"],
             "upd": v["updated"], "stage": v["stage"], "roles": len(v["roles"]), "tx": v["tx"], "late": bool(v["due"] and v["due"] <= today and v["status"] in ("contacted", "replied", "not_now")),
             "contact": (v["cr"]["champions"][0]["name"] + ", " + v["cr"]["champions"][0]["title"]) if v["cr"] and v["cr"]["champions"] else (v["contacts"][0]["name"] + (", " + v["contacts"][0]["title"] if v["contacts"][0]["title"] else "")) if v["contacts"] else ""} for v in vs]
    n = len(vs)
    counts = {k: sum(1 for v in vs if v["status"] == k) for k, _l in STATUSES}
    with db.connect() as conn:
        sales_growth.init(conn)
        inbound = conn.rows("SELECT count(*) AS n FROM sales_leads WHERE status = 'new'")[0]["n"]
    cov = [("Common Room use known", sum(1 for v in vs if v["cr"] and v["cr"]["uses"] != "unknown")), ("Users identified", sum(1 for v in vs if v["cr"] and v["cr"]["users"])), ("Champion identified", sum(1 for v in vs if v["cr"] and v["cr"]["champions"])), ("Recent signal found", sum(1 for v in vs if v["why"]))]
    return render_template("sales/accounts.html", rows=rows, weights=cm.DEFAULT_WEIGHTS, statuses=STATUSES, counts=counts, total=n, inbound=inbound, due=sum(1 for r in rows if r["late"]),
                           reached=n - counts["new"], target=70, stages=sales_journey.STAGES, cov=[(l, round(100 * c / max(n, 1))) for l, c in cov], with_contact=sum(1 for v in vs if v["contacts"] or (v["cr"] and (v["cr"]["users"] or v["cr"]["champions"]))), no_contact_top=sum(1 for v in vs if v["tier"] == 1 and not (v["cr"] and v["cr"]["champions"])),
                           regions=sorted({v["region"] for v in vs if v["region"] != "Unknown"}), segs=sorted({v["seg"] for v in vs}))


@app.route("/pipeline")
def pipeline():
    vs, _ = load()
    cols = [(k, l, [v for v in vs if v["status"] == k]) for k, l in STATUSES if k != "new"]
    return render_template("sales/pipeline.html", cols=cols, today=date.today().isoformat())


@app.route("/reference")
def reference():
    return render_template("sales/reference.html")


@app.route("/market")
def market():
    """Stage 1: competitor analysis, segmentation and positioning, in short."""
    vs, _ = load()
    try:
        R = json.loads((HERE / "market_research.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        R = {}
    segs = {}
    for v in vs:
        e = segs.setdefault(v["seg"], {"name": v["seg"], "n": 0, "acv": 0, "t1": 0})
        e["n"] += 1
        e["acv"] += v["acv"]
        e["t1"] += v["tier"] == 1
    S = content("assets_strategy")
    return render_template("sales/market.html", comps=(R.get("competition") or {}).get("competitors") or [], segs=sorted(segs.values(), key=lambda e: -e["n"]), pos=(S.get("positioning") or {}), total=len(vs), R=R)


@app.route("/campaigns")
def campaigns():
    """Stage 4: ABM, inbound, outbound, content and referrals, each with its live numbers."""
    with db.connect() as conn:
        sales_growth.init(conn)
        sales_toolkit.init(conn)
        q = lambda sql: conn.rows(sql)[0]["n"]
        n = {"toolkits": q("SELECT count(*) AS n FROM sales_toolkit"), "leads": q("SELECT count(*) AS n FROM sales_leads"), "new_leads": q("SELECT count(*) AS n FROM sales_leads WHERE status = 'new'"),
             "views": q("SELECT count(*) AS n FROM sales_events WHERE kind = 'view' AND sim = 0"), "variants": q("SELECT count(*) AS n FROM sales_variants"), "refs": q("SELECT count(*) AS n FROM sales_referrers")}
    vs, _ = load()
    n["sequence"] = sum(1 for v in vs if v["status"] != "new")
    return render_template("sales/campaigns.html", n=n, total=len(vs))


def toolkit_keys():
    with db.connect() as conn:
        sales_toolkit.init(conn)
        return {r["account_key"] for r in conn.rows("SELECT account_key FROM sales_toolkit_sum")}


@app.route("/toolkits")
def toolkits():
    """The stored sales toolkit of every company: when it was built, how many steps and channels, the chance of a meeting, and when Scout last read the company's site."""
    vs, _ = load()
    with db.connect() as conn:
        sales_toolkit.init(conn)
        meta = {r["account_key"]: dict(r) for r in conn.rows("SELECT * FROM sales_toolkit_sum")}
    rows = [{**v, "tk": meta.get(v["key"])} for v in vs]
    return render_template("sales/toolkits.html", rows=rows, built=sum(1 for r in rows if r["tk"]), total=len(vs))


@app.route("/scenarios")
def scenarios():
    return render_template("sales/scenarios.html", E=content("evidence"), P=content("plan"))


@app.route("/positioning")
def positioning():
    return render_template("sales/positioning.html", S=content("assets_strategy"), C=content("assets_copy"), M=messaging())


@app.route("/campaign")
def campaign():
    return render_template("sales/campaign.html", C=content("assets_copy"), S=content("assets_strategy"), CH=content("channels"), M=messaging())


@app.route("/plan")
def plan():
    return render_template("sales/plan.html", P=content("plan"))


@app.route("/model")
def model():
    vs, _ = load()
    avg = lambda xs: round(sum(x["acv"] for x in xs) / max(len(xs), 1))
    D = content("model_defaults")
    for i in D.get("inputs", []):
        if i["k"] == "acv1":
            i["v"] = avg([v for v in vs if v["tier"] == 1])
        if i["k"] == "acv2":
            i["v"] = avg([v for v in vs if v["tier"] == 2])
    return render_template("sales/model.html", P=content("plan"), B=content("benchmarks"), D=D)


@app.route("/a/<key>")
def account(key):
    vs, raw = load()
    v = next((x for x in vs if x["key"] == key), None)
    if not v:
        abort(404)
    r = raw[key]
    M = messaging()
    angle = request.args.get("angle") or None
    region = request.args.get("region") if request.args.get("region") in ("us", "eu") else None
    with db.connect() as conn:
        init(conn)
        log = [dict(x) for x in conn.rows("SELECT at, who, what FROM sales_log WHERE account_key = ? ORDER BY at DESC", [key])][:12]
    return render_template("sales/account.html", STAGE_LIST=sales_journey.STAGES, v=v, region=tone(v["region"]), log=log, prev=_neighbour(vs, key, -1), nxt=_neighbour(vs, key, 1))


def _neighbour(vs, key, step):
    i = next((i for i, x in enumerate(vs) if x["key"] == key), None)
    return vs[i + step] if i is not None and 0 <= i + step < len(vs) else None


@app.post("/a/<key>/log")
def save(key):
    check_csrf()
    status = request.form.get("status", "new")
    flag = request.form.get("flag", "")
    if status not in STATUS_LABEL or flag not in FLAG_LABEL:
        abort(400)
    who, note, owner = (request.form.get(k, "").strip()[:120] for k in ("who", "note", "owner"))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    with db.connect() as conn:
        init(conn)
        before = (conn.rows("SELECT * FROM sales_activity WHERE account_key = ?", [key]) or [{}])[0]
        if not conn.rows("SELECT 1 AS x FROM sales_activity WHERE account_key = ?", [key]) and not any((status != "new", flag, owner, note)):
            return redirect(url_for("account", key=key))
        conn.execute("DELETE FROM sales_activity WHERE account_key = ?", [key])
        conn.execute("INSERT INTO sales_activity (account_key, status, owner, flag, note, updated_at) VALUES (?,?,?,?,?,?)", [key, status, owner, flag, request.form.get("note", "").strip()[:1000], now])
        changes = [x for x in (f"Status: {STATUS_LABEL[status]}" if status != (before.get("status") or "new") else "", f"Flag: {FLAG_LABEL[flag]}" if flag != (before.get("flag") or "") else "",
                               f"Owner: {owner}" if owner and owner != (before.get("owner") or "") else "", f"Note: {note[:160]}" if note and note != (before.get("note") or "")[:120] else "") if x]
        due = (request.form.get("due") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
            was = (conn.rows("SELECT due FROM sales_due WHERE account_key = ?", [key]) or [{}])[0].get("due") or ""
            due = (date.today() + timedelta(days=FOLLOW_UP[status])).isoformat() if status in FOLLOW_UP and status != (before.get("status") or "new") else was
        if status in ("won", "lost", "meeting", "new"):
            due = ""
        conn.execute("DELETE FROM sales_due WHERE account_key = ?", [key])
        if due:
            conn.execute("INSERT INTO sales_due (account_key, due) VALUES (?,?)", [key, due])
        if changes:
            conn.execute("INSERT INTO sales_log (id, account_key, at, who, what) VALUES (?,?,?,?,?)", [secrets.token_hex(8), key, now, owner or "someone", "; ".join(changes)])
    return redirect(url_for("account", key=key) + "#log")


@app.route("/playbook")
def playbook():
    return render_template("sales/playbook.html", S=content("assets_strategy"), M=messaging(), T=content("channel_toolkit"), F=sales_ai.FORMATS)


# ---------- AI endpoints ----------
def api_guard(kind):
    """CSRF header, then the per-visitor and daily caps. None when allowed, else an error response."""
    if not hmac.compare_digest(request.headers.get("X-CSRF", ""), session.get("csrf", "x")):
        return jsonify(error="Reload the page and try again."), 400
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0]
    try:
        with db.connect() as conn:
            sales_ai.spend(conn, sales_ai.visitor(ip, request.headers.get("User-Agent", "")), kind)
    except sales_ai.Limit as e:
        return jsonify(error=str(e)), 429
    return None


def ai_call(kind, fn):
    err = api_guard(kind)
    if err:
        return err
    import llm
    try:
        return jsonify(ok=True, **fn())
    except (ValueError, RuntimeError, llm.LLMError) as e:
        return jsonify(error=str(e)[:300] or "The AI service did not answer. Try again."), 502


def _acct(key):
    vs, raw = load()
    v = next((x for x in vs if x["key"] == key), None)
    if not v:
        abort(404)
    with db.connect() as conn:
        v["intel"] = sales_toolkit.load(conn, key)[0]   # what Scout read on the company's own pages, when it has
    return v, raw[key]


def cache_get(kind, key):
    with db.connect() as conn:
        init(conn)
        hit = conn.rows("SELECT body, day FROM sales_ai_cache WHERE k = ?", [f"{kind}:{key}"])
    if hit and (date.today() - date.fromisoformat(hit[0]["day"])).days < 7:
        return json.loads(hit[0]["body"])
    return None


def cache_put(kind, key, body):
    with db.connect() as conn:
        conn.execute("DELETE FROM sales_ai_cache WHERE k = ?", [f"{kind}:{key}"])
        conn.execute("INSERT INTO sales_ai_cache (k, body, day) VALUES (?,?,?)", [f"{kind}:{key}", json.dumps(body), date.today().isoformat()])


@app.post("/api/draft")
def api_draft():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    angle = next((a for a in messaging().get("angles", []) if a["name"] == j.get("angle")), None)
    region = j.get("region") if j.get("region") in ("us", "eu") else tone(v["region"])
    ci = j.get("contact")
    contact = v["contacts"][ci] if isinstance(ci, int) and 0 <= ci < len(v["contacts"]) else (v["contacts"][0] if v["contacts"] else None)
    if not angle:
        return jsonify(error="Choose an angle."), 400
    return ai_call("draft", lambda: sales_ai.draft(v, contact, angle, region))


@app.post("/api/brief")
def api_brief():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    hit = cache_get("brief", v["key"])
    if hit:
        return jsonify(ok=True, brief=hit, cached=True)
    names = [a["name"] for a in messaging().get("angles", [])]

    def run():
        b = sales_ai.brief(v, names)
        cache_put("brief", v["key"], b)
        return {"brief": b, "cached": False}
    return ai_call("brief", run)


@app.get("/api/toolkit/<key>")
def api_toolkit(key):
    """The stored toolkit and intelligence for an account (built ahead of time by build_sales_toolkits.py), or nulls."""
    vs, _ = load()
    if not any(x["key"] == key for x in vs):
        abort(404)
    with db.connect() as conn:
        intel, tk = sales_toolkit.load(conn, key)
    return jsonify(ok=True, intel=intel, toolkit=tk)


@app.post("/api/scout")
def api_scout():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    q = (j.get("q") or "").strip()
    if len(q) < 3:
        return jsonify(error="Type a question."), 400
    with db.connect() as conn:
        tk = sales_toolkit.load(conn, v["key"])[1]
    return ai_call("scout", lambda: {"scout": sales_ai.scout(v, q, (tk or {}).get("play"))})


@app.route("/anatomy")
def anatomy():
    return render_template("sales/anatomy.html")


@app.post("/api/play")
def api_play():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    hit = cache_get("play", v["key"]) if not j.get("fresh") else None
    if hit:
        return jsonify(ok=True, play=hit, cached=True)

    def run():
        p = sales_ai.play(v, {c["name"] for c in v["contacts"]})
        cache_put("play", v["key"], p)
        return {"play": p, "cached": False}
    return ai_call("play", run)


@app.post("/api/asset")
def api_asset():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    channel = j.get("channel")
    hooks, steps = j.get("hooks") or [], j.get("step") or {}
    if channel not in sales_ai.ASSET_SPEC or not isinstance(steps, dict):
        return jsonify(error="Choose a channel from the plan."), 400
    hook = hooks[steps.get("hook", 0)] if isinstance(steps.get("hook"), int) and 0 <= steps.get("hook", 0) < len(hooks) else (hooks[0] if hooks else None)
    if not hook:
        return jsonify(error="Build the plan first."), 400
    region = j.get("region") if j.get("region") in ("us", "eu") else tone(v["region"])
    ci = j.get("contact")
    contact = v["contacts"][ci] if isinstance(ci, int) and 0 <= ci < len(v["contacts"]) else (v["contacts"][0] if v["contacts"] else None)
    clean = {k: str(hook.get(k, ""))[:400] for k in ("fact", "so_what", "format")}
    step = {"day": int(steps.get("day") or 1), "channel": channel, "audience": str(steps.get("audience", ""))[:200], "concept": str(steps.get("concept", ""))[:400]}
    return ai_call("asset", lambda: {"asset": sales_ai.asset(v, contact, channel, step, clean, region)})


@app.post("/api/reply")
def api_reply():
    j = request.get_json(silent=True) or {}
    v, _r = _acct(j.get("key", ""))
    text = (j.get("text") or "").strip()
    if len(text) < 3:
        return jsonify(error="Paste the prospect's reply first."), 400
    return ai_call("reply", lambda: {"reply": sales_ai.reply(v, text, content("assets_strategy").get("objections") or [])})


@app.post("/api/ask")
def api_ask():
    q = ((request.get_json(silent=True) or {}).get("q") or "").strip()
    if len(q) < 3:
        return jsonify(error="Type a question."), 400
    vs, _ = load()
    def tags(v):
        t = " ".join(w["text"] for w in v["why"]).lower()
        return [x for x, hit in (("hiring", any(w["label"] == "Hiring" for w in v["why"])), ("funded", bool(re.search(r"raised|series [a-z]|funding", t))),
                                 ("open-source", "open source" in (v["does"] or "").lower() or any("GitHub" in w["label"] for w in v["why"]))) if hit]
    rows = [{"key": v["key"], "name": v["name"], "tier": {1: "Priority", 2: "Next"}.get(v["tier"], "Other"), "seg": v["seg"], "region": v["region"], "band": v["band"], "score": cm.score(v["f"]),
             "status": v["status"], "contact": bool(v["contacts"]), "tags": tags(v), "one": v["one"]} for v in vs]
    names = {v["key"]: v["name"] for v in vs}

    def run():
        r = sales_ai.ask(q, rows)
        return {"answer": r["answer"], "accounts": [{"key": k, "name": names[k]} for k in r["keys"]]}
    return ai_call("ask", run)


def mark_won(conn, key):
    """A customer record moves the account to Won in the pipeline, keeping its owner, flag and note."""
    init(conn)
    before = (conn.rows("SELECT * FROM sales_activity WHERE account_key = ?", [key]) or [{}])[0]
    conn.execute("DELETE FROM sales_activity WHERE account_key = ?", [key])
    conn.execute("INSERT INTO sales_activity (account_key, status, owner, flag, note, updated_at) VALUES (?,?,?,?,?,?)", [key, "won", before.get("owner") or "", before.get("flag") or "", before.get("note") or "", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")])
    conn.execute("DELETE FROM sales_due WHERE account_key = ?", [key])


sales_growth.register(app, {"load": load, "check_csrf": check_csrf, "ai_call": ai_call, "tone": tone, "mark_won": mark_won})
sales_journey.register(app, {"toolkit_keys": toolkit_keys, "load": load, "check_csrf": check_csrf, "ai_call": ai_call, "content": content})
sales_kit.register(app, load, content)


@app.route("/export.csv")
def export():
    vs, _ = load()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Rank", "Account", "Website", "Region", "Headquarters", "Status", "Owner", "Flag", "Why now", "First contact", "Title"])
    for v in vs:
        c = v["contacts"][0] if v["contacts"] else {}
        w.writerow([v["rank"], v["name"], v["domain"], v["region"], v["hq"], STATUS_LABEL[v["status"]], v["owner"], FLAG_LABEL[v["flag"]], v["one"], c.get("name", ""), c.get("title", "")])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=reo-accounts.csv"})
