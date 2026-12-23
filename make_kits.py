"""Build full outreach kits (evidence, one-page view, narrated video) for accounts listed in CONFIG.

    python make_kits.py collect      # public GitHub, PyPI, npm and Docker Hub figures -> files/outreach/evidence.json
    python make_kits.py build        # after filling NAMES from that file: one-page view, video, studio/outreach.json
Needs `gh` (signed in), Microsoft Edge and Windows (voice and MP4 encoding). Package ownership in CONFIG was checked by hand:
for example the PyPI package "tailscale" is a third party's and is deliberately not used.
"""
import base64
import json
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import requests
from jinja2 import Template

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "files" / "outreach"
STATIC = ROOT / "studio" / "static" / "outreach"
EDGE = r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
CONFIG = {
    "supabase.com": {"name": "Supabase", "repo": "supabase/supabase", "what": "open-source Postgres development platform", "pypi": ["supabase"], "npm": ["@supabase/supabase-js"]},
    "exa.ai": {"name": "Exa", "repo": "exa-labs/exa-mcp-server", "what": "search API for AI", "pypi": ["exa-py"], "npm": ["exa-js"]},
    "fireworks.ai": {"name": "Fireworks AI", "repo": "fw-ai-external/cookbook", "what": "inference platform for generative AI", "pypi": ["fireworks-ai"], "npm": []},
    "crusoe.ai": {"name": "Crusoe", "repo": "crusoecloud/fastokens", "what": "AI cloud", "pypi": ["fastokens"], "npm": []},
    "tailscale.com": {"name": "Tailscale", "repo": "tailscale/tailscale", "what": "WireGuard-based private networking", "pypi": [], "npm": [], "docker": "tailscale/tailscale"},
}
# Built before this script, with its own video and message wording: only its one-page view is generated here.
EARLIER = {"livekit.io": {"name": "LiveKit", "repo": "livekit/agents", "what": "real-time voice, video and AI agents platform", "pypi": [], "npm": []}}
# Company names to show, picked by a person from what `collect` found on public fork profiles.
NAMES = {
    "livekit.io": ["Mistral", "Dassault Systèmes", "Trelis Research", "Curiosity", "Narya.ai", "OmniDim"],
    "supabase.com": ["Bolster", "Nipa Cloud", "Halcyon Systems", "Alder Labs", "Nebula Labs", "Universität Trier"],
    "exa.ai": ["Microsoft", "SLB", "Iron Mountain", "Dream11", "Relias", "University of Edinburgh"],
    "fireworks.ai": ["Amazon", "NVIDIA", "Glean", "Harness", "Langfuse", "Portkey AI"],
    "crusoe.ai": ["Google", "Spotify", "Ant Group", "Deep Infra", "UNSW", "Gray Swan"],
    "tailscale.com": ["Google", "Spotify", "Bayer", "DigitalOcean", "Cogna Educação", "Able Machines"],
}


def get(url):
    for wait in (0, 5, 20):
        time.sleep(wait)
        r = requests.get(url, timeout=30)
        if r.status_code != 429:
            break
    r.raise_for_status()
    return r.json()


def github(repo):
    o, n = repo.split("/")
    q = ('{repository(owner:"%s",name:"%s"){stargazerCount forkCount issues(states:OPEN){totalCount} forks(first:100,orderBy:{field:CREATED_AT,direction:DESC})'
         '{nodes{createdAt owner{__typename ... on User{company} ... on Organization{name}}}}}}') % (o, n)
    r = subprocess.run(["gh", "api", "graphql", "-f", "query=" + q], capture_output=True, text=True, encoding="utf-8", check=True)
    d = json.loads(r.stdout)["data"]["repository"]
    nodes = d["forks"]["nodes"]
    cos = []
    for x in nodes:
        w = x["owner"]
        c = (w.get("name") if w["__typename"] == "Organization" else w.get("company")) or ""
        if c.strip("@ "):
            cos.append(c.strip().lstrip("@"))
        elif w["__typename"] == "Organization":
            cos.append("(organisation)")
    return {"stars": d["stargazerCount"], "forks": d["forkCount"], "issues": d["issues"]["totalCount"], "sample": len(nodes), "named": len(cos),
            "since": nodes[-1]["createdAt"][:10], "until": nodes[0]["createdAt"][:10], "companies": sorted(set(cos))}


