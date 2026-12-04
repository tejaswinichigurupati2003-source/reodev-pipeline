"""Growth features of the campaign center, the consumer-growth half of the loop: a public landing page with a live A/B test and lead capture, a creative lab, referrals, customers (onboarding,
health, retention) and a deal desk.  Everything here writes to the same database as the rest of the app; the public pages (/sample, /refer, /r/<code>) need no login.
Registered on the app by sales_app: register(app, deps)."""
import hashlib
import math
import random
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from flask import abort, jsonify, redirect, render_template, request, session, url_for

import db
import sales_ai

MILESTONES = [("data", "Data connected (S3 or API import)", 3), ("signals", "First signals reaching the CRM or Slack", 7), ("team", "Team trained and an owner named", 14), ("meeting", "First meeting sourced from a signal", 30),
              ("referral", "Referral or reference asked for", 45), ("review", "Value review held", 60), ("renewal", "Renewal conversation opened", 270)]
LEAD_STATUS = [("new", "New"), ("contacted", "Contacted"), ("meeting", "Meeting"), ("won", "Won"), ("closed", "Closed")]
KINDS = [("customer", "Customer"), ("investor", "Investor"), ("partner", "Partner or agency"), ("alum", "Alum or friend"), ("employee", "Reo.Dev team")]
ROLES = ["Developer relations or community", "Growth or demand generation", "Revenue or marketing operations", "Marketing leader", "Sales leader", "Founder or GTM lead", "Engineering", "Other"]
FREE = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "live.com", "aol.com"}
SEED = [("A", "See who is behind your developer traffic", "Reo.Dev reads GitHub, package installs and documentation activity and shows the company, role and location behind it. Get a sample on your own data.", "Get my sample"),
        ("B", "Find the companies behind your open-source installs", "Stars and installs are not accounts. See which companies use your project, and which engineers are evaluating it, from public developer sources.", "Show me who is behind my installs")]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


def init(conn):
    for sql in ("CREATE TABLE IF NOT EXISTS sales_variants (id TEXT PRIMARY KEY, surface TEXT, headline TEXT, body TEXT, cta TEXT, idea TEXT, active INTEGER, origin TEXT, created_at TEXT)",
                "CREATE TABLE IF NOT EXISTS sales_events (id TEXT PRIMARY KEY, at TEXT, kind TEXT, variant TEXT, ref TEXT, sim INTEGER, who TEXT)",
                "CREATE TABLE IF NOT EXISTS sales_leads (id TEXT PRIMARY KEY, at TEXT, source TEXT, variant TEXT, ref TEXT, company TEXT, name TEXT, email TEXT, role TEXT, region TEXT, repo TEXT, note TEXT, consent INTEGER, "
                "account_key TEXT, score INTEGER, status TEXT)",
                "CREATE TABLE IF NOT EXISTS sales_referrers (code TEXT PRIMARY KEY, name TEXT, org TEXT, kind TEXT, created_at TEXT)",
                "CREATE TABLE IF NOT EXISTS sales_customer (account_key TEXT PRIMARY KEY, started TEXT, acv INTEGER, done TEXT, note TEXT)"):
        conn.execute(sql)
    if not conn.rows("SELECT id FROM sales_variants WHERE surface = 'hero'"):
        for vid, h, b, c in SEED:
            conn.execute("INSERT INTO sales_variants (id, surface, headline, body, cta, idea, active, origin, created_at) VALUES (?,?,?,?,?,?,?,?,?)", [vid, "hero", h, b, c, "", 1, "seed", now() + vid])


def who_hash():
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "").split(",")[0]
    return hashlib.sha256(f"{ip}|{request.headers.get('User-Agent', '')}".encode()).hexdigest()[:12]


