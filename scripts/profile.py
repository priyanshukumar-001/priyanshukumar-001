"""Render the public profile cards using only Python's standard library."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from urllib.error import URLError
from html import escape
from html.parser import HTMLParser
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

USER = "priyanshukumar-001"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
DAY = timedelta(days=1)
COLORS = ["#202840", "#53478c", "#8767dc", "#b09cff", "#71e2cf"]


def fetch(url):
    request = Request(url, headers={"User-Agent": "public-profile-renderer"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode()


def api(path):
    return json.loads(fetch("https://api.github.com" + path))


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.levels = {}
        self.values = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "td" and "data-date" in fields:
            day = date.fromisoformat(fields["data-date"])
            self.cells[fields["id"]] = day
            self.levels[day] = int(fields["data-level"])
        if tag == "tool-tip":
            self.current = self.cells.get(fields.get("for"))

    def handle_data(self, data):
        if self.current and "contribution" in data:
            count = data.split()[0].replace(",", "")
            self.values[self.current] = 0 if count == "No" else int(count)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.current = None


def calendar(query=""):
    parser = Calendar()
    parser.feed(fetch(f"https://github.com/users/{USER}/contributions{query}"))
    if not parser.values or len(parser.values) != len(parser.cells):
        raise ValueError("Incomplete GitHub calendar")
    return parser


def streaks(history):
    run = longest = current = 0
    last = max(history)
    for day in sorted(history):
        if history[day]:
            run += 1
            longest = max(longest, run)
        elif day != last:
            run = 0
        current = run
    return current, longest


def text(x, y, label, size=16, color="#b9c6e1", weight=400, align="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{align}">{escape(str(label))}</text>')


def save(name, height, title, elements):
    root = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1080" height="{height}" '
            f'viewBox="0 0 1080 {height}" font-family="Segoe UI,Arial,sans-serif" role="img">'
            f'<title>{escape(title)}</title>')
    (ASSETS / name).write_text("\n".join([root, *elements, "</svg>"]) + "\n", encoding="utf-8")


def stats(profile, recent, history, languages):
    current, longest = streaks(history)
    total = sum(recent.values())
    days = sum(n > 0 for n in recent.values())
    cards = []
    for x, w, title, accent in [(0, 338, "Public GitHub stats", "#b6a2ff"),
                                 (351, 330, "Contribution streak", "#ffac95"),
                                 (694, 386, "Top languages", "#71e2cf")]:
        cards.append(f'<rect x="{x+1}" y="1" width="{w-2}" height="230" rx="18" fill="#10172c" stroke="#2b3654"/>')
        cards.append(text(x+23, 38, title, 22, accent, 700))
    cards.extend([
        text(23, 98, f"{total:,}", 46, "white", 700),
        text(23, 125, "Contributions · past year"),
        text(23, 164, f"{days} active days", 18, "#dfd9ff", 600),
        text(23, 198, f"{profile['public_repos']} public repositories", 18, "#dfd9ff", 600),
        text(374, 98, f"{current} day{'s' if current != 1 else ''}", 44, "white", 700),
        text(374, 125, "Current public streak"),
        text(374, 164, f"Longest · {longest} days", 18, "#ffd5ca", 600),
        text(374, 198, f"Updated {max(recent):%d %b %Y}", 15)
    ])
    palette = ["#a58aff", "#60d9c8", "#ffa989", "#6aabff", "#f5d779"]
    for index, (name, count) in enumerate(languages.most_common(5)):
        y = 72 + index * 29
        share = count / languages.total()
        width = round(97 * count / max(languages.values()), 1)
        cards.extend([text(717, y, name, 16, "#eef2ff", 500),
                      f'<rect x="893" y="{y-10}" width="97" height="9" rx="4" fill="#27324d"/>',
                      f'<rect x="893" y="{y-10}" width="{width}" height="9" rx="4" fill="{palette[index]}"/>',
                      text(1057, y, f"{share:.1%}", 15, "#eef2ff", 600, "end")])
    cards.append(text(717, 216, "Code bytes in original public projects", 13))
    save("stats.svg", 232, f"{total} contributions · {current} day streak · Top languages", cards)


def snake(recent, levels):
    # Visit every day once, alternating direction in each week.
    start = min(recent)
    start -= timedelta(days=(start.weekday()+1) % 7)
    weeks = (max(recent)-start).days // 7 + 1
    points = []
    blocks = []
    step = min(19, 987 // (weeks-1))
    origin = 1052 - (weeks-1)*step
    targets = []
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        blocks.append(text(origin-16, 94+row*19, label, 14, align="end"))
    for week in range(weeks):
        sunday = start + timedelta(weeks=week)
        x = origin + week*step
        if sunday.day <= 7 and x < 1040:
            blocks.append(text(x-6, 68, sunday.strftime("%b"), 15))
        for row in (range(7) if week % 2 == 0 else reversed(range(7))):
            day = start + timedelta(days=week*7 + row)
            y = 89 + row*19
            if day not in recent:
                continue
            points.append(f"{x},{y}")
            n = recent[day]
            fill = COLORS[levels[day]]
            blocks.append(f'<rect x="{x-7}" y="{y-7}" width="14" height="14" rx="3" fill="{fill}"/>')
            label = f"{n:,} contribution{'' if n == 1 else 's'} on {day:%b %d, %Y}"
            left = max(8, min(798, x-137))
            targets.append((day, f'<g class="day" tabindex="0" aria-label="{label}">'
                            f'<rect class="hit" x="{x-8}" y="{y-8}" width="16" height="16" rx="3" fill="transparent"/>'
                            f'<g class="tip" transform="translate({left} {y-49})">'
                            '<rect width="274" height="34" rx="8" fill="#f4f5ff"/>'
                            + text(137, 22, label, 15, "#111a35", 600, "middle") + '</g></g>'))
    blocks.append(text(24, 247, "Public activity", 14))
    blocks.append(text(866, 247, "Less", 14))
    for i, color in enumerate(COLORS):
        blocks.append(f'<rect x="{908+i*20}" y="235" width="14" height="14" rx="3" fill="{color}"/>')
    blocks.append(text(1014, 247, "More", 14))
    path = "M" + " L".join(points + [f"1210,{y}"])
    title = f"{sum(recent.values()):,} contributions in the last year"
    elements = ['<style>.tip{display:none;pointer-events:none}.day:hover .tip,.day:focus .tip{display:block}'
                '.day:hover .hit,.day:focus .hit{stroke:white;stroke-width:2}.day{outline:none}'
                '@media(prefers-reduced-motion:reduce){.snake{display:none}}</style>',
                '<rect width="1080" height="268" rx="18" fill="#10172c"/>',
                text(24, 35, title, 23, "#b6a2ff", 700),
                text(1058, 35, f"{min(recent):%d %b %Y} – {max(recent):%d %b %Y}", 15, "#b9c6e1", 400, "end"),
                *blocks, f'<path id="route" d="{path}" fill="none"/>',
                '<g class="snake" pointer-events="none">']
    for i in reversed(range(9)):
        radius = 8-i*.45
        eyes = '<path stroke="#10172c" stroke-width="2.8" stroke-linecap="round" d="M2 -3h.1M2 3h.1"/>' if i == 0 else ""
        elements.append(f'<g opacity="{1-i*.078:.2f}"><circle r="{radius}" fill="#ffbf94"/>{eyes}'
                        f'<animateMotion dur="32s" rotate="auto" begin="{i*.061}s" repeatCount="indefinite">'
                        '<mpath xlink:href="#route"/></animateMotion></g>')
    elements.append('</g>')
    elements.extend(markup for day, markup in sorted(targets))
    save("snake.svg", 268, title, elements)


def leetcode_days(today):
    # Calendar keys are UTC midnights. Request older years only for very long runs.
    days = set()
    year = None
    while True:
        query = """query Calendar($year: Int) {
          matchedUser(username: "priyanshupvt") {
            userCalendar(year: $year) { submissionCalendar }
          }
        }"""
        request = Request(
            "https://leetcode.com/graphql/",
            data=json.dumps({"query": query, "variables": {"year": year}}).encode(),
            headers={"Content-Type": "application/json",
                     "Referer": "https://leetcode.com/u/priyanshupvt/",
                     "User-Agent": "GitHub-Profile-Calendar/1.0"},
        )
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
        data = result["data"]["matchedUser"]["userCalendar"]
        calendar_data = json.loads(data["submissionCalendar"])
        if not calendar_data:
            raise ValueError("Empty LeetCode calendar")
        days.update(datetime.fromtimestamp(int(key), timezone.utc).date()
                    for key, count in calendar_data.items() if count > 0)
        # A rolling calendar can truncate a streak at its oldest edge.
        first = min(days)
        if (today - first).days < 360:
            break
        end = today if today in days else today - DAY
        if current_run(days, today) != (end - first).days + 1:
            break
        previous = (first - DAY).year
        if previous == year or previous < 2011:
            break
        year = previous
    return days


def current_run(days, today):
    # Today's submission can still arrive before midnight UTC.
    end = today if today in days else today - DAY
    length = 0
    while end - length * DAY in days:
        length += 1
    return length


def leetcode_card():
    today = datetime.now(timezone.utc).date()
    days = leetcode_days(today)
    length = current_run(days, today)
    label = f"{length} day" if length == 1 else f"{length} days"
    parts = [
        '<rect x="1" y="1" width="1078" height="110" rx="18" fill="#10172c" stroke="#2b3654"/>',
        '<path d="M46 34L25 55L45 76" stroke="#ffb956" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',
        '<path d="M43 55H62" stroke="#fff" stroke-width="6" stroke-linecap="round"/>',
        text(82, 45, "LeetCode streak", 21, "#ffc065", 700),
        text(82, 83, label, 32, "#ffffff", 700),
        text(351, 35, "Submission activity", 16, "#dfd9ff", 600),
        text(1052, 35, f"{today - 13*DAY:%d %b} – {today:%d %b %Y} UTC", 15, "#b9c6e1", 400, "end"),
    ]
    for i in range(14):
        day = today - (13 - i) * DAY
        x = 351 + 51 * i
        active = day in days
        fill = "#ffbf66" if active else "#27324d"
        parts.append(f'<rect x="{x}" y="51" width="38" height="35" rx="8" fill="{fill}"/>')
        parts.append(text(x+19, 74, day.day, 16, "#10172c" if active else "#bbc6dd", 700, "middle"))
    save("leetcode.svg", 112, f"Current LeetCode streak: {label}", parts)
    print("Current LeetCode streak:", label)


def update_image_links():
    # GitHub can serve a cached image after a successful workflow run.
    readme = ASSETS.parent / "README.md"
    content = readme.read_text(encoding="utf-8")
    for stem in ("stats", "snake", "leetcode"):
        source = ASSETS / f"{stem}.svg"
        if not source.exists():
            continue
        version = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
        target = ASSETS / f"{stem}-{version}.svg"
        pattern = rf'\./assets/{stem}(?:-[0-9a-f]{{12}})?\.svg(?:\?v=[0-9a-f]+)?'
        content, matches = re.subn(pattern, f"./assets/{target.name}", content)
        if matches != 1:
            raise ValueError(f"Expected one README image for {stem}")
        if stem == "snake":
            content, links = re.subn(r'@main/assets/snake(?:-[0-9a-f]{12})?\.svg',
                                     f"@main/assets/{target.name}", content)
            if links != 1:
                raise ValueError("Expected one interactive calendar link")
        source.replace(target)
        for old in ASSETS.glob(f"{stem}-*.svg"):
            if old != target and re.fullmatch(rf"{stem}-[0-9a-f]{{12}}\.svg", old.name):
                old.unlink()
    readme.write_text(content, encoding="utf-8")


def github_cards():
    profile = api(f"/users/{USER}")
    graph = calendar()
    recent = graph.values
    history = {}
    for year in range(int(profile["created_at"][:4]), min(recent).year+1):
        history.update(calendar(f"?from={year}-01-01&to={year}-12-31").values)
    history.update(recent)
    languages = Counter()
    page = 1
    while True:
        repos = api(f"/users/{USER}/repos?per_page=100&page={page}")
        for repo in repos:
            if not repo["fork"] and repo["name"] != USER:
                languages.update(api(f"/repos/{USER}/{repo['name']}/languages"))
        if len(repos) < 100:
            break
        page += 1
    print(max(recent), sum(recent.values()), streaks(history), languages.most_common(5))
    stats(profile, recent, history, languages)
    snake(recent, graph.levels)

if __name__ == "__main__":
    updated = False
    for render in (github_cards, leetcode_card):
        try:
            render()
            updated = True
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            print(f"::warning::{render.__name__} unavailable ({type(error).__name__}). Keeping previous cards.")
    if not updated:
        raise RuntimeError("Both public calendars are unavailable")
    update_image_links()
