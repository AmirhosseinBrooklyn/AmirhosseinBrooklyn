from datetime import date, datetime
from html import escape
import math
import re
import textwrap
import unicodedata

PALETTE = ("#a97bff", "#f1e05a", "#58a6ff", "#f78166", "#7b83c4", "#89929b")
THEMES = {
    "dark": ("#e6edf3", "#919ba8", "#30363d"),
    "light": ("#1f2328", "#59636e", "#d1d9e0"),
}


# Shared chart styling

def card(title, subtitle, description, theme, body):
    foreground, muted, border = THEMES[theme]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="450" height="310" viewBox="0 0 450 310" role="img">
  <title>{escape(title)}</title>
  <desc>{escape(description)}</desc>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif; fill: {foreground}; }}
    .muted {{ fill: {muted}; }}
    .grid {{ stroke: {border}; fill: none; }}
    .enter {{ animation: fade .9s ease both; }}
    @keyframes fade {{ from {{ opacity: .65; }} to {{ opacity: 1; }} }}
    @media (prefers-reduced-motion: reduce) {{ .enter {{ animation: none; }} }}
  </style>
  <rect x=".5" y=".5" width="449" height="309" rx="10" class="grid"/>
  <text x="24" y="32" font-size="15" font-weight="600">{escape(title)}</text>
  <text x="24" y="53" class="muted" font-size="11">{escape(subtitle)}</text>
{body}
</svg>
"""


# Language footprint

def donut(language_bytes, updated, theme):
    languages = sorted(
        ((name, size) for name, size in language_bytes.items() if size > 0),
        key=lambda item: (-item[1], item[0]),
    )
    total = sum(size for _, size in languages)
    slices = languages[:5]
    if len(languages) > 5:
        slices.append(("Other", sum(size for _, size in languages[5:])))

    body = []
    circumference = math.tau * 68
    offset = 0.0
    description = []
    for index, ((name, size), color) in enumerate(zip(slices, PALETTE)):
        share = size / total
        length = share * circumference
        gap = min(3, length * .25) if len(slices) > 1 else 0
        y = 98 + index * 26
        body.extend((
            f'  <circle cx="116" cy="158" r="68" fill="none" stroke="{color}" stroke-width="23" '
            f'stroke-dasharray="{length - gap:.3f} {circumference:.3f}" stroke-dashoffset="{-offset:.3f}" '
            'transform="rotate(-90 116 158)" class="enter"/>',
            f'  <rect x="223" y="{y - 8}" width="8" height="8" rx="2" fill="{color}"/>',
            f'  <text x="241" y="{y}" font-size="13">{escape(name)}</text>',
            f'  <text x="417" y="{y}" text-anchor="end" font-size="13" class="muted">{share:.1%}</text>',
        ))
        description.append(f"{name}: {share:.1%}")
        offset += length
    if not languages:
        body.append('  <text x="225" y="158" text-anchor="middle" class="muted">No public language data</text>')
    else:
        body.extend((
            f'  <text x="116" y="156" text-anchor="middle" font-size="24" font-weight="600">{len(languages)}</text>',
            '  <text x="116" y="177" text-anchor="middle" class="muted" font-size="11">languages</text>',
        ))
    stamp = date.fromisoformat(updated).strftime("%d %b %Y")
    body.extend((
        '  <text x="24" y="274" class="muted" font-size="11">Forks excluded. Percentages are based on code size.</text>',
        f'  <text x="24" y="291" class="muted" font-size="10">Updated {stamp}</text>',
    ))
    return card("Language footprint", "Public original repositories · by code size",
                ". ".join(description) or "No public language data", theme, "\n".join(body))


# Collaboration radar

def radar(values, repository_count, theme):
    metrics = [*values.items(), ("Public repos", repository_count)]
    peak = max(value for _, value in metrics)
    maximum = max(100, 10 ** math.ceil(math.log10(max(1, peak))))
    center_x, center_y, radius = 225, 166, 65

    def point(index, level=1):
        angle = math.tau * index / len(metrics) - math.pi / 2
        return center_x + math.cos(angle) * radius * level, center_y + math.sin(angle) * radius * level

    def polygon(points):
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)

    body = []
    for level in (.25, .5, .75, 1):
        outline = polygon(point(index, level) for index in range(len(metrics)))
        body.append(f'  <polygon points="{outline}" class="grid" stroke-dasharray="3 4"/>')

    vertices = []
    for index, (label, value) in enumerate(metrics):
        x, y = point(index)
        body.append(f'  <line x1="{center_x}" y1="{center_y}" x2="{x:.2f}" y2="{y:.2f}" class="grid"/>')
        x, y = point(index, 1.29)
        body.extend((
            f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" font-size="12">{escape(label)}</text>',
            f'  <text x="{x:.2f}" y="{y + 15:.2f}" text-anchor="middle" font-weight="600" font-size="13">{value:,}</text>',
        ))
        vertices.append(point(index, math.log1p(value) / math.log1p(maximum)))

    body.append(f'  <polygon points="{polygon(vertices)}" fill="#3fb950" fill-opacity=".20" '
                'stroke="#3fb950" stroke-width="2" class="enter"/>')
    for x, y in vertices:
        body.append(f'  <circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="#3fb950"/>')
    body.extend((
        '  <text x="24" y="274" class="muted" font-size="10">Commits, issues, PRs and reviews cover the past 365 days.</text>',
        f'  <text x="24" y="291" class="muted" font-size="10">Log scale 0–{maximum:,}. Public repo count includes forks.</text>',
    ))
    description = ". ".join(f"{label}: {value:,}" for label, value in metrics)
    return card("Collaboration radar", "Public GitHub data · logarithmic scale",
                description, theme, "\n".join(body))


# Featured project cards

def is_rtl(text):
    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in ("R", "AL"):
            return True
        if direction == "L":
            return False
    return False


def project_card(repo, theme):
    foreground, muted, border = THEMES[theme]
    text = " ".join((repo["description"] or "No description yet.").split())
    lines = textwrap.wrap(text, 58, max_lines=3, placeholder="…")
    side = 'x="426" direction="rtl"' if is_rtl(text) else 'x="24"'
    description = "\n".join(
        f'  <text {side} y="{61 + index * 20}" class="muted" font-size="13">{escape(line)}</text>'
        for index, line in enumerate(lines))

    language = repo["primaryLanguage"]
    stars = f'★ {repo["stargazerCount"]:,}'
    if language:
        footer = (f'  <circle cx="29" cy="130" r="5" fill="{language["color"] or muted}"/>\n'
                  f'  <text x="41" y="134" font-size="12" xml:space="preserve">'
                  f'{escape(language["name"])}  ·  {stars}</text>')
    else:
        footer = f'  <text x="24" y="134" font-size="12">{stars}</text>'
    pushed = datetime.fromisoformat(repo["pushedAt"].replace("Z", "+00:00")).strftime("%d %b %Y")
    origin = ""
    if repo["isFork"]:
        parent = (repo["parent"] or {}).get("nameWithOwner")
        label = f"Fork of {parent}" if parent and len(parent) < 32 else "Fork"
        origin = f'  <text x="426" y="32" text-anchor="end" class="muted" font-size="11">{escape(label)}</text>\n'
    # The 10px below the border keeps stacked cards apart on phones.
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="450" height="164" viewBox="0 0 450 164" role="img">
  <title>{escape(repo["name"])}</title>
  <desc>{escape(text)}</desc>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Tahoma, sans-serif; fill: {foreground}; }}
    .muted {{ fill: {muted}; }}
  </style>
  <rect x=".5" y=".5" width="449" height="153" rx="10" fill="none" stroke="{border}"/>
  <text x="24" y="32" font-size="15" font-weight="600">{escape(repo["name"])}</text>
{origin}{description}
{footer}
  <text x="426" y="134" text-anchor="end" class="muted" font-size="11">Updated {pushed}</text>
</svg>
"""


# Write files

def write_project_cards(directory, projects):
    expected = set()
    for repo in projects:
        for theme in THEMES:
            path = directory / f"project-{repo['name']}-{theme}.svg"
            path.write_text(project_card(repo, theme), encoding="utf-8")
            expected.add(path)
    for path in directory.glob("project-*.svg"):
        if path not in expected:
            path.unlink()


def write_if_changed(path, svg):
    """Skip a chart whose only difference is its date stamp, so quiet days need no commit."""
    def undated(text):
        return re.sub(r"Updated \d{2} \w{3} \d{4}", "", text)

    if not path.exists() or undated(path.read_text(encoding="utf-8")) != undated(svg):
        path.write_text(svg, encoding="utf-8")


def write_charts(directory, data):
    for theme in THEMES:
        write_if_changed(directory / f"languages-{theme}.svg",
                         donut(data["languages"], data["date"], theme))
        write_if_changed(directory / f"radar-{theme}.svg",
                         radar(data["contributions"], data["public_repos"], theme))
