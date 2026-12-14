import http.client
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from linkedin_intake import __main__ as intake
from linkedin_intake.entries import Entry, existing_ids
from linkedin_intake.net import FetchError
from linkedin_intake.parse import LineError

FIXTURES = Path(__file__).parent / "fixtures"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8
POST_ID = "7271835972403212345"
POST_URL = f"https://www.linkedin.com/posts/lagivan_x-activity-{POST_ID}-AbCd/"
IMG_PREFIX = "https://media.licdn.com/dms/image/v2/D4E22AQExample/"


def fake_fetch(url):
    if url == POST_URL:
        return (FIXTURES / "post.html").read_bytes(), url
    if url.startswith(IMG_PREFIX) and "&v=beta&t=" in url:
        return PNG, url
    raise FetchError(f"unexpected {url}")


def blocked(url):
    raise FetchError("blocked")


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "linkedin"

    def test_run_adds_post_with_fetched_metadata_and_image(self):
        result = intake.run(POST_URL, 5, self.dir, fake_fetch)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.added), 1)
        bundle = self.dir / f"2024-12-09-{POST_ID}"
        self.assertTrue((bundle / "index.md").is_file())
        self.assertEqual((bundle / "cover.png").read_bytes(), PNG)
        self.assertTrue(result.added[0].title)
        self.assertNotIn("Ivan Lagunov on LinkedIn", result.added[0].title)

    def test_run_blocked_preview_needs_title(self):
        result = intake.run(POST_URL, 5, self.dir, blocked)
        self.assertEqual(result.added, [])
        self.assertEqual(len(result.errors), 1)
        self.assertIn("add a title", result.errors[0].reason)
        self.assertFalse(self.dir.exists() and any(self.dir.iterdir()))

        result = intake.run(f"{POST_URL} | My title", 5, self.dir, blocked)
        self.assertEqual([e.title for e in result.added], ["My title"])
        self.assertIsNone(result.added[0].summary)
        text = (self.dir / f"2024-12-09-{POST_ID}" / "index.md").read_text()
        self.assertNotIn("summary:", text)

    def test_article_without_date_errors(self):
        body = "https://www.linkedin.com/pulse/x-y-z/ | T"
        result = intake.run(body, 5, self.dir, blocked)
        self.assertEqual(result.added, [])
        self.assertIn("article date unknown", result.errors[0].reason)

    def test_article_date_is_midnight_utc(self):
        body = "https://www.linkedin.com/pulse/x-y-z/ | T | | 2025-01-02"
        result = intake.run(body, 5, self.dir, blocked)
        self.assertEqual(result.errors, [])
        text = (self.dir / "2025-01-02-x-y-z" / "index.md").read_text()
        self.assertIn('date: "2025-01-02T00:00:00Z"', text)

    def test_thumbnail_failure_goes_to_notes(self):
        body = f"{POST_URL} | My title\n![i](https://evil.io/a.png)"
        result = intake.run(body, 5, self.dir, blocked)
        self.assertEqual(len(result.added), 1)
        self.assertEqual(
            result.notes, ["My title: thumbnail skipped (image host not allowed), placeholder used"]
        )

    def test_out_of_range_post_id_is_a_line_error(self):
        bad = "https://www.linkedin.com/posts/lagivan_x-activity-9271835972403212345-AbCd | T"
        result = intake.run(f"{bad}\n{POST_URL} | My title", 5, self.dir, blocked)
        self.assertEqual([e.title for e in result.added], ["My title"])
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0].line, bad)
        self.assertEqual(result.errors[0].reason, "couldn't process this link (ValueError)")

    def test_incomplete_read_does_not_crash_run(self):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def geturl(self):
                return self.url

            def read(self, amount):
                raise http.client.IncompleteRead(b"partial")

        class Opener:
            def open(self, request, timeout):
                response = Response()
                response.url = request.full_url
                return response

        body = f"{POST_URL} | My title\n![i]({IMG_PREFIX}a.png)"
        with mock.patch("urllib.request.build_opener", return_value=Opener()):
            result = intake.run(body, 5, self.dir)
        self.assertEqual(result.errors, [])
        self.assertEqual([e.title for e in result.added], ["My title"])
        self.assertEqual(
            result.notes, ["My title: thumbnail skipped (image download failed), placeholder used"]
        )

    def test_colliding_bundle_dir_is_a_line_error(self):
        bundle = self.dir / f"2024-12-09-{POST_ID}"
        bundle.mkdir(parents=True)
        result = intake.run(f"{POST_URL} | My title", 5, self.dir, blocked)
        self.assertEqual(result.added, [])
        self.assertEqual(
            result.errors,
            [LineError(f"{POST_URL} | My title", "couldn't process this link (FileExistsError)")],
        )
        self.assertEqual(list(bundle.iterdir()), [])

    def test_no_links_is_an_error(self):
        result = intake.run("### LinkedIn link(s)\n\n_No response_\n", 5, self.dir, blocked)
        self.assertEqual(result.added, [])
        self.assertEqual(result.errors, [LineError("", "No LinkedIn link found — add one link per line")])
        text = intake.render_comment(result, live=False)
        self.assertIn("**Needs attention**", text)
        self.assertIn("\n- No LinkedIn link found — add one link per line\n", text)
        self.assertNotIn("``", text)

    def test_run_skips_existing_and_duplicates(self):
        intake.run(f"{POST_URL} | A", 1, self.dir, blocked)
        result = intake.run(f"{POST_URL}\n{POST_URL}", 2, self.dir, fake_fetch)
        self.assertEqual([i.linkedin_id for i in result.existing], [POST_ID])
        self.assertEqual(result.added, [])

    def test_run_twice_is_idempotent(self):
        body = f"{POST_URL}\nhttps://www.linkedin.com/pulse/x-y-z/ | T | | 2025-01-02"
        first = intake.run(body, 5, self.dir, fake_fetch)
        second = intake.run(body, 5, self.dir, fake_fetch)
        self.assertEqual(len(first.added), 2)
        self.assertEqual(second.added, [])
        self.assertEqual(len(second.existing), 2)
        self.assertEqual(len(existing_ids(self.dir)), 2)


    def test_bulk_links_pause_between_fetches(self):
        body = f"{POST_URL}\nhttps://www.linkedin.com/pulse/x-y-z/ | T | | 2025-01-02\n" \
            "https://www.linkedin.com/pulse/a-b-c/ | U | | 2025-01-03"
        with mock.patch.object(intake.time, "sleep") as sleep:
            result = intake.run(body, 5, self.dir, fake_fetch, pause=2.0)
        self.assertEqual(len(result.added), 3)
        self.assertEqual(sleep.call_args_list, [mock.call(2.0), mock.call(2.0)])

    def test_time_budget_defers_remaining_links(self):
        intake.run(f"{POST_URL} | A", 1, self.dir, blocked)
        body = f"{POST_URL}\nhttps://www.linkedin.com/pulse/x-y-z/ | T | | 2025-01-02"
        result = intake.run(body, 2, self.dir, fake_fetch, budget=0)
        self.assertEqual([i.linkedin_id for i in result.existing], [POST_ID])
        self.assertEqual(result.added, [])
        self.assertEqual([e.reason for e in result.errors], [intake.DEFERRED])
        again = intake.run(body, 2, self.dir, fake_fetch, budget=60)
        self.assertEqual(len(again.added), 1)
        self.assertEqual(again.errors, [])

