"""Build full outreach kits (evidence, one-page view, narrated video) for accounts listed in CONFIG.

    python make_kits.py collect      # public GitHub, PyPI, npm and Docker Hub figures -> files/outreach/evidence.json
    python make_kits.py build        # after filling NAMES from that file: one-page view, video, studio/outreach.json
Needs `gh` (signed in), Microsoft Edge and Windows (voice and MP4 encoding). Package ownership in CONFIG was checked by hand:
for example the PyPI package "tailscale" is a third party's and is deliberately not used.
"""
import json
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import requests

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
# Company names to show, picked by a person from what `collect` found on public fork profiles.
NAMES = {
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
    out = {}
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


def one_pager(c, e, f):
    g = e["github"]
    logo = (ROOT / "static" / "reodev-logo.svg").read_text(encoding="utf-8").replace('width="191" height="81"', 'width="120" height="51" role="img" aria-label="Reo.Dev"')
    rows = "".join(f'<tr><td>{a}</td><td class="n"><a href="{u}">{b}</a></td></tr>' for a, b, u in f["rows"])
    tags = "".join(f"<span>{x}</span>" for x in f["names"])
    who = (f'<h2>Who forked {c["repo"]}</h2><p>Of the {g["sample"]} newest forks (since {f["since"]}), {g["named"]} have a company on the profile or are owned by an organisation. Some of those named:</p>'
           f'<p class="tags">{tags}</p><p class="m">Taken from what each account wrote on its public GitHub profile. Not verified, and a fork does not mean the company is evaluating or buying.</p>') if f["names"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{c['name']} developer activity: one-page view</title>
<meta name="claude:search" content="A one-page view of {c['name']}'s public developer activity with a source link for every figure.">
<style>body{{margin:0;background:#f7f5ee;color:#10212b;font:16px/1.5 system-ui,Segoe UI,sans-serif}}main{{max-width:820px;margin:0 auto;padding:32px 18px 48px}}h1{{font-size:30px;line-height:1.2;margin:10px 0 8px}}h2{{font-size:18px;margin:28px 0 8px}}
.eb{{color:#007670;font-weight:700;font-size:13px;letter-spacing:.06em;text-transform:uppercase}}.m{{color:#5b6b75;font-size:14px}}.k{{background:#fff;border:1px solid #e4e0d3;border-radius:14px;padding:14px}}.k b{{display:block;font-size:30px;color:#007670}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e4e0d3;font-size:15px}}td{{padding:9px 12px;border-bottom:1px solid #e4e0d3}}td.n{{text-align:right;white-space:nowrap}}a{{color:#007670}}
.tags span{{display:inline-block;background:#fff;border:1px solid #e4e0d3;border-radius:999px;padding:4px 12px;margin:0 6px 8px 0;font-size:14px}}</style></head><body><main>
{logo}
<div class="eb">Prepared for {c['name']} · public data only · {f['day']}</div>
<h1>{f['hook']} Who is behind them?</h1>
<p class="m">Every number below links to where it comes from, so you can check it.</p>
<div class="k"><b>{f['big'][0]}</b>{f['big'][1]}</div>
<h2>The figures</h2><table>{rows}</table>
<p class="m">Downloads and pulls include automated builds and repeat installs, so they are not a count of people or companies.</p>
{who}
<h2>What this view leaves out</h2>
<p>It covers public activity only. Docs visits, sign-ups and product use are yours, and matching them to people and companies is what we would show on a sample of your own data.</p>
<p><b>Worth a look?</b> Reply to the message this came with.</p>
<p class="m">Prepared by Reo.Dev from public data. Not produced or endorsed by {c['name']}.</p>
</main></body></html>"""


def shot(url, png):
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080", "--virtual-time-budget=15000", f"--screenshot={png}", url], check=True, capture_output=True, timeout=120)


def video(key, c, e, f, work):
    """Five narrated scenes -> mp4. Screens 1, 3, 4, 5 are drawn; screen 2 is a live screenshot of the repository."""
    g = e["github"]
    css = ("<meta charset='utf-8'><style>body{margin:0;width:1920px;height:1080px;background:#00303B;color:#fff;font:44px/1.35 'Segoe UI',sans-serif;display:flex;flex-direction:column;justify-content:center;padding:0 160px;box-sizing:border-box;overflow:hidden}"
           "h1{font-size:88px;line-height:1.14;margin:0 0 34px}.e{color:#FF9A62;font-size:36px;font-weight:700;letter-spacing:3px;text-transform:uppercase;margin-bottom:28px}.m{color:#A8C7C9;font-size:34px}"
           ".g{display:flex;gap:36px;margin:20px 0 40px}.k{background:#fff;color:#10212b;border-radius:28px;padding:40px;flex:1;font-size:32px}.k b{display:block;font-size:88px;color:#007670;line-height:1.1}"
           ".t span{display:inline-block;border:3px solid #3FA39B;border-radius:99px;padding:12px 34px;margin:0 18px 22px 0}</style>"
           f"<img src='{(ROOT / 'static' / 'reodev-logo-white.svg').as_uri()}' style='position:absolute;top:64px;left:160px;height:84px'>")
    tiles = [(short(n), f"{pkg} ({eco})") for eco, pkg, n, _ in e["packages"]]
    if c.get("docker"):
        tiles.append((short(e["docker"]), "Docker Hub pulls, all time"))
    tiles += [(short(g["stars"]), "GitHub stars"), (short(g["forks"]), "forks")][: max(0, 3 - len(tiles))]
    boxes = "".join(f"<div class='k'><b>{a}</b>{b}</div>" for a, b in tiles[:3])
    tags = "".join(f"<span>{x}</span>" for x in f["names"][:6])
    scenes = [
        (f"<div class='e'>For {c['name']} · public data only</div><h1>{f['hook']}</h1><div class='m'>How many of them are pipeline?</div>",
         f["said"] + " How many of those are pipeline?"),
        (None, f"Your {c['repo'].split('/')[1].replace('-', ' ')} repository has {spoken(g['stars'])} stars and {spoken(g['forks'])} forks."),
        (f"<div class='e'>Public developer activity</div><div class='g'>{boxes}</div><div class='m'>Sources on the one-page view, read {f['day']}. Downloads include automated builds.</div>",
         "Developers reach for your code every week, long before anyone fills in a form."),
        (f"<div class='e'>Newest {g['sample']} forks of {c['repo']}</div><h1 style='font-size:70px'>{g['named']} have a company or<br>organisation on their profile.</h1><div class='t'>{tags}</div><div class='m'>As written on public GitHub profiles. Not verified. A fork is not a buying signal on its own.</div>",
         f"Of your newest {g['sample']} forks, {g['named']} have a company or an organisation on their profile."),
        ("<h1>See who is behind it,<br>on a sample of your own data.</h1><div>15 days, free, beside Common Room. You keep the scorecard.</div><p style='color:#FF9A62'>Worth a look?</p>",
         "Reo dot dev shows you who is behind it, on a sample of your own data. Fifteen days free, next to Common Room. Worth a look?"),
    ]
    work.mkdir(parents=True, exist_ok=True)
    for i, (body, _) in enumerate(scenes, 1):
        if body is None:
            shot(f["url"], work / f"s{i}.png")
        else:
            (work / f"c{i}.html").write_text(css + body, encoding="utf-8")
            shot((work / f"c{i}.html").as_uri(), work / f"s{i}.png")
    (work / "lines.json").write_text(json.dumps([s for _, s in scenes]), encoding="utf-8")
    mp4 = STATIC / f"{key}-demo.mp4"
    mp4.unlink(missing_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "make_video.ps1"), "-Src", str(work), "-Out", str(mp4)], check=True, timeout=600)
    assert mp4.stat().st_size < 4_400_000, f"{mp4.name} is too large for the host to serve"
    shutil.copy(mp4, OUT / mp4.name)


def build():
    saved = json.loads((OUT / "evidence.json").read_text(encoding="utf-8"))
    d = date.fromisoformat(saved["read_on"])
    day = f"{d.day} {d:%B %Y}"
    kits = json.loads((ROOT / "studio" / "outreach.json").read_text(encoding="utf-8"))
    STATIC.mkdir(parents=True, exist_ok=True)
    for dom, c in CONFIG.items():
        e, key = saved["accounts"][dom], dom.split(".")[0]
        f = facts(dom, c, e, NAMES.get(dom, []), day)
        (STATIC / f"{key}.html").write_text(one_pager(c, e, f), encoding="utf-8")
        video(key, c, e, f, ROOT / "data" / "kits" / key)
        kits[dom] = {**kits.get(dom, {}), "read_on": day, "subject": f["subject"], "opening": f["opening"], "page": f"outreach/{key}.html", "video": f"outreach/{key}-demo.mp4", "evidence": f["rows"]}
        kits[dom].setdefault("link", "")
        (ROOT / "studio" / "outreach.json").write_text(json.dumps(kits, ensure_ascii=False, indent=1), encoding="utf-8")
        print("built", c["name"], (STATIC / f"{key}-demo.mp4").stat().st_size)


if __name__ == "__main__":
    {"collect": collect, "build": build}[sys.argv[1]]()
