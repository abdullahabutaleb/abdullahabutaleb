"""Read the small public snapshots used by Amber Lamplight."""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


LOGIN = "abdullahabutaleb"
AMMAN = ZoneInfo("Asia/Amman")
GITHUB = "https://api.github.com"
WEATHER = "https://api.open-meteo.com/v1/forecast?" + urlencode({
    "latitude": 31.9539, "longitude": 35.9106,
    "current": "weather_code,is_day", "timezone": AMMAN.key, "forecast_days": 1,
})
SHA = re.compile(r"[0-9a-f]{40}")
SOURCE_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError)


@dataclass(frozen=True)
class Weather:
    code: int
    daylight: bool
    observed_at: datetime


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str
    committed_at: datetime


@dataclass(frozen=True)
class Snapshot:
    refreshed_at: datetime
    weather: Weather | None
    commits: tuple[Commit, ...]
    languages: tuple[str, ...]


def get_json(url):
    token = os.getenv("STUDIO_GITHUB_TOKEN") if url.startswith(f"{GITHUB}/") else None
    try:
        return read_json(url, token)
    except HTTPError as error:
        if not token or error.code not in (401, 403, 404, 429):
            raise
        error.close()
        return read_json(url, None)


def read_json(url, token):
    request = Request(url, headers={
        "Accept": "application/json", "User-Agent": "Amber-Lamplight-Profile/1.0",
    })
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    for attempt in range(2):
        try:
            with urlopen(request, timeout=8) as response:
                body = response.read(2_000_001)
                if len(body) > 2_000_000:
                    raise ValueError("response exceeds 2 MB")
                return json.loads(body)
        except (URLError, TimeoutError) as error:
            if attempt or (isinstance(error, HTTPError) and error.code < 500):
                raise
            time.sleep(0.5)


def parse_time(value, naive_zone=None):
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        if naive_zone is None:
            raise ValueError("timestamp requires a timezone")
        timestamp = timestamp.replace(tzinfo=naive_zone)
    return timestamp


def parse_commit(row):
    sha = row["sha"]
    subject = row["message"].splitlines()
    if not SHA.fullmatch(sha) or not subject or not subject[0].strip():
        raise ValueError("invalid commit")
    return Commit(sha, subject[0].strip(), parse_time(row["committed_at"]))


def parse_weather(current):
    code, daylight = current["weather_code"], current["is_day"]
    if type(code) is not int or not 0 <= code <= 99 or daylight not in (0, 1):
        raise ValueError("invalid weather observation")
    return Weather(code, bool(daylight), parse_time(current["time"], AMMAN))


def fetch_weather(get=get_json):
    return parse_weather(get(WEATHER)["current"])


def public_repositories(get):
    page = 1
    while True:
        rows = get(f"{GITHUB}/users/{LOGIN}/repos?type=owner&per_page=100&page={page}")
        if not isinstance(rows, list):
            raise ValueError("invalid repository list")
        for row in rows:
            if (row.get("private") is False and row.get("fork") is False
                    and row["owner"]["login"].casefold() == LOGIN
                    and row["name"].casefold() != LOGIN):
                yield row
        if len(rows) < 100:
            return
        page += 1


def fetch_github(get=get_json):
    commits = {}
    language_bytes = Counter()
    for repo in public_repositories(get):
        path = f"{GITHUB}/repos/{LOGIN}/{quote(repo['name'], safe='')}"
        try:
            sizes = get(f"{path}/languages")
            recent = public_commits(path, repo["default_branch"], get)
        except HTTPError as error:
            if error.code == 404:
                # The repository may have become private after the public listing.
                continue
            if error.code != 409:  # GitHub reports an empty Git repository as a conflict.
                raise
            continue
        if not isinstance(sizes, dict):
            raise ValueError("invalid GitHub repository data")
        for name, count in sizes.items():
            if isinstance(name, str) and name.strip() and type(count) is int and count > 0:
                language_bytes[name] += count
        for commit in recent:
            commits[commit.sha] = commit
    latest = sorted(commits.values(), key=lambda item: (item.committed_at, item.sha), reverse=True)
    languages = sorted(language_bytes, key=lambda name: (-language_bytes[name], name.casefold()))
    return tuple(latest[:2]), tuple(languages[:3])


def public_commits(path, branch, get):
    found = []
    page = 1
    while len(found) < 2:
        query = urlencode({"sha": branch, "per_page": 100, "page": page})
        rows = get(f"{path}/commits?{query}")
        if not isinstance(rows, list):
            raise ValueError("invalid GitHub commit list")
        # The author query can omit commits even when GitHub identifies their author.
        for row in rows:
            author = row.get("author") or {}
            if author.get("login", "").casefold() != LOGIN:
                continue
            found.append(parse_commit({
                "sha": row["sha"], "message": row["commit"]["message"],
                "committed_at": row["commit"]["committer"]["date"],
            }))
            if len(found) == 2:
                break
        if len(rows) < 100:
            break
        page += 1
    return found


def collect(now=None, get=get_json):
    refreshed_at = now if now is not None else datetime.now(UTC)
    try:
        weather = fetch_weather(get)
        if abs((refreshed_at - weather.observed_at).total_seconds()) > 7200:
            raise ValueError("weather observation is stale")
    except SOURCE_ERRORS as error:
        print(f"Open-Meteo unavailable ({type(error).__name__}); using a neutral window.", file=sys.stderr)
        weather = None
    try:
        commits, languages = fetch_github(get)
    except SOURCE_ERRORS as error:
        detail = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
        print(f"GitHub unavailable ({detail}); omitting unverified activity.", file=sys.stderr)
        commits, languages = (), ()
    return Snapshot(refreshed_at, weather, commits, languages)


def load_snapshot(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return Snapshot(
        parse_time(data["refreshed_at"]),
        parse_weather(data["weather"]) if data["weather"] is not None else None,
        tuple(parse_commit(row) for row in data["commits"][:2]),
        tuple(name for name in data["languages"][:3] if isinstance(name, str) and name.strip()),
    )