def ztest(c1, n1, c2, n2):
    """Two-sided p-value for a difference between two conversion rates (normal approximation); None when there is no data."""
    if min(n1, n2) == 0:
        return None
    p = (c1 + c2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return 1.0 if se == 0 else math.erfc(abs(c2 / n2 - c1 / n1) / se / math.sqrt(2))


def variant_stats(conn, sim=False):
    vs = [dict(r) for r in conn.rows("SELECT * FROM sales_variants WHERE surface = 'hero' ORDER BY created_at")]
    ev = {(r["variant"], r["kind"]): r["n"] for r in conn.rows("SELECT variant, kind, count(*) AS n FROM sales_events WHERE sim = ? GROUP BY variant, kind", [1 if sim else 0])}
    for v in vs:
        v["views"], v["leads"] = ev.get((v["id"], "view"), 0), ev.get((v["id"], "lead"), 0)
        v["rate"] = v["leads"] / v["views"] if v["views"] else None
    if vs:
        c = vs[0]
        for v in vs:
            v["lift"] = (v["rate"] / c["rate"] - 1) if v is not c and c["rate"] and v["rate"] is not None else None
            v["p"] = ztest(c["leads"], c["views"], v["leads"], v["views"]) if v is not c else None
            v["call"] = ("Control" if v is c else "Not enough data" if min(c["views"], v["views"]) < 100 else "Winner" if v["p"] is not None and v["p"] < 0.1 and v["rate"] > c["rate"] else
                         "Loser" if v["p"] is not None and v["p"] < 0.1 else "No clear difference")
    return vs


def lead_score(email, role, repo, matched):
    dom = email.split("@")[-1].lower()
    s = 0
    s += 50 if matched else 0
    s += 15 if dom not in FREE else 0
    s += 20 if re.search(r"developer relations|growth|operations|marketing|sales|founder", role or "", re.I) else 5 if role else 0
    s += 15 if repo else 0
    return min(100, s)


def register(app, D):
    """D: load() -> (views, raw), check_csrf(), ai_call(kind, fn), tone(region), PUBLIC (list to extend with the public endpoint names)."""

    def pick_variant(conn):
        vs = [dict(r) for r in conn.rows("SELECT * FROM sales_variants WHERE surface = 'hero' AND active = 1 ORDER BY created_at")]
        if not vs:
            return None
        cur = next((v for v in vs if v["id"] == session.get("vid")), None)
        return cur or random.choice(vs)

    # ---------- public: landing, thanks, referral form, referral link ----------
    @app.route("/sample", methods=["GET", "POST"])
    def landing():
        region = "eu" if request.values.get("region") == "eu" else "us"
        err = ""
        with db.connect() as conn:
            init(conn)
            code = request.args.get("ref") or session.get("ref") or ""
            if code and conn.rows("SELECT code FROM sales_referrers WHERE code = ?", [code]):
                session["ref"] = code
            else:
                code = ""
            v = pick_variant(conn)
            if request.method == "POST":
                D["check_csrf"]()
                f = {k: request.form.get(k, "").strip()[:300] for k in ("name", "email", "company", "role", "repo", "note")}
                n_recent = conn.rows("SELECT count(*) AS n FROM sales_events WHERE kind = 'lead' AND who = ? AND at > ?", [who_hash(), (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")])[0]["n"]
                if request.form.get("website"):                                   # honeypot: a person never fills this
                    return redirect(url_for("thanks"))
                if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", f["email"]):
                    err = "Enter a work email address."
                elif region == "eu" and not request.form.get("consent"):
                    err = "Please tick the box so we can use your details to prepare the sample."
                elif n_recent >= 5:
                    err = "Too many requests from this device. Try again later."
                else:
                    vs, _ = D["load"]()
                    dom = f["email"].split("@")[-1].lower()
                    acct = next((x for x in vs if x["domain"] and (dom == x["domain"] or dom.endswith("." + x["domain"]))), None)
                    lid = secrets.token_hex(6)
                    conn.execute("INSERT INTO sales_leads (id, at, source, variant, ref, company, name, email, role, region, repo, note, consent, account_key, score, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                 [lid, now(), "referral" if code else "landing", v["id"] if v else "", code, f["company"] or (acct["name"] if acct else ""), f["name"], f["email"], f["role"], region, f["repo"], f["note"],
                                  1 if request.form.get("consent") else 0, acct["key"] if acct else "", lead_score(f["email"], f["role"], f["repo"], bool(acct)), "new"])
                    conn.execute("INSERT INTO sales_events (id, at, kind, variant, ref, sim, who) VALUES (?,?,?,?,?,?,?)", [secrets.token_hex(6), now(), "lead", v["id"] if v else "", code, 0, who_hash()])
                    return redirect(url_for("thanks", name=f["name"].split(" ")[0] if f["name"] else ""))
            seen = session.get("seen") or []
            if v and request.method == "GET" and v["id"] not in seen:
                conn.execute("INSERT INTO sales_events (id, at, kind, variant, ref, sim, who) VALUES (?,?,?,?,?,?,?)", [secrets.token_hex(6), now(), "view", v["id"], code, 0, who_hash()])
                session["seen"] = seen + [v["id"]]
            if v:
                session["vid"] = v["id"]
        return render_template("sales/landing.html", v=v, region=region, err=err, code=code, form=request.form if request.method == "POST" else {}, roles=ROLES)

    @app.route("/sample/thanks")
    def thanks():
        return render_template("sales/thanks.html", name=request.args.get("name", ""))

    @app.route("/r/<code>")
    def referral_link(code):
        with db.connect() as conn:
            init(conn)
            ok = conn.rows("SELECT code FROM sales_referrers WHERE code = ?", [code])
        if ok:
            session["ref"] = code
        return redirect(url_for("landing"))

    @app.route("/refer", methods=["GET", "POST"])
    def refer():
        msg = err = ""
        if request.method == "POST":
            D["check_csrf"]()
            f = {k: request.form.get(k, "").strip()[:300] for k in ("you", "org", "company", "contact", "email", "note", "code")}
            if not f["company"] or not f["you"]:
                err = "Tell us who you are and which company you are suggesting."
            elif request.form.get("website"):
                msg = "Thank you."
            else:
                with db.connect() as conn:
                    init(conn)
                    ok = f["code"] and conn.rows("SELECT code FROM sales_referrers WHERE code = ?", [f["code"]])
                    conn.execute("INSERT INTO sales_leads (id, at, source, variant, ref, company, name, email, role, region, repo, note, consent, account_key, score, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                 [secrets.token_hex(6), now(), "referral", "", f["code"] if ok else "", f["company"], f["contact"], f["email"], "", "us", "", f"Referred by {f['you']} ({f['org']}). {f['note']}"[:300], 1, "", 50, "new"])
                msg = "Thank you. We will reach out carefully and mention you only if you want us to."
        return render_template("sales/refer.html", msg=msg, err=err, code=request.args.get("ref", ""))

    # ---------- internal: leads ----------
    @app.route("/leads")
    def leads():
        with db.connect() as conn:
            init(conn)
            rows = [dict(r) for r in conn.rows("SELECT * FROM sales_leads ORDER BY at DESC")][:200]
            refs = {r["code"]: dict(r) for r in conn.rows("SELECT * FROM sales_referrers")}
        vs, _ = D["load"]()
        names = {v["key"]: v["name"] for v in vs}
        for r in rows:
            r["account_name"] = names.get(r["account_key"], "")
            r["referrer"] = (refs.get(r["ref"]) or {}).get("name", "")
        return render_template("sales/leads.html", rows=rows, statuses=LEAD_STATUS)

    @app.post("/leads/<lid>/status")
    def lead_status(lid):
        D["check_csrf"]()
        st = request.form.get("status")
        if st not in dict(LEAD_STATUS):
            abort(400)
        with db.connect() as conn:
            init(conn)
            conn.execute("UPDATE sales_leads SET status = ? WHERE id = ?", [st, lid])
        return redirect(url_for("leads"))

    @app.post("/api/lead_reply")
    def api_lead_reply():
        lid = (request.get_json(silent=True) or {}).get("id", "")
        with db.connect() as conn:
            init(conn)
            r = conn.rows("SELECT * FROM sales_leads WHERE id = ?", [lid])
        if not r:
            return jsonify(error="Lead not found."), 404
        lead = dict(r[0])
        vs, _ = D["load"]()
        v = next((x for x in vs if x["key"] == lead["account_key"]), None)
        rec = sales_ai.record(v) if v else ""
        return D["ai_call"]("lead", lambda: {"reply": sales_ai.lead_reply(lead, rec)})

    # ---------- internal: creative lab ----------
    @app.route("/lab")
    def lab():
        with db.connect() as conn:
            init(conn)
            live, sim = variant_stats(conn), variant_stats(conn, True)
            bank = [dict(r) for r in conn.rows("SELECT * FROM sales_variants WHERE surface != 'hero' ORDER BY created_at DESC")][:20]
        vs, _ = D["load"]()
        return render_template("sales/lab.html", live=live, sim=sim, bank=bank, segs=sorted({v["seg"] for v in vs}), surfaces=sales_ai.SURFACES)

    @app.post("/api/variants")
    def api_variants():
        j = request.get_json(silent=True) or {}
        if j.get("surface") not in sales_ai.SURFACES:
            return jsonify(error="Choose what to write."), 400
        return D["ai_call"]("variants", lambda: {"variants": sales_ai.variants(j["surface"], str(j.get("segment") or "developer-tool companies")[:80])})

    @app.post("/lab/add")
    def lab_add():
        D["check_csrf"]()
        f = {k: request.form.get(k, "").strip()[:300] for k in ("surface", "headline", "body", "cta", "idea")}
        if f["surface"] not in sales_ai.SURFACES or not f["headline"] or sales_ai.violates(" ".join(f.values()), ""):
            abort(400)
        with db.connect() as conn:
            init(conn)
            conn.execute("INSERT INTO sales_variants (id, surface, headline, body, cta, idea, active, origin, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                         [secrets.token_hex(3).upper(), f["surface"], f["headline"], f["body"], f["cta"], f["idea"], 1 if f["surface"] == "hero" else 0, "ai", now()])
        return redirect(url_for("lab"))

    @app.post("/lab/toggle/<vid>")
    def lab_toggle(vid):
        D["check_csrf"]()
        with db.connect() as conn:
            init(conn)
            r = conn.rows("SELECT active FROM sales_variants WHERE id = ? AND surface = 'hero'", [vid])
            if r:
                conn.execute("UPDATE sales_variants SET active = ? WHERE id = ?", [0 if r[0]["active"] else 1, vid])
        return redirect(url_for("lab"))

    @app.post("/lab/simulate")
    def lab_simulate():
        """Demo traffic, stored apart from real traffic and shown in its own table: lets a reviewer see the test statistics without waiting for visitors."""
        D["check_csrf"]()
        rng = random.Random(len(str(now())) + int(datetime.now().timestamp()) % 1000)
        with db.connect() as conn:
            init(conn)
            for i, v in enumerate(variant_stats(conn)):
                true_rate = 0.045 + 0.02 * i if i < 3 else 0.05
                for _ in range(150):
                    conn.execute("INSERT INTO sales_events (id, at, kind, variant, ref, sim, who) VALUES (?,?,?,?,?,?,?)", [secrets.token_hex(6), now(), "view", v["id"], "", 1, "sim"])
                    if rng.random() < true_rate:
                        conn.execute("INSERT INTO sales_events (id, at, kind, variant, ref, sim, who) VALUES (?,?,?,?,?,?,?)", [secrets.token_hex(6), now(), "lead", v["id"], "", 1, "sim"])
        return redirect(url_for("lab") + "#results")

    @app.post("/lab/clear-sim")
    def lab_clear():
        D["check_csrf"]()
        with db.connect() as conn:
            init(conn)
            conn.execute("DELETE FROM sales_events WHERE sim = 1")
        return redirect(url_for("lab") + "#results")

    # ---------- internal: deal desk ----------
    @app.route("/deals")
    def deals():
        return render_template("sales/deals.html")

    # ---------- internal: customers ----------
    @app.route("/customers")
    def customers():
        today = date.today()
        vs, _ = D["load"]()
        by = {v["key"]: v for v in vs}
        rows = []
        with db.connect() as conn:
            init(conn)
            for r in conn.rows("SELECT * FROM sales_customer ORDER BY started DESC"):
                r = dict(r)
                start = date.fromisoformat(r["started"])
                done = set(filter(None, (r["done"] or "").split(",")))
                steps = []
                for k, label, days in MILESTONES:
                    due = start + timedelta(days=days)
                    steps.append({"k": k, "label": label, "due": due.isoformat(), "done": k in done, "late": (not (k in done)) and due < today, "days_late": (today - due).days})
                late = [s for s in steps if s["late"]]
                r.update(name=(by.get(r["account_key"]) or {}).get("name", r["account_key"]), steps=steps, health="At risk" if (len(late) >= 2 or any(s["days_late"] > 7 for s in late)) else "Watch" if late else "On track",
                         renewal=(start + timedelta(days=365)).isoformat(), pct=round(100 * len(done) / len(MILESTONES)), ask_due=any(s["k"] == "referral" and not s["done"] and s["due"] <= today.isoformat() for s in steps))
                rows.append(r)
            options = [v for v in vs if v["key"] not in {r["account_key"] for r in rows}]
        n = len(rows)
        kpi = {"customers": n, "on_track": sum(1 for r in rows if r["health"] == "On track"), "risk": sum(1 for r in rows if r["health"] == "At risk"), "watch": sum(1 for r in rows if r["health"] == "Watch"),
               "renew90": sum(1 for r in rows if (date.fromisoformat(r["renewal"]) - today).days <= 90), "asks": sum(1 for r in rows if r["ask_due"]),
               "mrr": sum(r["acv"] or 0 for r in rows) // 12 if rows else 0}
        return render_template("sales/customers.html", rows=rows, kpi=kpi, options=options, today=today.isoformat())

    @app.post("/customers/add")
    def customers_add():
        D["check_csrf"]()
        key, started = request.form.get("key", ""), request.form.get("started") or date.today().isoformat()
        try:
            acv = max(0, min(10 ** 7, int(request.form.get("acv") or 30000)))
            date.fromisoformat(started)
        except ValueError:
            abort(400)
        vs, _ = D["load"]()
        if not any(v["key"] == key for v in vs):
            abort(400)
        with db.connect() as conn:
            init(conn)
            conn.execute("DELETE FROM sales_customer WHERE account_key = ?", [key])
            conn.execute("INSERT INTO sales_customer (account_key, started, acv, done, note) VALUES (?,?,?,?,?)", [key, started, acv, "", ""])
            D["mark_won"](conn, key)
        return redirect(url_for("customers"))

    @app.post("/customers/<key>/toggle/<k>")
    def customers_toggle(key, k):
        D["check_csrf"]()
        if k not in {m[0] for m in MILESTONES}:
            abort(400)
        with db.connect() as conn:
            init(conn)
            r = conn.rows("SELECT done FROM sales_customer WHERE account_key = ?", [key])
            if r:
                done = set(filter(None, (r[0]["done"] or "").split(",")))
                done ^= {k}
                conn.execute("UPDATE sales_customer SET done = ? WHERE account_key = ?", [",".join(sorted(done)), key])
        return redirect(url_for("customers") + "#" + key)

    @app.post("/customers/<key>/remove")
    def customers_remove(key):
        D["check_csrf"]()
        with db.connect() as conn:
            init(conn)
            conn.execute("DELETE FROM sales_customer WHERE account_key = ?", [key])
        return redirect(url_for("customers"))

    # ---------- internal: referrals ----------
    @app.route("/referrals")
    def referrals():
        with db.connect() as conn:
            init(conn)
            refs = [dict(r) for r in conn.rows("SELECT * FROM sales_referrers ORDER BY created_at DESC")]
            leads_by = {}
            for r in conn.rows("SELECT ref, status, count(*) AS n FROM sales_leads WHERE ref != '' GROUP BY ref, status"):
                leads_by.setdefault(r["ref"], {})[r["status"]] = r["n"]
            total = conn.rows("SELECT count(*) AS n FROM sales_leads")[0]["n"]
        for r in refs:
            c = leads_by.get(r["code"], {})
            r["leads"], r["meetings"], r["won"] = sum(c.values()), c.get("meeting", 0) + c.get("won", 0), c.get("won", 0)
        vs, _ = D["load"]()
        k = {"referrers": len(refs), "leads": sum(r["leads"] for r in refs), "meetings": sum(r["meetings"] for r in refs), "won": sum(r["won"] for r in refs), "all": total}
        return render_template("sales/referrals.html", refs=refs, kinds=KINDS, k=k, accounts=[{"key": v["key"], "name": v["name"]} for v in vs[:70]], base=request.host_url.rstrip("/"))

    @app.post("/referrals/new")
    def referrals_new():
        D["check_csrf"]()
        name, org, kind = (request.form.get(x, "").strip()[:120] for x in ("name", "org", "kind"))
        if not name or kind not in dict(KINDS):
            abort(400)
        with db.connect() as conn:
            init(conn)
            conn.execute("INSERT INTO sales_referrers (code, name, org, kind, created_at) VALUES (?,?,?,?,?)", [secrets.token_urlsafe(5).replace("_", "x").replace("-", "y"), name, org, kind, now()])
        return redirect(url_for("referrals"))

    @app.post("/api/referral_ask")
    def api_referral_ask():
        j = request.get_json(silent=True) or {}
        with db.connect() as conn:
            init(conn)
            r = conn.rows("SELECT * FROM sales_referrers WHERE code = ?", [j.get("code", "")])
        vs, _ = D["load"]()
        v = next((x for x in vs if x["key"] == j.get("key")), None)
        if not r or not v:
            return jsonify(error="Choose a referrer and an account."), 400
        return D["ai_call"]("referral", lambda: {"ask": sales_ai.referral_ask(dict(r[0]), v)})
