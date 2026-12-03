"""Writes an account-specific sales toolkit automatically, from the research record, with the model (Gemini or OpenRouter, see llm.py).

The output has the same shape as the hand-written bespoke/<key>.json files (argument, facts with sources, a one-page prospect brief, one email per reader, checks before
sending), and is checked in code before it is kept:
  * every fact must cite a URL that is in the record (an invented source drops the fact);
  * the prospect-facing text may not contain internal words, prices, offer terms or Reo.Dev's own numbers;
  * emails go only to people in the record, end with the placeholder sign-off, and invent no detail of how the company uses Common Room beyond the public evidence;
  * a reply that fails is retried once with the reasons, then refused (nothing weak is saved).
Saved in the database (table ra_auto_toolkits) so the deployed site shows it; a hand-written file in bespoke/ always wins.
"""
import json
import re
from pathlib import Path

import llm
import market_regions
from ra_common import now

SCHEMA = {
    "type": "object",
    "properties": {
        "argument": {"type": "string"}, "thin": {"type": "boolean"},
        "facts": {"type": "array", "items": {"type": "object", "properties": {"fact": {"type": "string"}, "source": {"type": "string"}}, "required": ["fact", "source"]}},
        "external": {"type": "array", "items": {"type": "object", "properties": {"heading": {"type": "string"}, "items": {"type": "array", "items": {"type": "string"}}}, "required": ["heading", "items"]}},
        "emails": {"type": "array", "items": {"type": "object", "properties": {"to_name": {"type": "string"}, "to_title": {"type": "string"}, "use": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}},
                                              "required": ["to_name", "to_title", "use", "subject", "body"]}},
        "before_sending": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["argument", "thin", "facts", "external", "emails", "before_sending"],
}
BANNED = re.compile(r"common ?room|competitor|incumbent|\bscore\b|propensity|confidence|unverified|switching|dissatisf|zoom|acquisition|acquired|\btrial\b|six months|free period|discount|\bprice|pricing|\$\s?\d|63\s?%|24\s?%", re.I)
SIGNOFF = "[Sender name]\nReo.Dev"
EXAMPLE = Path(__file__).resolve().parent / "bespoke" / "incident-io.json"

SYSTEM = ("You write account-specific sales toolkits for Reo.Dev, a platform that turns developer-source signals (GitHub, packages, docs, sign-ups, communities) into account and contact intelligence, "
          "delivered to a CRM or Slack. You use only the record you are given. You never invent a fact, number, person, relationship or URL.")


def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ra_auto_toolkits (account_key TEXT PRIMARY KEY, body TEXT, model TEXT, created_at TEXT)")


def load_all(db):
    init(db)
    return {r["account_key"]: json.loads(r["body"]) for r in db.rows("SELECT account_key, body FROM ra_auto_toolkits")}


def save(db, key, data, model=""):
    init(db)
    db.execute("DELETE FROM ra_auto_toolkits WHERE account_key = ?", [key])
    db.execute("INSERT INTO ra_auto_toolkits (account_key, body, model, created_at) VALUES (?,?,?,?)", [key, json.dumps(data, ensure_ascii=False), model, now()])


def record(r):
    """The research record as plain text, and the set of URLs in it (the only sources a fact may cite)."""
    a, L, urls = r["a"], [], set()
    L.append(f"Company: {a['name']} ({a.get('domain') or 'no domain'}). Tier {r['tier']} on Reo.Dev's official account list of Common Room customers.")
    hq = ((a.get("live") or {}).get("headquarters") or {}).get("value") or ""
    reg = market_regions.region(market_regions.country(hq))
    L.append(f"Region (by headquarters): {reg}. " + ("Tone: direct and value-first, lead with a concrete offer of a sample." if reg == "North America" else
             "Tone: softer and platform-led, state privacy and GDPR handling before any specific claim." if reg in ("Europe", "Israel / Middle East") else "Tone: neutral, plain and specific."))
    for f, v in (a.get("live") or {}).items():
        if (v or {}).get("value"):
            L.append(f"Profile, {f}: {v['value']}" + (f" [{v['source_url']}]" if v.get("source_url") else ""))
            urls.add(v.get("source_url") or "")
    for u in a.get("usecases", []):
        L.append(f"Use case ({u['status']}): {u['use_case']}. Team: {u['team']}. " + (f"Quote: \"{u['quote']}\". " if u.get("quote") else "") + (f"[{u['source_url']}]" if u.get("source_url") else ""))
        urls.add(u.get("source_url") or "")
    for e in a.get("evidence", [])[:8]:
        L.append(f"Common Room evidence ({e.get('evidence_type')}): {e.get('note') or ''} [{e['url']}]")
        urls.add(e["url"])
    for s in a.get("signals", [])[:6]:
        L.append(f"Signal ({s.get('signal_type')}): {s.get('summary')} [{s.get('source_url') or ''}]")
        urls.add(s.get("source_url") or "")
    for n in a.get("uc_notes", [])[:6]:
        L.append(f"Note: {n['note']}")
    people = [c for c in a.get("contacts", []) if c.get("stage") != "disqualified"][:6]
    for c in people:
        L.append(f"Person: {c['name']}, {c.get('title') or 'no title'} (team {c.get('team') or 'unknown'}).")
    for i in a.get("intros", [])[:4]:
        L.append(f"Warm-path finding: {i['person']} ({i.get('affiliation') or i['kind']}) [{i['source_url']}]")
        urls.add(i["source_url"])
    urls.discard("")
    return "\n".join(L), urls, [c["name"] for c in people]