class RenderTest(unittest.TestCase):
    def entry(self, title="Hello"):
        from datetime import datetime, timezone

        return Entry(title, datetime(2024, 12, 9, tzinfo=timezone.utc), "u", "post", None, "1", 1)

    def test_render_comment_marker_and_sections(self):
        ok = intake.Result(added=[self.entry()])
        text = intake.render_comment(ok, live=False)
        self.assertTrue(text.startswith("<!-- linkedin-intake -->"))
        self.assertIn("- Hello — Post, Dec 09, 2024", text)
        self.assertIn("**Added**", text)
        self.assertNotIn("Needs attention", text)
        self.assertIn("Live on", intake.render_comment(ok, live=True))
        bad = intake.Result(errors=[intake.LineError("l", "why")])
        self.assertIn("**Needs attention** — edit this issue to fix; it re-runs automatically.",
                      intake.render_comment(bad, live=False))

    def test_render_comment_neutralises_mentions(self):
        result = intake.Result(
            added=[self.entry("hi @octocat")],
            errors=[intake.LineError("see @a", "bad @b")],
            notes=["@c: note"],
        )
        text = intake.render_comment(result, live=False)
        for name in "octocat", "a", "b", "c":
            self.assertNotIn(f"@{name}", text)
            self.assertIn(f"@​{name}", text)

    def test_commit_message(self):
        self.assertEqual(intake.commit_message(intake.Result(added=[self.entry()]), 3),
                         "Add LinkedIn post: Hello (#3)")
        two = intake.Result(added=[self.entry(), self.entry()])
        self.assertEqual(intake.commit_message(two, 3), "Add 2 LinkedIn items (#3)")


class MainTest(unittest.TestCase):
    def test_main_writes_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            env = {
                "ISSUE_BODY": f"{POST_URL} | My title",
                "ISSUE_NUMBER": "9",
                "CONTENT_DIR": str(d / "c"),
                "COMMENT_FILE": str(d / "c.md"),
                "COMMENT_LIVE_FILE": str(d / "live.md"),
                "GITHUB_OUTPUT": str(d / "out"),
            }
            real_run = intake.run
            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
                intake, "run", lambda b, n, c, **kw: real_run(b, n, c, blocked, **kw)
            ):
                self.assertEqual(intake.main(), 0)
            out = (d / "out").read_text().splitlines()
            self.assertEqual(out, ["added=1", "errors=0", "commit_message=Add LinkedIn post: My title (#9)"])
            self.assertIn("Live on", (d / "live.md").read_text())
            self.assertNotIn("Live on", (d / "c.md").read_text())

    def test_main_without_optional_env(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"ISSUE_BODY": "", "ISSUE_NUMBER": "1", "CONTENT_DIR": d}
            with mock.patch.dict(os.environ, env, clear=False):
                for k in ("GITHUB_OUTPUT", "COMMENT_FILE", "COMMENT_LIVE_FILE"):
                    os.environ.pop(k, None)
                self.assertEqual(intake.main(), 0)
