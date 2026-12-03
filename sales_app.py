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
from datetime import date, datetime, timezone
from pathlib import Path

from flask import Flask, Response, abort, redirect, render_template, request, session, url_for

import campaign_model as cm
import db
import intel_views
import market_regions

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
    if request.endpoint in ("static", "login") or not PASSWORD or session.get("ok"):
        return None
    return redirect(url_for("login", next=request.path))


def token():
    session.setdefault("csrf", secrets.token_hex(16))
    return session["csrf"]


def check_csrf():
    if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        abort(400)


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
    return [view(r, acts.get(r["key"], {})) for r in rows], {r["key"]: r for r in rows}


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
@app.route("/")
def overview():
    vs, raw = load()
    plan = content("plan")
    counts = {k: sum(1 for v in vs if v["status"] == k) for k, _ in STATUSES}
    opp = cm.opportunity([raw[v["key"]] for v in vs])
    renew = (date(2027, 1, 1) - date.today()).days
    nxt = (plan.get("daily_plan") or [{}])[0]
    return render_template("sales/overview.html", vs=vs, counts=counts, opp=opp, renew=renew, top=vs[:5], nxt=nxt, total=len(vs), with_contact=sum(1 for v in vs if v["contacts"]),
                           with_trigger=sum(1 for v in vs if v["trigger"]), regions={k: sum(1 for v in vs if v["region"] == k) for k in sorted({v["region"] for v in vs})})


@app.route("/accounts")
def accounts():
    vs, raw = load()
    rows = [{"key": v["key"], "name": v["name"], "does": v["does"], "one": v["one"], "region": v["region"], "seg": v["seg"], "band": v["band"], "acv": v["acv"], "f": v["f"], "status": v["status"],
             "flag": v["flag"], "contact": (v["contacts"][0]["name"] + (", " + v["contacts"][0]["title"] if v["contacts"][0]["title"] else "")) if v["contacts"] else "", "tier0": v["tier"]} for v in vs]
    segs = {}
    for v in vs:
        e = segs.setdefault(v["seg"], {"name": v["seg"], "n": 0, "acv": 0, "t1": 0, "score": 0})
        e["n"] += 1
        e["acv"] += v["acv"]
        e["t1"] += v["tier"] == 1
        e["score"] += cm.score(v["f"])
    for e in segs.values():
        e["avg"] = round(e.pop("score") / e["n"])
    bands = {b[0]: 0 for b in cm.SIZE_BANDS}
    bands["Size unknown"] = 0
    for v in vs:
        bands[v["band"]] += 1
    approach = {x["segment"]: x for x in (content("assets_copy").get("pillars_by_segment") or [])}
    opp = cm.opportunity([raw[v["key"]] for v in vs])
    return render_template("sales/accounts.html", rows=rows, segs=sorted(segs.values(), key=lambda e: -e["n"]), bands=bands, weights=cm.DEFAULT_WEIGHTS, help=cm.FACTOR_HELP, opp=opp, approach=approach,
                           statuses=STATUSES, regions=sorted({v["region"] for v in vs if v["region"] != "Unknown"}), total=len(vs))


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
    k = kit(r, v, angle, region)
    facts = [(lbl, fact(r, fk)) for fk, lbl in (("headquarters", "Headquarters"), ("employee_count", "Size"), ("company_stage", "Stage"), ("target_customers", "Sells to"), ("business_model", "Business model")) if fact(r, fk)]
    return render_template("sales/account.html", v=v, kit=k, angles=[a["name"] for a in (M.get("angles") or [])], facts=facts, log=log, prev=_neighbour(vs, key, -1), nxt=_neighbour(vs, key, 1))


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
        if changes:
            conn.execute("INSERT INTO sales_log (id, account_key, at, who, what) VALUES (?,?,?,?,?)", [secrets.token_hex(8), key, now, owner or "someone", "; ".join(changes)])
    return redirect(url_for("account", key=key) + "#log")


@app.route("/playbook")
def playbook():
    return redirect(url_for("campaign") + "#angles")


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
