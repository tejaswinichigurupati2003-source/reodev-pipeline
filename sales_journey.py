"""The B2B sales journey for the campaign center: nine stages from market research to closing (post-sale stages are out of scope), and a deal record per account that moves through them.

Account stages: identified, mapped (stakeholders mapped), engaged (in sequence), qualified, evaluating, negotiating, won, lost. A stage is derived from what is known (committee mapped, outreach status) unless a person sets it.
The deal record (table sales_deal, one JSON document per account) holds: committee (buying-committee roles), qual (BANT), eval (demo, pilot, use case, ROI, enablement sent), nego (proposal, objections, floor, ask),
close (ACV, close date, probability, outcome, reason). Probabilities by stage are assumptions, labelled as such.
"""
import json
from datetime import date, datetime, timezone

from flask import abort, jsonify, render_template, request, url_for

import campaign_model as cm
import db

JOURNEY = [("market", "01", "Market research", "Competitor analysis · Segmentation · Positioning", "market"),
           ("target", "02", "Target identification", "ICP · Account profiling · Account scoring", "accounts"),
           ("stakeholder", "03", "Stakeholder intelligence", "Buyer persona · Account mapping · Lead enrichment", "mapping"),
           ("demand", "04", "Demand generation", "ABM · Inbound · Outbound · Content", "campaigns"),
           ("engage", "05", "Sales engagement", "Cadence · Touchpoints · Omnichannel · Multi-threading", "engage"),
           ("qualify", "06", "Qualification", "MQL · SQL · Discovery · BANT", "qualification"),
           ("evaluate", "07", "Solution evaluation", "Demo · Pilot · Use case · ROI · Buyer enablement", "evaluation"),
           ("negotiate", "08", "Negotiation", "Objection handling · BATNA · ZOPA · Proposal", "negotiation"),
           ("close", "09", "Closing", "Opportunity · ACV · Win rate", "closing")]
STAGES = [("identified", "Target identified"), ("mapped", "Stakeholders mapped"), ("engaged", "In sequence"), ("qualified", "Qualified"), ("evaluating", "Evaluating"), ("negotiating", "Negotiating"), ("won", "Won"), ("lost", "Lost")]
STAGE_LABEL = dict(STAGES)
PROB = {"identified": 0.03, "mapped": 0.05, "engaged": 0.08, "qualified": 0.20, "evaluating": 0.40, "negotiating": 0.65, "won": 1.0, "lost": 0.0}   # assumptions, from the 21% opportunity-to-win benchmark and typical stage ramps
ROLES = [("economic_buyer", "Economic buyer"), ("champion", "Champion"), ("technical_evaluator", "Technical evaluator"), ("user", "Day-to-day user"), ("blocker", "Blocker or influencer")]
ROLE_LABEL = dict(ROLES)
BANT = [("budget", "Budget", "Is there budget or a renewal decision coming?"), ("authority", "Authority", "Have we reached someone who can decide or sign?"),
        ("need", "Need", "Do they have the problem: developer signal they cannot see?"), ("timeline", "Timeline", "Is there a date: a renewal, a launch, a quarter-end?")]
EVID = [("sample", "Sample on their own data sent"), ("story", "Customer story sent"), ("security", "Security and data-handling pack sent"), ("checklist", "Side-by-side evaluation checklist sent")]
PROPOSAL = [("none", "None"), ("drafted", "Drafted"), ("sent", "Sent"), ("revised", "Revised"), ("accepted", "Accepted")]
OBJECTIONS = ["Developer data is not a priority now", "Workflows easier on current tool", "Contract timing", "We already have a system", "Adoption or complexity", "In-house build", "Security or privacy review", "Wait and see"]
TRI = ("unknown", "yes", "no")


