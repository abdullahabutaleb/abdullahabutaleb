"""Compose the approved pixel artwork with current data and declarative SVG motion."""

from dataclasses import dataclass, field
from html import escape
from math import cos, pi, sin
from pathlib import Path
import re

from .sources import AMMAN, Snapshot


ART = Path(__file__).with_name("art") / "room.svg"
LOOP_SECONDS = 18
MINT = "#8dd7ad"
BOOK_COLORS = (
    ("#546b99", "#9ba4c7", "#8393bc", "#3d4269"),
    ("#685077", "#ac89a8", "#9a7494", "#463653"),
    ("#795747", "#bc9070", "#ac7a62", "#543b3b"),
)
COMMIT_LABELS = {
    "08878f63c9d21009e41e7c5cd87094fac4005936": "CHAT LOG",
    "daf4af392121ece041609a3f43b6cf9ece0d8788": "RELEASE",
}
BOOK_LABELS = {"Python": "PY", "CSS": "CSS", "JavaScript": "JS", "TypeScript": "TS"}
GLYPHS = {
    "A": (6, 9, 9, 15, 9, 9, 9), "B": (14, 9, 9, 14, 9, 9, 14),
    "C": (7, 8, 8, 8, 8, 8, 7), "D": (14, 9, 9, 9, 9, 9, 14),
    "E": (15, 8, 8, 14, 8, 8, 15), "F": (15, 8, 8, 14, 8, 8, 8),
    "G": (7, 8, 8, 11, 9, 9, 7), "H": (9, 9, 9, 15, 9, 9, 9),
    "I": (7, 2, 2, 2, 2, 2, 7), "J": (1, 1, 1, 1, 9, 9, 6),
    "K": (9, 10, 12, 12, 10, 9, 9), "L": (8, 8, 8, 8, 8, 8, 15),
    "M": (9, 15, 15, 9, 9, 9, 9), "N": (9, 13, 13, 11, 11, 9, 9),
    "O": (6, 9, 9, 9, 9, 9, 6), "P": (14, 9, 9, 14, 8, 8, 8),
    "Q": (6, 9, 9, 9, 11, 10, 5), "R": (14, 9, 9, 14, 10, 9, 9),
    "S": (7, 8, 8, 6, 1, 1, 14), "T": (15, 6, 6, 6, 6, 6, 6),
    "U": (9, 9, 9, 9, 9, 9, 6), "V": (9, 9, 9, 9, 9, 6, 6),
    "W": (9, 9, 9, 9, 15, 15, 9), "X": (9, 9, 6, 6, 6, 9, 9),
    "Y": (9, 9, 9, 6, 6, 6, 6), "Z": (15, 1, 2, 4, 8, 8, 15),
    "0": (6, 9, 11, 13, 9, 9, 6), "1": (2, 6, 2, 2, 2, 2, 7),
    "2": (6, 9, 1, 2, 4, 8, 15), "3": (14, 1, 1, 6, 1, 1, 14),
    "4": (9, 9, 9, 15, 1, 1, 1), "5": (15, 8, 8, 14, 1, 1, 14),
    "6": (7, 8, 8, 14, 9, 9, 6), "7": (15, 1, 2, 2, 4, 4, 4),
    "8": (6, 9, 9, 6, 9, 9, 6), "9": (6, 9, 9, 7, 1, 1, 14),
}
SMALL_BOOK_GLYPHS = {"P": (6, 5, 6, 4, 4), "Y": (5, 5, 2, 2, 2),
                     "C": (3, 4, 4, 4, 3), "S": (3, 4, 2, 1, 6), "J": (1, 1, 1, 5, 2)}


def rect(x, y, width, height, fill):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}"/>'


def sprite(name):
    return f'<use href="#{name}-sprite"/>'


def pixels(points, fill, size=1):
    commands = "".join(f"M{x} {y}h{size}v{size}h-{size}z" for x, y in points)
    return f'<path fill="{fill}" d="{commands}"/>'


