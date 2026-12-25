"""Render the public profile cards using only Python's standard library."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from urllib.error import URLError
from html import escape
from html.parser import HTMLParser
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

USER = "priyanshukumar-001"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
DAY = timedelta(days=1)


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
        self.values = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "td" and "data-date" in fields:
            day = date.fromisoformat(fields["data-date"])
            self.cells[fields["id"]] = day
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
    return parser.values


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
    (ASSETS / name).write_text("\n".join([root, *elements, "</svg>"]) + "\n", encoding="utf-8", newline="\n")


def leetcode_snapshot():
    query = """query Profile {
      matchedUser(username: "priyanshupvt") {
        submitStatsGlobal { acSubmissionNum { difficulty count } }
        userCalendar { submissionCalendar }
      }
    }"""
    user = leetcode_user(query)
    rows = user["submitStatsGlobal"]["acSubmissionNum"]
    counts = {row["difficulty"]: row["count"] for row in rows}
    if sum(counts[key] for key in ("Easy", "Medium", "Hard")) != counts["All"]:
        raise ValueError("Inconsistent LeetCode totals")
    return counts, user["userCalendar"]


def stats(solved, recent, history, languages):
    current, longest = streaks(history)
    total = solved["All"]
    cards = []
    for x, w, title, accent in [(0, 338, "LeetCode problems", "#b6a2ff"),
                                 (351, 330, "Contribution streak", "#ffac95"),
                                 (694, 386, "Top languages", "#71e2cf")]:
        cards.append(f'<rect x="{x+1}" y="1" width="{w-2}" height="230" rx="18" fill="#10172c" stroke="#2b3654"/>')
        cards.append(text(x+23, 38, title, 22, accent, 700))
    cards.extend([
        '<circle cx="90" cy="137" r="63" fill="none" stroke="#27324d" stroke-width="10"/>',
        text(90, 142, f"{total:,}", 34 if total < 1000 else 28, "white", 700, "middle"),
        text(90, 164, "Solved", 15, align="middle"),
        text(374, 98, f"{current} day{'s' if current != 1 else ''}", 44, "white", 700),
        text(374, 125, "Current public streak"),
        text(374, 164, f"Longest · {longest} days", 18, "#ffd5ca", 600),
        text(374, 198, f"Updated {max(recent):%d %b %Y}", 15)
    ])
    offset = 0
    for index, (level, color) in enumerate([("Easy", "#51d9bd"), ("Medium", "#ffbf59"), ("Hard", "#ff758d")]):
        count = solved[level]
        share = 100 * count / max(1, total)
        if count:
            arc = share - min(1.2, share / 4)
            cards.append(f'<circle cx="90" cy="137" r="63" fill="none" stroke="{color}" '
                         f'stroke-width="10" pathLength="100" stroke-dasharray="{arc} {100-arc}" '
                         f'stroke-dashoffset="{-offset}" transform="rotate(-90 90 137)"/>')
        offset += share
        y = 103 + index * 40
        cards.extend([f'<circle cx="184" cy="{y-6}" r="4.5" fill="{color}"/>',
                      text(197, y, level, 16, "#dfd9ff", 500),
                      text(314, y, count, 19, color, 700, "end")])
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
    save("stats.svg", 232, f"{total} LeetCode problems solved · {current} day GitHub streak · Top languages", cards)


def leetcode_user(query, variables=None):
    request = Request(
        "https://leetcode.com/graphql/",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Content-Type": "application/json",
                 "Referer": "https://leetcode.com/u/priyanshupvt/",
                 "User-Agent": "GitHub-Profile-Calendar/1.0"},
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response)["data"]["matchedUser"]


def leetcode_days(today, data):
    # Calendar keys are UTC midnights. Request older years only for very long runs.
    days = set()
    year = None
    while True:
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
        query = """query Calendar($year: Int) {
          matchedUser(username: "priyanshupvt") {
            userCalendar(year: $year) { submissionCalendar }
          }
        }"""
        data = leetcode_user(query, {"year": year})["userCalendar"]
    return days


def current_run(days, today):
    # Today's submission can still arrive before midnight UTC.
    end = today if today in days else today - DAY
    length = 0
    while end - length * DAY in days:
        length += 1
    return length


def leetcode_card(data):
    today = datetime.now(timezone.utc).date()
    days = leetcode_days(today, data)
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
    for stem in ("stats", "leetcode"):
        source = ASSETS / f"{stem}.svg"
        if not source.exists():
            continue
        version = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
        target = ASSETS / f"{stem}-{version}.svg"
        pattern = rf'\./assets/{stem}(?:-[0-9a-f]{{12}})?\.svg(?:\?v=[0-9a-f]+)?'
        content, matches = re.subn(pattern, f"./assets/{target.name}", content)
        if matches != 1:
            raise ValueError(f"Expected one README image for {stem}")
        source.replace(target)
        for old in ASSETS.glob(f"{stem}-*.svg"):
            if old != target and re.fullmatch(rf"{stem}-[0-9a-f]{{12}}\.svg", old.name):
                old.unlink()
    readme.write_text(content, encoding="utf-8")


def github_cards(solved):
    profile = api(f"/users/{USER}")
    recent = calendar()
    history = {}
    for year in range(int(profile["created_at"][:4]), min(recent).year+1):
        history.update(calendar(f"?from={year}-01-01&to={year}-12-31"))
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
    stats(solved, recent, history, languages)

if __name__ == "__main__":
    solved, activity = leetcode_snapshot()
    leetcode_card(activity)
    # Avoid fetching every repository on checks where the solved total is unchanged.
    previous = next(ASSETS.glob("stats-*.svg"), None)
    expected = f"<title>{solved['All']} LeetCode problems solved "
    if (os.getenv("QUICK_CHECK") != "true" or not previous
            or expected not in previous.read_text(encoding="utf-8")):
        try:
            github_cards(solved)
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            print(f"::warning::GitHub data unavailable ({type(error).__name__}). Keeping previous stats.")
    update_image_links()
