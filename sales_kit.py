"""Outreach kits: the four-step sequence for each account, shown the way the buyer would see it, with its evidence, one-page view and video.
An account with no entry in studio/outreach.json gets the same sequence with no figures, and says what still has to be produced."""
import re
from pathlib import Path

from flask import abort, render_template

from studio.kits import OPS, evidence, messages as kit_messages

TARGET = re.compile(r"growth|marketing|demand|revops|revenue op|gtm|developer rel|devrel|community", re.I)


def people(v):
    cr = v.get("cr") or {}
    return [p for p in list(v.get("contacts") or []) + list(cr.get("users") or []) + list(cr.get("champions") or []) if p.get("name")]


def recipient(v):
    """(to, cc): a growth or developer-relations person if we have one, else the first champion or contact. cc is an operations person, or None."""
    ps = people(v)
    champs = (v.get("cr") or {}).get("champions") or []
    to = next((p for p in ps if TARGET.search(p.get("title") or "")), None) or (champs[0] if champs else (ps[0] if ps else None))
    cc = next((p for p in ps if OPS.search(p.get("title") or "") and (not to or p["name"] != to["name"])), None)
    return to, cc


def messages(v, ev):
    to, cc = recipient(v)
    return to, cc, kit_messages(v["name"], to and to["name"], cc and cc["name"], ev)


def shown():
    """Kits whose files this app also serves (the studio holds the rest), keyed the way this app keys accounts."""
    static = Path(__file__).resolve().parent / "static"
    return {k.replace(".", "-"): x for k, x in evidence().items() if (static / x["video"]).exists()}


def register(app, load):
    @app.route("/kits")
    def kits():
        vs, _ = load()
        ev = shown()
        rows = sorted(vs, key=lambda v: (v["key"] not in ev, not recipient(v)[0], v["tier"], v["name"].lower()))
        return render_template("sales/kits.html", rows=[(v, recipient(v)[0]) for v in rows], ev=ev, total=len(vs))

    @app.route("/kit/<key>")
    def kit(key):
        vs, _ = load()
        v = next((x for x in vs if x["key"] == key), None)
        if not v:
            abort(404)
        ev = shown().get(key)
        to, cc, steps = messages(v, ev)
        return render_template("sales/kit.html", v=v, ev=ev, to=to, cc=cc, steps=steps)
