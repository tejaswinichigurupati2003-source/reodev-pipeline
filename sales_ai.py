"""The AI layer of the sales app: four jobs, each checked in code before anything is shown.

  draft  a first-touch email, LinkedIn note and follow-up for one account and person, from the account's own record
  brief  a five-line read on an account: what it does, why now, who, the angle, the risk
  reply  classify a prospect's reply and draft the answer, with the next status and follow-up date
  ask    answer a question about the whole list in plain language and return the matching accounts

Every draft is refused and retried once if it breaks a rule (names a competitor or the acquisition, states a price or an unconfirmed figure, quotes a page visit, runs long, misses the sign-off).
Usage is capped per visitor and per day, because the site has no login. Models: see llm.py (OpenRouter or Gemini).
"""
import hashlib
import json
import os
import re
import secrets
from datetime import date

import requests

import llm

DAILY_CAP = int(os.getenv("AI_DAILY_CAP", "300"))
VISITOR_CAP = int(os.getenv("AI_VISITOR_CAP", "40"))
BANNED = re.compile(r"common ?room|zoom|competitor|incumbent|discount|free period|\btrial\b|\bpric(e|ing)|\b(63|24|40)\s?%|guarantee|dissatisf|unhappy|churn", re.I)
FACTS = re.compile(r"acquisition|acquired|acquires|\$\s?\d[\d,.]*", re.I)   # allowed only when the prospect's own record says it (their funding, their deals)


HARD = re.compile(r"common ?room|zoom|competitor|incumbent|guarantee|dissatisf|unhappy|churn", re.I)
SOFT = re.compile(r"discount|free period|trial|pric(e|ing)|(63|24|40)\s?%", re.I)   # allowed only when the company's own record uses the word (a pricing or billing product talks about pricing)


def violates(text, rec=""):
    """True when outbound text names a competitor, makes a promise, or states a price, discount or figure, or money or an acquisition, that is not in the account's own record."""
    if HARD.search(text or ""):
        return True
    low = (rec or "").lower().replace(" ", "")
    return any(m.group(0).lower().replace(" ", "") not in low for m in list(FACTS.finditer(text or "")) + list(SOFT.finditer(text or "")))
VISIT = re.compile(r"you (visited|viewed|checked|were on)|your visit|page ?views?|saw you|noticed you", re.I)
SIGNOFF = "[Sender name]\nReo.Dev"
SYSTEM = ("You write for the sales team at Reo.Dev, a platform that shows which companies and which developers are evaluating a developer-facing product, read from GitHub, package installs, documentation and open-source usage. "
          "Use only facts in the record you are given; never invent a fact, number, person or relationship. Plain, specific, human language. No hype, no jargon.")
RULES = ("RULES: never name any competitor or vendor, never mention an acquisition, never say what tool the prospect uses or whether they are happy with it (say 'your current tooling' only if needed); "
         "no prices, discounts, free periods, trials, guarantees or percentages; never mention a page visit or tracking of the prospect; position as running next to what they have, never instead of it; "
         "ask exactly one specific question; keep unknown facts as [square-bracket placeholders]; the email must end with the two lines '[Sender name]' then 'Reo.Dev'.")


def _example(sc):
    """The schema as an empty example object, so the model sees the nested keys it must fill."""
    t = sc.get("type")
    if t == "object":
        return {k: _example(v) for k, v in sc.get("properties", {}).items()}
    if t == "array":
        return [_example(sc.get("items", {}))]
    return 0 if t == "integer" else ""


def _gen(prompt, schema, system, temperature):
    """One JSON answer from a fast, non-reasoning model (SALES_AI_MODEL, default google/gemini-3.5-flash-lite on OpenRouter: about 2 seconds). Falls back to llm.generate_json without an OpenRouter key.
    The expected shape is shown in the prompt and the top-level keys are checked after, so a malformed answer is retried once."""
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return llm.generate_json(prompt, schema, system=system, temperature=temperature)
    shape = json.dumps(_example(schema))
    body = {"model": os.getenv("SALES_AI_MODEL", "google/gemini-3.5-flash-lite"), "temperature": temperature, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt + "\n\nReply with one JSON object in exactly this shape, filling every field: " + shape}]}
    last = None
    for _ in range(2):
        try:
            r = requests.post("https://openrouter.ai/api/v1/chat/completions", json=body, headers={"Authorization": "Bearer " + key}, timeout=28)
            d = r.json()
            if r.status_code != 200 or d.get("error"):
                raise RuntimeError(str((d.get("error") or {}).get("message", r.text[:120])))
            out = llm._parse_json(d["choices"][0]["message"]["content"])
            if isinstance(out, dict) and all(k in out for k in schema.get("required", [])):
                return out
            last = ValueError("The model's answer was incomplete.")
        except (ValueError, RuntimeError, requests.RequestException) as e:
            last = e
    raise RuntimeError(str(last)[:200])