def init(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS sales_deal (account_key TEXT PRIMARY KEY, stage TEXT, data TEXT, updated TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_cr (account_key TEXT PRIMARY KEY, body TEXT, built_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_tracxn (account_key TEXT PRIMARY KEY, body TEXT)")


def load_tracxn(conn):
    """Funding and size from Tracxn (written by import_tracxn.py), with a flag for a round in the last 12 months."""
    out, cutoff = {}, date.today().replace(year=date.today().year - 1).isoformat()
    for r in conn.rows("SELECT account_key, body FROM sales_tracxn"):
        try:
            d = json.loads(r["body"])
        except ValueError:
            continue
        d["recent"] = bool(d.get("last_round_iso")) and d["last_round_iso"] >= cutoff
        d["exited"] = d.get("stage") in ("Acquired", "Acqui-Hired")
        out[r["account_key"]] = d
    return out


def load_cr(conn):
    """Common Room research per account (written by build_cr_intel.py)."""
    out = {}
    for r in conn.rows("SELECT account_key, body FROM sales_cr"):
        try:
            out[r["account_key"]] = json.loads(r["body"])
        except ValueError:
            pass
    return out


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


def load_deals(conn):
    init(conn)
    out = {}
    for r in conn.rows("SELECT * FROM sales_deal"):
        try:
            out[r["account_key"]] = {"stage": r["stage"] or "", "data": json.loads(r["data"] or "{}"), "updated": r["updated"]}
        except ValueError:
            out[r["account_key"]] = {"stage": r["stage"] or "", "data": {}, "updated": r["updated"]}
    return out


def derive(status, data):
    """The stage implied by what is known, when nobody set one."""
    if status in ("won", "lost"):
        return status
    if status == "meeting":
        return "qualified"
    if status in ("contacted", "replied"):
        return "engaged"
    if len({m.get("role") for m in (data.get("committee") or []) if m.get("name")}) >= 3:
        return "mapped"
    return "identified"


def clean(section, d):
    """Validated, size-limited content for one section of the deal record. Unknown keys are dropped."""
    s = lambda x, n=200: str(x or "").strip()[:n]
    num = lambda x, hi: max(0, min(hi, int(float(x)))) if str(x or "").strip() not in ("", "None") else None
    if section == "committee":
        out = []
        for m in (d or [])[:12]:
            if isinstance(m, dict) and m.get("role") in ROLE_LABEL and s(m.get("name"), 80):
                out.append({"role": m["role"], "name": s(m.get("name"), 80), "note": s(m.get("note"), 200)})
        return out
    if section == "qual":
        d = d or {}
        return {**{k: (d.get(k) if d.get(k) in TRI else "unknown") for k, _l, _q in BANT}, "note": s(d.get("note"), 300)}
    if section == "eval":
        d = d or {}
        return {"demo": d.get("demo") if d.get("demo") in ("none", "scheduled", "done") else "none", "pilot": d.get("pilot") if d.get("pilot") in ("none", "running", "done") else "none",
                "use_case": s(d.get("use_case"), 300), "roi": num(d.get("roi"), 10 ** 8), "enablement": [k for k, _l in EVID if k in (d.get("enablement") or [])]}
    if section == "nego":
        d = d or {}
        return {"proposal": d.get("proposal") if d.get("proposal") in dict(PROPOSAL) else "none", "objections": [{"type": s(o.get("type"), 80), "note": s(o.get("note"), 200)} for o in (d.get("objections") or [])[:8] if isinstance(o, dict) and s(o.get("type"), 80)],
                "ask": num(d.get("ask"), 10 ** 8), "floor": num(d.get("floor"), 10 ** 8), "note": s(d.get("note"), 300)}
    if section == "close":
        d = d or {}
        cd = s(d.get("close_date"), 10)
        try:
            date.fromisoformat(cd)
        except ValueError:
            cd = ""
        return {"acv": num(d.get("acv"), 10 ** 8), "close_date": cd, "prob": num(d.get("prob"), 100), "outcome": d.get("outcome") if d.get("outcome") in ("open", "won", "lost") else "open", "reason": s(d.get("reason"), 200)}
    raise ValueError("Unknown section")


def adjust_for_tracxn(v):
    """Tracxn facts move the score: a round in the last 12 months raises need and timing (+15), an acquired company lowers it (-30, the decision may sit elsewhere),
    and its headcount fills in the size when our own research had none (so value is no longer an assumption)."""
    tx = v["tx"]
    if not tx:
        return
    f = dict(v["f"])
    try:
        n = int(tx["employees"].replace(",", ""))
    except (ValueError, AttributeError):
        n = None
    if n and "value" in f["assumed"]:
        v["acv"], v["band"] = cm.acv(n), cm.band(n)
        f["value"] = round(100 * v["acv"] / 60000)
        f["assumed"] = [k for k in f["assumed"] if k != "value"]
    if tx["recent"]:
        f["propensity"] = min(100, f["propensity"] + 15)
    if tx["exited"]:
        f["propensity"] = max(0, f["propensity"] - 30)
    v["f"] = f


def attach(vs, conn):
    """Stage and deal data on every account view."""
    deals = load_deals(conn)
    crs, txs = load_cr(conn), load_tracxn(conn)
    for v in vs:
        v["cr"] = crs.get(v["key"])
        v["tx"] = txs.get(v["key"])
        adjust_for_tracxn(v)
        d = deals.get(v["key"], {"stage": "", "data": {}})
        data = d["data"]
        v["deal"] = data
        v["stage"] = d["stage"] if d["stage"] in STAGE_LABEL else derive(v["status"], data)
        v["roles"] = sorted({m["role"] for m in (data.get("committee") or []) if m.get("name")})
        q = data.get("qual") or {}
        v["bant_yes"] = sum(1 for k, _l, _q in BANT if q.get(k) == "yes")
        c = data.get("close") or {}
        est = c.get("acv") or v["acv"]
        p = (c.get("prob") / 100) if c.get("prob") is not None else PROB[v["stage"]]
        v["opp_acv"], v["opp_prob"], v["opp_weighted"] = est, p, round(est * p)
    return vs


def register(app, D):
    """D: load() -> (views, raw); check_csrf(); ai_call(kind, fn)."""
    def journey_counts(vs):
        return {k: sum(1 for v in vs if v["stage"] == k) for k, _l in STAGES}

    @app.route("/")
    def overview():
        vs, _ = D["load"]()
        counts = journey_counts(vs)
        open_vs = [v for v in vs if v["stage"] not in ("won", "lost")]
        k = {"accounts": len(vs), "mapped": sum(1 for v in vs if len(v["roles"]) >= 3), "engaged": sum(1 for v in vs if v["stage"] in ("engaged", "qualified", "evaluating", "negotiating", "won")),
             "pipeline": sum(v["opp_acv"] for v in vs if v["stage"] in ("qualified", "evaluating", "negotiating")), "weighted": sum(v["opp_weighted"] for v in open_vs), "won": sum(v["opp_acv"] for v in vs if v["stage"] == "won")}
        won, lost = counts["won"], counts["lost"]
        k["win_rate"] = round(100 * won / (won + lost)) if won + lost else None
        cr = [v["cr"] for v in vs if v["cr"]]
        k.update(cr_known=sum(1 for c in cr if c["uses"] != "unknown"), cr_conf=sum(1 for c in cr if c["uses"] == "confirmed"), users=sum(1 for c in cr if c["users"]), champs=sum(1 for c in cr if c["champions"]))
        tk = D["toolkit_keys"]()
        funnel = [("accounts", "Common Room customers on the list", len(vs)), ("usage", "How they use Common Room is known", k["cr_known"]), ("users", "Day-to-day users identified", k["users"]),
                  ("champions", "A champion to approach identified", k["champs"]), ("toolkit", "Sales toolkit ready", sum(1 for v in vs if v["key"] in tk)),
                  ("ready", "Fully equipped: usage, champion and toolkit", sum(1 for v in vs if v["cr"] and v["cr"]["uses"] != "unknown" and v["cr"]["champions"] and v["key"] in tk)),
                  ("handed", "Handed to Reo.Dev reps (outreach started)", sum(1 for v in vs if v["status"] != "new"))]
        nxt = []
        if k["champs"] < len(vs):
            nxt.append((f"{len(vs) - k['champs']} accounts still have no champion identified", url_for("champions")))
        if counts["engaged"] == 0:
            nxt.append(("Start the first sequences from the company toolkits", url_for("toolkits")))
        if counts["qualified"]:
            nxt.append((f"Run discovery on {counts['qualified']} qualified account(s)", url_for("qualification")))
        return render_template("sales/journey.html", k=k, funnel=funnel, counts=counts, nxt=nxt, journey=JOURNEY, total=len(vs), built=sum(1 for v in vs if v["key"] in tk))

    def stage_page(tpl, accounts_fn, **extra):
        vs, _ = D["load"]()
        return render_template(tpl, rows=accounts_fn(vs), **extra)

    @app.route("/champions")
    def champions():
        vs, _ = D["load"]()
        return render_template("sales/champions.html", rows=sorted(vs, key=lambda v: (v["cr"] is None, v["cr"] and v["cr"]["uses"] != "confirmed", v["rank"])), total=len(vs), done=sum(1 for v in vs if v["cr"]),
                               conf=sum(1 for v in vs if v["cr"] and v["cr"]["uses"] == "confirmed"), champs=sum(1 for v in vs if v["cr"] and v["cr"]["champions"]))

    @app.route("/mapping")
    def mapping():
        import json as _j
        vs, _ = D["load"]()
        rows = [v for v in vs if v["tier"] <= 2][:70]
        pers = (D["content"]("assets_copy").get("personas") or [])
        return render_template("sales/mapping.html", rows=rows, roles=ROLES, personas=pers, total=len(vs), covered=sum(1 for v in vs if len(v["roles"]) >= 3), enriched=sum(1 for v in vs if v["contacts"]))

    @app.route("/qualification")
    def qualification():
        vs, _ = D["load"]()
        rows = [v for v in vs if v["stage"] in ("engaged", "qualified") or v["bant_yes"]]
        rows.sort(key=lambda v: (-v["bant_yes"], v["rank"]))
        mql = [v for v in vs if v["status"] in ("replied", "meeting")]
        sql = [v for v in vs if v["bant_yes"] >= 3]
        return render_template("sales/qualification.html", rows=rows, bant=BANT, mql=len(mql), sql=len(sql), total=len(vs))

    @app.route("/evaluation")
    def evaluation():
        vs, _ = D["load"]()
        rows = [v for v in vs if v["stage"] in ("qualified", "evaluating") or (v["deal"].get("eval") or {}).get("demo", "none") != "none"]
        return render_template("sales/evaluation.html", rows=rows, evid=EVID, total=len(vs))

    @app.route("/negotiation")
    def negotiation():
        vs, _ = D["load"]()
        rows = [v for v in vs if v["stage"] in ("evaluating", "negotiating") or (v["deal"].get("nego") or {}).get("proposal", "none") != "none"]
        return render_template("sales/negotiation.html", rows=rows, proposals=PROPOSAL, objections=OBJECTIONS, total=len(vs))

    @app.route("/closing")
    def closing():
        vs, _ = D["load"]()
        rows = sorted([v for v in vs if v["stage"] in ("qualified", "evaluating", "negotiating", "won", "lost")], key=lambda v: -v["opp_weighted"])
        won, lost = [v for v in vs if v["stage"] == "won"], [v for v in vs if v["stage"] == "lost"]
        k = {"open": sum(v["opp_acv"] for v in rows if v["stage"] in ("qualified", "evaluating", "negotiating")), "weighted": sum(v["opp_weighted"] for v in rows if v["stage"] in ("qualified", "evaluating", "negotiating")),
             "won": sum(v["opp_acv"] for v in won), "n_won": len(won), "n_lost": len(lost), "win_rate": round(100 * len(won) / (len(won) + len(lost))) if won or lost else None}
        return render_template("sales/closing.html", rows=rows, k=k, prob=PROB, stages=STAGES)

    # ---- the deal record of one account ----
    @app.get("/api/deal/<key>")
    def api_deal_get(key):
        vs, _ = D["load"]()
        v = next((x for x in vs if x["key"] == key), None)
        if not v:
            abort(404)
        return jsonify(ok=True, stage=v["stage"], deal=v["deal"], stages=STAGES)

    @app.post("/api/deal/<key>")
    def api_deal_set(key):
        import hmac
        from flask import session
        if not hmac.compare_digest(request.headers.get("X-CSRF", ""), session.get("csrf", "x")):
            return jsonify(error="Reload the page and try again."), 400
        j = request.get_json(silent=True) or {}
        vs, _ = D["load"]()
        if not any(x["key"] == key for x in vs):
            abort(404)
        with db.connect() as conn:
            init(conn)
            cur = load_deals(conn).get(key, {"stage": "", "data": {}})
            data, stage = dict(cur["data"]), cur["stage"]
            try:
                if j.get("section"):
                    data[j["section"]] = clean(j["section"], j.get("data"))
                if "stage" in j:
                    stage = j["stage"] if j["stage"] in STAGE_LABEL else ""
            except (ValueError, TypeError) as e:
                return jsonify(error=str(e) or "That value is not valid."), 400
            conn.execute("DELETE FROM sales_deal WHERE account_key = ?", [key])
            conn.execute("INSERT INTO sales_deal (account_key, stage, data, updated) VALUES (?,?,?,?)", [key, stage, json.dumps(data), now()])
        return jsonify(ok=True)
