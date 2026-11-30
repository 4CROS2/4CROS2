#!/usr/bin/env python3
"""Generate the profile SVG cards (stats, languages, activity) in light and dark.

Uses only the standard library. Needs a token with access to the user's
repositories (private ones included) in GH_TOKEN; the login goes in GH_USER.
"""
import datetime as dt
import json
import os
import pathlib
import urllib.request
from collections import Counter
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "4CROS2")
TOKEN = os.environ["GH_TOKEN"]
OUT = pathlib.Path(__file__).resolve().parent.parent / "assets"

# Languages that come from build tooling / platform runners, not code I write.
IGNORED_LANGS = {
    "CMake", "C++", "C", "Objective-C", "Ruby", "Batchfile", "Makefile",
    "Dockerfile", "Procfile", "PowerShell", "Shell", "Smarty", "Less",
}

THEMES = {
    "dark": dict(bg="#0d1117", card="#161b22", border="#30363d", text="#e6edf3",
                 muted="#8b949e", accent="#4fc3f7", accent2="#7c4dff", grid="#21262d"),
    "light": dict(bg="#ffffff", card="#f6f8fa", border="#d0d7de", text="#1f2328",
                  muted="#59636e", accent="#0277bd", accent2="#5e35b1", grid="#e7ebef"),
}
FONT = "font-family:'Segoe UI',Ubuntu,'Helvetica Neue',Sans-Serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req) as resp:
        body = json.load(resp)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]


