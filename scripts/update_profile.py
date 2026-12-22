"""Regenerate README.md and the panel SVG slices from public GitHub data.

Run: GITHUB_TOKEN=... python scripts/update_profile.py
"""
import collections
import datetime as dt
import html
import json
import os
import pathlib
import re
import urllib.error
import urllib.request

USER = "danitrrga"
ROOT = pathlib.Path(__file__).resolve().parent.parent
WIDTH = 55  # characters per panel line
CHAR, LINE, PAD = 9.6, 20, 24  # px

PANEL = """\
daniel@tarraga ─────────────────────────────────────────
. Role: ................. Student, Cofounder of Castalia
. Studies: ............ Applied Physics & Maths, TU/e
. Location: .................. Eindhoven, Netherlands
. Languages.Code: ................. Python, TypeScript
. Languages.Real: .................... Spanish, English

- Building ─────────────────────────────────────────────
. plasma: ....... one setup for coding agents everywhere
. apex: ........... takes a change from idea to merged PR
. castalia: ..... AI tutor that prepares you for lectures
""".splitlines()

# An SVG shown as an image cannot hold links, so the panel is cut into stacked
# slices and each slice gets its own. (name, first panel line, link)
SLICES = [
    ("header", 0, "https://danitrrga.com"),
    ("about", 1, None),
    ("plasma", 8, f"https://github.com/{USER}/plasma"),
    ("apex", 9, f"https://github.com/{USER}/apex"),
    ("rest", 10, None),
]

LINKS = [
    ("plasma", f"https://github.com/{USER}/plasma"),
    ("apex", f"https://github.com/{USER}/apex"),
    ("danitrrga.com", "https://danitrrga.com"),
    ("YouTube", "https://www.youtube.com/@danitrrgacc"),
    ("X", "https://x.com/danitrrga_"),
    ("Instagram", "https://instagram.com/danitrrga"),
]

THEMES = {
    "dark": dict(bg="#161b22", text="#c9d1d9", key="#ffa657", value="#a5d6ff", dots="#616e7f",
                 bar=("#a5d6ff", "#ffa657", "#3fb950", "#616e7f")),
    "light": dict(bg="#f6f8fa", text="#24292f", key="#953800", value="#0a3069", dots="#8c959f",
                  bar=("#0969da", "#bc4c00", "#1a7f37", "#8c959f")),
}


def api(path):
    """GET an endpoint; list endpoints are followed through all their pages."""
    url = f"https://api.github.com/{path}"
    items = []
    while url:
        request = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "profile-readme",
        })
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
            next_link = re.search(r'<([^>]+)>; rel="next"', response.headers.get("Link") or "")
        if isinstance(data, dict):
            return data
        items += data
        url = next_link and next_link.group(1)
    return items


def collect():
    repos = [r for r in api(f"users/{USER}/repos?type=owner&per_page=100") if not r["private"]]
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    commits, sizes = 0, collections.Counter()
    for repo in repos:
        if repo["fork"] or repo["name"].lower() == USER:
            continue
        sizes.update(api(f"repos/{repo['full_name']}/languages"))
        try:
            commits += len(api(f"repos/{repo['full_name']}/commits?author={USER}&since={since}&per_page=100"))
        except urllib.error.HTTPError as error:
            if error.code != 409:  # 409 = empty repository
                raise
    stats = [
        ("public repos", len(repos)),
        ("stars", sum(r["stargazers_count"] for r in repos)),
        ("commits, 30 days", commits),
    ]
    # Whole percentages, so a few changed bytes do not change the image.
    total = sum(sizes.values()) or 1
    languages = [(name, round(100 * size / total)) for name, size in sizes.most_common(3)]
    languages = [(name, share) for name, share in languages if share]
    rest = 100 - sum(share for _, share in languages)
    if rest > 0:
        languages.append(("Other", rest))
    return stats, languages


def align(line):
    """Stretch or trim the dot leaders and rules so every row ends in the same column."""
    row = re.match(r"^(\. [^:]+: )\.+( .*)$", line)
    if row:
        head, tail = row.groups()
        return head + "." * (WIDTH - len(head) - len(tail)) + tail
    rule = re.match(r"^(.*?) ─+$", line)
    if rule:
        return f"{rule.group(1)} ".ljust(WIDTH, "─")
    return line


def span(cls, text):
    return f'<tspan class="{cls}">{html.escape(text)}</tspan>'


def colour(line):
    row = re.match(r"^(\. )([^:]+)(: )(\.+ )(.*)$", line)
    if row:
        prefix, key, colon, dots, value = row.groups()
        return span("dots", prefix) + span("key", key) + colon + span("dots", dots) + span("value", value)
    head = re.match(r"^(.*?)( ─+)$", line)
    if head:
        return html.escape(head.group(1)) + span("dots", head.group(2))
    return html.escape(line)


