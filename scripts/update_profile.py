"""Rebuilds the images in assets/, docs/data.json and the automatic parts of README.md.

You normally don't need to edit this file. Change profile.json instead.
It uses only Python's standard library, so there is nothing to install.

  python scripts/update_profile.py                 fetch live data (needs GITHUB_TOKEN)
  python scripts/update_profile.py --data x.json   use saved data, for offline testing
"""
import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
import textwrap
import urllib.request
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SANS = "'Segoe UI',Ubuntu,'Helvetica Neue',Helvetica,Arial,sans-serif"
MONO = "'Cascadia Code',Consolas,Menlo,'DejaVu Sans Mono',monospace"

THEMES = {
    "dark": dict(
        panel="#0e1322", edge="#2c3450", rim="#ffffff", sheen=".13", glow=".34", shade=".35",
        ink="#f3f5ff", soft="#b4bdd6", link="#8fe3f5",
        a="#22d3ee", b="#a78bfa", c="#f472b6", deep="#5b3fd1",
        cells=["#242c44", "#1b7f95", "#12a3bf", "#22d3ee", "#a5f3fc"],
        chart=["#338ced", "#e76624", "#00a888", "#d28e05"], other="#7d8797",
    ),
    "light": dict(
        panel="#f4f6ff", edge="#cfd6ec", rim="#ffffff", sheen=".75", glow=".26", shade=".12",
        ink="#141a2e", soft="#47516b", link="#0b6379",
        a="#38bdf8", b="#8b5cf6", c="#f472b6", deep="#4c1d95",
        cells=["#dde3f3", "#62c5da", "#2fb0ca", "#0e8aa5", "#0b5569"],
        chart=["#257de0", "#f47230", "#00b894", "#f2a600"], other="#8b94a5",
    ),
}


# ---------------------------------------------------------------- fetching

def request(url, body=None, token=None, limit=5_000_000):
    headers = {"User-Agent": "profile-readme-updater", "Accept": "application/json, */*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read(limit)


def graphql(query, login, token):
    raw = request("https://api.github.com/graphql",
                  {"query": query, "variables": {"login": login}}, token)
    out = json.loads(raw)
    if out.get("errors") or not (out.get("data") or {}).get("user"):
        raise RuntimeError(f"GitHub API error: {out.get('errors')}")
    return out["data"]["user"]


def fetch(login, today):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set. It is provided automatically by GitHub Actions.")
    user = graphql("""query($login:String!){user(login:$login){createdAt
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,
                   orderBy:{field:PUSHED_AT,direction:DESC}){totalCount nodes{
        name pushedAt stargazerCount
        languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}""",
                   login, token)
    years = range(int(user["createdAt"][:4]), today.year + 1)
    parts = "".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}" for y in years)
    cal = graphql("query($login:String!){user(login:$login){" + parts + "}}", login, token)
    days = {d["date"]: d["contributionCount"]
            for y in cal.values()
            for w in y["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    events = json.loads(request(
        f"https://api.github.com/users/{login}/events/public?per_page=100", token=token))
    return {
        "repo_count": user["repositories"]["totalCount"],
        "repos": [{"name": r["name"], "pushed": r["pushedAt"], "stars": r["stargazerCount"],
                   "languages": {e["node"]["name"]: e["size"] for e in r["languages"]["edges"]}}
                  for r in user["repositories"]["nodes"]],
        "days": days,
        "events": [{"type": e["type"], "repo": e["repo"]["name"], "date": e["created_at"],
                    "action": (e.get("payload") or {}).get("action", "")} for e in events],
    }


# ---------------------------------------------------------------- numbers

def summarise(data, cfg, today):
    days = {k: v for k, v in data["days"].items() if k <= today.isoformat()}
    count = lambda d: days.get(d.isoformat(), 0)
    one = dt.timedelta(days=1)

    cursor = today if count(today) else today - one   # today may simply not be over yet
    current = 0
    while count(cursor):
        current, cursor = current + 1, cursor - one

    longest = run = 0
    prev = None
    for key in sorted(k for k, v in days.items() if v):
        d = dt.date.fromisoformat(key)
        run = run + 1 if prev and d - prev == one else 1
        longest, prev = max(longest, run), d

    year_start = today - dt.timedelta(days=364)
    langs = {}
    for r in data["repos"]:
        if r["name"].lower() == cfg["username"].lower():
            continue          # skip this profile repository itself
        for name, size in r["languages"].items():
            langs[name] = langs.get(name, 0) + size
    total = sum(langs.values())
    shares = [(n, langs.pop(n, 0)) for n in cfg["chart_languages"][:4]]
    shares.append(("Other", sum(langs.values())))
    return {
        "year": sum(v for k, v in days.items() if k >= year_start.isoformat()),
        "all": sum(days.values()),
        "active": sum(1 for k, v in days.items() if v and k >= year_start.isoformat()),
        "repos": data["repo_count"],
        "stars": sum(r["stars"] for r in data["repos"]),
        "current": current, "longest": longest,
        "langs": [(n, s / total * 100) for n, s in shares] if total else [],
        "days": days,
    }