def collect():
    saved = OUT / "evidence.json"
    out = json.loads(saved.read_text(encoding="utf-8"))["accounts"] if saved.exists() else {}   # keeps accounts this run does not collect
    for dom, c in CONFIG.items():
        e = {"github": github(c["repo"]), "packages": []}
        for p in c["pypi"]:
            e["packages"].append(["PyPI", p, get(f"https://pypistats.org/api/packages/{p}/recent")["data"]["last_week"], f"https://pypistats.org/packages/{p}"])
        for p in c["npm"]:
            e["packages"].append(["npm", p, get(f"https://api.npmjs.org/downloads/point/last-week/{p}")["downloads"], f"https://www.npmjs.com/package/{p}"])
        if c.get("docker"):
            e["docker"] = get(f"https://hub.docker.com/v2/repositories/{c['docker']}/")["pull_count"]
        out[dom] = e
        print(dom, {k: v for k, v in e["github"].items() if k != "companies"}, e["packages"], e.get("docker"))
        print("   ", " | ".join(e["github"]["companies"]))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "evidence.json").write_text(json.dumps({"read_on": date.today().isoformat(), "accounts": out}, ensure_ascii=False, indent=1), encoding="utf-8")


def short(n):
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{round(n / 1e3)}K" if n >= 1e4 else f"{n:,}"


def spoken(n):
    return f"{n / 1e6:.1f} million" if n >= 1e6 else f"{round(n / 1e3)} thousand" if n >= 1e4 else f"{n:,}"


def facts(dom, c, e, names, day):
    """The numbers for one account, in the words each output needs. Every figure comes from `e`."""
    g = e["github"]
    if c.get("docker"):
        big = (short(e["docker"]), f"all-time pulls of the {c['docker']} image on Docker Hub")
        hook = f"{c['name']}’s Docker image has been pulled about {short(e['docker'])} times."
        said = f"Your {c['name']} Docker image has been pulled {spoken(e['docker'])} times."
        subject = f"{c['name']}’s {short(e['docker'])} Docker pulls: how many are pipeline?"
        opening = f"{c['name']}’s {c['what']} image has been pulled about {short(e['docker'])} times from Docker Hub."
    else:
        eco, pkg, n, _ = e["packages"][0]
        lang = "Python" if eco == "PyPI" else "npm"
        big = (short(n), f"downloads of the {pkg} {lang} package, last week")
        hook = f"{short(n)} downloads of the {pkg} {lang} package last week."
        said = f"Your {pkg} {lang} package was downloaded {spoken(n)} times last week."
        subject = f"{c['name']}’s {short(n)} weekly downloads: how many are pipeline?"
        opening = f"{c['name']}’s {pkg} package is pulling about {short(n)} {lang} downloads a week."
    rows = [[f"{pkg}, {eco} downloads last week", f"{n:,}", url] for eco, pkg, n, url in e["packages"]]
    if c.get("docker"):
        rows.append([f"{c['docker']}, all-time Docker Hub pulls", f"{e['docker']:,}", f"https://hub.docker.com/r/{c['docker']}"])
    url = f"https://github.com/{c['repo']}"
    rows += [[f"{c['repo']} stars and forks", f"{g['stars']:,} and {g['forks']:,}", url],
             [f"Newest {g['sample']} forks with a company on the profile or owned by an organisation", str(g["named"]), url + "/forks"]]
    return {"big": big, "hook": hook, "said": said, "subject": subject, "opening": opening, "rows": rows, "since": f"{date.fromisoformat(g['since']):%d %B %Y}".lstrip("0"), "url": url, "names": names, "day": day}


def model(key, c, e, f):
    """What the sheet and the video both draw, so they cannot disagree."""
    g = e["github"]
    logo = (ROOT / "static" / "reodev-logo.svg").read_text(encoding="utf-8").replace('width="191" height="81"', 'role="img" aria-label="Reo.Dev"')
    items = [(pkg, f"{pkg} ({eco}), last week", n, url, f"{lang} downloads last week") for eco, pkg, n, url in e["packages"] for lang in [("Python" if eco == "PyPI" else "npm")]]
    if c.get("docker"):
        items.append((c["docker"], f"{c['docker']}, all-time pulls", e["docker"], f"https://hub.docker.com/r/{c['docker']}", "Docker Hub pulls, all time"))
    items.sort(key=lambda x: -x[2])
    bars = [{"short": sh, "value": short(n), "width": 100 * n / items[0][2], "url": url, "tile": tile} for sh, _, n, url, tile in items]
    rows = [{"label": label, "value": f"{n:,}", "url": url} for _, label, n, url, _ in items][:2]
    shot = base64.b64encode((ROOT / "data" / "kits" / key / "repo.png").read_bytes()).decode()
    return dict(name=c["name"], day=f["day"], logo=logo, noun="Docker pulls" if c.get("docker") else "downloads", bars=bars, rows=rows, g=g,
                pct=round(100 * g["named"] / g["sample"]), repo=c["repo"], short_repo=c["repo"].split("/")[1], repo_url=f["url"], names=f["names"], since=f["since"], shot="data:image/png;base64," + shot)


def render(template, **values):
    return Template((ROOT / template).read_text(encoding="utf-8"), autoescape=True).render(**values)