def prompt(r):
    text, _, _ = record(r)
    ex = json.loads(EXAMPLE.read_text(encoding="utf-8")) if EXAMPLE.exists() else {}
    shown = {k: ex.get(k) for k in ("argument", "external", "emails", "before_sending")} if ex else {}
    if shown.get("emails"):
        shown["emails"] = shown["emails"][:1]
    return (f"RECORD\n{text}\n\nTASK\nWrite the toolkit as JSON: argument (one internal paragraph: the single thesis, why it fits THIS company and the team that would use it); thin (true if the record is too thin for a real argument, "
            "then keep it short and honest); facts (each with a source URL that appears in the record); external (5 or 6 sections for the prospect, one page, hypotheses labelled as hypotheses, built around a narrow test the prospect can run on its own data); "
            "emails (1 to 3, each to a person named in the record, each opening with a different true specific fact, ending with the sign-off '[Sender name]' then 'Reo.Dev'; write none if the record names no one); "
            "before_sending (checks, always including that Reo.Dev must confirm it can deliver any test promised).\n"
            "RULES: the prospect-facing text and emails must not contain: score, propensity, confidence, unverified, switching, dissatisfaction, zoom, acquisition, trial, discount, price, any number about results, or Reo.Dev's own performance figures. "
            "Position as additive next to what they run; never criticise Common Room; do not promise results. "
            "Reo.Dev's list says this company has Common Room's tracking script on its site; the script can outlive a contract, so that fact is for the internal argument only. In the prospect brief and in every email never name Common Room or any other vendor or competitor; say 'your current tooling' if you must refer to it, and never assert what it is or that it is in use. Invent no detail of how, who runs it or since when beyond what the public evidence above states. Build the argument on how technical buyers evaluate its product. "
            "Follow the Region tone line in the record. Most software renewals fall between January and March, so a renewal-timed ask is fair, but never claim to know this company's renewal date or that it still uses Common Room "
            "(its site script may outlive the contract). "
            "If the record has a sourced use case or a public statement by the company, open with it. "
            "Where the record has a buying-trigger, hiring, developer-community, GitHub, package-download or Reddit line, use it as the specific, dated reason to write now, and name the developer signal Reo.Dev would read for that company "
            "(the repository, package or channel named in the record); never state a number that is not in the record.\n\n"
            f"EXAMPLE OF THE STANDARD (a different company; copy its depth and form, not its content):\n{json.dumps(shown, ensure_ascii=False)}")


def check(d, r):
    """Reasons the draft must not be kept (an empty list means it passes). Also repairs what can be repaired: facts with an invented source are dropped."""
    _, urls, names = record(r)
    why = []
    d["facts"] = [f for f in d.get("facts", []) if f.get("source") in urls]
    if not d["facts"] and not d.get("thin"):
        why.append("no fact cites a URL from the record (set thin to true if the record is too thin)")
    if len(d.get("external", [])) < 4 or any(not s.get("items") for s in d.get("external", [])):
        why.append("the prospect brief needs at least 4 sections with content")
    text = json.dumps(d["external"], ensure_ascii=False) + json.dumps(d.get("emails", []), ensure_ascii=False)
    if BANNED.search(text):
        why.append("forbidden word or figure in prospect-facing text: " + BANNED.search(text).group(0))
    for e in d.get("emails", []):
        if e["to_name"] not in names:
            why.append(f"email to {e['to_name']}, who is not in the record")
        if not e["body"].rstrip().endswith(SIGNOFF):
            why.append("every email must end with '[Sender name]' then 'Reo.Dev'")
    if len(d.get("emails", [])) > 3:
        d["emails"] = d["emails"][:3]
    return why


def generate(r):
    """A checked toolkit dict for one ranked row, or ValueError with the reasons."""
    p, feedback = prompt(r), ""
    for attempt in range(2):
        d = llm.generate_json(p + feedback, SCHEMA, system=SYSTEM, temperature=0.3)
        d["key"] = r["key"]
        why = check(d, r)
        if not why:
            return d
        feedback = "\n\nYOUR LAST DRAFT WAS REFUSED FOR THESE REASONS; FIX THEM:\n- " + "\n- ".join(why)
    raise ValueError("The toolkit was refused after a retry: " + "; ".join(why))