# ---------------------------------------------------------------- drawing

def svg(w, h, title, body, css=""):
    style = f"<style>{css}</style>" if css else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
            f'height="{h}" role="img"><title>{escape(title)}</title>{style}{body}</svg>\n')


def text(x, y, value, size, fill, extra="", font=SANS):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
            f'fill="{fill}" {extra}>{escape(str(value))}</text>')


def glass(w, h, t, r=24, behind=""):
    """A pane of glass: soft colour behind it, a frosted veil, a bright rim and a sheen."""
    blur = max(18, min(w, h) * .22)
    return (
        f'<defs><clipPath id="p"><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="{r}"/></clipPath>'
        f'<filter id="b" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="{blur:.0f}"/></filter>'
        f'<linearGradient id="r" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{t["rim"]}" stop-opacity=".95"/>'
        f'<stop offset=".35" stop-color="{t["rim"]}" stop-opacity=".18"/><stop offset=".7" stop-color="{t["rim"]}" stop-opacity=".12"/>'
        f'<stop offset="1" stop-color="{t["rim"]}" stop-opacity=".7"/></linearGradient>'
        f'<linearGradient id="s" x2="0" y2="1"><stop stop-color="#fff" stop-opacity="{t["sheen"]}"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
        f'<g clip-path="url(#p)"><rect width="{w}" height="{h}" fill="{t["panel"]}"/>'
        f'<g filter="url(#b)" opacity="{t["glow"]}"><circle cx="{w*.12:.0f}" cy="{h*.1:.0f}" r="{h*.45:.0f}" fill="{t["a"]}"/>'
        f'<circle cx="{w*.9:.0f}" cy="{h*.95:.0f}" r="{h*.5:.0f}" fill="{t["b"]}"/>'
        f'<circle cx="{w*.62:.0f}" cy="{-h*.1:.0f}" r="{h*.3:.0f}" fill="{t["c"]}"/></g>{behind}'
        f'<rect width="{w}" height="{min(h*.5, 60):.0f}" fill="url(#s)"/></g>'
        f'<rect x="1.5" y="1.5" width="{w-3}" height="{h-3}" rx="{r-.5}" fill="none" stroke="{t["edge"]}"/>'
        f'<rect x="1.5" y="1.5" width="{w-3}" height="{h-3}" rx="{r-.5}" fill="none" stroke="url(#r)" stroke-width="1.5"/>')


def draw_header(cfg, t):
    """Animation 1 of 3: 3D glass drops drifting behind the name."""
    drops = [(68, 58, 34, "a", 11), (738, 152, 42, "b", 14), (662, 40, 17, "c", 9), (112, 180, 22, "b", 12)]
    defs = body = ""
    for i, (x, y, r, k, secs) in enumerate(drops):
        defs += (f'<radialGradient id="d{i}" cx=".34" cy=".28" r=".85"><stop stop-color="#fff" stop-opacity=".95"/>'
                 f'<stop offset=".22" stop-color="{t[k]}" stop-opacity=".55"/><stop offset=".68" stop-color="{t[k]}" stop-opacity=".22"/>'
                 f'<stop offset=".93" stop-color="{t[k]}" stop-opacity=".8"/><stop offset="1" stop-color="#fff" stop-opacity=".8"/></radialGradient>')
        body += (f'<g class="d" style="animation-duration:{secs}s;animation-delay:-{i*3}s">'
                 f'<ellipse cx="{x+4}" cy="{y+r*1.12:.0f}" rx="{r*.8:.0f}" ry="{r*.16:.0f}" fill="#000" opacity="{t["shade"]}"/>'
                 f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#d{i})"/>'
                 f'<ellipse cx="{x-r*.32:.1f}" cy="{y-r*.45:.1f}" rx="{r*.3:.1f}" ry="{r*.16:.1f}" fill="#fff" opacity=".85" '
                 f'transform="rotate(-32 {x-r*.32:.1f} {y-r*.45:.1f})"/></g>')
    fit = min(56, 1150 / max(1, len(cfg["name"])))
    out = f"<defs>{defs}</defs>" + glass(800, 220, t, 32, body)
    out += text(400, 116, cfg["name"], round(fit, 1), t["ink"], 'text-anchor="middle" font-weight="700" letter-spacing="-1"')
    out += text(400, 152, cfg["role"], 20, t["soft"], 'text-anchor="middle"')
    css = ("@media (prefers-reduced-motion:no-preference){.d{animation:f 12s ease-in-out infinite alternate}}"
           "@keyframes f{from{transform:translate(-6px,8px)}to{transform:translate(9px,-10px)}}")
    return svg(800, 220, f'{cfg["name"]}, {cfg["role"]}', out, css)