def one_pager(key, c, e, f):
    """onepager_template.html filled from the evidence: a single sales sheet (816 x 1056) that also prints to PDF."""
    return render("onepager_template.html", big=f["hook"], rest="", **model(key, c, e, f))


def shot(url, png):
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080", "--virtual-time-budget=15000", f"--screenshot={png}", url], check=True, capture_output=True, timeout=120)


def video(key, c, e, f, work):
    """Six narrated scenes in the style of the sheet (video_template.html) -> mp4."""
    g = e["github"]
    work.mkdir(parents=True, exist_ok=True)
    if not (work / "repo.png").exists():
        shot(f["url"], work / "repo.png")
    lines = [
        f["said"] + " Who is behind them?",
        f"Your {c['repo'].split('/')[1].replace('-', ' ')} repository has {spoken(g['stars'])} stars and {spoken(g['forks'])} forks.",
        "Developers reach for your code every week, long before anyone fills in a form.",
        f"Of your newest {g['sample']} forks, {g['named']} have a company or an organisation on their profile.",
        "Public pages stop there. Reo dot dev matches that activity to companies, on your own data.",
        "Run it free for fifteen days, next to what you use today, and keep the scorecard. Worth a look?",
    ]
    values = model(key, c, e, f)
    for i in range(1, len(lines) + 1):
        (work / f"c{i}.html").write_text(render("video_template.html", scene=i, hook=f["hook"], **values), encoding="utf-8")
        shot((work / f"c{i}.html").as_uri(), work / f"s{i}.png")
    (work / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
    mp4 = STATIC / f"{key}-demo.mp4"
    mp4.unlink(missing_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "make_video.ps1"), "-Src", str(work), "-Out", str(mp4)], check=True, timeout=600)
    assert mp4.stat().st_size < 4_400_000, f"{mp4.name} is too large for the host to serve"
    shutil.copy(mp4, OUT / mp4.name)


def videos():
    """Every video again from the figures already collected."""
    saved = json.loads((OUT / "evidence.json").read_text(encoding="utf-8"))
    d = date.fromisoformat(saved["read_on"])
    for dom, c in {**CONFIG, **EARLIER}.items():
        e, key = saved["accounts"][dom], dom.split(".")[0]
        video(key, c, e, facts(dom, c, e, NAMES.get(dom, []), f"{d.day} {d:%B %Y}"), ROOT / "data" / "kits" / key)
        print("video", c["name"], (STATIC / f"{key}-demo.mp4").stat().st_size)


def pages():
    """The one-page views and their PDFs, from the figures already collected: no new numbers, no new video."""
    saved = json.loads((OUT / "evidence.json").read_text(encoding="utf-8"))
    d = date.fromisoformat(saved["read_on"])
    kits = json.loads((ROOT / "studio" / "outreach.json").read_text(encoding="utf-8"))
    for dom, c in {**CONFIG, **EARLIER}.items():
        e, key = saved["accounts"][dom], dom.split(".")[0]
        page = STATIC / f"{key}.html"
        page.write_text(one_pager(key, c, e, facts(dom, c, e, NAMES.get(dom, []), f"{d.day} {d:%B %Y}")), encoding="utf-8")
        shot_pdf(page, STATIC / f"{key}.pdf")
        kits[dom]["pdf"] = f"outreach/{key}.pdf"
        print("page", c["name"])
    (ROOT / "studio" / "outreach.json").write_text(json.dumps(kits, ensure_ascii=False, indent=1), encoding="utf-8")


def shot_pdf(page, pdf):
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=20000", f"--print-to-pdf={pdf}", page.as_uri()], check=True, capture_output=True, timeout=120)


def build():
    saved = json.loads((OUT / "evidence.json").read_text(encoding="utf-8"))
    d = date.fromisoformat(saved["read_on"])
    day = f"{d.day} {d:%B %Y}"
    kits = json.loads((ROOT / "studio" / "outreach.json").read_text(encoding="utf-8"))
    STATIC.mkdir(parents=True, exist_ok=True)
    for dom, c in CONFIG.items():
        e, key = saved["accounts"][dom], dom.split(".")[0]
        f = facts(dom, c, e, NAMES.get(dom, []), day)
        video(key, c, e, f, ROOT / "data" / "kits" / key)
        kits[dom] = {**kits.get(dom, {}), "read_on": day, "subject": f["subject"], "opening": f["opening"], "page": f"outreach/{key}.html", "video": f"outreach/{key}-demo.mp4", "evidence": f["rows"]}
        kits[dom].setdefault("link", "")
        (ROOT / "studio" / "outreach.json").write_text(json.dumps(kits, ensure_ascii=False, indent=1), encoding="utf-8")
        print("built", c["name"], (STATIC / f"{key}-demo.mp4").stat().st_size)
    pages()


if __name__ == "__main__":
    {"collect": collect, "build": build, "pages": pages, "videos": videos}[sys.argv[1]]()