def stats_block(stats, languages, theme, top):
    """Three large numbers in columns, then a language bar with its legend."""
    inner = WIDTH * CHAR
    column = inner / len(stats)
    parts = []
    for i, (label, number) in enumerate(stats):
        x = PAD + column * (i + 0.5)
        parts.append(f'<text x="{x:.1f}" y="{top + 30}" class="number">{number:,}</text>')
        parts.append(f'<text x="{x:.1f}" y="{top + 52}" class="label">{html.escape(label)}</text>')
        if i:
            parts.append(f'<rect x="{PAD + column * i:.1f}" y="{top + 6}" width="1" height="48" '
                         f'fill="{theme["dots"]}" opacity="0.5"/>')
    bar = top + 74
    parts.append(f'<clipPath id="bar"><rect x="{PAD}" y="{bar}" width="{inner:.1f}" height="8" rx="4"/></clipPath>')
    x = PAD
    for (_, share), colour_ in zip(languages, theme["bar"]):
        width = inner * share / 100
        parts.append(f'<rect x="{x:.1f}" y="{bar}" width="{width:.1f}" height="8" fill="{colour_}" clip-path="url(#bar)"/>')
        x += width
        # 2px gap between segments
        parts.append(f'<rect x="{x - 2:.1f}" y="{bar}" width="2" height="8" fill="{theme["bg"]}"/>' if x < PAD + inner - 1 else "")
    x = PAD
    for (name, share), colour_ in zip(languages, theme["bar"]):
        label = f"{name} {share}%"
        parts.append(f'<circle cx="{x + 4:.1f}" cy="{bar + 27}" r="4" fill="{colour_}"/>')
        parts.append(f'<text x="{x + 14:.1f}" y="{bar + 31}" class="legend">{html.escape(label)}</text>')
        x += 14 + len(label) * 7.8 + 22
    return "\n".join(filter(None, parts))


def slices(lines, stats, languages, theme):
    """The panel drawn once, then windowed by viewBox into one SVG per slice."""
    width = round(WIDTH * CHAR + 2 * PAD)
    top = PAD + len(lines) * LINE + 12
    height = top + 110 + PAD
    texts = "\n".join(
        f'<text x="{PAD}" y="{PAD + 14 + i * LINE}" textLength="{len(line) * CHAR:.1f}" '
        f'lengthAdjust="spacingAndGlyphs">{colour(line)}</text>'
        for i, line in enumerate(lines) if line
    )
    body = f"""<style>
text {{ font: 16px Consolas, "SF Mono", Menlo, "DejaVu Sans Mono", monospace; fill: {theme["text"]}; white-space: pre; }}
.key {{ fill: {theme["key"]}; }} .value {{ fill: {theme["value"]}; }} .dots {{ fill: {theme["dots"]}; }}
.number {{ font-size: 30px; font-weight: bold; fill: {theme["value"]}; text-anchor: middle; }}
.label {{ font-size: 13px; fill: {theme["key"]}; text-anchor: middle; }}
.legend {{ font-size: 13px; }}
</style>
<rect width="{width}" height="{height}" rx="15" fill="{theme["bg"]}"/>
{texts}
{stats_block(stats, languages, theme, top)}"""
    edges = [0] + [PAD + first * LINE for _, first, _ in SLICES[1:]] + [height]
    return {
        name: f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{end - start}" '
              f'viewBox="0 {start} {width} {end - start}">\n{body}\n</svg>\n'
        for (name, _, _), start, end in zip(SLICES, edges, edges[1:])
    }


def readme(lines, stats, languages):
    def text(part):
        return " ".join(re.sub(r"\.{2,}|─+", "", line).strip() for line in part if line)

    images = []
    for i, (name, first, url) in enumerate(SLICES):
        end = SLICES[i + 1][1] if i + 1 < len(SLICES) else len(lines)
        alt = text(lines[first:end])
        if name == "rest":
            alt += " " + ", ".join(f"{number:,} {label}" for label, number in stats)
            alt += ". " + ", ".join(f"{language} {share}%" for language, share in languages)
        # Floats stack without the line-height gap GitHub leaves under inline images.
        image = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="panel/dark-{name}.svg">'
                 f'<img align="left" width="{round(WIDTH * CHAR + 2 * PAD)}" alt="{html.escape(alt)}" '
                 f'src="panel/light-{name}.svg"></picture>')
        images.append(f'<a href="{url}">{image}</a>' if url else image)
    links = " · ".join(f'<a href="{url}">{name}</a>' for name, url in LINKS)
    return f"""<p>{"".join(images)}</p>
<br clear="all">
<br>
<p>{links}</p>
"""


def main():
    stats, languages = collect()
    heading = "- Stats " + "─" * (WIDTH - len("- Stats "))
    lines = [align(line) for line in PANEL + ["", heading]]
    outputs = {"README.md": readme(lines, stats, languages)}
    for mode, theme in THEMES.items():
        for name, content in slices(lines, stats, languages, theme).items():
            outputs[f"panel/{mode}-{name}.svg"] = content
    (ROOT / "panel").mkdir(exist_ok=True)
    for name, content in outputs.items():
        (ROOT / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
