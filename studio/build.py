"""Build studio/out/studio.json from the existing research files (read-only). Deterministic: same inputs, same output.

    python studio/build.py [--data PATH]

Scores are computed in code from stored evidence. Messages are rule-drafted from that evidence (no LLM, no spend);
a human edits and approves them in the app. Unknown is a neutral prior, never zero, and lowers confidence.
"""
import csv, json, os, re, subprocess, sys
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import reo_list  # noqa: E402

ICP = json.load(open(HERE / "icp.json"))
W = ICP["weights"]
TODAY = date.fromisoformat(os.getenv("STUDIO_TODAY", ICP["date"]))
EXTRA_ALIASES = {"labelstud.io": "humansignal.com"}  # same company (Label Studio is HumanSignal's product)
ACQUIRED_BY = {"atomicjar.com": "docker.com", "windsurf.com": "cognition.ai", "oxla.com": "redpanda.com",
               "stackstate.com": "suse.com", "votiro.com": "menlosecurity.com"}  # suspected acquisitions to verify; kept separate, flagged
EU_TLD = (".de", ".fr", ".nl", ".se", ".uk", ".eu", ".ie", ".es", ".it", ".ch", ".dk", ".fi", ".no", ".pl")


def data_dir(arg=None):
    if arg:
        return Path(arg)
    if os.getenv("REO_DATA_DIR"):
        return Path(os.environ["REO_DATA_DIR"])
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return (Path(common).resolve().parent / "data") if common else ROOT / "data"


