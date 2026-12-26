"""Rebuilds the images in assets/ and the automatic parts of README.md.

You normally don't need to edit this file. Change profile.json instead.
It uses only Python's standard library, so there is nothing to install.

  python scripts/update_profile.py                 fetch live data (needs GITHUB_TOKEN)
  python scripts/update_profile.py --data x.json   use saved data, for offline testing
"""
import argparse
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
        bg="#0d1117", panel="#10172a", line="#2b3a5c", ink="#eef2ff", soft="#a5b0c8",
        a="#22d3ee", b="#a78bfa", trace="#23314f",
        cells=["#1a2336", "#1b7f95", "#12a3bf", "#22d3ee", "#a5f3fc"],
        chart=["#338ced", "#e76624", "#00a888", "#d28e05"], other="#7d8797",
    ),
    "light": dict(
        bg="#ffffff", panel="#f6f8ff", line="#c9d2ea", ink="#141a2e", soft="#4b556e",
        a="#0e7490", b="#6d28d9", trace="#d5dcf0",
        cells=["#e6eaf4", "#7fd3e4", "#2fb0ca", "#0e8aa5", "#0b5569"],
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


def gradient(t):
    return (f'<defs><linearGradient id="g" x1="0" x2="1"><stop stop-color="{t["a"]}"/>'
            f'<stop offset="1" stop-color="{t["b"]}"/></linearGradient></defs>')


def panel(w, h, t):
    return (f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="12" fill="{t["panel"]}" '
            f'stroke="{t["line"]}" stroke-width="1.5"/>')


def draw_header(cfg, t):
    """Animation 1 of 3: light pulses along circuit traces."""
    paths = [
        "M0 40H150L180 70H250", "M0 200H80L105 175H140", "M800 40H650L620 70H550",
        "M800 200H720L695 175H660", "M0 22H290L312 44H488L510 22H800",
        "M0 218H270L292 196H508L530 218H800",
    ]
    nodes = [(250, 70), (140, 175), (550, 70), (660, 175)]
    body = gradient(t) + panel(800, 240, t)
    for i, p in enumerate(paths):
        body += f'<path d="{p}" fill="none" stroke="{t["trace"]}" stroke-width="2"/>'
        body += (f'<path class="p" style="animation-delay:-{i*0.9}s" d="{p}" pathLength="100" '
                 f'fill="none" stroke="{t["a"] if i % 2 else t["b"]}" stroke-width="2.5"/>')
    for x, y in nodes:
        body += f'<circle cx="{x}" cy="{y}" r="4" fill="{t["panel"]}" stroke="{t["a"]}" stroke-width="2"/>'
    fit = min(60, 1240 / max(1, len(cfg["name"])))
    body += text(400, 130, cfg["name"], round(fit, 1), "url(#g)",
                 'text-anchor="middle" font-weight="800"')
    body += text(400, 168, cfg["role"], 21, t["soft"], 'text-anchor="middle"', MONO)
    css = (".p{stroke-dasharray:9 91;stroke-linecap:round;opacity:.9}"
           "@media (prefers-reduced-motion:no-preference){.p{animation:f 6s linear infinite}}"
           "@keyframes f{from{stroke-dashoffset:100}to{stroke-dashoffset:0}}")
    return svg(800, 240, f'{cfg["name"]}, {cfg["role"]}', body, css)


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


def draw_tile(label, icon, icons):
    """Icon tile. One version works on both light and dark pages."""
    t = THEMES["dark"]
    body = gradient(t) + panel(104, 104, t)
    if icon in icons:
        body += f'<path transform="translate(33 19) scale(1.6)" fill="{t["a"]}" d="{icons[icon]}"/>'
    else:   # no logo available: a small game-pad drawn here
        body += (f'<g fill="none" stroke="{t["a"]}" stroke-width="3" stroke-linecap="round">'
                 '<rect x="29" y="25" width="46" height="28" rx="13"/>'
                 '<path d="M37 39h10M42 34v10M60 36h.1M66 42h.1"/></g>')
    body += text(52, 86, label, 15, t["ink"], 'text-anchor="middle" font-weight="600"')
    return svg(104, 104, label, body)


def draw_project(p, t):
    body = gradient(t) + panel(270, 176, t) + '<rect x="18" y="18" width="34" height="4" rx="2" fill="url(#g)"/>'
    body += text(18, 48, p["repo"], 18, t["ink"], 'font-weight="700"')
    for i, line in enumerate(textwrap.wrap(p["text"], 34)[:4]):
        body += text(18, 74 + i * 19, line, 13.5, t["soft"])
    body += text(18, 158, p["tags"], 12.5, t["a"], 'font-weight="600"')
    return svg(270, 176, f'{p["repo"]}: {p["text"]}', body)


def draw_stats(s, t):
    body = panel(405, 200, t) + text(20, 34, "GitHub stats", 17, t["ink"], 'font-weight="700"')
    tiles = [(s["year"], "contributions, 12 mo"), (s["repos"], "public repos"), (s["stars"], "stars")]
    for x, (value, label) in zip((20, 190, 315), tiles):
        body += text(x, 80, f"{value:,}", 30, t["ink"], 'font-weight="700"')
        body += text(x, 99, label, 12.5, t["soft"])
    shown = [(n, p, c) for (n, p), c in zip(s["langs"], t["chart"] + [t["other"]]) if p > 0]
    x, usable = 20.0, 365 - 2 * max(0, len(shown) - 1)
    for i, (n, p, c) in enumerate(shown):
        w = usable * p / 100
        body += f'<rect x="{x:.1f}" y="120" width="{w:.1f}" height="10" rx="2" fill="{c}"/>'
        x += w + 2
        cx, cy = 20 + (i % 3) * 124, 154 + (i // 3) * 23
        body += f'<circle cx="{cx+5}" cy="{cy-4}" r="5" fill="{c}"/>'
        body += text(cx + 16, cy, f"{n} {p:.0f}%", 12.5, t["ink"])
    return svg(405, 200, "GitHub stats and languages", body)


def draw_streak(s, t):
    body = gradient(t) + panel(405, 200, t) + text(20, 34, "Streak", 17, t["ink"], 'font-weight="700"')
    unit = lambda n: "day" if n == 1 else "days"
    body += text(20, 112, s["current"], 64, "url(#g)", 'font-weight="800"')
    body += text(20, 140, f'{unit(s["current"])}, current streak', 14, t["soft"])
    body += f'<path d="M205 62V168" stroke="{t["line"]}" stroke-width="1.5"/>'
    rows = [(s["longest"], f'{unit(s["longest"])}, longest streak'),
            (s["active"], "active days, 12 mo"), (s["all"], "contributions, all time")]
    for i, (value, label) in enumerate(rows):
        body += text(228, 78 + i * 38, value, 20, t["ink"], 'font-weight="700"')
        body += text(270, 78 + i * 38, label, 12.5, t["soft"])
    return svg(405, 200, "Contribution streak", body)


def draw_snake(s, t, today):
    """Animation 3 of 3: a snake that eats the last year of contributions."""
    pitch, size, left, top, secs = 14.6, 11.6, 13, 38, 45
    sunday = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    start = sunday - dt.timedelta(weeks=52)
    pos = lambda c, r: (left + c * pitch, top + r * pitch)
    level = lambda n: 0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4
    steps = 53 * 7 + 5                        # the extra steps let the tail leave the grid
    body = text(13, 24, "Contributions, last 12 months", 14, t["soft"], 'font-weight="600"')
    frames = ""
    for c in range(53):
        for r in range(7):
            day = start + dt.timedelta(days=c * 7 + r)
            if day > today:
                continue
            n = level(s["days"].get(day.isoformat(), 0))
            x, y = pos(c, r)
            extra = ""
            if n:
                at = (c * 7 + (r if c % 2 == 0 else 6 - r) + 1) / steps * 100
                frames += (f"@keyframes e{c}_{r}{{0%,{at:.2f}%{{fill:{t['cells'][n]}}}"
                           f"{at + .15:.2f}%,99%{{fill:{t['cells'][0]}}}100%{{fill:{t['cells'][n]}}}}}")
                extra = f' class="e" style="--n:e{c}_{r}"'
            body += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="3" '
                     f'fill="{t["cells"][n]}"{extra}/>')
    pts = [(0, -1, 0)]
    for c in range(53):
        a, b = (0, 6) if c % 2 == 0 else (6, 0)
        pts += [(c * 7 + 1, c, a), (c * 7 + 7, c, b)]
    pts.append((53 * 7 + 1, 53, 6))
    move = "".join(
        f"{k / steps * 100:.3f}%{{transform:translate({pos(c, r)[0]:.1f}px,{pos(c, r)[1]:.1f}px)}}"
        for k, c, r in pts)
    ex, ey = pos(53, 6)
    frames += f"@keyframes m{{{move}100%{{transform:translate({ex:.1f}px,{ey:.1f}px)}}}}"
    for i in range(4, -1, -1):
        inset = i * 0.7
        body += (f'<rect class="m" style="animation-delay:{i * secs / steps:.3f}s" x="{inset:.1f}" '
                 f'y="{inset:.1f}" width="{size - 2 * inset:.1f}" height="{size - 2 * inset:.1f}" '
                 f'rx="4" fill="{t["b"]}"/>')
    css = (".m{opacity:0}@media (prefers-reduced-motion:no-preference){"
           f".m{{opacity:1;animation:m {secs}s linear infinite both}}"
           f".e{{animation:var(--n) {secs}s linear infinite}}}}" + frames)
    return svg(800, 146, "Contribution calendar with a snake eating the active days", body, css)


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
    out, seen = [], set()
    for e in data["events"]:
        verb = words.get(e["type"]) or (opened.get(e["type"]) if e["action"] == "opened" else None)
        repo = e["repo"]
        if not verb or repo.lower() == own or (verb, repo) in seen or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            continue
        seen.add((verb, repo))
        out.append(f"- {verb} [{repo}](https://github.com/{repo}) · {nice(e['date'])}")
    if out:
        return "\n".join(out[:5])
    # GitHub only lists recent events, so fall back to the latest pushes.
    recent = [r for r in data["repos"] if r["pushed"] and r["name"].lower() != login.lower()][:4]
    return "\n".join(f"- Last pushed to [{r['name']}](https://github.com/{login}/{r['name']}) · {nice(r['pushed'])}"
                     for r in recent) or "- Nothing public yet."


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
        files[f"streak-{mode}"] = draw_streak(s, t)
        files[f"snake-{mode}"] = draw_snake(s, t, today)
        for i, p in enumerate(cfg["projects"], 1):
            files[f"project-{i}-{mode}"] = draw_project(p, t)
    for item in cfg["tech"] + cfg["contacts"]:
        slug = re.sub(r"[^a-z0-9]+", "-", item["label"].lower()).strip("-")
        files[f"icon-{slug}"] = draw_tile(item["label"], item["icon"], icons)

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
    for name, content in files.items():
        ET.fromstring(content)   # refuse to save a broken image
        (ASSETS / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")
    path.write_text(readme, encoding="utf-8", newline="\n")
    print(f"Wrote {len(files)} images. {s['year']} contributions in the last year.")


if __name__ == "__main__":
    main()