def draw_typing(cfg, t):
    """Animation 2 of 3: typed tagline."""
    lines, cw, x0 = cfg["typing_lines"], 14.4, 46
    width = round(x0 + cw * (max(map(len, lines)) + 2))
    type_s, hold_s = 0.07, 1.8
    total = sum(len(s) * type_s + hold_s for s in lines)
    body, frames, cursor, clock = text(14, 38, ">", 24, t["b"], 'font-weight="700"', MONO), "", [], 0.0
    pct = lambda s: f"{s / total * 100:.3f}%"
    for li, line in enumerate(lines):
        end = clock + len(line) * type_s + hold_s
        cursor.append((clock, 0))
        for ci, ch in enumerate(line):
            on = clock + (ci + 1) * type_s
            cursor.append((on, ci + 1))
            if ch == " ":
                continue
            name = f"c{li}_{ci}"
            frames += (f"@keyframes {name}{{0%{{opacity:0}}{pct(on)}{{opacity:1}}"
                       f"{pct(end - 0.01)}{{opacity:0}}100%{{opacity:0}}}}")
            body += text(round(x0 + ci * cw, 1), 38, ch, 24, t["ink"],
                         f'class="{"c s" if li == 0 else "c"}" style="--n:{name}"', MONO)
        clock = end
    frames += "@keyframes k{" + "".join(
        f"{pct(s)}{{transform:translateX({n * cw:.1f}px)}}" for s, n in cursor) + "}"
    body += f'<rect class="k" x="{x0}" y="17" width="12" height="26" rx="2" fill="{t["a"]}"/>'
    css = (".c{opacity:0}.s{opacity:1}"
           f".k{{transform:translateX({len(lines[0]) * cw:.1f}px)}}"
           "@media (prefers-reduced-motion:no-preference){"
           f".c{{opacity:0;animation:var(--n) {total:.2f}s step-end infinite}}"
           f".k{{animation:k {total:.2f}s step-end infinite}}}}" + frames)
    return svg(width, 58, " ".join(lines), body, css)


def draw_tile(label, icon, icons, t):
    body = glass(104, 104, t, 26)
    if icon in icons:
        body += f'<path transform="translate(33 20) scale(1.58)" fill="{t["ink"]}" d="{icons[icon]}"/>'
    else:   # no logo available: a small game-pad drawn here
        body += (f'<g fill="none" stroke="{t["ink"]}" stroke-width="3" stroke-linecap="round">'
                 '<rect x="29" y="25" width="46" height="28" rx="13"/>'
                 '<path d="M37 39h10M42 34v10M60 36h.1M66 42h.1"/></g>')
    body += text(52, 84, label, 14.5, t["ink"], 'text-anchor="middle" font-weight="600"')
    return svg(104, 104, label, body)


def draw_link(label, t):
    w = 84 + round(len(label) * 9.6)
    body = glass(w, 56, t, 28) + text(28, 35, label, 18, t["ink"], 'font-weight="600"')
    body += (f'<path d="M{w-42} 34l12-12m-10 0h10v10" fill="none" stroke="{t["ink"]}" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round"/>')
    return svg(w, 56, label, body)


