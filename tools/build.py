"""Draws the profile README images from live GitHub data. Standard library only.

Run: GITHUB_TOKEN=... python tools/build.py
Edit PROFILE and CONTACT below to change the text on the card.
"""
import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

LOGIN = "ahsanmadan"
TZ = timezone(timedelta(hours=7))  # WIB
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"

PROFILE = [
    ("OS", "Windows, Android"),
    ("Uptime", "{uptime} on GitHub"),
    ("Kernel", "Web, Android, and a bit of ML"),
    ("Status", "{status}"),
    None,
    ("Languages.Programming", "{languages}"),
    ("Languages.Computer", "HTML, CSS, SQL, Markdown"),
    ("Languages.Real", "Indonesian, English"),
    None,
    ("Stack.Web", "Laravel, Next.js, Tailwind CSS"),
    ("Stack.Android", "Kotlin, Jetpack Compose, Room"),
    ("Stack.Data", "MySQL, Supabase"),
]
CONTACT = [("Instagram", "ahsnramdan"), ("GitHub", LOGIN)]
BUTTONS = {"instagram": "Instagram", "repositories": "Repositories"}
NOT_PROGRAMMING = {"HTML", "CSS", "SCSS", "Blade", "PLpgSQL", "Shell", "PowerShell", "Batchfile", "Dockerfile", "Procfile"}

THEMES = {
    "dark": dict(bg="#161b22", line="#30363d", text="#e6edf3", dim="#7d8590", key="#f0a04b", value="#a5d6ff", add="#3fb950", sub="#f85149",
                 g="#f0f6fc", b="#58a6ff", p="#ff9eb0", f1="#a8692f", f2="#dc9a55", f3="#f7d3a1",
                 levels=["#262c36", "#5c3d1e", "#96602a", "#d4873a", "#ffc069"]),
    "light": dict(bg="#f6f8fa", line="#d0d7de", text="#1f2328", dim="#656d76", key="#a14f00", value="#0a3069", add="#1a7f37", sub="#cf222e",
                  g="#1f2328", b="#0969da", p="#cf5a72", f1="#8a4f17", f2="#b87333", f3="#d99a58",
                  levels=["#e6eaef", "#fbd9ae", "#f2b066", "#d9812b", "#9a4f0c"]),
}
FONT = "font-family=\"Consolas,'SF Mono',Menlo,'DejaVu Sans Mono',monospace\""


# ---------------------------------------------------------------- data
def query(text, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": text, "variables": variables}).encode(),
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "profile-readme"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]


