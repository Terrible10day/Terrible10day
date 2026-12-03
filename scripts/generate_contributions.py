#!/usr/bin/env python3
"""Generate a monochrome terminal-style GitHub contribution heatmap SVG for the current year."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Terrible10day")
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "contributions.svg"

LEVEL_COLORS = {
    "NONE": "#161616",
    "FIRST_QUARTILE": "#4a4a4a",
    "SECOND_QUARTILE": "#828282",
    "THIRD_QUARTILE": "#bfbfbf",
    "FOURTH_QUARTILE": "#ffffff",
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def get_token() -> str:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL).strip()
        if out:
            return out
    except Exception:
        pass
    raise RuntimeError("Missing GITHUB_TOKEN environment variable (and `gh auth token` failed).")


def fetch_calendar(username: str, year: int, token: str) -> dict:
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps(
        {
            "query": query,
            "variables": {
                "login": username,
                "from": f"{year}-01-01T00:00:00Z",
                "to": f"{year}-12-31T23:59:59Z",
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "rafiyev-profile-contrib-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render_svg(calendar: dict, year: int, updated_date: str) -> str:
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]

    width = 860
    height = 224
    cell = 11
    gap = 3
    step = cell + gap
    grid_x = 64
    grid_y = 84

    font = "'JetBrains Mono','Fira Code',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Contribution activity in {year}">',
        f'  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0a0a0a" stroke="#262626"/>',
        f'  <rect x="1" y="1" width="{width - 2}" height="34" rx="9.5" fill="#121212"/>',
        f'  <rect x="1" y="25" width="{width - 2}" height="10" fill="#121212"/>',
        f'  <line x1="1" y1="35" x2="{width - 1}" y2="35" stroke="#222222"/>',
        '  <circle cx="22" cy="18" r="5" fill="#3a3a3a"/>',
        '  <circle cx="40" cy="18" r="5" fill="#525252"/>',
        '  <circle cx="58" cy="18" r="5" fill="#737373"/>',
        f'  <text x="80" y="22" font-family="{font}" font-size="12" fill="#e5e5e5">$ contrib --year {year} --auto</text>',
        f'  <text x="{width - 22}" y="22" text-anchor="end" font-family="{font}" font-size="12" fill="#a3a3a3">{total} contributions in {year}</text>',
    ]

    # Month labels
    last_month = None
    last_label_x = -100
    for w_idx, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        if not days:
            continue
        # Pick the first day in the week that belongs to `year`
        target_day = next((d for d in days if d["date"].startswith(f"{year}-")), days[0])
        month = int(target_day["date"][5:7])
        if month != last_month:
            x = grid_x + w_idx * step
            if x - last_label_x >= 32:
                parts.append(
                    f'  <text x="{x}" y="{grid_y - 12}" font-family="{font}" font-size="10" fill="#737373">{MONTH_NAMES[month - 1]}</text>'
                )
                last_label_x = x
            last_month = month

    # Day-of-week labels (Mon, Wed, Fri)
    for row_idx, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = grid_y + row_idx * step + 9
        parts.append(f'  <text x="{grid_x - 10}" y="{y}" text-anchor="end" font-family="{font}" font-size="10" fill="#737373">{label}</text>')

    # Contribution grid
    for w_idx, week in enumerate(weeks):
        for day in week.get("contributionDays", []):
            d_obj = dt.date.fromisoformat(day["date"])
            # GitHub calendar rows: Sunday=0 .. Saturday=6
            row = (d_obj.weekday() + 1) % 7
            x = grid_x + w_idx * step
            y = grid_y + row * step
            fill = LEVEL_COLORS.get(day["contributionLevel"], "#161616")
            stroke = "#242424" if day["contributionLevel"] == "NONE" else "none"
            stroke_attr = f' stroke="{stroke}" stroke-width="0.6"' if stroke != "none" else ""
            parts.append(
                f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{fill}"{stroke_attr}>'
                f'<title>{day["date"]}: {day["contributionCount"]} contributions</title></rect>'
            )

    # Footer: last updated + legend
    footer_y = height - 18
    parts.append(
        f'  <text x="24" y="{footer_y}" font-family="{font}" font-size="10" fill="#666666">auto-updated: {updated_date} UTC</text>'
    )
    legend_x = width - 178
    parts.append(f'  <text x="{legend_x - 8}" y="{footer_y}" text-anchor="end" font-family="{font}" font-size="10" fill="#737373">Less</text>')
    for idx, color in enumerate(["#161616", "#4a4a4a", "#828282", "#bfbfbf", "#ffffff"]):
        lx = legend_x + idx * (cell + 4)
        stroke_attr = ' stroke="#242424" stroke-width="0.6"' if idx == 0 else ""
        parts.append(f'  <rect x="{lx}" y="{footer_y - 9}" width="{cell}" height="{cell}" rx="2" fill="{color}"{stroke_attr}/>')
    parts.append(
        f'  <text x="{legend_x + 5 * (cell + 4) + 6}" y="{footer_y}" font-family="{font}" font-size="10" fill="#737373">More</text>'
    )

    parts.append("</svg>\n")
    return "\n".join(parts)


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    year = now.year
    updated_date = now.strftime("%Y-%m-%d")

    token = get_token()
    calendar = fetch_calendar(USERNAME, year, token)
    svg = render_svg(calendar, year, updated_date)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} ({year}: {calendar['totalContributions']} contributions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