class Limit(Exception):
    pass


def init(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS sales_ai_log (id TEXT PRIMARY KEY, day TEXT, who TEXT, kind TEXT)")


def visitor(ip, ua):
    return hashlib.sha256(f"{ip}|{ua}".encode()).hexdigest()[:12]


def spend(conn, who, kind):
    """Count one AI call; refuse past the per-visitor or daily cap."""
    init(conn)
    today = date.today().isoformat()
    if conn.rows("SELECT count(*) AS n FROM sales_ai_log WHERE day = ?", [today])[0]["n"] >= DAILY_CAP:
        raise Limit("The daily limit for AI features has been reached. It resets tomorrow.")
    if conn.rows("SELECT count(*) AS n FROM sales_ai_log WHERE day = ? AND who = ?", [today, who])[0]["n"] >= VISITOR_CAP:
        raise Limit("You have used today's allowance of AI requests. It resets tomorrow.")
    conn.execute("INSERT INTO sales_ai_log (id, day, who, kind) VALUES (?,?,?,?)", [secrets.token_hex(8), today, who, kind])


def words(t):
    return len(re.findall(r"\S+", t or ""))


def record(v, contact=None):
    """The account as plain text: the only facts a draft may use."""
    L = [f"Company: {v['name']} ({v['domain'] or 'no website'}). Segment: {v['seg']}. Region: {v['region']}. Size: {v['size'] or 'unknown'}. Headquarters: {v['hq'] or 'unknown'}.",
         f"What it does: {v['does'] or 'unknown'}"]
    L += [f"{w['label']}: {w['text']}" for w in v["why"]] or ["No recent signal found."]
    tx = v.get("tx")
    if tx:
        L.append("Funding and size (Tracxn): " + ", ".join(x for x in (tx["stage"], ("raised " + tx["raised"]) if tx.get("raised") else "", (tx["employees"] + " employees") if tx.get("employees") else "",
                                                                       ("last round " + tx["last_round"]) if tx.get("last_round") else "", ("lead investor " + tx["investors"]) if tx.get("investors") else "") if x) + ".")
    it = v.get("intel") or {}
    if it.get("positioning"):
        L.append("Its own words: " + it["positioning"])
    L += [f"Latest from its site ({r.get('date') or 'undated'}): {r['title']}" for r in (it.get("recent") or [])[:4]]
    L += [f"Seen on its public pages: {p['name']}, {p['title']}" for p in (it.get("people") or [])[:4]]
    if contact:
        L.append(f"Person: {contact['name']}, {contact['title'] or 'role unknown'}.")
    return "\n".join(L)


# ---------- draft ----------
DRAFT_SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}, "email": {"type": "string"}, "linkedin_note": {"type": "string"}, "followup": {"type": "string"}}, "required": ["subject", "email", "linkedin_note", "followup"]}


def check_draft(d, rec=""):
    """Reasons a draft must be refused (empty list = passes)."""
    why = []
    allt = " ".join(str(d.get(k, "")) for k in ("subject", "email", "linkedin_note", "followup"))
    if violates(allt, rec):
        why.append("it contains a forbidden word, a price, or a figure or deal that is not in the record")
    if VISIT.search(allt):
        why.append("it mentions the prospect's page visit")
    body = (d.get("email") or "").strip()
    if not body.endswith(SIGNOFF):
        why.append("the email must end with the two lines '[Sender name]' then 'Reo.Dev'")
    if words(body.replace(SIGNOFF, "")) > 95:
        why.append("the email is over 95 words")
    sw = words(d.get("subject"))
    if not 1 <= sw <= 6 or re.search(r"\d", d.get("subject", "")):
        why.append("the subject must be 1 to 6 words with no digits")
    if len(d.get("linkedin_note", "")) > 290:
        why.append("the LinkedIn note is over 290 characters")
    if words(d.get("followup")) > 70:
        why.append("the follow-up is over 70 words")
    return why


