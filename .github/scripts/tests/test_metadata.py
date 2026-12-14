import unittest
import urllib.request
from datetime import date
from pathlib import Path
from unittest import mock

from linkedin_intake import net
from linkedin_intake.metadata import Metadata, clean, fetch_metadata, parse_og
from linkedin_intake.net import FetchError
from linkedin_intake.parse import Item

FIXTURES = Path(__file__).parent / "fixtures"
ITEM = Item(
    url="https://www.linkedin.com/posts/lagivan_x-activity-7271835972403212345-AbCd/",
    kind="post",
    linkedin_id="7271835972403212345",
    title=None,
    summary=None,
    date=None,
    image_url=None,
    line="",
)


def only_linkedin(host: str) -> bool:
    return host == "www.linkedin.com"


class ParseOgTest(unittest.TestCase):
    def test_parse_og_reads_meta_tags(self):
        og = parse_og((FIXTURES / "post.html").read_text(encoding="utf-8"))
        self.assertTrue(og["og:title"].startswith("Ivan Lagunov on LinkedIn: "))
        self.assertIn("boring workflows", og["og:description"])
        self.assertIn("&v=beta&t=", og["og:image"])
        self.assertNotIn("&amp;", og["og:image"])

    def test_parse_og_article_has_published_time(self):
        og = parse_og((FIXTURES / "article.html").read_text(encoding="utf-8"))
        self.assertEqual(og["article:published_time"], "2026-11-04T08:00:00.000+00:00")


class CleanTest(unittest.TestCase):
    def test_clean_post_strips_boilerplate(self):
        og = {
            "og:title": "Ivan Lagunov on LinkedIn: What we learned rolling out an AI assistant. "
            "Six weeks in, the wins came from boring workflows. #ai #product | 12 comments"
        }
        md = clean("post", og)
        self.assertEqual(md.title, "What we learned rolling out an AI assistant.")
        self.assertEqual(md.summary, "Six weeks in, the wins came from boring workflows.")

    def test_clean_post_prefers_description_when_title_differs(self):
        og = {
            "og:title": "Ivan Lagunov on LinkedIn: Short headline",
            "og:description": "A different body. With a second sentence.",
        }
        md = clean("post", og)
        self.assertEqual(md.title, "A different body.")
        self.assertEqual(md.summary, "With a second sentence.")

    def test_clean_long_title_cut_at_word(self):
        sentence = " ".join(["compounding"] * 12) + "."
        self.assertGreater(len(sentence), 120)
        md = clean("post", {"og:title": f"Ivan Lagunov on LinkedIn: {sentence}"})
        self.assertLessEqual(len(md.title), 91)
        self.assertTrue(md.title.endswith("…"))
        self.assertTrue(all(w == "compounding" for w in md.title[:-1].split()))

    def test_clean_long_summary_is_capped(self):
        body = "First. " + "word " * 100
        md = clean("post", {"og:title": body})
        self.assertLessEqual(len(md.summary), 201)
        self.assertTrue(md.summary.endswith("…"))

    def test_clean_empty_post(self):
        md = clean("post", {})
        self.assertEqual((md.title, md.summary, md.image_url, md.published), (None,) * 4)

    def test_clean_article(self):
        og = {
            "og:title": "Measure adoption, not output | LinkedIn",
            "article:published_time": "2026-11-04T08:00:00.000+00:00",
        }
        md = clean("article", og)
        self.assertEqual(md.title, "Measure adoption, not output")
        self.assertEqual(md.published, date(2026, 11, 4))

    def test_clean_article_bad_date(self):
        md = clean("article", {"og:title": "T", "article:published_time": "soon"})
        self.assertIsNone(md.published)

    def test_image_url_must_be_licdn(self):
        bad = clean("post", {"og:title": "x", "og:image": "https://evil.example/x.jpg"})
        self.assertIsNone(bad.image_url)
        good = clean("post", {"og:title": "x", "og:image": "https://media.licdn.com/dms/image/abc"})
        self.assertEqual(good.image_url, "https://media.licdn.com/dms/image/abc")


class FetchMetadataTest(unittest.TestCase):
    def test_fetch_metadata_returns_none_on_fetch_error(self):
        def boom(url):
            raise FetchError("nope")

        self.assertIsNone(fetch_metadata(ITEM, boom))

    def test_fetch_metadata_uses_injected_fetcher(self):
        body = (FIXTURES / "post.html").read_bytes()
        seen = []

        def fake(url):
            seen.append(url)
            return body, url

        md = fetch_metadata(ITEM, fake)
        self.assertEqual(seen, [ITEM.url])
        self.assertIsInstance(md, Metadata)
        self.assertEqual(md.title, "What we learned rolling out an AI assistant.")
        self.assertTrue(md.image_url.startswith("https://media.licdn.com/"))


class HttpGetTest(unittest.TestCase):
    def _redirect(self, newurl):
        handler = net._GuardedRedirect(only_linkedin)
        req = urllib.request.Request("https://www.linkedin.com/posts/x")
        return handler.redirect_request(req, None, 302, "Found", {}, newurl)

    def test_http_get_blocks_redirect_to_other_host(self):
        with self.assertRaises(FetchError):
            self._redirect("https://evil.example/")

    def test_redirect_blocks_http_and_authwall(self):
        for url in ("http://www.linkedin.com/x", "https://www.linkedin.com/authwall?x=1",
                    "https://www.linkedin.com/login"):
            with self.subTest(url=url), self.assertRaises(FetchError):
                self._redirect(url)

    def test_redirect_allows_same_host(self):
        new = self._redirect("https://www.linkedin.com/posts/y")
        self.assertEqual(new.full_url, "https://www.linkedin.com/posts/y")

    def test_http_get_rejects_disallowed_start_url(self):
        with self.assertRaises(FetchError):
            net.http_get("https://evil.example/", allowed_hosts=only_linkedin, max_bytes=10)

    def _fake_response(self, status, body, url="https://www.linkedin.com/x"):
        resp = mock.MagicMock()
        resp.status = status
        resp.geturl.return_value = url
        resp.read.side_effect = lambda n: body[:n]
        resp.__enter__.return_value = resp
        return resp

    def _get(self, resp, max_bytes=100):
        with mock.patch("urllib.request.OpenerDirector.open", return_value=resp):
            return net.http_get("https://www.linkedin.com/x", allowed_hosts=only_linkedin,
                                max_bytes=max_bytes)

    def test_http_get_ok(self):
        self.assertEqual(self._get(self._fake_response(200, b"hi")),
                         (b"hi", "https://www.linkedin.com/x"))

    def test_http_get_rejects_oversize(self):
        with self.assertRaises(FetchError):
            self._get(self._fake_response(200, b"x" * 50), max_bytes=10)

    def test_http_get_rejects_non_200(self):
        with self.assertRaises(FetchError):
            self._get(self._fake_response(999, b""))

    def test_http_get_rejects_final_authwall(self):
        resp = self._fake_response(200, b"x", url="https://www.linkedin.com/authwall?trk=1")
        with self.assertRaises(FetchError):
            self._get(resp)


if __name__ == "__main__":
    unittest.main()
