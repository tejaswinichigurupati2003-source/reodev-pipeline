"""Step 0 - Build the account list: companies that appear to be Common Room customers.

    python discover.py                      # scrape commonroom.io customer pages -> data/accounts.csv
    python discover.py --seed my_list.csv   # add accounts you found by hand (columns: name,domain,source_url,how_identified)

Every account keeps HOW it was identified (`how_identified`, `source_url`, `evidence`) and a
`status` of `verified_public` (Common Room's own site names it) or `unverified` (everything else:
manual seeds, G2 lists, LinkedIn posts ...). We never guess a domain: if a customer name cannot be
resolved to a website from the page itself, `domain` stays empty and the row is flagged
`needs_domain` so a person fills it in.
"""
import argparse
import csv
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

import pipeline_io as io
from scrapers import own_scraper

START_PAGES = ["https://www.commonroom.io/customers/", "https://www.commonroom.io/case-studies/"]
SITEMAP = "https://www.commonroom.io/sitemap/sitemap-index.xml"
LOGO_PAGES = ["https://www.commonroom.io/", "https://www.commonroom.io/pricing/"]
FIELDS = ["name", "domain", "status", "how_identified", "source_url", "evidence", "first_seen", "last_scraped"]
# Hosts that are never "the customer's own website".
IGNORE_HOSTS = ("commonroom.io", "linkedin.com", "twitter.com", "x.com", "facebook.com", "youtube.com", "instagram.com",
                "github.com", "g2.com", "google.com", "apple.com", "calendly.com", "hubspot.com", "zoom.us", "zoom.com",
                "medium.com", "notion.so", "wistia.com", "vimeo.com", "cloudfront.net", "gstatic.com")


def normalize_domain(value):
    """'https://www.Acme.com/path' -> 'acme.com'. Empty string if it is not a usable domain."""
    value = (value or "").strip().lower()
    if not value:
        return ""
    host = urlparse(value if "//" in value else "//" + value).hostname or ""
    host = re.sub(r"^www\.", "", host)
    return host if "." in host else ""


def clean_name(name):
    """Customer name from messy page text, or None if it is not a company name (stats, video captions ...)."""
    name = (name or "").strip()
    m = re.search(r"Common Room x ([^\"]+)", name)
    if m:
        name = m.group(1).strip()
    name = re.sub(r"\s*(logo|case study)\s*$", "", name, flags=re.I).strip()
    if not (1 < len(name) <= 40) or re.search(r"\d|%|(more|faster|booked|pipeline|meetings|title card)", name, re.I):
        return None
    return name


def _ignored(host):
    return any(host == h or host.endswith("." + h) for h in IGNORE_HOSTS)


def customers_from_page(html, page_url):
    """Customer names from one Common Room page: logo alt text and case-study links.
    Returns [{"name", "case_study_url", "evidence"}]. Pure function: no network."""
    soup = BeautifulSoup(html, "lxml")
    found = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if re.search(r"/(customers|case-studies?)/[\w-]+/?$", href):
            img = a.find("img")
            name = (img.get("alt") if img else None) or a.get_text(" ", strip=True)
            name = clean_name(name)
            if name:
                url = href if href.startswith("http") else page_url.rstrip("/").rsplit("/", 1)[0] + "/" + href.lstrip("/")
                found.setdefault(name.lower(), {"name": name, "case_study_url": url,
                                                "evidence": f"linked from {page_url} as '{name}'"})
    for img in soup.find_all("img", alt=True):  # logo walls with no link
        name = clean_name(img["alt"])
        if name and name.lower() not in found and "common room" not in name.lower():
            found[name.lower()] = {"name": name, "case_study_url": None, "evidence": f"logo on {page_url} (alt text '{img['alt']}')"}
    return list(found.values())


def domain_from_case_study(html, name):
    """The customer's own site, read from a case study page: the outbound link whose host looks like the name."""
    soup = BeautifulSoup(html, "lxml")
    slug = re.sub(r"[^a-z0-9]", "", name.lower())
    for a in soup.find_all("a", href=True):
        host = normalize_domain(a["href"]) if a["href"].startswith("http") else ""
        if host and not _ignored(host) and slug and slug[:6] in re.sub(r"[^a-z0-9]", "", host):
            return host  # the host contains the company name: confident
    return None  # a random outbound link is NOT good enough: leave blank for a human


