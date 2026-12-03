from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from studio.generate import write_svg
from studio.room import LOOP_SECONDS, caption, render
from studio.sources import AMMAN, GITHUB, LOGIN, WEATHER, Commit, Snapshot, Weather, collect, fetch_github, get_json, load_snapshot


SAMPLE = load_snapshot(Path(__file__).resolve().parents[1] / "preview-snapshot.json")
NS = {"s": "http://www.w3.org/2000/svg"}


def repository(name, *, private=False, fork=False, owner=LOGIN):
    return {"owner": {"login": owner}, "name": name, "default_branch": "main",
            "private": private, "fork": fork}


def github_commit(commit, *, author=LOGIN):
    return {"sha": commit.sha, "author": {"login": author}, "commit": {
        "message": commit.subject, "committer": {"date": commit.committed_at.isoformat()},
    }}


class PublicDataTests(unittest.TestCase):
    def test_builtin_token_is_scoped_and_anonymous_fallback_is_available(self):
        def reply(request, timeout):
            if "Authorization" in request.unredirected_hdrs:
                self.assertEqual(request.host, "api.github.com")
                self.assertNotIn("Authorization", request.headers)
                raise HTTPError(request.full_url, 403, "test", {}, BytesIO())
            return BytesIO(b"{}")

        with patch.dict("os.environ", {"STUDIO_GITHUB_TOKEN": "test-fixture"}), \
                patch("studio.sources.urlopen", side_effect=reply) as opener:
            self.assertEqual(get_json(f"{GITHUB}/users/{LOGIN}/repos"), {})
            self.assertEqual(get_json(WEATHER), {})
            self.assertEqual(opener.call_count, 3)

    def test_public_sources_filter_merge_rank_and_paginate(self):
        ignored = [repository("private", private=True), repository("fork", fork=True),
                   repository(LOGIN), repository("another-owner", owner="somebody-else")]
        latest, previous = SAMPLE.commits
        foreign = Commit("a" * 40, "Foreign", latest.committed_at + timedelta(hours=1))

        def fetch(url):
            parts = urlsplit(url)
            if parts.path.endswith("/repos"):
                if parse_qs(parts.query)["page"] == ["1"]:
                    return ignored * 24 + ignored[:3] + [repository("one")]
                return [repository("two"), repository("gone"), repository("empty")]
            slug, endpoint = parts.path.split("/")[-2:]
            self.assertIn(slug, ("one", "two", "gone", "empty"))
            if endpoint == "languages":
                return {"CSS": 40, "Python": 20, "invalid": -7} if slug == "one" else {
                    "Python": 40, "JavaScript": 15, "Go": 1,
                }
            self.assertEqual(parse_qs(parts.query), {"sha": ["main"], "per_page": ["100"], "page": ["1"]})
            if slug in ("gone", "empty"):
                raise HTTPError(url, 404 if slug == "gone" else 409, "test", {}, None)
            return [github_commit(latest), github_commit(foreign, author="somebody-else")] if slug == "one" else [
                github_commit(latest), github_commit(previous),
            ]

        self.assertEqual(fetch_github(fetch), (SAMPLE.commits, ("Python", "CSS", "JavaScript")))

    def test_weather_and_github_fail_independently(self):
        def weather_down(url):
            if url == WEATHER:
                raise URLError("test")
            return []

        self.assertEqual(collect(SAMPLE.refreshed_at, weather_down), Snapshot(SAMPLE.refreshed_at, None, (), ()))

        def github_down(url):
            if url == WEATHER:
                return {"current": {"time": "2026-12-03T17:45", "weather_code": 2, "is_day": 0}}
            raise URLError("test")

        current = collect(SAMPLE.refreshed_at, github_down)
        self.assertEqual(current.weather, SAMPLE.weather)
        self.assertFalse(current.commits or current.languages)
        self.assertIsNone(collect(SAMPLE.refreshed_at + timedelta(hours=3), github_down).weather)

    def test_invalid_payload_never_publishes_unverified_commit(self):
        get = Mock(side_effect=[{"current": {"time": "2026-12-03T17:45", "weather_code": 2, "is_day": 0}},
                                [repository("one")], {"Python": 123}, [{"sha": "x", "author": {"login": LOGIN}}]])
        self.assertFalse(collect(SAMPLE.refreshed_at, get).commits)

    def test_reads_past_other_authors_to_find_account_commits(self):
        latest, previous = SAMPLE.commits
        unrelated = github_commit(latest, author="somebody-else")
        get = Mock(side_effect=[[repository("one")], {"Python": 10}, [unrelated] * 100,
                                [github_commit(latest) | {"author": None},
                                 github_commit(latest), github_commit(previous)]])
        self.assertEqual(fetch_github(get), (SAMPLE.commits, ("Python",)))
        self.assertIn("page=2", get.call_args.args[0])