def bitmap(label, center, top, fill, size=2, small=False):
    columns = 3 if small else 4
    advance = columns + 1
    glyphs = SMALL_BOOK_GLYPHS if small else GLYPHS
    width = sum(3 if c == " " else advance for c in label) * size - size
    x = center - width // 2
    dots = []
    for character in label:
        for row, mask in enumerate(glyphs.get(character, ())):
            dots.extend((x + col * size, top + row * size) for col in range(columns)
                        if mask & (1 << (columns - 1 - col)))
        x += (3 if character == " " else advance) * size
    return pixels(dots, fill, size)


@dataclass
class Motion:
    # A frame is (percentage, x offset, y offset, opacity). Preview and CSS use the same timeline.
    seconds: float | None
    rules: list[str] = field(default_factory=list)

    def group(self, name, art, duration, frames, *, smooth=False, phase=0):
        _, x, y, opacity = frames[0]
        if self.seconds is None:
            keyframes = "".join(
                f"{pct}%{{transform:translate({dx}px,{dy}px);opacity:{alpha}}}"
                for pct, dx, dy, alpha in frames
            )
            timing = "linear" if smooth else "steps(1,end)"
            self.rules.append(f"#{name}{{animation:{name} {duration}s {timing} {-phase:g}s infinite}}"
                              f"@keyframes {name}{{{keyframes}}}")
        else:
            pct = 100 * ((self.seconds + phase) % duration) / duration
            for previous, following in zip(frames, frames[1:]):
                if previous[0] <= pct < following[0]:
                    _, x, y, opacity = previous
                    if smooth:
                        ratio = (pct - previous[0]) / (following[0] - previous[0])
                        x += (following[1] - x) * ratio
                        y += (following[2] - y) * ratio
                        opacity += (following[3] - opacity) * ratio
                    break
        return f'<g id="{name}" transform="translate({x:g} {y:g})" opacity="{opacity:.4g}">{art}</g>'

    def style(self):
        rules = "\n".join(self.rules)
        return (f'<style>\n{rules}\n@media (prefers-reduced-motion:reduce)'
                '{#scene g{animation:none!important}}\n</style>') if rules else ""


