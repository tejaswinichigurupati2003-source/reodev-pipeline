"""Where the listed accounts are, from the headquarters on record: region and country counts, tier mix, average prospect score, size and what they sell. Pure function of the ranked rows (no new data).
A headquarters that cannot be read is 'Unknown', never guessed. Regions are by HQ only: where a company sells or hires is not known here."""
import re

US = r"united states|\busa\b|\bu\.s\.|\bus\b|, (al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy|dc)\b|\bca\b|california|san francisco|bay area|new york|seattle|boston|austin|massachusetts|denver|washington|texas|chicago|atlanta|michigan|los angeles|palo alto|san jose|mountain view|colorado|virginia|florida|utah|d\.c\."
COUNTRIES = [("United States", US), ("Israel", r"israel|tel aviv"), ("United Kingdom", r"united kingdom|\buk\b|london|england|scotland|edinburgh|manchester"), ("Germany", r"germany|berlin|munich"),
             ("Canada", r"canada|toronto|vancouver|montreal"), ("Poland", r"poland|warsaw|krak"), ("Netherlands", r"netherlands|amsterdam"), ("Ireland", r"ireland|dublin|cork"), ("France", r"france|paris"),
             ("Switzerland", r"switzerland|zurich|geneva"), ("Portugal", r"portugal|lisbon"), ("Luxembourg", r"luxembourg"), ("Singapore", r"singapore"), ("India", r"india|bangalore|bengaluru|mumbai"),
             ("South Korea", r"south korea|seoul"), ("Australia", r"australia|sydney|melbourne"), ("Sweden", r"sweden|stockholm"), ("Spain", r"spain|barcelona|madrid"), ("Denmark", r"denmark|copenhagen"), ("Finland", r"finland|helsinki")]
REGION = {"United States": "North America", "Canada": "North America", "Israel": "Israel / Middle East", "Singapore": "Asia-Pacific", "India": "Asia-Pacific", "South Korea": "Asia-Pacific", "Australia": "Asia-Pacific"}
SF = r"san francisco|bay area|palo alto|san jose|mountain view|sunnyvale|oakland|berkeley|, ca\b|\bca\b|california"


def country(hq):
    h = (hq or "").split(";")[0].lower()   # the first place named when several are listed
    if not h.strip():
        return "Unknown"
    for name, rx in COUNTRIES:
        if re.search(rx, h):
            return name
    return "Other"


def region(c):
    return "Unknown" if c == "Unknown" else REGION.get(c, "Europe" if c not in ("Other",) else "Other")


def breakdown(rows):
    """rows: gtm ranked rows. Returns {'regions': [...], 'countries': [...], 'us_bay_area': n, 'unknown': n, 'total': n}."""
    def agg(keyf):
        g = {}
        for r in rows:
            k = keyf(r)
            e = g.setdefault(k, {"name": k, "n": 0, "t1": 0, "t2": 0, "score": 0, "sizes": [], "accts": []})
            e["n"] += 1; e["t1"] += r["tier"] == 1; e["t2"] += r["tier"] == 2; e["score"] += r["s"]["propensity"]
            if r["a"].get("size"):
                e["sizes"].append(r["a"]["size"])
            e["accts"].append(r["name"])
        out = []
        for e in g.values():
            s = sorted(e.pop("sizes"))
            e["avg_score"] = round(e.pop("score") / e["n"]); e["median_size"] = s[len(s) // 2] if s else None; e["accts"] = e["accts"][:8]
            out.append(e)
        return sorted(out, key=lambda e: -e["n"])
    hq = lambda r: ((r["a"].get("live") or {}).get("headquarters") or {}).get("value") or ""
    cnt = lambda r: country(hq(r))
    bay = sum(1 for r in rows if country(hq(r)) == "United States" and re.search(SF, hq(r).split(";")[0].lower()))
    return {"regions": agg(lambda r: region(cnt(r))), "countries": agg(cnt), "us_bay_area": bay, "unknown": sum(1 for r in rows if cnt(r) == "Unknown"), "total": len(rows)}