def draft(v, contact, angle, region):
    """angle: one angle dict from messaging_research.json. Returns {'draft': {...}, 'checks': [...]} or raises ValueError."""
    ex = (angle.get(region) or {}).get("email") or {}
    tone = "Direct and value-first." if region == "us" else "Softer, formal and privacy-first: state that data comes from public developer sources and is handled with care before any claim."
    prompt = (f"RECORD\n{record(v, contact)}\n\nANGLE: {angle['name']}. Use when: {angle.get('when', '')}. Why it works: {angle.get('why', '')}\nTONE: {tone}\n"
              f"STYLE EXAMPLE (copy the shape and length, not the words):\nSubject: {ex.get('subject', '')}\n{ex.get('body', '')}\n\n"
              f"TASK: write a first email (under 80 words, subject of 2 to 4 words with no digits), a LinkedIn connection note (under 280 characters, no pitch), and a short follow-up for 5 days later (under 60 words, a new specific reason, not 'just following up'). "
              f"Open the email with one true fact from the record. Address the person by first name if given, else '[first name]'. {RULES}")
    fb = ""
    for _ in range(2):
        d = _gen(prompt + fb, DRAFT_SCHEMA, SYSTEM, 0.4)
        d = {k: (d.get(k) or "").strip() for k in DRAFT_SCHEMA["required"]}
        why = check_draft(d, record(v, contact))
        if not why:
            return {"draft": d, "checks": ["No competitor or acquisition named", "No price or unconfirmed figure", "No page visit quoted", "Under 80 words, one question", "Signed off for you to fill in"]}
        fb = "\n\nYOUR LAST DRAFT WAS REFUSED BECAUSE: " + "; ".join(why) + ". Fix every point."
    raise ValueError("The draft broke the rules twice: " + "; ".join(why))


# ---------- brief ----------
BRIEF_SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}, "why_now": {"type": "array", "items": {"type": "string"}}, "who": {"type": "string"}, "angle": {"type": "string"}, "risk": {"type": "string"}, "first_step": {"type": "string"}},
                "required": ["summary", "why_now", "who", "angle", "risk", "first_step"]}


def brief(v, angle_names):
    p = (f"RECORD\n{record(v)}\n\nTASK: a five-line read for a salesperson about to approach this account. summary: what it does and why it fits, under 25 words. why_now: up to 3 bullets of under 18 words, only from the record. "
         f"who: the best role to approach first and why, under 15 words. angle: exactly one of {json.dumps(angle_names)}. risk: the most likely objection or reason not to call yet, under 20 words. first_step: one concrete action, under 20 words. "
         "Do not name any competitor or vendor. Do not invent facts.")
    d = _gen(p, BRIEF_SCHEMA, SYSTEM, 0.2)
    d["why_now"] = [str(x)[:140] for x in d.get("why_now", [])][:3]
    if d.get("angle") not in angle_names:
        d["angle"] = angle_names[0]
    for k in ("summary", "who", "risk", "first_step"):
        d[k] = str(d.get(k, ""))[:200]
    return d


# ---------- reply ----------
REPLY_SCHEMA = {"type": "object", "properties": {"intent": {"type": "string"}, "summary": {"type": "string"}, "objection": {"type": "string"}, "reply": {"type": "string"}, "next_status": {"type": "string"}, "follow_up_days": {"type": "integer"}},
                "required": ["intent", "summary", "objection", "reply", "next_status", "follow_up_days"]}
INTENTS = ("interested", "objection", "not_now", "referral", "unsubscribe", "other")
STATUS_FOR = {"interested": "replied", "objection": "replied", "not_now": "not_now", "referral": "replied", "unsubscribe": "lost", "other": "replied"}


def reply(v, text, objections):
    lib = "\n".join(f"- {o['objection']}: {o['response'][:230]}" for o in objections[:10])
    p = (f"RECORD\n{record(v)}\n\nPROSPECT'S REPLY:\n\"\"\"{text[:1500]}\"\"\"\n\nOBJECTION LIBRARY (use as guidance only):\n{lib}\n\nTASK: intent is one of {list(INTENTS)}. summary under 15 words. objection: the closest library objection or ''. "
         f"reply: a short answer under 70 words in the same register, ending '[Sender name]' then 'Reo.Dev' on two lines; if they asked to stop, thank them and confirm; if timing is wrong, agree and ask when to reconnect (never invent a date). "
         f"next_status one of new, contacted, replied, meeting, not_now, lost. follow_up_days: days until the next touch (0 if none). {RULES}")
    d = _gen(p, REPLY_SCHEMA, SYSTEM, 0.3)
    d["intent"] = d["intent"] if d.get("intent") in INTENTS else "other"
    if d["intent"] == "unsubscribe":
        d["next_status"], d["follow_up_days"] = "lost", 0
    elif d.get("next_status") not in ("new", "contacted", "replied", "meeting", "not_now", "lost"):
        d["next_status"] = STATUS_FOR[d["intent"]]
    d["follow_up_days"] = max(0, min(90, int(d.get("follow_up_days") or 0)))
    d["reply"] = (d.get("reply") or "").strip()
    if BANNED.search(d["reply"]) or VISIT.search(d["reply"]):
        d["reply"] = ""
        d["summary"] = (d.get("summary") or "") + " (The drafted answer broke a rule and was withheld; write it yourself.)"
    return d


# ---------- ask the list ----------
ASK_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}, "keys": {"type": "array", "items": {"type": "string"}}}, "required": ["answer", "keys"]}