def sitemap_urls(fetch_text=None, url=SITEMAP, depth=0):
    """Every page address listed in a sitemap (following sitemap indexes two levels deep). Same polite fetching as the pages."""
    fetch_text = fetch_text or own_scraper.fetch_text
    out = []
    for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", fetch_text(url)):
        if loc.endswith(".xml") and depth < 2:
            out += sitemap_urls(fetch_text, loc, depth + 1)
        else:
            out.append(loc)
    return out


def case_study_urls(urls):
    return [u for u in urls if re.search(r"commonroom\.io/(customers|case-studies?)/[^/]+/?$", u)]


def name_from_slug(url):
    """A first guess at the company from a case-study address: 'how-dbt-labs-uses-common-room-...' -> 'Dbt Labs', 'zapier-unified-...' -> 'Zapier'.
    It is only a guess: the row is flagged for a person to confirm when no website can be read from the page."""
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    m = re.match(r"how-(.+?)-(?:uses|used|scales|grew|grows|built|turned)-", slug)
    words = (m.group(1) if m else slug.split("-")[0]).split("-")
    return " ".join(w.capitalize() for w in words)


def stem(name):
    """The company name without punctuation, '.io'/'.ai'-style endings and 'Labs'/'Inc', for spotting the same company twice."""
    n = re.sub(r"\.(io|ai|com|dev|co)\b", "", (name or "").split("/")[0].lower())
    return re.sub(r"\b(labs|inc|hq|technologies)\b", "", re.sub(r"[^a-z0-9 ]", "", n)).replace(" ", "")


def discover(fetch=None, fetch_text=None, deep=False):
    """Scrape Common Room's public customer pages. `fetch(url)` -> own_scraper.fetch_doc-like dict (tests replace it).
    deep=True also reads the sitemap: every case study it lists, and the logo walls on the home and pricing pages."""
    fetch = fetch or own_scraper.fetch_doc
    rows, seen = _discover_start_pages(fetch)
    if deep:
        rows += _discover_deep(fetch, fetch_text, seen, rows)
    today = date.today().isoformat()
    for r in rows:
        r.setdefault("last_scraped", today)
    return rows


def _discover_deep(fetch, fetch_text, seen, rows):
    new = []
    try:
        urls = sitemap_urls(fetch_text)
    except Exception as exc:
        print(f"  could not read the sitemap: {exc}")
        return new
    known_urls = {r["source_url"] for r in rows}
    for u in case_study_urls(urls):
        name = name_from_slug(u)
        if u in known_urls or stem(name) in seen:
            continue
        try:
            html = fetch(u)["raw_html"]
        except Exception:
            continue
        seen.add(stem(name))
        domain = domain_from_case_study(html, name) or ""
        new.append({"name": name, "domain": domain, "status": "verified_public" if domain else "needs_domain",
                    "how_identified": "Case study on Common Room's public site (name read from the page address: confirm it)",
                    "source_url": u, "evidence": f"case study page {u}"})
    for u in LOGO_PAGES:  # product pages are not read: their logos are integrations and partners, not customers
        try:
            html = fetch(u)["raw_html"]
        except Exception:
            continue
        for img in BeautifulSoup(html, "lxml").find_all("img", alt=True):
            alt = img["alt"].strip()
            name = clean_name(alt) if re.search(r"\blogo\s*$", alt, re.I) else None
            if name and stem(name) not in seen and "common room" not in name.lower():
                seen.add(stem(name))
                new.append({"name": name, "domain": "", "status": "needs_domain",
                            "how_identified": "Logo on a Common Room page (the vendor's own claim of a customer)",
                            "source_url": u, "evidence": f"logo on {u} (alt text '{alt}')"})
    return new