def weather_name(weather):
    if weather is None:
        return "Weather unavailable"
    code = weather.code
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow"
    if code >= 51:
        return "Rain"
    if code in (45, 48):
        return "Fog"
    return {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast"}.get(code, "Cloudy")


def window(weather, motion):
    condition = weather_name(weather)
    daylight = weather is not None and weather.daylight
    if condition in ("Clear", "Mostly clear", "Partly cloudy") and not daylight:
        sky = sprite("window-sky") + sprite("moon")
        stars = [[(28, 35), (49, 34), (65, 55), (86, 32), (31, 56), (45, 58)],
                 [(40, 45), (57, 36), (91, 50), (87, 66), (70, 32)]]
        for index, points in enumerate(stars):
            sky += motion.group(f"stars-{index}", pixels(points, "#aeb0a5"), 9,
                                [(0, 0, 0, .82), (25, 0, 0, .5), (50, 1, 0, .64),
                                 (75, 0, 0, .9), (100, 0, 0, .82)], phase=index * 2)
    else:
        if condition == "Weather unavailable":
            shades = ("#22283d", "#2c344a", "#354058", "#414a5d")
        elif condition in ("Clear", "Mostly clear", "Partly cloudy"):
            shades = ("#3a4c73", "#4b6086", "#597093", "#767c9e")
        else:
            shades = ("#303853", "#3a455f", "#43516d", "#52617a") if daylight else (
                "#1b243c", "#24314a", "#2d3c55", "#3c4961")
        sky = "".join(rect(22, 29 + i * 15, 75, 15, shade) for i, shade in enumerate(shades))
        if daylight and condition in ("Clear", "Mostly clear", "Partly cloudy"):
            sky += '<path fill="#ebc999" d="M74 35h8v2h3v3h2v7h-2v3h-3v2h-8v-2h-3v-3h-2v-7h2v-3h3z"/>'

    if condition != "Weather unavailable":
        daytime_cloud = "#939ab4" if daylight else "#48536e"
        cloud = f'<path fill="{daytime_cloud}" d="M28 53h10v-3h11v2h7v4H28zM70 61h7v-2h11v2h4v2H70z"/>'
        if condition in ("Partly cloudy", "Overcast", "Rain", "Snow", "Fog"):
            cloud += f'<path fill="{daytime_cloud}" opacity=".68" d="M28 40h8v-2h13v2h5v3H28zM81 45h7v-2h9v4H81z"/>'
        if condition != "Clear":
            offsets = (0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 0)
            sky += motion.group("clouds", cloud, LOOP_SECONDS,
                                [(i * 10, dx, 0, .9) for i, dx in enumerate(offsets)])

    sky += sprite("distant-houses")
    if condition in ("Rain", "Snow"):
        for row in range(3):
            drops = []
            for index in range(15):
                x = 22 + (index * 23 + row * 17) % 75
                y = 15 + (index * 13 + row * 23) % 71
                drops.append((x, y))
                if condition == "Rain":
                    drops.extend([(x, y + 1), (x - 1, y + 2)])
            interval = 2.25 if condition == "Rain" else 4.5
            fall = 13 if condition == "Rain" else 8
            frames = [(0, 0, 0, 0), *((i * 8, -(i // 5), round(fall * i / 12), .52)
                                     for i in range(1, 12)), (96, -2, fall, 0), (100, 0, 0, 0)]
            sky += motion.group(f"precip-{row}", pixels(drops, "#9daec6"), interval, frames,
                                phase=interval * row / 3)
    if condition == "Fog":
        sky += rect(22, 59, 75, 17, "#8990a4").replace("/>", ' opacity=".18"/>')
    return f'<g clip-path="url(#window-clip)">{sky}</g>'


def caption(commit):
    if commit.sha in COMMIT_LABELS:
        return COMMIT_LABELS[commit.sha]
    subject = re.sub(r"^\s*[a-z]+(?:\([^)]*\))?!?:\s*", "", commit.subject, flags=re.I)
    words = re.findall(r"[A-Z0-9]+", subject.upper(), flags=re.ASCII)
    if not words:
        return commit.sha[:7].upper()
    label = words[0][:8]
    if len(words) > 1 and len(label) + len(words[1]) <= 7:
        label += " " + words[1]
    return label


def monitor(commits, motion):
    if not commits:
        return bitmap("GIT LOG", 187, 72, "#749a90")
    first = bitmap(caption(commits[0]), 187, 72, MINT)
    if len(commits) == 1 or caption(commits[0]) == caption(commits[1]):
        return first
    second = bitmap(caption(commits[1]), 187, 72, MINT)
    first_frames = [(0, 0, 0, 1), (43, 0, 0, 1), (48, 0, -2, 0),
                    (91, 0, 2, 0), (96, 0, 0, 1), (100, 0, 0, 1)]
    second_frames = [(0, 0, 2, 0), (48, 0, 2, 0), (53, 0, 0, 1),
                     (86, 0, 0, 1), (91, 0, -2, 0), (100, 0, 2, 0)]
    art = motion.group("commit-latest", first, LOOP_SECONDS, first_frames, smooth=True)
    art += motion.group("commit-previous", second, LOOP_SECONDS, second_frames, smooth=True)
    return f'<g clip-path="url(#monitor-clip)">{art}</g>'


def books(languages):
    placements = {1: [(286, 23)], 2: [(281, 20), (304, 14)],
                  3: [(277, 20), (298, 13), (311, 10)]}
    if not languages:
        return ""
    art = []
    for i, (name, (x, width)) in enumerate(zip(languages, placements[len(languages)])):
        label = BOOK_LABELS.get(name) or "".join(re.findall(r"[A-Z0-9]", name.upper()))[:2]
        fill, trim, heel, shade = BOOK_COLORS[i]
        top = (53, 58, 61)[i]
        art.extend([rect(x, top + 1, width + 1, 75 - top, "#121522"),
                    rect(x + 1, top, width - 2, 76 - top, fill),
                    rect(x + 1, top + 1, width - 3, 2, trim),
                    rect(x + 1, 72, width - 3, 2, heel),
                    rect(x + width - 2, top + 2, 2, 74 - top, shade)])
        if label == "PY" and i == 0:
            art.append(bitmap(label, x + width // 2, 60, "#f8dfaa", small=True))
        elif label in ("CSS", "JS"):
            art.append(bitmap(label, x + width // 2, top + 7, "#f8dfaa", size=1, small=True))
        else:
            art.append(bitmap(label, x + width // 2, top + 6, "#f8dfaa", size=1))
    if len(languages) == 1:
        art.append(rect(309, 73, 7, 3, "#4a3136"))
    return f"<g><title>{escape(', '.join(languages))}</title>{''.join(art)}</g>"


def clock(local):
    def hand(radius, turns):
        angle = 2 * pi * turns
        dx, dy = round(radius * sin(angle)), round(-radius * cos(angle))
        samples = max(abs(dx), abs(dy))
        points = [(310 + round(dx * i / samples), 33 + round(dy * i / samples))
                  for i in range(samples + 1)]
        return pixels(points, "#392a3e")

    art = hand(5, (local.hour % 12 + local.minute / 60) / 12) + hand(8, local.minute / 60)
    art += pixels([(309, 33), (310, 32), (310, 33), (310, 34), (311, 33)], "#e9a565")
    return f'<g><title>Amman · {local:%H:%M} at refresh</title>{art}</g>'


def steam(motion):
    wisp = pixels([(244, 100), (244, 99), (245, 98), (245, 97), (244, 96)], "#b39d9f")
    frames = [(0, 0, 0, 0), (14, 0, -1, .55), (30, 1, -3, .68), (46, 1, -5, .58),
              (61, 0, -7, .48), (77, -1, -10, .35), (89, -1, -12, .16), (100, -2, -14, 0)]
    return (motion.group("steam-near", wisp, 6, frames)
            + motion.group("steam-far", wisp, 6, frames, phase=3))


def cat(motion):
    high = [(0, 0, 0, 1), (32, 0, 0, 0), (74, 0, 0, 1), (100, 0, 0, 1)]
    low = [(pct, x, y, 1 - alpha) for pct, x, y, alpha in high]
    mark = [(0, 0, 0, .72), (33, 0, -1, 1), (52, 0, -3, .78),
            (70, 0, -4, .45), (85, 0, -5, .12), (100, 0, 0, .72)]
    return (motion.group("breath-high", sprite("sleeping-cat"), 4.5, high)
            + motion.group("breath-low", sprite("sleeping-cat-low"), 4.5, low)
            + motion.group("sleep-mark", sprite("sleep-mark"), 9, mark))


def render(snapshot: Snapshot, *, seconds=None):
    """None creates the animated asset. A time samples the same loop for a frame export."""
    motion = Motion(seconds)
    local = snapshot.refreshed_at.astimezone(AMMAN)
    description = ["Amber-lit pixel room with a sleeping cat and a coffee mug.",
                   f"Amman at refresh: {local:%Y-%m-%d %H:%M %Z}."]
    if snapshot.weather:
        day_part = "day" if snapshot.weather.daylight else "night"
        weather_at = snapshot.weather.observed_at.astimezone(AMMAN)
        description.append(f"{weather_name(snapshot.weather)} {day_part} as of {weather_at:%H:%M}.")
    else:
        description.append("Weather unavailable at refresh.")
    if snapshot.commits:
        description.append("Recent public commits: " + ", ".join(
            f"{caption(commit)} ({commit.sha[:7]})" for commit in snapshot.commits) + ".")
    if snapshot.languages:
        description.append("Language shelf: " + ", ".join(snapshot.languages) + ".")

    slots = {"WINDOW": window(snapshot.weather, motion), "CLOCK": clock(local),
             "BOOKS": books(snapshot.languages), "COMMITS": monitor(snapshot.commits, motion),
             "CAT": cat(motion), "STEAM": steam(motion), "CSS": motion.style(),
             "DESCRIPTION": escape(" ".join(description))}
    return re.sub(r"<!-- ([A-Z]+) -->", lambda match: slots[match[1]],
                  ART.read_text(encoding="utf-8"))