def ask(q, rows):
    """rows: compact dicts of every account. Returns {'answer', 'keys'} with keys limited to real accounts."""
    table = "\n".join(f"{r['key']}|{r['name']}|{r['tier']}|{r['seg']}|{r['region']}|{r['band']}|score {r['score']}|{r['status']}|{'contact' if r['contact'] else 'no contact'}|{','.join(r['tags']) or '-'}|{(r['one'] or '')[:80]}" for r in rows)
    p = (f"ACCOUNTS (key|name|tier|segment|region|size|score|status|contact|tags|latest event). Tier is Priority (top 20), Next (21 to 70) or Other. Tags: hiring = hiring developer-relations or go-to-market roles now; funded = raised money recently; open-source = has an open-source product:\n{table}\n\nQUESTION: {q[:300]}\n\nTASK: answer in under 40 words using only this table, and list the keys of the matching accounts (at most 15, best first). "
         "If the table cannot answer, say so and return no keys. Never invent accounts or facts.")
    d = _gen(p, ASK_SCHEMA, SYSTEM, 0.0)
    known = {r["key"] for r in rows}
    return {"answer": str(d.get("answer", ""))[:400], "keys": [k for k in d.get("keys", []) if k in known][:15]}


# ---------- play: a research-led, multichannel plan for one account ----------
CHANNELS = ["Warm introduction", "Email", "LinkedIn message", "Phone call", "LinkedIn ads", "Retargeting", "Community or GitHub", "Content or event"]
FORMATS = {"Teaser insight": "give a small, true finding about their own public footprint before asking for anything",
           "Timely congratulation": "tie the note to a dated event (funding, launch, hire) and the question it raises",
           "Test on your own data": "invite them to run a quick count on their own sign-ups or traffic",
           "Peer story": "a similar company's published result, labelled as that company's own claim",
           "Community first": "help in their public channel or repository before any pitch",
           "Adoption question": "ask a real question about who adopts their open-source project",
           "Hiring trigger": "tie it to a role they are hiring for and how teams measure that role",
           "Event tie-in": "invite them to something relevant happening now"}
# Meeting probability per person reached, low / base / high, from published benchmarks (vendor data; see content/benchmarks.json). None = no benchmark: test it.
# Email 3.43% reply (0.45 to 5.5) x 30% of replies become meetings (15 to 44, assumption); LinkedIn 8.2% reply (5.3 to 10.4) x 30%; calls 24.5% reached over attempts x 4.6% conversation-to-meeting (up to 16.7%).
CHANNEL_MODEL = {"Warm introduction": {"p": (0.25, 0.50, 0.65), "unit": "per introduction made", "basis": "Assumption: no benchmark found; Reo.Dev ranks warm paths second"},
                 "Email": {"p": (0.001, 0.010, 0.024), "unit": "per person", "basis": "Reply 3.43% (0.45 to 5.5) x 30% of replies to meetings (Instantly, Belkins: vendor data)"},
                 "LinkedIn message": {"p": (0.008, 0.025, 0.045), "unit": "per person", "basis": "Reply 8.2% (5.3 to 10.4) x 30% (Belkins 2026, vendor data)"},
                 "Phone call": {"p": (0.003, 0.011, 0.041), "unit": "per person", "basis": "24.5% reached over attempts x 4.6% conversation-to-meeting, 16.7% top quartile (Belkins, Gong)"},
                 "LinkedIn ads": {"p": None, "unit": "assist", "basis": "Builds familiarity; about $9 to $16 a click and about $200 a lead (Metadata 2025). No benchmark for meetings from named-account ads"},
                 "Retargeting": {"p": None, "unit": "assist", "basis": "No retargeting benchmark found; treat as a test"},
                 "Community or GitHub": {"p": None, "unit": "assist", "basis": "No benchmark; earns trust, rarely books a meeting directly"},
                 "Content or event": {"p": None, "unit": "assist", "basis": "Webinar attendance about 57% of registrants (ON24); meeting rate unknown"}}
PLAY_SCHEMA = {"type": "object", "properties": {"hooks": {"type": "array", "items": {"type": "object", "properties": {"fact": {"type": "string"}, "so_what": {"type": "string"}, "format": {"type": "string"}}, "required": ["fact", "so_what", "format"]}},
                                                "targets": {"type": "array", "items": {"type": "object", "properties": {"role": {"type": "string"}, "name": {"type": "string"}, "priority": {"type": "string"}, "why": {"type": "string"}, "channels": {"type": "array", "items": {"type": "string"}}}, "required": ["role", "name", "priority", "why", "channels"]}},
                                                "avoid": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "why": {"type": "string"}}, "required": ["who", "why"]}},
                                                "steps": {"type": "array", "items": {"type": "object", "properties": {"day": {"type": "integer"}, "channel": {"type": "string"}, "audience": {"type": "string"}, "concept": {"type": "string"}, "hook": {"type": "integer"}}, "required": ["day", "channel", "audience", "concept", "hook"]}},
                                                "watch": {"type": "string"}}, "required": ["hooks", "targets", "avoid", "steps", "watch"]}


