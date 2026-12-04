"""A complete sales toolkit for one company, built ahead of time and stored: Scout's reading of its public pages (company_intel), a research-led multichannel play (sales_ai.play), and the copy for every
step of that play in its labelled components. The app shows the stored toolkit instantly; build_toolkits.py fills it for all accounts and refreshes it when it is stale.
Tables: sales_intel (account_key, body, scraped_at) and sales_toolkit (account_key, body, built_at)."""
import json
from datetime import date, datetime, timezone

import sales_ai   # company_intel (the scraper) is not imported here: the deployed site excludes scrapers/


_ready = False


def init(conn):
    global _ready
    if _ready:   # create the tables once per process: concurrent CREATE TABLE IF NOT EXISTS can collide in Postgres
        return
    conn.execute("CREATE TABLE IF NOT EXISTS sales_intel (account_key TEXT PRIMARY KEY, body TEXT, scraped_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_toolkit (account_key TEXT PRIMARY KEY, body TEXT, built_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS sales_toolkit_sum (account_key TEXT PRIMARY KEY, built_at TEXT, steps INTEGER, copy INTEGER, channels TEXT, chance REAL, intel_at TEXT)")
    _ready = True


def load(conn, key):
    """(intel, toolkit) for an account; each None when not built yet."""
    init(conn)
    i = conn.rows("SELECT body FROM sales_intel WHERE account_key = ?", [key])
    t = conn.rows("SELECT body FROM sales_toolkit WHERE account_key = ?", [key])
    return (json.loads(i[0]["body"]) if i else None), (json.loads(t[0]["body"]) if t else None)


def save_intel(conn, key, intel):
    init(conn)
    conn.execute("DELETE FROM sales_intel WHERE account_key = ?", [key])
    conn.execute("INSERT INTO sales_intel (account_key, body, scraped_at) VALUES (?,?,?)", [key, json.dumps(intel, ensure_ascii=False), intel.get("scraped_at", "")])


def save_toolkit(conn, key, tk):
    init(conn)
    conn.execute("DELETE FROM sales_toolkit WHERE account_key = ?", [key])
    conn.execute("INSERT INTO sales_toolkit (account_key, body, built_at) VALUES (?,?,?)", [key, json.dumps(tk, ensure_ascii=False), tk["built_at"]])
    save_summary(conn, key, tk)


def save_summary(conn, key, tk):
    """One small row per toolkit, so the list of all toolkits does not have to read every full document."""
    steps = (tk.get("play") or {}).get("steps") or []
    conn.execute("DELETE FROM sales_toolkit_sum WHERE account_key = ?", [key])
    conn.execute("INSERT INTO sales_toolkit_sum (account_key, built_at, steps, copy, channels, chance, intel_at) VALUES (?,?,?,?,?,?,?)",
                 [key, tk.get("built_at", ""), len(steps), sum(1 for a in tk.get("assets", []) if a.get("asset")), ", ".join(dict.fromkeys(s["channel"] for s in steps)),
                  (((tk.get("play") or {}).get("expected") or {}).get("combined") or [0, 0, 0])[1], tk.get("intel_date", "")])


def pick_contact(v, audience):
    """The person a step is aimed at: the contact whose name appears in the audience text, else the first contact."""
    a = (audience or "").lower()
    return next((c for c in v["contacts"] if c["name"].lower() in a), v["contacts"][0] if v["contacts"] else None)


def build(v, intel=None, region="us", log=print):
    """v: an account view (sales_app.view) with 'intel' optionally attached. Returns the toolkit dict; each step's copy that cannot be written (rules broken twice) is left out with the reason."""
    v = dict(v, intel=intel or v.get("intel"))
    try:
        play = sales_ai.play(v, {c["name"] for c in v["contacts"]})
    except ValueError:
        if not v.get("intel"):
            raise
        v["intel"] = None   # a post title on its own site tripped a rule (a rival or a figure): plan from the research record alone
        play = sales_ai.play(v, {c["name"] for c in v["contacts"]})
    assets = []
    for i, st in enumerate(play["steps"]):
        hook = play["hooks"][st["hook"]]
        try:
            assets.append({"step": i, "asset": sales_ai.asset(v, pick_contact(v, st["audience"]), st["channel"], st, hook, region), "region": region})
        except ValueError as e:
            assets.append({"step": i, "error": str(e)[:200], "region": region})
            log(f"  step {i} ({st['channel']}): {e}")
    return {"play": play, "assets": assets, "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "intel_date": (v.get("intel") or {}).get("scraped_at", "")}


def stale(built_at, days=7):
    try:
        return (date.today() - date.fromisoformat(built_at[:10])).days >= days
    except (ValueError, TypeError):
        return True
