"""Render the profile's rolling contribution calendar as self-contained SVGs."""

import argparse
import calendar
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
COLORS = ["#699ac0", "#8795a9", "#adbccc", "#d8e5f0", "#ffffff"]
STEP = 20
DAY = timedelta(days=1)


def contributions():
    # With no fixed dates GitHub rolls both ends of the profile window each day.
    query = """
    query($owner: String!) {
      user(login: $owner) {
        contributionsCollection {
          hasAnyRestrictedContributions
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount contributionLevel } }
          }
        }
      }
    }"""
    variables = {"owner": os.environ["OWNER"]}
    request = Request("https://api.github.com/graphql",
                      json.dumps({"query": query, "variables": variables}).encode(),
                      {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                       "Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError(result["errors"])
    collection = result["data"]["user"]["contributionsCollection"]
    # Keep the last complete image if GitHub only returns public activity.
    if not collection["hasAnyRestrictedContributions"]:
        raise ValueError("No private activity visible. Check Profile > Contribution settings > Private contributions.")
    data = collection["contributionCalendar"]
    days = {}
    counts = {}
    for week in data["weeks"]:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            days[day] = LEVELS.index(item["contributionLevel"])
            counts[day] = item["contributionCount"]
    if not 365 <= len(days) <= 367 or len(days) != (max(days) - min(days)).days + 1:
        raise ValueError("Incomplete contribution calendar")
    if sum(counts.values()) != data["totalContributions"]:
        raise ValueError("Daily counts disagree with the calendar total")
    return days, counts


def sunday(day):
    return day - timedelta(days=day.isoweekday() % 7)


def symbols():
    # Build up the silhouette and lift the shadow as the daily level increases.
    shapes = []
    for level, color in enumerate(COLORS):
        scale = [0.68, 0.79, 0.9, 1, 1.1][level]
        opacity = 0.42 if level == 0 else 1
        shapes.append(f"""
  <rect id="b{level}" x="2" y="2" width="16" height="16" rx="3" fill="{color}" opacity="{opacity}"/>
  <g id="c{level}" opacity="{opacity}" transform="translate(0 10) scale(1 {scale}) translate(0 -10)">
    <path fill="{color}" d="M5 17a4.4 4.4 0 0 1-.5-8.77A5.85 5.85 0 0 1 16 8.6 4.24 4.24 0 0 1 15.2 17Z"/>
    <path fill="#233957" opacity="{[0.17, 0.35, 0.23, 0.13, 0.06][level]}" d="M1 14q1 1.8 4 .5 4-2 7 0 4 1 7-2 0 4.5-4 4.5H5q-3 0-4-3"/>
  </g>""")
    return "".join(shapes)


def grid(start, end, days, span, top):
    parts = [f'<g transform="translate(66 {top})">']
    for row, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(f'<text x="-10" y="{row * STEP + 15}" text-anchor="end">{name}</text>')
    week = sunday(start)
    x = 0
    while week < end:
        cells = []
        for row in range(7):
            day = week + row * DAY
            if not start <= day < end:
                continue
            if day.day == 1 or (day == start and day.day < 12):
                parts.append(f'<text x="{x + 1}" y="-13">{calendar.month_abbr[day.month]}</text>')
            cells.append(f'<use href="#d{days[day]}" y="{row * STEP}"><title>{day}</title></use>')
        if cells:
            delay = 0.55 + 4 * (x + STEP / 2) / span
            parts.append(f'<g transform="translate({x})" style="--at:{delay:.3f}s">{"".join(cells)}</g>')
        week += 7 * DAY
        x += STEP
    parts.append("""<g class="beam">
  <rect x="-11" width="22" height="140" fill="url(#light)"/>
  <path stroke="#fff5bf" stroke-width="2" d="M0 0V140"/>
  <use href="#spark" fill="#fff9d6"/>
  <circle cy="140" r="2.5" fill="#fff9d6"/>
</g></g>""")
    return "\n".join(parts)


def render(days, total, mobile):
    first, last = min(days), max(days)
    split = sunday(first) + 26 * 7 * DAY
    ranges = [(first, split), (split, last + DAY)] if mobile else [(first, last + DAY)]
    weeks = max((sunday(end - DAY) - sunday(start)).days // 7 + 1 for start, end in ranges)
    span = STEP * weeks
    width = span + 94
    height = 522 if mobile else 318
    center = width // 2
    headline = f'{total:,} contribution{"s" if total != 1 else ""} in the last year'
    as_of = f"{last:%b} {last.day}, {last.year}"
    period = f"{first:%b} {first.day}, {first.year} – {as_of}"
    caption = as_of if mobile else period
    panels = "\n".join(grid(start, end, days, span, 98 + i * 198) for i, (start, end) in enumerate(ranges))
    icons = "".join(f'<use href="#c{i}" x="{i * 27}"/>' for i in range(5))
    tiles = "\n".join(f'<g id="d{i}"><use class="box" href="#b{i}"/><use class="cloud" href="#c{i}"/></g>'
                      for i in range(5))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" id="still" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">{headline}, {period}</title>
<desc id="desc">A week per column, Sunday to Saturday. Faint blue clouds mark days without contributions. Gray clouds grow thicker and whiter with more activity.</desc>
<style>
text {{ font: 16px "Segoe UI", Helvetica, Arial, sans-serif; fill: #e0f3ff }}
.heading {{ font-size: {23 if mobile else 26}px; font-weight: 650; fill: white }}
.period {{ font-size: {17 if mobile else 18}px }}
.box, .beam {{ opacity: 0 }}
#still:target {{ --hide: none; --grow: none; --move: none }}
@media (prefers-reduced-motion: no-preference) {{
  .box {{ animation: var(--hide, vanish) .14s ease calc(var(--at) - .07s) both }}
  .cloud {{ animation: var(--grow, bloom) .24s ease-out calc(var(--at) - .07s) both; transform-origin: 10px 10px }}
  .beam {{ animation: var(--move, pass) 4s linear .55s both }}
}}
@keyframes vanish {{ from {{ opacity: 1 }} to {{ opacity: 0 }} }}
@keyframes bloom {{
  from {{ opacity: 0; transform: scale(.5) }}
  70% {{ opacity: 1; transform: scale(1.09) }}
  to {{ opacity: 1; transform: scale(1) }}
}}
@keyframes pass {{
  0% {{ transform: translateX(0); opacity: 0 }}
  2%, 98% {{ opacity: 1 }}
  100% {{ transform: translateX({span}px); opacity: 0 }}
}}
</style>
<defs>
  <linearGradient id="sky" x2="0" y2="1">
    <stop stop-color="#0c2348"/><stop offset=".73" stop-color="#195385"/><stop offset="1" stop-color="#347098"/>
  </linearGradient>
  <linearGradient id="light">
    <stop stop-color="#fff4ad" stop-opacity="0"/><stop offset=".5" stop-color="#fff4ad" stop-opacity=".5"/><stop offset="1" stop-color="#fff4ad" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="silver" x2="0" y2="1">
    <stop stop-color="#ffe9cc"/><stop offset=".3" stop-color="#ecc8c5"/><stop offset="1" stop-color="#889dcc"/>
  </linearGradient>
  <path id="spark" d="M0-9Q1-1 8 0Q1 1 0 9Q-1 1-8 0Q-1-1 0-9"/>
  <path id="bank" d="M-2 0V-61Q24-62 31-40C51-50 69-44 79-26Q101-36 120-18Q137-21 144-12Q178-14 216 0Z"/>
  <g id="horizon">
    <use href="#bank" fill="url(#silver)"/>
    <use href="#bank" fill="#92b4df" transform="translate(-10 10)"/>
    <use href="#bank" fill="#547db3" transform="translate(-35 21) scale(1.28 1)"/>
    <use href="#bank" fill="#285180" transform="translate(-66 28)"/>
  </g>
  <clipPath id="frame"><rect width="{width}" height="{height}" rx="12"/></clipPath>
{symbols()}
  {tiles}
</defs>
<g clip-path="url(#frame)">
<rect width="{width}" height="{height}" fill="url(#sky)"/>
<use href="#horizon" transform="translate(0 {height})"/>
<use href="#horizon" transform="translate({width} {height}) scale(-1.15 .89)"/>
<g transform="translate(45 37)">
  <circle cx="5" cy="-5" r="11" fill="#ffd680"/>
  <path stroke="#ffe4a1" stroke-width="2.4" stroke-linecap="round" d="M5-20v-3M16-16l2-2M20-5h3M-6-16l-2-2M16 6l2 2"/>
  <use href="#c4" transform="translate(-22 -9) scale(1.7)"/>
</g>
<text class="heading" x="83" y="46">{headline}</text>
<text class="period" x="{width - 28}" y="45" text-anchor="end">{caption}</text>
{panels}
<g transform="translate({center - 64} {height - 47})">
  <text x="-12" y="16" text-anchor="end">Less</text>{icons}<text x="140" y="16">More</text>
</g>
</g>
</svg>
"""


def update(include_commit):
    days, counts = contributions()
    total = sum(counts.values())
    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    files = [assets / "contribution-sky.svg", assets / "contribution-sky-mobile.svg"]
    if include_commit:
        today = datetime.now(timezone.utc).date()
        if max(days) != today:
            raise ValueError("GitHub has not returned today's calendar yet")
        # Compare before projecting. An unchanged calendar needs no commit.
        if all(path.exists() and path.read_text(encoding="utf-8") == render(days, total, mobile)
               for mobile, path in enumerate(files)):
            print("Calendar already up to date.")
            return
        # Start from GitHub on every run, never from a previously projected total.
        # Use GitHub's level for a matching count when available. The next
        # snapshot reconciles any change in the thresholds themselves.
        levels = {counts[day]: level for day, level in days.items()}
        days[today] = levels.get(counts[today] + 1, max(1, days[today]))
        print(f"GitHub returned {total}. Including the pending refresh commit gives {total + 1}.")
        total += 1
    for mobile, path in enumerate(files):
        path.write_text(render(days, total, mobile), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-commit", action="store_true",
                        help="Include the upcoming author contribution when publishing changed calendars.")
    update(parser.parse_args().include_commit)