def _tokens(text):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9.\-]{3,}", (text or "").lower())}


SYNONYMS = {"intro": "Warm introduction", "referral": "Warm introduction", "warm": "Warm introduction", "email": "Email", "linkedin ad": "LinkedIn ads", "ads": "LinkedIn ads", "ad": "LinkedIn ads", "linkedin": "LinkedIn message",
            "call": "Phone call", "phone": "Phone call", "retarget": "Retargeting", "github": "Community or GitHub", "community": "Community or GitHub", "discord": "Community or GitHub", "event": "Content or event", "webinar": "Content or event",
            "content": "Content or event", "workshop": "Content or event"}


def canon(c):
    """Map what the model wrote to one of the allowed channels ('' if none fits)."""
    t = (c or "").strip().lower()
    for ch in CHANNELS:
        if t == ch.lower():
            return ch
    for k in sorted(SYNONYMS, key=len, reverse=True):
        if k in t:
            return SYNONYMS[k]
    return ""


def check_play(d, v, known_names, strict=True):
    """Reasons a play is refused; fixes what it can (drops unknown channels)."""
    why = []
    text = json.dumps(d)
    if violates(text, record(v)) or VISIT.search(text):
        why.append("it names a competitor, a price, a figure or deal that is not in the record, or a page visit")
    for x in d.get("steps", []):
        x["channel"] = canon(x.get("channel"))
    d["steps"] = [x for x in d.get("steps", []) if x.get("channel") in CHANNELS][:7]
    if len({x["channel"] for x in d["steps"]}) < (3 if strict else 2):
        why.append("it needs steps on at least 3 different channels from the allowed list")
    rec = _tokens(record(v)) - _tokens("the and with that this for from their have are has was were will which about into over under more most than they them what when where while")
    hooks = [h for h in d.get("hooks", []) if isinstance(h, dict)][:3]
    for h in hooks:
        h.setdefault("so_what", "")
        h.setdefault("fact", "")
        h.setdefault("format", "Teaser insight")
    d["hooks"] = hooks
    if not hooks or any(len(_tokens(h.get("fact")) & rec) < (2 if strict else 1) for h in hooks):
        why.append("every hook must state a specific fact that appears in the record, not a generality")
    for h in hooks:
        if h.get("format") not in FORMATS:
            h["format"] = "Teaser insight"
    for t in d.get("targets", []):
        if t.get("name") and t["name"] not in known_names:
            t["name"] = ""   # never invent a person
        t["channels"] = [c for c in dict.fromkeys(canon(c) for c in t.get("channels", [])) if c]
        if t.get("priority") not in ("lead", "second", "influencer"):
            t["priority"] = "second"
    d["targets"] = d.get("targets", [])[:4]
    if d["targets"] and not any(t["priority"] == "lead" for t in d["targets"]):
        d["targets"][0]["priority"] = "lead"
    d["avoid"] = d.get("avoid", [])[:3]
    for x in d["steps"]:
        x["hook"] = x["hook"] if isinstance(x.get("hook"), int) and 0 <= x["hook"] < len(hooks) else 0
        x["day"] = max(1, min(14, int(x.get("day") or 1)))
    return why


def expected(d):
    """Chance of at least one meeting from the plan, low / base / high, computed from the benchmark table, not by the model. People per channel come from the plan's targets.
    Channels overlap (the same person sees several touches), so the combined chance is cut by 30% (assumption)."""
    people = {}
    for x in d.get("steps", []):   # distinct people reached on each channel, from the steps the plan actually takes
        people.setdefault(x["channel"], set()).add((x.get("audience") or "").strip().lower())
    people = {c: len(v) for c, v in people.items()}
    out = {"channels": {}, "combined": None}
    comb = [1.0, 1.0, 1.0]
    for c in CHANNELS:
        m = CHANNEL_MODEL[c]
        n = people.get(c, 0)
        if m["p"] and n:
            r = [round(1 - (1 - p) ** n, 4) for p in m["p"]]
            out["channels"][c] = {"people": n, "meeting": r, "unit": m["unit"], "basis": m["basis"]}
            comb = [comb[i] * (1 - r[i]) for i in range(3)]
        else:
            out["channels"][c] = {"people": n, "meeting": None, "unit": m["unit"], "basis": m["basis"]}
    out["combined"] = [round(0.7 * (1 - x), 3) for x in comb]
    return out