class ArtworkTests(unittest.TestCase):
    def test_all_states_are_well_formed_and_image_only(self):
        cases = [(None, False), (0, True), (2, False), (63, True), (75, False), (45, True)]
        for code, daylight in cases:
            with self.subTest(code=code, daylight=daylight):
                weather = Weather(code, daylight, SAMPLE.refreshed_at) if code is not None else None
                snapshot = Snapshot(SAMPLE.refreshed_at, weather, SAMPLE.commits, SAMPLE.languages)
                asset = render(snapshot)
                root = ElementTree.fromstring(asset)
                self.assertEqual(root.attrib["viewBox"], "0 0 360 184")
                self.assertLess(len(asset.encode()), 120_000)
                self.assertIn("prefers-reduced-motion", asset)
                self.assertIn("@keyframes breath-high", asset)
                self.assertIn("@keyframes steam-near", asset)
                self.assertEqual("@keyframes precip-0" in asset, code in (63, 75))
                self.assertEqual("@keyframes stars-0" in asset, code == 2)
                self.assertEqual("@keyframes clouds" in asset, code in (2, 63, 75, 45))
                self.assertNotRegex(asset, r"<!-- [A-Z]+ -->")
                self.assertNotRegex(asset, r"<script|<foreignObject|href=\"https?:")
                self.assertEqual(len(root.findall('.//s:g[@id="commit-latest"]', NS)), 1)

    def test_timeline_repeats_and_changes_inside_the_cycle(self):
        first = render(SAMPLE, seconds=0)
        self.assertEqual(first, render(SAMPLE, seconds=LOOP_SECONDS))
        self.assertNotEqual(first, render(SAMPLE, seconds=1.8))
        midpoint = ElementTree.fromstring(render(SAMPLE, seconds=11))
        self.assertEqual(midpoint.find('.//s:g[@id="commit-latest"]', NS).get("opacity"), "0")
        self.assertEqual(midpoint.find('.//s:g[@id="commit-previous"]', NS).get("opacity"), "1")
        self.assertNotIn("@keyframes commit", render(Snapshot(SAMPLE.refreshed_at, None, SAMPLE.commits[:1], ())))

    def test_clock_uses_amman_date_rollover(self):
        utc = datetime.fromisoformat("2026-12-02T21:08:00+00:00")
        data = Snapshot(utc, None, (), ())
        self.assertIn("2026-12-03 00:08", render(data))
        self.assertEqual(data.refreshed_at.astimezone(AMMAN).minute, 8)

    def test_commit_copy_is_short_and_safe_in_svg(self):
        when = SAMPLE.refreshed_at
        self.assertEqual(caption(SAMPLE.commits[0]), "CHAT LOG")
        self.assertEqual(caption(Commit("c" * 40, "fix(api): tighten <payload>", when)), "TIGHTEN")
        self.assertEqual(caption(Commit("f" * 40, "🙂", when)), "FFFFFFF")
        self.assertEqual(caption(Commit("d" * 40, "docs: writingdocumentationforever", when)), "WRITINGD")

    def test_svg_replacement_is_validated_before_overwriting(self):
        with TemporaryDirectory() as tmp:
            asset = Path(tmp) / "folder" / "room.svg"
            content = render(SAMPLE)
            write_svg(asset, content)
            with self.assertRaises(ElementTree.ParseError):
                write_svg(asset, "<svg>")
            self.assertEqual(asset.read_text(encoding="utf-8"), content)