def _discover_start_pages(fetch):
    rows, seen = [], set()
    for start in START_PAGES:
        try:
            doc = fetch(start)
        except Exception as exc:
            print(f"  could not read {start}: {exc}")
            continue
        for c in customers_from_page(doc["raw_html"], start):
            if stem(c["name"]) in seen:
                continue
            seen.add(stem(c["name"]))
            domain = ""
            if c["case_study_url"]:
                try:
                    domain = domain_from_case_study(fetch(c["case_study_url"])["raw_html"], c["name"]) or ""
                except Exception:
                    pass
            rows.append({"name": c["name"], "domain": domain, "status": "verified_public" if domain else "needs_domain",
                         "how_identified": "Named as a customer on Common Room's public site",
                         "source_url": c["case_study_url"] or start, "evidence": c["evidence"]})
    return rows, seen


USER_FIELDS = ["name", "title", "company", "domain", "quote", "source_url", "status"]
CTA = re.compile(r"^(read full story|watch.*|read more|learn more)$", re.I)
STAT = re.compile(r"^\d[\d.,]*\s*(x|%)?\+?$")


def users_from_page(html, page_url):
    """Named people quoted on Common Room's customers page (they are Common Room users).
    Each testimonial card is a link holding: [stat], quote, person name, job title, [call to action].
    Returns [{"name", "title", "company_hint", "quote", "source_url"}]. Pure function: no network."""
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for col in soup.select("[class*=masonryGridColumn]"):
        for card in col.find_all(recursive=False):
            parts = [p for p in card.get_text("|", strip=True).split("|") if p and not CTA.match(p)]
            q = next((i for i, p in enumerate(parts) if p[:1] in "\"“‘'" and len(p) > 30), None)
            if q is None or len(parts) < q + 3:  # need quote + name + title
                continue
            name, title = parts[q + 1], parts[q + 2]
            if STAT.match(name) or len(name.split()) > 4 or name.lower() in seen:
                continue
            seen.add(name.lower())
            href = card.get("href") or ""
            alt = next((i.get("alt") for i in card.find_all("img") if i.get("alt")), "")
            out.append({"name": name, "title": title, "quote": parts[q][:400],
                        "company_hint": (href.strip("/").split("/")[-1] if "/customers/" in href else "") or re.sub(r"\s*logo\s*$", "", alt, flags=re.I),
                        "source_url": (href if href.startswith("http") else "https://www.commonroom.io" + href) if href else page_url})
    return out


def match_company(hint, accounts):
    """Map a case-study slug or logo name ('semgrep-warm-outbound...') to an account. Returns the account or None."""
    slug = re.sub(r"[^a-z0-9]", "", (hint or "").lower())
    if len(slug) < 3:
        return None
    best = None
    for a in accounts:
        key = re.sub(r"[^a-z0-9]", "", a["name"].split("/")[0].split()[0].lower())
        if len(key) >= 3 and key in slug and (best is None or len(key) > len(best[0])):  # longest name inside the slug wins
            best = (key, a)
    return best[1] if best else None


def discover_users(accounts, fetch=None):
    fetch = fetch or own_scraper.fetch_doc
    url = START_PAGES[0]
    rows = []
    for u in users_from_page(fetch(url)["raw_html"], url):
        a = match_company(u["company_hint"], accounts)
        rows.append({"name": u["name"], "title": u["title"], "company": a["name"] if a else u["company_hint"],
                     "domain": a["domain"] if a else "", "quote": u["quote"], "source_url": u["source_url"],
                     "status": "matched" if a and a["domain"] else "needs_company"})
    return rows


def save_users(rows):
    path = io.DATA_DIR / "common_room_users.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=USER_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def load_users():
    path = io.DATA_DIR / "common_room_users.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


TLDS = ["com", "io", "ai", "dev", "co", "so", "app"]


def candidate_domains(name):
    """Plausible websites for a company name, e.g. 'Otter AI' -> otterai.com, otterai.io ..."""
    slug = re.sub(r"[^a-z0-9]", "", name.split("/")[0].lower())
    return [f"{slug}.{t}" for t in TLDS] if slug else []


def resolve_domain(name, fetch=None):
    """Find a company's website by fetching candidates and checking the page text mentions the name.
    Returns a domain or None. This is a CHECKED GUESS (e.g. circle.com is a different 'Circle'),
    so callers must mark it for human review, never as verified."""
    fetch = fetch or own_scraper.fetch_doc
    first = re.sub(r"[^a-z0-9 ]", "", name.split("/")[0].lower()).strip()
    for cand in candidate_domains(name):
        try:
            text = fetch(f"https://{cand}")["markdown"][:3000].lower()
        except Exception:
            continue
        if first and first in text:
            return cand
    return None