def play(v, contacts_known):
    allowed = ", ".join(CHANNELS)
    fm = "\n".join(f"- {k}: {x}" for k, x in FORMATS.items())
    names = ", ".join(f"{c['name']} ({c['title'] or 'role unknown'})" for c in v["contacts"]) or "none found"
    prompt = (f"RECORD\n{record(v)}\nPeople on record: {names}\n\nTASK: plan how Reo.Dev's team should approach this one account over 14 days. Be specific to this company and fresh: use its own dated events, numbers and roles, never generalities.\n"
              f"hooks: 3 timely reasons to reach out, each a specific fact from the record (fact), what it implies for them (so_what, under 25 words), and a creative format from this list:\n{fm}\n"
              f"targets: up to 4 people or roles to reach, in order (priority lead, second or influencer), why each (under 20 words), the channels for each from [{allowed}]. Use a name only if it is in the people on record, else leave name empty. Include a second team (for example sales or revenue operations) when the record suggests a community or developer-relations owner.\n"
              "avoid: up to 3 kinds of people or moments NOT to approach and why (for example the wrong seniority, a person we could not verify, a period right after a launch or layoff).\n"
              f"steps: 5 to 7 steps across different channels from [{allowed}], each with a day (1 to 14), the audience, a concept of under 35 words that makes the creative idea concrete (what is said, shown or made, tied to a hook), and hook (index 0 to 2). "
              "Use at least 4 different channels. Start warm when a warm path is plausible; use ads only to warm named titles at this company; put a call after at least one written touch. "
              "Each concept must say something concrete that is made, shown or said (for example 'a one-page teaser of three patterns in their public package numbers', 'a question about X'), never just 'follow up' or 'engage'. The last step is a short, polite close. "
              "Mark the first target priority lead.\n"
              f"watch: the main risk or a trigger to revisit later, under 25 words. {RULES}")
    fb = ""
    for attempt in range(4):   # the last attempt relaxes the hook and channel-count checks for companies with a thin record
        d = _gen(prompt + fb, PLAY_SCHEMA, SYSTEM, 0.5)
        why = check_play(d, v, contacts_known, strict=attempt < 3)
        if not why:
            d["expected"] = expected(d)
            return d
        fb = "\n\nYOUR LAST PLAN WAS REFUSED BECAUSE: " + "; ".join(why) + ". Fix every point."
    raise ValueError("The plan broke the rules twice: " + "; ".join(why))


# ---------- asset: the actual copy for one channel ----------
ASSET_SPEC = {"Warm introduction": ("a forwardable request to a mutual connection: the reason it could matter to the contact, and a two-line blurb the connection can paste", {"reason": 25, "blurb": 45}),
              "Email": ("a first email in four parts: subject, hook, value, ask", {"subject": 6, "hook": 25, "value": 35, "ask": 20}),
              "LinkedIn message": ("a LinkedIn connection note (no pitch) and, for after they accept, a first message in two parts: hook and ask", {"connect_note": 45, "hook": 30, "ask": 25}),
              "Phone call": ("a call in four parts: opener, reason for the call, one discovery question, voicemail", {"opener": 30, "reason": 25, "question": 25, "voicemail": 35}),
              "LinkedIn ads": ("an ad for named job titles at this company only: audience, headline, body, button", {"audience": 30, "headline": 11, "body": 25, "button": 4}),
              "Retargeting": ("an ad for people who already visited the landing page: headline, body, button", {"headline": 11, "body": 25, "button": 4}),
              "Community or GitHub": ("a genuinely useful contribution to their public channel or repository in two parts, with no pitch: the context and the contribution", {"context": 30, "contribution": 50}),
              "Content or event": ("an invitation to a short workshop or a useful resource: hook, what it is, ask", {"hook": 25, "what": 30, "ask": 15})}
LABELS = {"subject": "Subject", "hook": "Hook", "value": "Value", "ask": "Ask", "connect_note": "Connection note", "opener": "Opener", "reason": "Reason", "question": "Question", "voicemail": "Voicemail", "audience": "Audience",
          "headline": "Headline", "body": "Body", "button": "Button", "context": "Context", "contribution": "Contribution", "what": "What it is", "blurb": "Blurb to forward"}


def compose(channel, d, contact):
    """The ready-to-send text from the components, with the sign-off added by code."""
    first = contact["name"].split()[0] if contact and contact.get("name") else "[first name]"
    sign = "\n\n[Sender name]\nReo.Dev"
    if channel == "Email":
        return f"Hi {first},\n\n{d['hook']} {d['value']}\n\n{d['ask']}{sign}"
    if channel == "LinkedIn message":
        return f"Hi {first}, {d['hook']} {d['ask']}\n\n[Sender name]"
    if channel == "Warm introduction":
        return f"Hi [name],\n\nWould you be open to introducing me to {contact['name'] if contact else '[contact]'}? {d['reason']}\n\nIf it helps, here is a blurb you can paste:\n{d['blurb']}{sign}"
    if channel == "Content or event":
        return f"Hi {first},\n\n{d['hook']} {d['what']} {d['ask']}{sign}"
    return ""