def jload(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def parse_round(s):
    s = (s or "").strip()
    for f in ("%b %d, %Y", "%b %Y", "%Y"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def num(s):
    s = re.sub(r"[^0-9.]", "", s or "")
    return float(s) if s else None


def tracxn(D):
    out = {}
    p = D / "tracxn.psv"
    if p.exists():
        for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="|"):
            out[r["domain"]] = r
    return out


DEVREL = re.compile(r"developer (advocate|relations|experience|evangelist)|devrel|community|evangelist|ecosystem", re.I)
NOT_DEVREL = re.compile(r"technical writer|technical staff|recruit|engineering manager", re.I)


def clean_roles(roles, devrel):
    """Dedupe titles; for DevRel keep only titles that really are DevRel/community (a technical writer is not)."""
    seen, out = set(), []
    for r in roles or []:
        k = r.strip().lower()
        if k in seen or (devrel and (not DEVREL.search(r) or NOT_DEVREL.search(r))):
            continue
        seen.add(k); out.append(r.strip())
    return out


def lerp(frac, hi):
    return round(max(0.0, min(1.0, frac)) * hi, 1)


def score(a):
    """Return (total, dims, confidence). dims[k] = {score,max,evidenced,why}. Unknown -> prior, evidenced False."""
    prior = ICP["unknown_prior"]
    e, s, hc = a["extract"], a["scan"], a["headcount"]
    j = s.get("jobs") or {}
    dims = {}

    def dim(k, frac, why, evidenced=True):
        dims[k] = {"score": lerp(frac if evidenced else prior, W[k]), "max": W[k], "evidenced": evidenced, "why": why}

    # ICP alignment: developer audience, OSS, PLG, public developer surface
    pts, why = 0, []
    if e.get("sells_to_developers") is not None:
        pts += 0.3 if e["sells_to_developers"] else 0
        why.append("sells to developers" if e["sells_to_developers"] else "does not sell to developers")
    if e.get("is_open_source"):
        pts += 0.25; why.append("open-source (Reo's strongest segment, per Reo)")
    if e.get("plg_signup") or s.get("signup"):
        pts += 0.15; why.append("self-serve sign-up")
    if s.get("packages"):
        pts += 0.15; why.append("public packages")
    if s.get("docs"):
        pts += 0.1; why.append("public docs")
    if e.get("company_type") in ("devtool", "open_source_company", "data_or_ai_platform", "infrastructure_or_cloud"):
        pts += 0.05
    if hc and ICP["sweet_spot_headcount"][0] <= hc <= ICP["sweet_spot_headcount"][1]:
        pts += 0.1; why.append("headcount in sweet spot")
    dim("icp", pts, "; ".join(why) or "no developer-fit evidence", bool(why))

    # Intent: hiring, recent funding. Direct switching intent is not evidenced for any account yet.
    pts, why = 0, []
    if j.get("devrel"):
        pts += 0.35; why.append(f"{len(j['devrel'])} DevRel/community role(s) open")
    if j.get("gtm"):
        pts += 0.25; why.append(f"{len(j['gtm'])} GTM role(s) open")
    if a["recent_round"]:
        pts += 0.3; why.append(f"funding round {a['tracxn'].get('last_round')}")
    dim("intent", pts, "; ".join(why) or "no hiring or funding signal found; no switching-intent evidence for any account", bool(why))

    # Common Room usage and displacement fit
    cr = a["cr_status"]
    if a["reo_detected"]:
        dims["displacement"] = {"score": 0, "max": W["displacement"], "evidenced": True, "why": "Reo.Dev script already detected: already a Reo account"}
    else:
        base = {"script_detected": 0.8, "public_customer_page": 0.55, "supplied_only": None}[cr]
        why = {"script_detected": "Common Room script detected on site (current use likely; a script can outlive a contract)",
               "public_customer_page": "named on a Common Room public page (historical; current use unverified)",
               "supplied_only": "on Reo's list; no Common Room evidence found"}[cr]
        if base is not None and hc and hc > ICP["enterprise_headcount"]:
            base -= 0.35; why += "; large enterprise, harder to displace (Reo's own caution)"
        dim("displacement", base or 0, why, base is not None)

    # Pain: public surface where identity is likely lost (hypothesis, not observed pain)
    pts, why = 0, []
    pk = s.get("packages") or {}
    wk = sum((v or {}).get("weekly", 0) for v in pk.values())
    if wk >= 100000:
        pts += 0.4; why.append(f"{wk:,} weekly package downloads (anonymous usage)")
    elif wk:
        pts += 0.2; why.append(f"{wk:,} weekly package downloads")
    comm = s.get("community") or {}
    if len(comm) >= 2:
        pts += 0.3; why.append(f"{len(comm)} separate community surfaces")
    elif comm:
        pts += 0.15; why.append("1 community surface")
    if e.get("plg_signup") or s.get("signup"):
        pts += 0.2; why.append("self-serve sign-ups")
    if not s.get("stack"):
        pts += 0.1; why.append("no GTM/intent tooling visible on site")
    dim("pain", pts, ("hypothesis from public surface: " + "; ".join(why)) if why else "no public-surface pain indicators", bool(why))

    # Commercial opportunity
    pts, why = 0, []
    if hc:
        lo, hi = ICP["sweet_spot_headcount"]
        pts += 0.6 if lo <= hc <= hi else (0.3 if hc > hi else 0.25)
        why.append(f"{hc:,} staff")
    t = a["tracxn"]
    if t.get("funding"):
        pts += 0.2; why.append(f"funding {t['funding']}")
    if t.get("stage"):
        pts += 0.2; why.append(t["stage"])
    dim("commercial", pts, "; ".join(why) or "size and funding unknown", bool(why))

    # Accessibility
    pts, why = 0, []
    if a["contacts"]:
        pts += 0.4; why.append(f"{len(a['contacts'])} contact(s) found")
    if a["known_users"]:
        pts += 0.25; why.append(f"{len(a['known_users'])} named Common Room user(s) in a public customer story")
    if comm:
        pts += 0.2; why.append("public community to engage in")
    if j.get("devrel"):
        pts += 0.15; why.append("DevRel team exists")
    dim("access", pts, "; ".join(why) or "no contact or channel evidence yet", bool(why))

    total = round(sum(d["score"] for d in dims.values()), 1)
    if a["reo_detected"]:
        total = min(total, 20)
    conf = round(sum(W[k] for k, d in dims.items() if d["evidenced"]) / sum(W.values()) * 100)
    return total, dims, conf


def angles(a):
    """Distinct strategic theses, each tied to evidence found for THIS account. No evidence, no angle."""
    e, s = a["extract"], a["scan"]
    j = s.get("jobs") or {}
    name, out = a["name"], []
    eu = a["region"] == "Europe"
    tone = "Europe: lead with GDPR-safe handling of identity data before any claim." if eu else "US: direct and value-first."
    pk = s.get("packages") or {}
    comm = s.get("community") or {}

    def add(key, title, persona, ev, why, now, hyp, cap, channel, route, msg, cta, objection, risk, validate, conf):
        out.append(dict(id=f"{a['domain']}::{key}", key=key, title=title, persona=persona, evidence=ev, why=why, why_now=now, hypothesis=hyp,
                        capability=cap, channel=channel, route=route, message=msg, cta=cta, objection=objection, risk=risk,
                        validation=validate, confidence=conf, tone=tone))

    pk = {k: v for k, v in pk.items() if (v or {}).get("weekly", 0) >= 10000}  # tiny packages are not a usage signal
    if pk:
        top = max(pk.items(), key=lambda kv: (kv[1] or {}).get("weekly", 0))
        wk = top[1].get("weekly", 0)
        pkg = (top[1].get("packages") or [top[1].get("package")])[0]
        add("oss_identity", "Who is behind the downloads", "Head of DevRel / Growth",
            [f"{top[0]} package '{pkg}': about {wk:,} weekly downloads (registry stats, scanned {a['signals_date']})"],
            "Package usage is anonymous by default; the commercial buyers inside it are invisible to sales.",
            "Downloads are a standing fact, so this is evergreen; sharper if no usage-identity tooling is visible.",
            f"A meaningful share of {name}'s package usage comes from companies sales could sell to, and none of it is attributed.",
            "Person- and company-level identity on anonymous developer activity (Reo's stated edge, strongest in commercial open source).",
            "Founder-led note to DevRel", "direct",
            f"{name} ships '{pkg}' with roughly {wk:,} weekly installs. I am curious how many of the companies behind those installs your sales team can currently name. We can run a one-off sample on your public signals and show what comes back; no demo needed.",
            "Offer a free sample of companies behind public activity", "We already track this in our CRM.", "Sounds like fishing; keep the sample genuinely free.",
            "How do you decide today which installing companies deserve a sales touch?", "medium")
    if len(comm) >= 2:
        names = [k.lower() if k.lower() == "forum" else k for k in sorted(comm)]
        places = (", ".join(names[:-1]) + " and " + names[-1])
        add("community_revenue", "Community signal lives in separate rooms", "Community lead / DevRel",
            [f"Public community surfaces: {places}"] + list(comm.values())[:3],
            "Developer conversation is split across surfaces, so no one sees one person's full footprint.",
            "Evergreen; sharper if the community team is hiring.", f"{name}'s community activity is not connected to pipeline across {places}.",
            "Unified person-level view of community, product and web activity feeding the CRM.",
            "Contribute in community first, then offer a roundtable", "indirect",
            f"Question for {name}'s community team: across your {places} communities, how do you tell which active members work at accounts that could buy? Happy to share a short written teardown of how other developer-tool teams connect that.",
            "Share a teardown, not a call", "Community is for belonging, not sales.",
            "Reads as promotion in community spaces; contribute first and follow each community's rules.",
            "Who reads community signal today and what do they do with it?", "medium")
    if j.get("devrel"):
        role = j["devrel"][0].strip()
        add("devrel_roi", "A new DevRel program must prove pipeline", "VP Marketing / Head of DevRel",
            [f"Open DevRel roles: {', '.join(x.strip() for x in j['devrel'][:3])}", j.get("board", "")],
            "New DevRel capacity is justified by revenue influence, which needs attribution from day one.",
            "Open roles mean the program is being built now.", f"Leadership will ask {name}'s new DevRel hires to show pipeline impact within two quarters.",
            "Developer-to-account attribution and a DevRel-to-pipeline report.", "LinkedIn to the hiring manager; DevRel community post", "direct",
            f"I saw {name} is hiring a '{role}'. The first question a DevRel hire gets is how to show pipeline impact. We have a short measurement starter for that; happy to send it whether or not you ever look at us.",
            "Send a measurement starter (offer)", "Too early to buy tooling.", "Job posts can be stale; confirm the role is open.",
            "How will the new role's impact be measured?", "medium")
    if len(j.get("gtm") or []) >= 2 and (s.get("signup") or e.get("plg_signup")):
        add("plg_handoff", "Self-serve signups meeting a growing sales team", "VP Sales / RevOps",
            [f"Open GTM roles: {', '.join(x.strip() for x in j['gtm'][:3])}", "Self-serve sign-up present"],
            "A sales team hired into a PLG funnel needs to know which signups are real buying teams.",
            "Hiring sellers now implies handoff rules are being written.", f"{name}'s new sellers lack a ranking of which product-led accounts to call first.",
            "Account-level developer intent that ranks PLG signups for sales.", "Email or LinkedIn to RevOps", "direct",
            f"{name} is adding sellers while keeping self-serve sign-up. The hard part is usually which signups deserve a human. I can show what a ranked list of the teams behind your developer activity looks like, on your public data.",
            "Offer a ranked-account sample", "We already have lead scoring.", "Could assume their funnel is broken; ask, do not assert.",
            "How do reps pick which PLG accounts to work?", "low")
    if a["cr_status"] == "script_detected":
        add("parallel_entry", "Add Reo beside Common Room, not instead of it", "Head of Sales / RevOps",
            [f"Common Room script detected on {a['domain']}"],
            "Reo's own record: parallel team entry (a sales team on Reo while DevRel stays on Common Room) and data-quality wins.",
            "Renewals mostly fall Jan to Mar (Reo-stated). This account's contract date is unknown.",
            f"{name} may keep Common Room for community and want better person-level identity for sales.",
            "Person-level visitor identity (Reo reports about 2x more anonymous visitors identified; Reo's claim, not independently verified).",
            "Direct email / LinkedIn to RevOps", "direct",
            f"A different ask: we would like to run a sample on {name}'s own site traffic next to whatever you use today, and show only the difference. If it adds nothing you have lost twenty minutes.",
            "Side-by-side sample on their data", "Common Room is embedded in our workflows.",
            "Script presence does not prove a current contract; never imply we know their renewal or tool use.",
            "Which team owns Common Room, and who wants better identity data?", "medium")
    elif a["cr_status"] == "public_customer_page" and a["known_users"]:
        who = [f"{u.get('name')}, {u.get('title')}" for u in a["known_users"][:2]]
        add("champion_route", "Reach the Common Room champion named in a public story", "Named user from public story",
            ["Named on a Common Room public customer page (historical)"] + who,
            "A public story names who championed Common Room; champions move and compare tools.",
            "The story may be old; confirm current role and tool use first.", f"The people who ran Common Room at {name} are the best-informed evaluators.",
            "Champion mobility and a data-quality comparison.", "LinkedIn after verifying role", "direct",
            f"You were part of a published story about running community and signal programs at {name}. If that program is still yours, I would value your view on one data-quality question, and I will share what we learn from other teams.",
            "Ask for a view, offer shared findings", "Not my decision anymore.", "Do not cite the story as proof of current use.",
            "Is that setup still in place?", "low")
    if a["recent_round"]:
        t = a["tracxn"]
        add("new_budget", "New funding, new pipeline plan", "Founder / CRO",
            [f"Last round: {t.get('last_round')} ({t.get('stage')}, total funding {t.get('funding')}) per Tracxn"],
            "Fresh capital usually follows with a go-to-market build-out.", "Round is within 12 months.",
            f"{name} is allocating new GTM budget and will choose tooling for developer-led pipeline.",
            "Fast time to value (Reo reports live in days; Reo's claim).", "Founder note, via warm intro if one exists", "direct",
            f"Since {name}'s {t.get('stage')} round ({t.get('last_round')}), the pipeline plan for the developer base is probably being rewritten. The first blind spot is usually which people inside that base are buyers. I can share a one-page view of how peers instrument it, no call needed.",
            "One-page peer view", "Budget not allocated yet.", "Funding data is third-party; do not quote amounts as certain.",
            "What pipeline target does the round fund?", "low")
    return out


def initiatives(rows):
    live = [r for r in rows if not r["reo_detected"]]

    def grp(pred):
        return [r["domain"] for r in live if pred(r)]
    specs = [
        ("OSS adoption-to-pipeline benchmark", "Inbound", "Publish a benchmark on converting package adoption into pipeline; accounts with public packages are the audience.",
         grp(lambda r: r["packages"]), "Package registry stats per account", "One researcher, about 3 weeks, public data only", "Report downloads by target accounts; replies"),
        ("Community teardown series", "Indirect", "Useful, non-promotional posts in communities these accounts already run; read each community's rules first.",
         grp(lambda r: len(r["community"]) >= 2), "Community links found on each account's site", "Contributor time; rules review per community", "Useful replies and inbound DMs; zero removals"),
        ("DevRel measurement starter", "Inbound", "A short kit for new DevRel hires on proving pipeline, offered to accounts hiring DevRel now.",
         grp(lambda r: (r["jobs"] or {}).get("devrel")), "Open DevRel roles on job boards", "One kit, sent per account", "Kit opens, meetings booked"),
        ("Parallel-entry offer for Common Room script accounts", "Direct", "Side-by-side identity sample on their own traffic.",
         grp(lambda r: r["cr_status"] == "script_detected"), "Common Room script detected on the site", "A sample run per account (Reo cost)", "Samples accepted, meetings"),
        ("Post-raise pipeline plan", "Direct", "One-page peer view for recently funded accounts.",
         grp(lambda r: r["recent_round"]), "Tracxn last round within 12 months", "One page, founder-led sends", "Replies from founders/CROs"),
        ("Europe GDPR-first track", "Direct", "Platform-led, GDPR-forward framing before any claim, per Reo's regional guidance.",
         grp(lambda r: r["region"] == "Europe"), "Domain suffix (weak signal; verify HQ)", "Localised copy", "Reply rate versus US"),
    ]
    return [dict(title=t, route=rt, thesis=th, accounts=ac, count=len(ac), evidence=ev, requirements=rq, success=sc)
            for t, rt, th, ac, ev, rq, sc in specs if ac]


def build_domains():
    ALIAS = {**reo_list.ALIASES, **EXTRA_ALIASES}
    return sorted({ALIAS.get(d, d) for d in reo_list.RECEIVED_DOMAINS})


CURATED = {k: v for k, v in jload(HERE / "curated_angles.json", {}).items() if not k.startswith("_")}


def build(data=None):
    D = data_dir(data)
    if not (D / "accounts.csv").exists():
        sys.exit(f"research data not found at {D}; pass --data or set REO_DATA_DIR")
    ALIAS = {**reo_list.ALIASES, **EXTRA_ALIASES}
    received = reo_list.RECEIVED_DOMAINS
    domains = sorted({ALIAS.get(d, d) for d in received})
    acc = {r["domain"]: r for r in csv.DictReader(open(D / "accounts.csv", encoding="utf-8"))}
    scan, script = jload(D / "signals_scan.json", {}), jload(D / "script_scan.json", {})
    trx = tracxn(D)
    pkgcheck = jload(HERE / "out" / "package_check.json", {})
    sdate = max((jload(D / "search_enriched.json", {}) or {"": "unknown"}).values())
    rows = []
    for d in domains:
        e = jload(D / d / "step2_extracted.json", {}) or {}
        sc, scr, t = dict(scan.get(d) or {}), script.get(d) or {}, trx.get(d, {})
        sc["packages"] = {k: v for k, v in (sc.get("packages") or {}).items() if pkgcheck.get(f"{d}::{k}", {}).get("verified")}  # name matches alone are not trusted
        if sc.get("jobs"):
            sc["jobs"] = dict(sc["jobs"], devrel=clean_roles(sc["jobs"].get("devrel"), True), gtm=clean_roles(sc["jobs"].get("gtm"), False))
        emp = num(t.get("employees"))
        hc = num(str(e.get("headcount") or "")) or emp
        hc = int(hc) if hc else None
        lr = parse_round(t.get("last_round"))
        recent = bool(lr and 0 <= (TODAY - lr).days <= ICP["recent_round_months"] * 30)
        cs = jload(D / d / "step4_contacts.json", {}) or {}
        contacts = [{k: c.get(k) for k in ("name", "title", "persona", "linkedin")} for c in cs.get("contacts", [])]
        ku = [{k: u.get(k) for k in ("name", "title", "source_url")} for u in (jload(D / d / "known_users.json", {}) or {}).values()]
        ar = acc.get(d, {})
        cr = "script_detected" if scr.get("found") else ("public_customer_page" if ar.get("status") == "verified_public" else "supplied_only")
        region = "Europe" if d.endswith(EU_TLD) else "US/other (not verified)"
        a = dict(domain=d, name=e.get("company") or ar.get("name") or d, extract=e, scan=sc, headcount=hc, tracxn=t, recent_round=recent,
                 contacts=contacts, known_users=ku, cr_status=cr, reo_detected=bool(scr.get("reo")), region=region, signals_date=sdate)
        total, dims, conf = score(a)
        fields = [bool(e.get("product_summary")), bool(hc), sc.get("jobs") is not None, bool(sc.get("community")), bool(t), bool(contacts), bool(scr.get("scanned"))]
        ang = [dict(x, id=f"{d}::{x['key']}", curated=True) for x in CURATED.get(d, [])] + angles(a)  # hand-written first
        rows.append(dict(
            domain=d, name=a["name"], summary=e.get("product_summary"), company_type=e.get("company_type"), open_source=bool(e.get("is_open_source")),
            headcount=hc, stage=t.get("stage"), funding=t.get("funding"), last_round=t.get("last_round"), recent_round=recent, region=region,
            cr_status=cr, cr_source=ar.get("source_url", ""), reo_detected=a["reo_detected"], parent=ACQUIRED_BY.get(d),
            score=total, dims=dims, confidence=conf, completeness=round(sum(fields) / len(fields) * 100),
            evidence=[dict(text=x.get("signal"), quote=x.get("evidence_quote"), url=x.get("source_url")) for x in e.get("devrel_signals", [])],
            missing=e.get("missing_info", []), jobs=sc.get("jobs"), packages=sc.get("packages"), community=sc.get("community") or {},
            github=sc.get("github"), contacts=contacts, known_users=ku, angles=ang, researched=sdate, rubric=ICP["version"]))
    rows.sort(key=lambda r: (-r["score"], r["domain"]))
    top = {r["domain"] for r in [x for x in rows if not x["reo_detected"]][: ICP["tiers"]["t1"]]}
    for r in rows:
        r["tier"] = 1 if r["domain"] in top else (2 if r["score"] >= ICP["tiers"]["t2_min_score"] and not r["reo_detected"] else 3)
        r["evidence_gap"] = r["completeness"] < 50 or r["confidence"] < 40
        if r["reo_detected"]:
            r["next_action"] = "Already a Reo account: do not prospect; look for expansion"
        elif r["angles"]:
            r["next_action"] = f"Engage via '{r['angles'][0]['title']}' ({r['angles'][0]['route']})"
        elif r["evidence_gap"]:
            r["next_action"] = "Research first: " + ", ".join(r["missing"][:3] or ["more evidence"])
        else:
            r["next_action"] = "Monitor; no evidenced angle yet"
    out = dict(built=TODAY.isoformat(), rubric=ICP["version"], counts=dict(received=len(received), organisations=len(rows)),
               reconciliation=dict(received=len(received), aliases={k: v for k, v in ALIAS.items() if k in received},
                                   flagged_acquisitions=ACQUIRED_BY,
                                   note="Acquired companies are kept as separate rows and flagged; only same-company duplicates are folded."),
               accounts=rows, initiatives=initiatives(rows))
    json.dump(out, open(HERE / "out" / "studio.json", "w", encoding="utf-8"), indent=1)
    return out


if __name__ == "__main__":
    o = build(sys.argv[sys.argv.index("--data") + 1] if "--data" in sys.argv else None)
    print(o["counts"], "tiers:", {t: sum(r["tier"] == t for r in o["accounts"]) for t in (1, 2, 3)})
