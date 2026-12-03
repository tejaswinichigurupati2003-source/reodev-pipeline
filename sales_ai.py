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
BANNED = re.compile(r"common ?room|zoom|acquisition|acquired|competitor|incumbent|discount|free period|\btrial\b|\bpric(e|ing)|\$\s?\d|\b(63|24|40)\s?%|guarantee|dissatisf|unhappy|churn", re.I)
VISIT = re.compile(r"you (visited|viewed|checked|were on)|your visit|page ?views?|saw you|noticed you", re.I)
SIGNOFF = "[Sender name]\nReo.Dev"
SYSTEM = ("You write for the sales team at Reo.Dev, a platform that shows which companies and which developers are evaluating a developer-facing product, read from GitHub, package installs, documentation and open-source usage. "
          "Use only facts in the record you are given; never invent a fact, number, person or relationship. Plain, specific, human language. No hype, no jargon.")
RULES = ("RULES: never name any competitor or vendor, never mention an acquisition, never say what tool the prospect uses or whether they are happy with it (say 'your current tooling' only if needed); "
         "no prices, discounts, free periods, trials, guarantees or percentages; never mention a page visit or tracking of the prospect; position as running next to what they have, never instead of it; "
         "ask exactly one specific question; keep unknown facts as [square-bracket placeholders]; the email must end with the two lines '[Sender name]' then 'Reo.Dev'.")


def _gen(prompt, schema, system, temperature):
    """One JSON answer from a fast, non-reasoning model (SALES_AI_MODEL, default google/gemini-3.5-flash-lite on OpenRouter: about 2 seconds). Falls back to llm.generate_json without an OpenRouter key.
    The schema's keys are named in the prompt and checked after, so a malformed answer is retried once."""
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return llm.generate_json(prompt, schema, system=system, temperature=temperature)
    keys = ", ".join(schema["properties"])
    body = {"model": os.getenv("SALES_AI_MODEL", "google/gemini-3.5-flash-lite"), "temperature": temperature, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt + "\n\nReply with one JSON object with exactly these keys: " + keys + "."}]}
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
    if contact:
        L.append(f"Person: {contact['name']}, {contact['title'] or 'role unknown'}.")
    return "\n".join(L)


# ---------- draft ----------
DRAFT_SCHEMA = {"type": "object", "properties": {"subject": {"type": "string"}, "email": {"type": "string"}, "linkedin_note": {"type": "string"}, "followup": {"type": "string"}}, "required": ["subject", "email", "linkedin_note", "followup"]}


def check_draft(d):
    """Reasons a draft must be refused (empty list = passes)."""
    why = []
    allt = " ".join(str(d.get(k, "")) for k in ("subject", "email", "linkedin_note", "followup"))
    m = BANNED.search(allt)
    if m:
        why.append(f"it contains a forbidden word or figure: '{m.group(0)}'")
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
        why = check_draft(d)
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