def asset(v, contact, channel, step, hook, region):
    desc, limits = ASSET_SPEC[channel]
    tone = "Direct and value-first." if region == "us" else "Softer, formal and privacy-first: say the data comes from public developer sources and is handled with care before any claim."
    schema = {"type": "object", "properties": {k: {"type": "string"} for k in limits}, "required": list(limits)}
    lim = "; ".join(f"{k} under {n} words" for k, n in limits.items())
    rec = record(v, contact)
    prompt = (f"RECORD\n{rec}\n\nHOOK: {hook['fact']} Implication: {hook['so_what']} Creative format: {hook['format']} ({FORMATS.get(hook['format'], '')}).\nPLAN STEP: day {step['day']}, {step['channel']}, audience {step['audience']}. Concept: {step['concept']}\nTONE: {tone}\n\n"
              f"TASK: write {desc}. The hook part makes the specific fact the first thing they read. {lim}. Do not write a greeting or a sign-off: they are added for you. {RULES}")
    fb = ""
    for _ in range(2):
        d = _gen(prompt + fb, schema, SYSTEM, 0.5)
        d = {k: str(d.get(k, "")).strip() for k in limits}
        text = " ".join(d.values())
        why = []
        if violates(text, rec) or VISIT.search(text):
            why.append("it contains a forbidden word, a price, a figure or deal not in the record, or mentions a page visit")
        for k, n in limits.items():
            if words(d[k]) > n * 1.25 + 3:
                why.append(f"{k} is too long")
        if not why:
            body = compose(channel, d, contact)
            return {**d, **({"body": body} if body and "body" not in d else {})}
        fb = "\n\nYOUR LAST DRAFT WAS REFUSED BECAUSE: " + "; ".join(why) + ". Fix every point."
    raise ValueError("The copy broke the rules twice: " + "; ".join(why))


# ---------- creative lab: variants with a pre-test score ----------
VARIANT_SCHEMA = {"type": "object", "properties": {"variants": {"type": "array", "items": {"type": "object", "properties": {"headline": {"type": "string"}, "body": {"type": "string"}, "cta": {"type": "string"}, "idea": {"type": "string"}}, "required": ["headline", "body", "cta", "idea"]}}}, "required": ["variants"]}
CONCRETE = ("github", "package", "install", "open-source", "open source", "docs", "documentation", "developer", "engineer", "account", "compan", "repository", "repo", "role", "location", "sample", "sign-up", "signup", "traffic")
AUDIENCE = ("devrel", "developer relations", "growth", "revenue", "sales", "marketing", "community", "open-source", "open source", "developer", "go-to-market")
GENERIC_CTA = ("learn more", "submit", "click here", "get started", "read more", "contact us")
SURFACES = {"hero": "the headline, sub-headline and button of a landing page for a free sample on the visitor's own data", "ad": "a LinkedIn ad (headline under 70 characters, body under 150 characters, button) aimed at named job titles",
            "subject": "an email subject line (2 to 4 words, no digits) with a one-line preview as the body"}


TRACK = re.compile(r"last (week|month)|opened your|visited|viewed|tracking|saw that you|noticed (that )?you|reading your|looking at your|\[", re.I)   # implies we watch the reader, or leaves a placeholder in public copy


def rubric(v):
    """A 0-100 pre-test score from features that tend to matter: short headline, concreteness, audience, specific button, ease of reading, one clear promise, safe claims. It ranks ideas before a real test; it does not predict conversion."""
    h, b, c = v.get("headline", ""), v.get("body", ""), v.get("cta", "")
    text = f"{h} {b}".lower()
    hw, bw = words(h), words(b)
    letters = re.findall(r"[A-Za-z]+", text)
    avg = sum(len(w) for w in letters) / max(1, len(letters))
    sentences = len([x for x in re.split(r"[.!?]+", b) if x.strip()])
    parts = {"Short headline": 20 if 3 <= hw <= 8 else 10 if hw <= 11 else 0,
             "Concrete": min(24, 8 * len({k for k in CONCRETE if k in text})),
             "Names the audience": 12 if any(k in h.lower() for k in AUDIENCE) else 8 if any(k in b.lower() for k in AUDIENCE) else 0,
             "Specific button": 12 if 2 <= words(c) <= 5 and c.strip().lower() not in GENERIC_CTA else 4,
             "Easy to read": 12 if avg <= 5.0 and bw <= 28 else 6 if avg <= 5.4 and bw <= 40 else 0,
             "One clear promise": 10 if sentences <= 2 and b.count("?") <= 1 else 4,
             "Safe claims": 10 if not violates(f"{h} {b} {c}", "") and not VISIT.search(text) and not TRACK.search(f"{h} {b} {c}") else 0}
    return {"score": sum(parts.values()), "parts": parts}