def draw_project(p, t):
    """A glass card with a sneak peek from docs/peek/."""
    peek = (ROOT / "docs" / "peek" / Path(p["peek"]).name)
    kind = "svg+xml" if peek.suffix == ".svg" else "jpeg"
    uri = f"data:image/{kind};base64,{base64.b64encode(peek.read_bytes()).decode()}"
    wide = p.get("wide")
    w, h, ph = (820, 380, 280) if wide else (268, 262, 148)
    pad = 10
    body = glass(w, h, t, 26)
    body += (f'<clipPath id="k"><rect x="{pad}" y="{pad}" width="{w-2*pad}" height="{ph-pad}" rx="18"/></clipPath>'
             f'<image href="{uri}" x="{pad}" y="{pad}" width="{w-2*pad}" height="{ph-pad}" '
             f'preserveAspectRatio="xMidYMid slice" clip-path="url(#k)"/>'
             f'<rect x="{pad+.5}" y="{pad+.5}" width="{w-2*pad-1}" height="{ph-pad-1}" rx="18" fill="none" stroke="#fff" stroke-opacity=".28"/>')
    if wide:
        body += text(28, 322, p["repo"], 27, t["ink"], 'font-weight="700"')
        body += text(28, 353, p["text"], 17, t["soft"])
        body += text(792, 322, p["tags"], 15, t["link"], 'text-anchor="end" font-weight="600"')
    else:
        body += text(20, 176, p["repo"], 17, t["ink"], 'font-weight="700"')
        for i, line in enumerate(textwrap.wrap(p["text"], 34)[:2]):
            body += text(20, 199 + i * 18, line, 13.5, t["soft"])
        body += text(20, 245, p["tags"], 12, t["link"], 'font-weight="600"')
    return svg(w, h, f'{p["repo"]}: {p["text"]}', body)


