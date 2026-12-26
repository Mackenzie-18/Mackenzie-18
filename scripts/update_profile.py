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
HEAD = "Bahnschrift,'DIN Alternate','Avenir Next Condensed','Roboto Condensed','Arial Narrow',sans-serif"
SANS = "'Segoe UI',Ubuntu,'Helvetica Neue',Helvetica,Arial,sans-serif"

# Backgrounds stay transparent, so the images sit directly on GitHub's own page colour.
THEMES = {
    "dark": dict(ink="#eef1f3", soft="#9aa5af", line="#303840", empty="#1d2329", accent="#ff7a3d",
                 chart=["#d28e05", "#e76624", "#338ced", "#00a888"], other="#7d8797"),
    "light": dict(ink="#13181b", soft="#4c575f", line="#ccd4d9", empty="#e6eaec", accent="#c2440c",
                  chart=["#b87900", "#e05c18", "#257de0", "#008a6f"], other="#76808f"),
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


def draw_header(cfg, t):
    """Animation 1 of 3: the aircraft is drawn from nose to tail, once."""
    art = json.loads((ROOT / "scripts" / "aircraft.json").read_text(encoding="utf-8"))
    parts = ""
    for i, (line, loft) in enumerate(zip(art["lines"], art["loft"])):
        parts += f'<g class="d" style="animation-delay:{.2 + i * .09:.2f}s">'
        parts += f'<path d="{loft}" stroke="{t["soft"]}" stroke-width=".55" opacity=".6"/>' if loft else ""
        parts += (f'<path d="{line}" stroke-width=".85"/>' if line else "") + "</g>"
    first, _, rest = cfg["name"].partition(" ")
    size = min(66, 760 / max(len(first), len(rest), 1))
    y = 112 if rest else 140
    body = text(0, y, first, round(size, 1), t["ink"], 'font-weight="600" letter-spacing="-1.4"', HEAD)
    if rest:
        body += text(0, y + size * .98, rest, round(size, 1), t["ink"], 'font-weight="600" letter-spacing="-1.4"', HEAD)
    body += text(2, y + size * .98 + 40, cfg["role"], 20, t["accent"], 'font-weight="600"')
    body += text(2, y + size * .98 + 68, cfg["focus"], 20, t["soft"])
    body += (f'<g transform="translate(388 14)" fill="none" stroke="{t["ink"]}" stroke-linejoin="round" '
             f'stroke-linecap="round">{parts}</g>')
    css = ("@media (prefers-reduced-motion:no-preference){.d{animation:d .7s ease-out backwards}}"
           "@keyframes d{from{opacity:0}}")
    return svg(860, 280, f'{cfg["name"]}, {cfg["role"]}: {cfg["focus"]}', body, css)


def facts(p, t):
    """Up to three numbers under a picture."""
    step, out = 860 / max(1, len(p["facts"])), ""
    for i, (value, label) in enumerate(p["facts"]):
        x = round(i * step, 1)
        out += text(x, 492, value, 38, t["ink"], 'font-weight="600"', HEAD) + text(x, 520, label, 18, t["soft"])
    return out


def draw_strip(p, t):
    """Tall slices side by side. A still picture, so the page keeps to three animations."""
    shots, gap = p["photos"], 5
    w, body = (860 - gap * (len(shots) - 1)) / len(shots), '<defs><clipPath id="c"><rect width="860" height="440" rx="6"/></clipPath></defs><g clip-path="url(#c)">'
    for i, (name, label) in enumerate(shots):
        x = round(i * (w + gap), 1)
        raw = (ROOT / "scripts" / "photos" / f"{Path(name).name}.jpg").read_bytes()
        body += (f'<svg x="{x}" width="{w:.1f}" height="440"><image width="100%" height="100%" preserveAspectRatio="xMidYMid slice" '
                 f'href="data:image/jpeg;base64,{base64.b64encode(raw).decode()}"/></svg>'
                 f'<rect x="{x}" y="396" width="{28 + len(label) * 11:.0f}" height="44" fill="#0c0e10"/>'
                 + text(x + 14, 424, label, 19, "#eef1f3"))
    return svg(860, 530, f'{p["title"]}: ' + ", ".join(label for _, label in shots), body + "</g>" + facts(p, t))


def draw_photos(p, t):
    """Animation 2 of 3: real renders, one scene after another."""
    shots, secs = p["photos"], 5
    total, n = secs * len(shots), len(shots)
    body = '<defs><clipPath id="c"><rect width="860" height="440" rx="6"/></clipPath></defs><g clip-path="url(#c)">'
    for i, (name, label) in reversed(list(enumerate(shots))):
        raw = (ROOT / "scripts" / "photos" / f"{Path(name).name}.jpg").read_bytes()
        body += (f'<g class="s" style="animation-delay:{i * secs - total}s"><image width="860" height="484" y="-22" '
                 f'href="data:image/jpeg;base64,{base64.b64encode(raw).decode()}"/>'
                 f'<rect y="396" width="{34 + len(label) * 10.4:.0f}" height="44" fill="#0c0e10"/>'
                 + text(16, 424, label, 19, "#eef1f3") + "</g>")
    body += "</g>"
    body += facts(p, t)
    on, fade = 100 / n, 100 * .7 / total
    css = ("@media (prefers-reduced-motion:no-preference){"
           f".s{{opacity:0;animation:s {total}s linear infinite}}}}"
           f"@keyframes s{{0%{{opacity:0}}{fade:.2f}%,{on:.2f}%{{opacity:1}}{on + fade:.2f}%,100%{{opacity:0}}}}")
    return svg(860, 530, f'{p["title"]}: ' + ", ".join(label for _, label in shots), body, css)


MONO = "'Cascadia Code',Consolas,Menlo,'DejaVu Sans Mono',monospace"


def session(run, width=88, most=7):
    """One recorded question as (style, text) lines for the terminal picture."""
    out, sent, code = [("you", "You: " + run["question"])], 0, ""
    ran = any(s["kind"] == "run" for s in run["steps"])
    for s in run["steps"]:
        if s["kind"] == "context":
            out.append(("step", "context  " + ("facts about the installed library attached" if s["added"] else "nothing to attach")))
        elif s["kind"] == "reply":
            out.append(("step", f'gemini   {"replied with a program" if s["code"] else "replied"} after {(s["ms"] - sent) / 1000:.1f} s'))
            if ran and s["code"] and s["code"] != code:
                rows = [r for r in s["code"].splitlines() if r.strip() and not r.strip().startswith("#")]
                keep = len(rows) if len(rows) <= most + 1 else most
                out += [("code", "  " + r) for r in rows[:keep]]
                if len(rows) > keep:
                    out.append(("step", f"  ... {len(rows) - most} more lines"))
            code = s["code"]
        elif s["kind"] == "check":
            out.append(("step", "syntax   " + (("code is valid" if s["blocks"] else "no code to check") if s["ok"] else "sent back to Gemini")))
        elif s["kind"] == "run":
            out.append(("step", "python   program run in a separate process"))
        sent = s["ms"]
    if code and not ran:
        out.append(("step", "python   not run, because you asked for code"))
    answer = [r for line in run["reply"].splitlines() for r in (textwrap.wrap(line, width) or [])]
    out += [("answer", r) for r in answer[:4]]
    return [(kind, r if len(r) <= width else r[:width - 3] + "...") for kind, r in out]


def draw_terminal(p, t):
    """Animation 3 of 3: recorded Null-Delusions sessions, one after another."""
    runs = json.loads((ROOT / "docs" / "terminal.json").read_text(encoding="utf-8"))["runs"]
    shown = [session(runs[i]) for i in p["sessions"]]
    rows, secs = max(map(len, shown)), 9
    total, h = secs * len(shown), 76 + rows * 25
    ink = {"you": "#ff7a3d", "step": "#a1abb4", "code": "#c9d1d8", "answer": "#eef1f3"}
    body = (f'<rect x="1" y="1" width="858" height="{h - 2}" rx="7" fill="#0a0c0e" stroke="{t["line"]}"/>'
            '<path d="M1 38h858" stroke="#2a3036"/>' + text(20, 25, "null-delusions", 14, "#a1abb4", font=MONO))
    css = ".l{animation-duration:%ds;animation-iteration-count:infinite;animation-timing-function:step-end}" % total
    for i, lines in enumerate(shown):
        for j, (kind, line) in enumerate(lines):
            on, off = 100 * (i * secs + j * .3) / total, 100 * (i + 1) * secs / total
            name = f"l{i}-{j}"
            body += text(20, 68 + j * 25, line, 15.5, ink[kind], f'class="l" xml:space="preserve" opacity="{0 if i else 1}" style="animation-name:{name}"'
                         + (' font-weight="600"' if kind == "answer" else ""), MONO)
            css += f"@keyframes {name}{{0%{{opacity:{0 if on else 1}}}{on:.2f}%{{opacity:1}}" + (f"{off:.2f}%{{opacity:0}}" if off < 100 else "") + "}"
    css += "@media (prefers-reduced-motion:reduce){.l{animation:none}}"
    return svg(860, h, f'{p["title"]} terminal: ' + " ".join(f'{runs[i]["question"]} {runs[i]["reply"]}' for i in p["sessions"]), body, css)


def draw_tree(p, t):
    """A minimax search tree, four moves deep, with one line of play picked out."""
    rows = [1, 3, 9, 27, 54]
    who = ["Engine to move", "Your reply", "Engine", "Your reply", "Positions scored"]
    x = lambda level, i: 250 + (i + .5) * 606 / rows[level]
    y = lambda level: 24 + level * 44
    best, quiet, dots = [0], "", ""
    for level in range(1, 5):
        k = rows[level] // rows[level - 1]
        best.append(best[-1] * k + (1 if k == 3 and level != 2 else k - 1))
        for i in range(rows[level]):
            quiet += f"M{x(level - 1, i // k):.1f} {y(level - 1)}L{x(level, i):.1f} {y(level)}"
    for level, n in enumerate(rows):
        dots += text(0, y(level) + 6, who[level], 17, t["ink"] if level in (0, 4) else t["soft"])
        for i in range(n):
            hot = best[level] == i
            r = (7 if level == 0 else 5.5 - level * .8) + (1.5 if hot else 0)
            dots += f'<circle cx="{x(level, i):.1f}" cy="{y(level)}" r="{r:.1f}" fill="{t["accent"] if hot else t["soft"]}"/>'
    hot = "M" + "L".join(f"{x(level, i):.1f} {y(level)}" for level, i in enumerate(best))
    body = (f'<path d="{quiet}" fill="none" stroke="{t["line"]}"/>'
            f'<path d="{hot}" fill="none" stroke="{t["accent"]}" stroke-width="2.4"/>{dots}')
    return svg(860, 220, f'{p["title"]}: diagram of a search four moves deep with the best line highlighted', body)


CARDS = {"photos": draw_photos, "terminal": draw_terminal, "tree": draw_tree, "strip": draw_strip}


def draw_activity(s, t, today):
    """The last 12 months. A still picture, so the page keeps to three animations."""
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7, weeks=52)
    body, step, month = "", 16.2, None
    for c in range(53):
        col, first = "", start + dt.timedelta(weeks=c)
        if first.month != month:
            if first.day <= 7:
                body += text(round(c * step, 1), 14, f"{first:%b}", 14, t["soft"])
            month = first.month
        for r in range(7):
            day = first + dt.timedelta(days=r)
            if day > today:
                break
            n = s["days"].get(day.isoformat(), 0)
            fill = f'fill="{t["accent"]}" opacity="{min(1, .5 + n * .1):.1f}"' if n else f'fill="{t["empty"]}"'
            col += f'<rect x="{c * step:.1f}" y="{26 + r * step:.1f}" width="13.4" height="13.4" rx="2" {fill}/>'
        body += col
    shown = [(n, p, c) for (n, p), c in zip(s["langs"], t["chart"] + [t["other"]]) if p > 0]
    x, lx, usable = 0.0, 0, 860 - 3 * max(0, len(shown) - 1)
    for n, p, c in shown:
        w = usable * p / 100
        body += f'<rect x="{x:.1f}" y="164" width="{w:.1f}" height="10" rx="2" fill="{c}"/>'
        x += w + 3
        label = f'{n} {f"{p:.0f}" if p >= 1 else "<1"}%'
        body += f'<rect x="{lx}" y="191" width="12" height="12" rx="2" fill="{c}"/>' + text(lx + 19, 203, label, 17, t["ink"])
        lx += 46 + round(len(label) * 9.4)
    return svg(860, 214, f'{s["year"]} contributions in the last 12 months, and languages by size of public code', body)