def resolve_missing(rows, fetch=None):
    """Fill empty domains where a candidate site checks out. Returns how many were resolved."""
    n = 0
    for r in rows:
        if r["domain"] or r["status"] != "needs_domain":
            continue
        d = resolve_domain(r["name"], fetch)
        if d:
            r["domain"], r["status"] = d, "domain_unconfirmed"
            r["how_identified"] += " | website found by name check, CONFIRM it is the right company"
            n += 1
    return n


def read_seed(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            domain = normalize_domain(r.get("domain"))
            rows.append({"name": (r.get("name") or domain).strip(), "domain": domain,
                         "status": "unverified" if domain else "needs_domain",
                         "how_identified": (r.get("how_identified") or "manual seed").strip(),
                         "source_url": (r.get("source_url") or "").strip(), "evidence": (r.get("evidence") or "").strip()})
    return rows


def merge(existing, new):
    """Keep one row per domain (or per name when the domain is unknown). Verified beats unverified. A name-only row is dropped when a row
    with a website already stands for the same company. The date a company was first seen is kept; the last-scraped date moves forward."""
    rank = {"verified_public": 0, "domain_unconfirmed": 1, "unverified": 2, "needs_domain": 3}
    out = {}
    for r in existing + new:
        key = r["domain"] or "name:" + stem(r["name"])
        cur = out.get(key)
        if cur is None:
            out[key] = r
            continue
        keep = dict(r if rank.get(r["status"], 3) < rank.get(cur["status"], 3) else cur)
        first = min([x for x in (cur.get("first_seen"), r.get("first_seen")) if x] or [""])
        last = max([x for x in (cur.get("last_scraped"), r.get("last_scraped")) if x] or [""])
        if first:
            keep["first_seen"] = first
        if last:
            keep["last_scraped"] = last
        out[key] = keep
    stems = {stem(r["name"]) for r in out.values() if r["domain"]}
    return [r for r in out.values() if r["domain"] or stem(r["name"]) not in stems]


def load_accounts():
    path = io.DATA_DIR / "accounts.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save_accounts(rows):
    path = io.DATA_DIR / "accounts.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the Common Room customer account list.")
    p.add_argument("--seed", help="CSV of accounts you found by hand")
    p.add_argument("--no-scrape", action="store_true", help="only merge --seed, skip commonroom.io")
    p.add_argument("--users", action="store_true", help="extract the named people quoted on Common Room's customers page")
    p.add_argument("--deep", action="store_true", help="also read the sitemap (every case study) and the logo walls on the home and pricing pages")
    p.add_argument("--sync-db", action="store_true", help="push the accounts into the secondary-research tables (Neon if DATABASE_URL is set)")
    p.add_argument("--resolve", action="store_true", help="try to find websites for rows with no domain (flagged for review)")
    args = p.parse_args(argv)
    if args.users:
        users = discover_users(load_accounts())
        print(f"{len(users)} named Common Room users saved to {save_users(users)} "
              f"({sum(1 for u in users if u['status'] == 'matched')} matched to an account with a website)")
        return
    new = [] if args.no_scrape else discover(deep=args.deep)
    today = date.today().isoformat()
    for r in new:
        r.setdefault("first_seen", today)
        r.setdefault("last_scraped", today)
    if args.seed:
        new += read_seed(args.seed)
    rows = merge(load_accounts(), new)
    if args.resolve:
        print(f"resolved {resolve_missing(rows)} domains (status domain_unconfirmed: please review)")
    path = save_accounts(rows)
    if args.sync_db:
        import db
        import intel
        with db.connect() as conn:
            print("research tables:", intel.sync_accounts(conn, rows, today))
    by = {}
    for r in rows:
        by[r["status"]] = by.get(r["status"], 0) + 1
    print(f"{len(rows)} accounts saved to {path}: {by}")
    if by.get("needs_domain"):
        print("Rows marked needs_domain have no website yet: fill the `domain` column by hand, then run the pipeline.")


if __name__ == "__main__":
    main()