def fetch():
    user = query("""query($login:String!){user(login:$login){id createdAt followers{totalCount}
      repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST]){totalCount}
      repositories(ownerAffiliations:OWNER,privacy:PUBLIC,first:100){totalCount nodes{name isFork stargazerCount
        languages(first:20){edges{size node{name}}}}}
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}""",
                 login=LOGIN)["user"]
    commits = added = removed = 0
    sizes = {}
    for repo in user["repositories"]["nodes"]:
        if repo["isFork"]:
            continue
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
        cursor = None
        while True:
            branch = query("""query($login:String!,$name:String!,$id:ID!,$cursor:String){repository(owner:$login,name:$name){
              defaultBranchRef{target{... on Commit{history(first:100,after:$cursor,author:{id:$id}){
                totalCount pageInfo{hasNextPage endCursor} nodes{additions deletions}}}}}}}""",
                           login=LOGIN, name=repo["name"], id=user["id"], cursor=cursor)["repository"]["defaultBranchRef"]
            if not branch:  # empty repository
                break
            history = branch["target"]["history"]
            commits += len(history["nodes"])
            added += sum(c["additions"] for c in history["nodes"])
            removed += sum(c["deletions"] for c in history["nodes"])
            if not history["pageInfo"]["hasNextPage"]:
                break
            cursor = history["pageInfo"]["endCursor"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    top = sorted((n for n in sizes if n not in NOT_PROGRAMMING), key=sizes.get, reverse=True)[:4]
    return dict(
        created=date.fromisoformat(user["createdAt"][:10]), followers=user["followers"]["totalCount"],
        repos=user["repositories"]["totalCount"], contributed=user["repositoriesContributedTo"]["totalCount"],
        stars=sum(r["stargazerCount"] for r in user["repositories"]["nodes"]),
        commits=commits, added=added, removed=removed, languages=", ".join(top),
        total=calendar["totalContributions"], weeks=[w["contributionDays"] for w in calendar["weeks"]],
    )


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def uptime(start, today):
    months = (today.year - start.year) * 12 + today.month - start.month - (today.day < start.day)
    return f"{plural(months // 12, 'year')}, {plural(months % 12, 'month')}"


def activity(weeks, today):
    """Current streak and a status line. A streak survives until a full day is missed."""
    active = {date.fromisoformat(d["date"]) for w in weeks for d in w if d["contributionCount"]}
    idle = next((i for i in range(366) if today - timedelta(i) in active), None)
    if idle is None:
        return 0, "hibernating"
    streak = 0
    while idle <= 1 and today - timedelta(idle + streak) in active:
        streak += 1
    if idle == 0:
        return streak, "typing, active today"
    if idle == 1:
        return streak, "snack break, active yesterday"
    return 0, f"napping, last active {idle} days ago"


# ---------------------------------------------------------------- drawing
def svg(width, height, label, body, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{escape(label)}">'
            f"<title>{escape(label)}</title><style>{style}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>\n")


def row(x, y, parts, char, size):
    """One monospace line. textLength pins the width whatever font the viewer has."""
    length = sum(len(t) for t, _ in parts)
    spans = "".join(f'<tspan fill="{c}">{escape(t).replace(" ", chr(160))}</tspan>' for t, c in parts)
    return f'<text x="{x:g}" y="{y:g}" font-size="{size}" textLength="{length * char:g}" lengthAdjust="spacingAndGlyphs">{spans}</text>'


def hamster_art(t, x, y, char, line):
    colours = {"g": t["g"], "b": t["b"], "p": t["p"], "1": t["f1"], "2": t["f2"], "3": t["f3"], " ": t["bg"]}
    tools = Path(__file__).parent
    out = ""
    art = (tools / "hamster.txt").read_text().splitlines()
    classes = (tools / "hamster-colors.txt").read_text().splitlines()
    for i, (chars, kinds) in enumerate(zip(art, classes)):
        start = len(chars) - len(chars.lstrip())
        parts = []
        for c, k in zip(chars[start:], kinds[start:]):
            if parts and parts[-1][1] == colours[k]:
                parts[-1] = (parts[-1][0] + c, colours[k])
            else:
                parts.append((c, colours[k]))
        if parts:
            out += row(x + start * char, y + i * line, parts, char, 8)
    return out


def card(t, data, today):
    streak, status = activity(data["weeks"], today)
    values = dict(uptime=uptime(data["created"], today), status=status, languages=data["languages"])
    cols, char, line, x, y = 65, 8.3, 20, 424, 38
    key, val, dim, text = t["key"], t["value"], t["dim"], t["text"]
    rows = []

    def heading(name, colour=text):
        rows.append([(name + " ", colour), ("─" * (cols - len(name) - 1), dim)])

    def field(name, value):
        rows.append([(". ", dim), (name + ":", key), (" " + "." * (cols - len(name) - len(value) - 5) + " ", dim), (value, val)])

    def pair(left, right):
        """Two fields on one line, split at a fixed column so the bars align."""
        half, parts = 34, [(". ", dim)]
        for (name, value), width in ((left, half - 2), (right, cols - half - 3)):
            if len(parts) > 1:
                parts.append((" | ", text))
            parts += [(name + ":", key), (" " + "." * (width - len(name) - len(value) - 3) + " ", dim), (value, val)]
        rows.append(parts)

    heading("ahsan@ramadan", key)
    for item in PROFILE:
        rows.append([(".", dim)]) if item is None else field(item[0], item[1].format(**values))
    rows.append([(".", dim)])
    heading("- Contact")
    for item in CONTACT:
        field(*item)
    rows.append([(".", dim)])
    heading("- GitHub Stats")
    pair(("Repos", f"{data['repos']} (+{data['contributed']} contributed)"), ("Stars", f"{data['stars']:,}"))
    pair(("Commits", f"{data['commits']:,}"), ("Followers", f"{data['followers']:,}"))
    pair(("This year", f"{data['total']:,} contributions"), ("Streak", plural(streak, "day")))
    net, plus, minus = f"{data['added'] - data['removed']:,}", f"{data['added']:,}++", f"{data['removed']:,}--"
    name = "Lines of Code"
    dots = cols - len(name) - len(net) - len(plus) - len(minus) - 12
    rows.append([(". ", dim), (name + ":", key), (" " + "." * dots + " ", dim), (net, val), (" ( ", text), (plus, t["add"]), (", ", text), (minus, t["sub"]), (" )", text)])

    height = y + len(rows) * line + 24
    body = f'<rect width="985" height="{height}" rx="12" fill="{t["bg"]}"/><g {FONT}>'
    body += hamster_art(t, 12, (height - 46 * 8.2) / 2 + 6, 4.35, 8.2)
    body += "".join(row(x, y + i * line, parts, char, 15) for i, parts in enumerate(rows))
    last = y + len(rows) * line
    body += f'<text x="{x}" y="{last}" font-size="15" fill="{key}">&gt;</text><rect class="cursor" x="{x + 16}" y="{last - 12}" width="8" height="15" fill="{text}"/></g>'
    label = f"Ahsan Ramadan. {status}. {data['commits']:,} commits, {data['stars']} stars, {plural(streak, 'day')} streak."
    return svg(985, height, label, body, "@keyframes blink{50%{opacity:0}}.cursor{animation:blink 1.2s steps(1) infinite}")


ICONS = {
    "instagram": '<rect x="2" y="2" width="20" height="20" rx="6"/><circle cx="12" cy="12" r="4.6"/><path d="M17.4 6.6h.01"/>',
    "repositories": '<path d="M5 3h14v14H7a2 2 0 0 0-2 2zM5 19a2 2 0 0 0 2 2h12v-4M9 7h6"/>',
}


def button(t, kind, label, left):
    """Half-width button. The gap between the pair is drawn inside the images."""
    width = 24 + 12 + len(label) * 9.4
    edge = 1 if left else 9
    x = edge + (482 - width) / 2
    body = (f'<rect x="{edge}" y="1" width="482" height="54" rx="8" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="2"/>'
            f'<g transform="translate({x:g} 16)" fill="none" stroke="{t["key"]}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{ICONS[kind]}</g>'
            f'<text x="{x + 36:g}" y="34" {FONT} font-size="17" fill="{t["text"]}" textLength="{len(label) * 9.4:g}" lengthAdjust="spacingAndGlyphs">{label}</text>')
    return svg(492, 56, label, body)


HAMSTER = ('<g class="bob"><ellipse cx="0" cy="1" rx="15" ry="11" fill="#e9a65c"/><ellipse cx="3" cy="6" rx="10" ry="5.5" fill="#fbe3c2"/>'
           '<circle cx="2" cy="-10" r="4.4" fill="#c97f3c"/><circle cx="2" cy="-10" r="2.2" fill="#ffb3c0"/><circle cx="11" cy="-3" r="8.5" fill="#f0b56f"/>'
           '<circle cx="13" cy="2" r="4.4" fill="#fbe3c2"/><circle cx="19.5" cy="-1.5" r="1.6" fill="#e8738a"/>'
           '<circle cx="12.5" cy="-4.5" r="4" fill="#fff" stroke="#1f2328" stroke-width="1.7"/><circle cx="13.5" cy="-4.3" r="1.7" fill="#1f2328"/><path d="M8.6 -5L0 -6.5" stroke="#1f2328" stroke-width="1.7"/></g>'
           '<g fill="#e8738a"><ellipse class="foot" cx="-7" cy="12" rx="3.4" ry="2"/><ellipse class="foot late" cx="7" cy="12" rx="3.4" ry="2"/></g>')


def board(t, data):
    """The hamster runs each weekday row in turn and eats the days with contributions."""
    left, top, pitch, size, seconds, turn = 50, 62, 17.2, 13.4, 63, 34
    weeks, width = data["weeks"], 985
    right = left + (len(weeks) - 1) * pitch
    span = right - left + 2 * turn
    levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    empty = food = months = ""
    previous = None
    for w, days in enumerate(weeks):
        x = left + w * pitch
        first = date.fromisoformat(days[0]["date"])
        if first.month != previous and w < len(weeks) - 2:
            if previous is not None or first.day <= 14:
                months += f'<text x="{x:.1f}" y="{top - 10}">{first:%b}</text>'
            previous = first.month
        for day in days:
            r = (date.fromisoformat(day["date"]).weekday() + 1) % 7
            spot = f'x="{x:.1f}" y="{top + r * pitch:.1f}"'
            empty += f"<use href=\"#c\" {spot}/>"
            level = levels.index(day["contributionLevel"])
            if level:
                along = (x - left + turn) / span
                when = (r + (along if r % 2 == 0 else 1 - along)) / 7 * seconds
                food += f'<use href="#c" class="l{level}" {spot} style="animation-delay:{when - seconds:.2f}s"/>'
    frames, flips = "", ""
    for r in range(7):
        a, b = (left - turn, right + turn) if r % 2 == 0 else (right + turn, left - turn)
        y = top + r * pitch + size / 2 - 2
        frames += f"{r / 7 * 100 + (.01 if r else 0):.3f}%{{transform:translate({a + size / 2:.1f}px,{y:.1f}px)}}{(r + 1) / 7 * 100:.3f}%{{transform:translate({b + size / 2:.1f}px,{y:.1f}px)}}"
        flips += f"{r / 7 * 100 + (.01 if r else 0):.3f}%,{(r + 1) / 7 * 100:.3f}%{{transform:scale({.95 if r % 2 == 0 else -.95},.95)}}"
    style = (f"@keyframes run{{{frames}}}@keyframes flip{{{flips}}}@keyframes eat{{0%,12%{{opacity:0}}15%,100%{{opacity:1}}}}"
             "@keyframes bob{50%{transform:translateY(-1.6px)}}@keyframes foot{50%{transform:translateX(5px)}}"
             f".run{{transform:translate({left}px,{top}px);animation:run {seconds}s linear infinite}}.flip{{animation:flip {seconds}s linear infinite}}"
             f"[class^=l]{{animation:eat {seconds}s linear infinite}}.bob{{animation:bob .32s infinite}}.foot{{animation:foot .32s infinite}}.late{{animation-delay:-.16s}}"
             + "".join(f".l{i}{{fill:{c}}}" for i, c in enumerate(t["levels"]) if i))
    bottom = top + 7 * pitch
    names = "".join(f'<text x="14" y="{top + r * pitch + 11:.1f}">{n}</text>' for r, n in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    legend = f'<text x="{width - 190}" y="{bottom + 21:.1f}">Less</text><text x="{width - 54}" y="{bottom + 21:.1f}">More</text>'
    legend += "".join(f'<rect x="{width - 154 + i * 18}" y="{bottom + 10:.1f}" width="{size}" height="{size}" rx="3" fill="{c}"/>' for i, c in enumerate(t["levels"]))
    height = int(bottom + 38)
    label = f"{data['total']:,} contributions in the last year"
    body = (f'<defs><rect id="c" width="{size}" height="{size}" rx="3"/><clipPath id="k"><rect width="{width}" height="{height}" rx="12"/></clipPath></defs>'
            f'<g clip-path="url(#k)"><rect width="{width}" height="{height}" fill="{t["bg"]}"/><g {FONT} font-size="12" fill="{t["dim"]}">'
            f'<text x="{left}" y="28" font-size="15" fill="{t["text"]}">{label}</text>{months}{names}{legend}</g>'
            f'<g fill="{t["levels"][0]}">{empty}</g>{food}<g class="run"><g class="flip">{HAMSTER}</g></g></g>')
    return svg(width, height, label + ", eaten one by one by a running hamster", body, style)


def main():
    data, today = fetch(), datetime.now(TZ).date()
    OUT.mkdir(exist_ok=True)
    for theme, t in THEMES.items():
        images = {"card": card(t, data, today), "board": board(t, data)}
        images.update({kind: button(t, kind, label, i == 0) for i, (kind, label) in enumerate(BUTTONS.items())})
        for name, image in images.items():
            (OUT / f"{name}-{theme}.svg").write_text(image, encoding="utf-8", newline="\n")
    print({k: v for k, v in data.items() if k != "weeks"}, activity(data["weeks"], today))


if __name__ == "__main__":
    main()