def fetch():
    base = gql(
        """query($login:String!){user(login:$login){
          createdAt followers{totalCount}
          repositories(ownerAffiliations:OWNER,first:100,isFork:false){
            totalCount nodes{stargazerCount
              languages(first:12,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
          pullRequests{totalCount}
          contributionsCollection{contributionCalendar{totalContributions
            weeks{contributionDays{date contributionCount}}}}}}""",
        login=USER,
    )["user"]
    first_year = int(base["createdAt"][:4])
    years = {}
    for year in range(first_year, dt.date.today().year + 1):
        cc = gql(
            """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
              contributionsCollection(from:$from,to:$to){contributionCalendar{totalContributions}}}}""",
            login=USER, **{"from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
        )
        years[year] = cc["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    return base, years


def card(theme, w, h, title, body):
    t = THEMES[theme]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">
<style>
  text{{{FONT};fill:{t['text']}}}
  .muted{{fill:{t['muted']}}} .title{{font-size:17px;font-weight:700;fill:{t['accent']}}}
  .fade{{opacity:0;animation:fade .6s ease-out forwards}}
  .grow{{transform-box:fill-box;transform-origin:bottom;transform:scaleY(0);animation:grow .8s cubic-bezier(.2,.8,.2,1) forwards}}
  .growx{{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:growx .9s cubic-bezier(.2,.8,.2,1) forwards}}
  .draw{{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 2.2s ease-out forwards}}
  @keyframes fade{{to{{opacity:1}}}} @keyframes grow{{to{{transform:scaleY(1)}}}}
  @keyframes growx{{to{{transform:scaleX(1)}}}} @keyframes draw{{to{{stroke-dashoffset:0}}}}
</style>
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t['accent']}"/><stop offset="1" stop-color="{t['accent2']}"/></linearGradient>
<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t['accent']}" stop-opacity=".45"/><stop offset="1" stop-color="{t['accent']}" stop-opacity="0"/></linearGradient></defs>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="{t['card']}" stroke="{t['border']}"/>
<text x="24" y="36" class="title">{escape(title)}</text>
{body}
</svg>"""


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    for i, c in enumerate(reversed(counts)):
        if c:
            current += 1
        elif i:  # today without contributions doesn't break the streak
            break
    return current, longest


def stats_card(theme, base, years):
    t = THEMES[theme]
    days = [d for w in base["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    repos = base["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    rows = [
        ("Total contributions", f"{sum(years.values()):,}"),
        ("Contributions (last 12 months)", f"{base['contributionsCollection']['contributionCalendar']['totalContributions']:,}"),
        ("Repositories (public + private)", str(repos["totalCount"])),
        ("Current streak · longest (12m)", f"{current} · {longest} days"),
        ("Stars earned · followers", f"{stars} · {base['followers']['totalCount']}"),
    ]
    body = []
    for i, (label, value) in enumerate(rows):
        y = 74 + i * 30
        body.append(f'<g class="fade" style="animation-delay:{i*120}ms">'
                    f'<circle cx="30" cy="{y-5}" r="4" fill="url(#g)"/>'
                    f'<text x="44" y="{y}" font-size="14" class="muted">{label}</text>'
                    f'<text x="300" y="{y}" font-size="15" font-weight="700">{value}</text></g>')
    # contributions per year mini bars
    mx = max(years.values()) or 1
    x0, base_y, bw = 395, 208, 14
    body.append(f'<text x="{x0}" y="62" font-size="12" class="muted">per year</text>')
    for i, (year, val) in enumerate(sorted(years.items())):
        h = max(2, val / mx * 120)
        x = x0 + i * (bw + 6)
        body.append(f'<rect class="grow" style="animation-delay:{300+i*100}ms" x="{x}" y="{base_y-h:.1f}" width="{bw}" height="{h:.1f}" rx="3" fill="url(#g)"><title>{year}: {val}</title></rect>'
                    f'<text x="{x+bw/2}" y="{base_y+14}" font-size="9" text-anchor="middle" class="muted">{str(year)[2:]}</text>')
    return card(theme, 495, 235, "GitHub activity", "\n".join(body))


def languages_card(theme, base):
    c, colors = Counter(), {}
    for r in base["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            if name not in IGNORED_LANGS:
                c[name] += e["size"]
                colors[name] = e["node"]["color"] or "#8b949e"
    total = sum(c.values())
    top = c.most_common(8)
    other = total - sum(v for _, v in top)
    t = THEMES[theme]
    body, x = [], 24
    width = 447
    body.append(f'<rect x="24" y="56" width="{width}" height="10" rx="5" fill="{t["grid"]}"/>')
    body.append('<clipPath id="bar"><rect x="24" y="56" width="447" height="10" rx="5"/></clipPath><g clip-path="url(#bar)" class="growx">')
    for name, v in top:
        w = v / total * width
        body.append(f'<rect x="{x:.2f}" y="56" width="{w:.2f}" height="10" fill="{colors[name]}"/>')
        x += w
    body.append("</g>")
    for i, (name, v) in enumerate(top + ([("Other", other)] if other else [])):
        col, row = i % 2, i // 2
        px, py = 24 + col * 230, 96 + row * 28
        pct = v / total * 100
        color = colors.get(name, t["muted"])
        body.append(f'<g class="fade" style="animation-delay:{200+i*90}ms"><circle cx="{px+6}" cy="{py-5}" r="6" fill="{color}"/>'
                    f'<text x="{px+20}" y="{py}" font-size="14">{escape(name)}</text>'
                    f'<text x="{px+200}" y="{py}" font-size="13" text-anchor="end" class="muted">{pct:.1f}%</text></g>')
    return card(theme, 495, 235, "Languages across all my repos", "\n".join(body))


def activity_card(theme, base):
    t = THEMES[theme]
    weeks = base["contributionsCollection"]["contributionCalendar"]["weeks"]
    vals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    dates = [w["contributionDays"][0]["date"] for w in weeks]
    W, H, L, R, T, B = 1000, 280, 50, 24, 80, 40
    pw, ph = W - L - R, H - T - B
    mx = max(vals) or 1
    pts = [(L + i * pw / (len(vals) - 1), T + ph - v / mx * ph) for i, v in enumerate(vals)]

    def smooth(points):
        d = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            cx = (x0 + x1) / 2
            d += f" C{cx:.1f},{y0:.1f} {cx:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
        return d

    line = smooth(pts)
    body = []
    for k in range(5):
        y = T + ph * k / 4
        body.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" stroke="{t["grid"]}"/>'
                    f'<text x="{L-10}" y="{y+4:.1f}" font-size="11" text-anchor="end" class="muted">{round(mx*(4-k)/4)}</text>')
    seen = set()
    for i, d in enumerate(dates):
        month = d[:7]
        if month not in seen and int(d[8:]) <= 7:
            seen.add(month)
            label = dt.date.fromisoformat(d).strftime("%b")
            body.append(f'<text x="{pts[i][0]:.1f}" y="{H-16}" font-size="11" text-anchor="middle" class="muted">{label}</text>')
    body.append(f'<path class="fade" style="animation-delay:600ms" d="{line} L{pts[-1][0]:.1f},{T+ph} L{pts[0][0]:.1f},{T+ph} Z" fill="url(#area)"/>')
    body.append(f'<path class="draw" pathLength="1" d="{line}" fill="none" stroke="url(#g)" stroke-width="2.5" stroke-linecap="round"/>')
    peak = max(range(len(vals)), key=vals.__getitem__)
    px, py = pts[peak]
    body.append(f'<g class="fade" style="animation-delay:1.8s"><circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{t["accent2"]}" stroke="{t["card"]}" stroke-width="2"/>'
                f'<text x="{px:.1f}" y="{py-12:.1f}" font-size="12" font-weight="700" text-anchor="middle">peak week · {vals[peak]}</text></g>')
    total = base["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    body.append(f'<text x="{W-R}" y="36" font-size="13" text-anchor="end" class="muted">{total:,} contributions · weekly, last 12 months</text>')
    return card(theme, W, H, "Contribution activity", "\n".join(body))


def main():
    base, years = fetch()
    OUT.mkdir(exist_ok=True)
    for theme in THEMES:
        (OUT / f"stats-{theme}.svg").write_text(stats_card(theme, base, years))
        (OUT / f"languages-{theme}.svg").write_text(languages_card(theme, base))
        (OUT / f"activity-{theme}.svg").write_text(activity_card(theme, base))
    print("cards written to", OUT)


if __name__ == "__main__":
    main()
