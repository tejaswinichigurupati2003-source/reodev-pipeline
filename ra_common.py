"""Small helpers shared by the research modules (intel, tenure, health, contacts)."""
import re
import uuid
from datetime import date, datetime, timezone
from urllib.parse import urlparse

CONFIDENCE = ("high", "medium", "low")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today():
    return date.today().isoformat()


def new_id():
    return uuid.uuid4().hex[:16]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:80]


def need_url(url, what="This"):
    url = (url or "").strip()[:500]
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError(f"{what} needs a source link starting with http:// or https://")
    return url


def host(url):
    h = (urlparse(url or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


VENDOR_DERIVED = ("usedby.ai",)   # trackers that restate Common Room's own pages: not independent either


def vendor_hosted(url):
    """Published by Common Room itself (its blog, case studies, quotes page), or a tracker that only restates those pages. Self-reported, so never independent evidence."""
    h = host(url)
    return h == "commonroom.io" or h.endswith(".commonroom.io") or h in VENDOR_DERIVED or "common-room" in h.split(".")[0] and h.endswith(".netlify.app")   # its site previews


def parse_ym(text):
    """(year, month, precision) from '2025', '2025-02', '2025-02-14' or '2025-Q1'. Month defaults to 6 for a bare year so ranges stay honest;
    precision tells the caller how much to trust the month. None when it holds no year."""
    t = (text or "").strip()
    m = re.search(r"(\d{4})-?Q([1-4])", t, re.I)
    if m:
        return int(m.group(1)), int(m.group(2)) * 3 - 1, "quarter"
    m = re.search(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", t)
    if not m:
        return None
    y = int(m.group(1))
    if not 2015 <= y <= 2100:
        return None
    return y, int(m.group(2)) if m.group(2) else 6, ("day" if m.group(3) else "month") if m.group(2) else "year"


def years_between(a, b):
    """Years from a to b, both (year, month, precision)."""
    return round(((b[0] * 12 + b[1]) - (a[0] * 12 + a[1])) / 12, 1)


def ym_now():
    t = date.today()
    return t.year, t.month, "day"


def ensure_columns(db, table, cols):
    """Add columns that are missing from an existing table. Never touches existing rows."""
    have = None
    for col, ctype in cols.items():
        if db.pg:
            db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ctype}")
        else:
            if have is None:
                have = [r["name"] for r in db.rows(f"PRAGMA table_info({table})")]
            if col not in have:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ctype}")


def months_ago(text):
    """Whole months between a date string (YYYY, YYYY-MM, YYYY-MM-DD, YYYY-Q1) and today. None when it cannot be read."""
    d = parse_ym(text)
    if not d:
        return None
    n = ym_now()
    return (n[0] * 12 + n[1]) - (d[0] * 12 + d[1])


def stem(name):
    """The company name without punctuation, '.io'/'.ai'-style endings and 'Labs'/'Inc', for spotting the same company twice."""
    n = re.sub(r"\.(io|ai|com|dev|co)\b", "", (name or "").split("/")[0].lower())
    return re.sub(r"\b(labs|inc|hq|technologies)\b", "", re.sub(r"[^a-z0-9 ]", "", n)).replace(" ", "")