def draw_stats(s, t):
    unit = lambda n: "day" if n == 1 else "days"
    cells = [(s["all"], "contributions, all time"), (s["year"], "contributions, 12 months"),
             (s["longest"], f'{unit(s["longest"])}, longest streak'), (s["current"], f'{unit(s["current"])}, current streak')]
    body = glass(405, 190, t)
    for i, (value, label) in enumerate(cells):
        x, y = 28 + (i % 2) * 190, 62 + (i // 2) * 80
        body += text(x, y, f"{value:,}", 36, t["ink"], 'font-weight="700"') + text(x, y + 21, label, 13, t["soft"])
    return svg(405, 190, "Contributions and streaks", body)


def draw_languages(s, t):
    body = glass(405, 190, t) + text(28, 46, "Languages", 17, t["ink"], 'font-weight="700"')
    body += text(377, 46, f'{s["repos"]} public repos', 13, t["soft"], 'text-anchor="end"')
    shown = [(n, p, c) for (n, p), c in zip(s["langs"], t["chart"] + [t["other"]]) if p > 0]
    x, usable = 28.0, 349 - 2 * max(0, len(shown) - 1)
    for i, (n, p, c) in enumerate(shown):
        w = usable * p / 100
        body += f'<rect x="{x:.1f}" y="68" width="{w:.1f}" height="12" rx="3" fill="{c}"/>'
        x += w + 2
        cx, cy = 28 + (i % 2) * 180, 112 + (i // 2) * 25
        body += f'<circle cx="{cx+5}" cy="{cy-5}" r="5" fill="{c}"/>'
        body += text(cx + 18, cy, f'{n} {f"{p:.0f}" if p >= 1 else "<1"}%', 14, t["ink"])
    return svg(405, 190, "Languages in public repositories", body)


def draw_snake(s, t, today):
    """Animation 3 of 3: a snake crossing a 3D board and eating the active days."""
    secs, ox, oy = 45, 50, 74
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7, weeks=52)
    pos = lambda c, r: (ox + c * 13.4 - r * 5.6, oy + c * 1.5 + r * 8.6)
    level = lambda n: 0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4
    poly = lambda pts, fill, extra="": (
        f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="{fill}" {extra}/>')
    lift = lambda pts, h: [(x, y - h) for x, y in pts]
    steps, frames, tiles, towers = 53 * 7 + 6, "", "", ""
    for r in range(7):
        for c in range(53):
            day = start + dt.timedelta(days=c * 7 + r)
            if day > today:
                continue
            tl, tr, br, bl = pos(c, r), pos(c + .84, r), pos(c + .84, r + .84), pos(c, r + .84)
            tiles += poly((tl, tr, br, bl), t["cells"][0])
            n = s["days"].get(day.isoformat(), 0)
            if not n:
                continue
            h, col = min(62, 8 + 13 * n ** .5), t["cells"][level(n)]
            at = (c * 7 + (r if c % 2 == 0 else 6 - r) + 1) / steps * 100
            frames += (f"@keyframes e{c}_{r}{{0%,{at:.2f}%{{opacity:1}}{at + .3:.2f}%,98.5%{{opacity:0}}100%{{opacity:1}}}}")
            towers += (f'<g class="e" style="--n:e{c}_{r}">'
                       + poly((bl, br, *lift((br, bl), h)), col)
                       + poly((bl, br, *lift((br, bl), h)), "#000", 'opacity=".22"')
                       + poly((br, tr, *lift((tr, br), h)), col) + poly((br, tr, *lift((tr, br), h)), "#000", 'opacity=".42"')
                       + poly(lift((tl, tr, br, bl), h), col) + "</g>")
    mid = lambda c, r: pos(c + .42, r + .42)
    pts = [(0, -1, 0)]
    for c in range(53):
        a, b = (0, 6) if c % 2 == 0 else (6, 0)
        pts += [(c * 7 + 1, c, a), (c * 7 + 7, c, b)]
    pts.append((53 * 7 + 1, 53, 6))
    at = lambda c, r: f"{{transform:translate({mid(c, r)[0]:.1f}px,{mid(c, r)[1] - 4:.1f}px)}}"
    frames += "@keyframes m{" + "".join(f"{k / steps * 100:.3f}%{at(c, r)}" for k, c, r in pts) + f"100%{at(53, 6)}}}"
    snake = "".join(f'<circle class="m" style="animation-delay:{i * secs / steps:.3f}s" r="{6 - i * .6:.1f}" fill="url(#o)"/>'
                    for i in range(5, -1, -1))
    body = (f'<defs><radialGradient id="o" cx=".35" cy=".3" r=".8"><stop stop-color="#fff"/><stop offset=".45" stop-color="{t["b"]}"/>'
            f'<stop offset="1" stop-color="{t["deep"]}"/></radialGradient></defs>' + glass(820, 250, t, 28)
            + text(28, 40, "Last 12 months", 17, t["ink"], 'font-weight="700"')
            + text(792, 40, f'{s["year"]} contributions on {s["active"]} days', 14, t["soft"], 'text-anchor="end"')
            + tiles + snake + towers)
    css = (".m{opacity:0}@media (prefers-reduced-motion:no-preference){"
           f".m{{opacity:1;animation:m {secs}s linear infinite both}}"
           f".e{{animation:var(--n) {secs}s linear infinite}}}}" + frames)
    return svg(820, 250, "3D contribution calendar with a snake eating the active days", body, css)


# ---------------------------------------------------------------- README text

def nice(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def activity(data, cfg):
    login = cfg["username"]
    own = f"{login}/{login}".lower()
    words = {"PushEvent": "Pushed to", "CreateEvent": "Created something in", "ForkEvent": "Forked",
             "PublicEvent": "Open-sourced", "ReleaseEvent": "Published a release in",
             "WatchEvent": "Starred"}
    opened = {"PullRequestEvent": "Opened a pull request in", "IssuesEvent": "Opened an issue in"}
    rows, seen = [], set()
    for e in data["events"]:
        verb = words.get(e["type"]) or (opened.get(e["type"]) if e["action"] == "opened" else None)
        repo = e["repo"]
        if not verb or repo.lower() == own or (verb, repo) in seen or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            continue
        seen.add((verb, repo))
        rows.append((e["date"], verb, repo))
    # GitHub only lists recent events, so add each repository's latest push too.
    pushed = {repo for verb, repo in seen if verb == "Pushed to"}
    for r in data["repos"]:
        repo = f"{login}/{r['name']}"
        if r["pushed"] and repo.lower() != own and repo not in pushed:
            rows.append((r["pushed"], "Last pushed to", repo))
    rows.sort(reverse=True)
    return "\n".join(f"- {verb} [{repo.split('/')[1] if repo.startswith(login + '/') else repo}]"
                     f"(https://github.com/{repo}) · {nice(date)}" for date, verb, repo in rows[:4]) or "- Nothing public yet."


def blog(cfg):
    """Returns README text, or None to keep what is there if the feed is down."""
    url = cfg.get("blog_feed", "").strip()
    if not url:
        return ""
    if not url.startswith("https://"):
        sys.exit("blog_feed in profile.json must start with https://")
    try:
        raw = request(url)
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise ValueError("feed contains a DOCTYPE")
        root = ET.fromstring(raw)
        posts = []
        for item in root.iter():
            if item.tag.split("}")[-1] not in ("item", "entry"):
                continue
            title = link = ""
            for el in item:
                tag = el.tag.split("}")[-1]
                if tag == "title":
                    title = " ".join("".join(el.itertext()).split())
                elif tag == "link" and el.get("rel", "alternate") == "alternate":
                    link = (el.get("href") or el.text or "").strip()
            if title and re.fullmatch(r"https?://[^\s<>\"']+", link):
                posts.append(f'- <a href="{escape(link)}">{escape(title).replace("`", "&#96;").replace("[", "&#91;")}</a>')
        if not posts:
            raise ValueError("no posts found")
        return "## Latest posts\n\n" + "\n".join(posts[:5])
    except Exception as err:
        print(f"::warning::Blog feed could not be read, keeping the old list: {err}")
        return None


def replace(readme, name, content):
    if content is None:
        return readme
    pattern = re.compile(rf"(<!-- {name}:START[^>]*-->).*?(<!-- {name}:END -->)", re.S)
    if len(pattern.findall(readme)) != 1:
        sys.exit(f"README.md must contain exactly one {name}:START / {name}:END pair.")
    middle = f"\n{content}\n" if content else "\n"
    return pattern.sub(lambda m: m[1] + middle + m[2], readme)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--today", help="YYYY-MM-DD, for testing")
    args = ap.parse_args()
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(dt.timezone.utc).date()
    cfg = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    icons = json.loads((ROOT / "scripts" / "icons.json").read_text(encoding="utf-8"))
    data = json.loads(Path(args.data).read_text(encoding="utf-8")) if args.data else fetch(cfg["username"], today)
    s = summarise(data, cfg, today)

    files = {}
    for mode, t in THEMES.items():
        files[f"header-{mode}"] = draw_header(cfg, t)
        files[f"typing-{mode}"] = draw_typing(cfg, t)
        files[f"stats-{mode}"] = draw_stats(s, t)
        files[f"languages-{mode}"] = draw_languages(s, t)
        files[f"open-{mode}"] = draw_link("Open the interactive version", t)
        files[f"snake-{mode}"] = draw_snake(s, t, today)
        for i, p in enumerate(cfg["projects"], 1):
            files[f"project-{i}-{mode}"] = draw_project(p, t)
        for item in cfg["tech"] + cfg["contacts"]:
            slug = re.sub(r"[^a-z0-9]+", "-", item["label"].lower()).strip("-")
            files[f"icon-{slug}-{mode}"] = draw_tile(item["label"], item["icon"], icons, t)

    # The interactive page in docs/ reads this file.
    first = (today - dt.timedelta(days=370)).isoformat()
    page = {k: cfg[k] for k in ("username", "name", "role", "projects")}
    page.update({k: s[k] for k in ("all", "year", "active", "longest", "current", "repos")})
    page["updated"] = today.isoformat()
    page["days"] = {k: v for k, v in sorted(s["days"].items()) if v and k >= first}

    path = ROOT / "README.md"
    readme = path.read_text(encoding="utf-8")
    readme = replace(readme, "ACTIVITY", activity(data, cfg))
    readme = replace(readme, "BLOG", blog(cfg))
    table = ["| Stat | Value |", "|---|---|", f"| Contributions, last 12 months | {s['year']} |",
             f"| Contributions, all time | {s['all']} |", f"| Current streak | {s['current']} |",
             f"| Longest streak | {s['longest']} |", f"| Public repositories | {s['repos']} |",
             f"| Stars | {s['stars']} |"]
    table += [f"| {n} | {p:.1f}% of public code |" for n, p in s["langs"] if p > 0]
    readme = replace(readme, "STATS", "\n" + "\n".join(table) + "\n")
    readme = replace(readme, "UPDATED", f"<sub>Last updated {nice(today.isoformat())} by GitHub Actions</sub>")

    # Everything worked, so write it all.
    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.glob("*.svg"):
        if old.stem not in files:
            old.unlink()     # an image that is no longer used
    for name, content in files.items():
        ET.fromstring(content)   # refuse to save a broken image
        (ASSETS / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")
    (ROOT / "docs" / "data.json").write_text(json.dumps(page, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
    path.write_text(readme, encoding="utf-8", newline="\n")
    print(f"Wrote {len(files)} images. {s['year']} contributions in the last year.")


if __name__ == "__main__":
    main()