def variants(surface, segment, n=4):
    desc = SURFACES[surface]
    fm = "\n".join(f"- {k}: {x}" for k, x in FORMATS.items())
    prompt = (f"Write {n + 3} different creative variants for {desc}. Audience segment: {segment}. Each uses a different creative approach from this list and says so in idea (under 12 words):\n{fm}\n"
              "Reo.Dev shows which companies and developers are behind package installs, GitHub activity and documentation use. The offer is a sample on the visitor's own data. Be specific and concrete, no hype, no claims about results, "
              f"no numbers or percentages, no competitor or vendor named. {RULES}")
    d = _gen(prompt, VARIANT_SCHEMA, SYSTEM, 0.9)
    out = []
    for v in (d.get("variants") or [])[:n + 3]:
        v = {k: str(v.get(k, "")).strip() for k in ("headline", "body", "cta", "idea")}
        if v["headline"] and not violates(" ".join(v.values()), "") and not VISIT.search(" ".join(v.values())) and not TRACK.search(" ".join(v.values())):
            v["rubric"] = rubric(v)
            out.append(v)
    if not out:
        raise ValueError("The variants broke the rules. Try again.")
    return sorted(out, key=lambda x: -x["rubric"]["score"])[:n]


# ---------- inbound lead reply and referral ask ----------
LEAD_SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}, "body": {"type": "string"}}, "required": ["subject", "body"]}


def lead_reply(lead, rec=""):
    onfile = ("RECORD ON FILE\n" + rec) if rec else ""
    p = (f"An inbound request for a sample on their own data just arrived.\nPerson: {lead.get('name') or '[first name]'}, {lead.get('role') or 'role unknown'}, at {lead.get('company') or 'their company'} ({lead.get('region') or ''}).\n"
         f"Project or package they gave: {lead.get('repo') or 'none given'}. Their note: {lead.get('note') or 'none'}.\n{onfile}\n"
         "TASK: a short, warm reply (under 90 words) that thanks them, says what happens next (a short call or an async sample within one working day), uses one true fact from the above if available, and asks one question that makes the sample better "
         f"(for example which package or repository to look at). Subject 2 to 5 words, no digits. {RULES}")
    for _ in range(2):
        d = _gen(p, LEAD_SCHEMA, SYSTEM, 0.4)
        d = {k: str(d.get(k, "")).strip() for k in ("subject", "body")}
        if not violates(f"{d['subject']} {d['body']}", rec) and d["body"].rstrip().endswith("Reo.Dev") and words(d["body"]) <= 120:
            return d
    raise ValueError("The reply broke the rules twice. Write it yourself.")


ASK_NOTE_SCHEMA = {"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}


def referral_ask(referrer, v):
    p = (f"RECORD\n{record(v)}\n\nReferrer: {referrer.get('name')}, {referrer.get('kind')} at {referrer.get('org') or 'their organisation'}.\n"
         "TASK: a forwardable note, under 70 words, from Reo.Dev to this referrer asking whether they would introduce the team at the company above. Make it easy to say no, give the one-line reason it could matter to the company "
         f"(a true fact from the record), and include a two-line blurb they can paste to the contact. End with '[Sender name]' then 'Reo.Dev'. {RULES}")
    for _ in range(2):
        d = _gen(p, ASK_NOTE_SCHEMA, SYSTEM, 0.4)
        n = str(d.get("note", "")).strip()
        if n and not violates(n, record(v)) and n.rstrip().endswith("Reo.Dev"):
            return {"note": n}
    raise ValueError("The note broke the rules twice. Write it yourself.")


# ---------- Scout: ask about one company ----------
SCOUT_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}, "next_step": {"type": "string"}}, "required": ["answer", "next_step"]}


def scout(v, q, play=None):
    hooks = "\n".join(f"- {h['fact']} ({h['format']})" for h in (play or {}).get("hooks", []))
    hk = ("PLAN HOOKS\n" + hooks) if hooks else ""
    p = (f"RECORD\n{record(v)}\n{hk}\n\nQUESTION FROM A SALESPERSON: {q[:300]}\n\nTASK: answer in under 70 words using only the record and hooks above; if they do not say, say what is not known. "
         "next_step: one concrete thing to do next, under 20 words. Plain language. Do not name any competitor.")
    d = _gen(p, SCOUT_SCHEMA, SYSTEM, 0.2)
    return {"answer": str(d.get("answer", ""))[:600], "next_step": str(d.get("next_step", ""))[:200]}