# ---------------------------------------------------------------- README text

def nice(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def picture(name, alt, width="100%"):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="./assets/{name}-dark.svg">'
            f'<img src="./assets/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>')


def links(cfg):
    shown = [("Portfolio", cfg["website"])] + [(c["label"], c["url"]) for c in cfg["contacts"]]
    for label, url in shown:
        if url and not re.fullmatch(r"(https://|mailto:)[^\s<>()\"]+", url):
            sys.exit(f"The {label} link in profile.json must start with https:// or mailto:")
    return " · ".join(f"[{label}]({url})" for label, url in shown if url)


def project_list(cfg):
    out = []
    for i, p in enumerate(cfg["projects"], 1):
        url = f'https://github.com/{cfg["username"]}/{p["repo"]}'
        go = ([f'[Live demo]({p["live"]})'] if p.get("live") else []) + [f"[Source]({url})"]
        plain = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", p["text"])
        out.append(f'### [{p["title"]}]({url})\n\n{p["text"]}\n\n'
                   f'<a href="{p.get("live") or url}">{picture(f"project-{i}", p["title"] + ". " + plain)}</a>\n\n'
                   + " ".join(f"`{x}`" for x in p["tags"]) + " · " + " · ".join(go))
    return "\n" + "\n\n".join(out) + "\n"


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
    data = json.loads(Path(args.data).read_text(encoding="utf-8")) if args.data else fetch(cfg["username"], today)
    s = summarise(data, cfg, today)

    files = {}
    for mode, t in THEMES.items():
        files[f"header-{mode}"] = draw_header(cfg, t)
        files[f"activity-{mode}"] = draw_activity(s, t, today)
        for i, p in enumerate(cfg["projects"], 1):
            files[f"project-{i}-{mode}"] = CARDS[p["card"]](p, t)

    # The portfolio page in docs/ reads this file.
    first = (today - dt.timedelta(days=370)).isoformat()
    page = {k: cfg[k] for k in ("username", "earlier", "toolkit")}
    page["projects"] = [{"repo": p["repo"], "live": p.get("live", "")} for p in cfg["projects"]]
    page["contacts"] = [c for c in cfg["contacts"] if c["url"]]
    page.update({k: s[k] for k in ("all", "year", "repos")})
    page["updated"] = today.isoformat()
    page["days"] = {k: v for k, v in sorted(s["days"].items()) if v and k >= first}

    path = ROOT / "README.md"
    readme = path.read_text(encoding="utf-8")
    readme = replace(readme, "TOP", f'{picture("header", cfg["name"] + ", " + cfg["role"] + ". " + cfg["focus"])}\n\n'
                                    f'{cfg["intro"]}\n\n{links(cfg)}')
    readme = replace(readme, "PROJECTS", project_list(cfg))
    readme = replace(readme, "TOOLKIT", "\n| Area | Tools | Used in |\n|---|---|---|\n" + "\n".join(
        f'| {k["area"]} | **{k["tools"]}** | {k["used"]} |' for k in cfg["toolkit"]) + "\n")
    readme = replace(readme, "EARLIER", "\n" + "\n".join(
        f'- [{p["repo"]}](https://github.com/{cfg["username"]}/{p["repo"]}): {p["text"]} {p["tags"]}, {p["year"]}.'
        for p in cfg["earlier"]) + "\n")
    readme = replace(readme, "ACTIVITY", "\n" + picture("activity", "Contribution calendar and languages. The same numbers "
                     "are listed as text under Activity in numbers.") + "\n\n" + activity(data, cfg) + "\n")
    readme = replace(readme, "BLOG", blog(cfg))
    table = ["| Measure | Value |", "|---|---|", f"| Contributions, last 12 months | {s['year']} |",
             f"| Contributions, all time | {s['all']} |", f"| Current streak | {s['current']} |",
             f"| Longest streak | {s['longest']} |", f"| Public repositories | {s['repos']} |"]
    table += [f"| {n} | {p:.1f}% of public code |" for n, p in s["langs"] if p > 0]
    readme = replace(readme, "STATS", "\n" + "\n".join(table) + "\n")
    readme = replace(readme, "UPDATED", f"<sub>Updated {nice(today.isoformat())} by GitHub Actions</sub>")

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
