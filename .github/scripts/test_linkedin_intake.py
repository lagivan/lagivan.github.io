import json
import tempfile
import unittest
from pathlib import Path

import linkedin_intake as intake

POST_ID = "7271835972403212345"
POST_URL = f"https://www.linkedin.com/posts/lagivan_x-activity-{POST_ID}-AbCd/"
SHARE_URL = "https://www.linkedin.com/posts/lagivan_x-share-7271835972400000000-Zz"  # same post
ARTICLE_URL = "https://www.linkedin.com/pulse/measure-adoption-not-output-ivan-lagunov/"
IMAGE = "https://media.licdn.com/dms/image/v2/x/0/1?e=1&v=beta&t=a"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8
POST_HTML = f"""<meta property="og:title" content="Ivan Lagunov on LinkedIn: What we learned. Six weeks in, @Ann helped. #ai | 12 comments">
<meta property="og:description" content="What we learned. Six weeks in, @Ann helped. #ai">
<meta property="og:image" content="{IMAGE.replace('&', '&amp;')}">
<meta property="og:url" content="{POST_URL}">"""
ARTICLE_HTML = """<meta property="og:title" content="Measure adoption, not output | LinkedIn">
<meta property="og:description" content="Adoption tells you.">
<script type="application/ld+json">{"@type":"Article","datePublished":"2026-11-04T08:00:00.000+00:00"}</script>
<div data-test-id="publishing-text-block"><p><span>Adoption tells you whether </span><a href="#">the work</a> changed.</p><p>Output doesn't.</p></div>
<div>More articles</div>"""


def linkedin(url):
    pages = {POST_URL: POST_HTML.encode(), SHARE_URL: POST_HTML.encode(), ARTICLE_URL: ARTICLE_HTML.encode(), IMAGE: PNG}
    if url not in pages:
        raise intake.FetchError("blocked")
    return pages[url]


def blocked(url):
    raise intake.FetchError("blocked")


class IntakeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def front(self, name):
        return json.loads((self.dir / name / "index.md").read_text(encoding="utf-8"))

    def test_accepted_and_rejected_links(self):
        for url, kind, lid in [
            (POST_URL + "?utm_source=share", "post", POST_ID),
            (SHARE_URL, "post", "7271835972400000000"),
            (f"https://linkedin.com/feed/update/urn:li:activity:{POST_ID}/", "post", POST_ID),
            (ARTICLE_URL, "article", "measure-adoption-not-output-ivan-lagunov"),
        ]:
            self.assertEqual(intake.parse_link(url)[1:], (kind, lid), url)
        for url in [
            POST_URL.replace("https", "http"),
            POST_URL.replace("www.linkedin.com", "evil.com"),
            "https://www.linkedin.com/in/lagivan/",
            POST_URL.replace("7", "٧"),  # non-ASCII digit
        ]:
            self.assertIsNone(intake.parse_link(url), url)

    def test_adds_post_with_preview_and_cover(self):
        added, existing, errors = intake.run(f"### LinkedIn link(s)\n\n- {POST_URL}", self.dir, linkedin)
        self.assertEqual((len(added), existing, errors), (1, [], []))
        name = f"2024-12-09-{POST_ID}"
        self.assertEqual(self.front(name), {
            "title": "What we learned.",
            "date": "2024-12-09T10:40:00+00:00",
            "external_url": POST_URL,
            "kind": "post",
            "summary": "Six weeks in, @Ann helped.",
        })
        self.assertEqual((self.dir / name / "cover.png").read_bytes(), PNG)

    def test_given_title_keeps_the_whole_post_text_as_summary(self):
        intake.run(f"{POST_URL} | Mine", self.dir, linkedin)
        self.assertEqual(self.front(f"2024-12-09-{POST_ID}")["summary"], "What we learned. Six weeks in, @Ann helped.")

    def test_article_uses_published_date_and_body_start(self):
        intake.run(ARTICLE_URL, self.dir, linkedin)
        front = self.front("2026-11-04-measure-adoption-not-output-ivan-lagunov")
        self.assertEqual(front["title"], "Measure adoption, not output")
        self.assertEqual(front["date"], "2026-11-04T08:00:00+00:00")
        self.assertEqual(front["summary"], "Adoption tells you whether the work changed. Output doesn't.")

    def test_rerun_skips_items_already_on_the_site_whichever_link_form(self):
        body = f"{SHARE_URL}\n{POST_URL}\n{ARTICLE_URL}"
        self.assertEqual(len(intake.run(body, self.dir, linkedin)[0]), 2)
        added, existing, errors = intake.run(body, self.dir, linkedin)
        self.assertEqual((added, len(existing), errors), ([], 3, []))

    def test_blocked_preview_needs_title_and_article_date(self):
        _, _, errors = intake.run(f"{POST_URL}\n{ARTICLE_URL} | T\nhttps://x.com/a\n{POST_URL} | | | 2025-13-01", self.dir, blocked)
        self.assertEqual([e.split("→ ")[1][:20] for e in errors], [
            "LinkedIn didn't shar", "article date unknown", "not a LinkedIn post ", "date must be YYYY-MM",
        ])
        added, _, errors = intake.run(f"{POST_URL} | Mine | Sum\n{ARTICLE_URL} | T | | 2025-01-02", self.dir, blocked)
        self.assertEqual((len(added), errors), (2, []))
        self.assertEqual(self.front(f"2024-12-09-{POST_ID}")["summary"], "Sum")
        self.assertFalse((self.dir / f"2024-12-09-{POST_ID}" / "cover.png").exists())

    def test_empty_issue_is_an_error(self):
        self.assertEqual(intake.run("### LinkedIn link(s)\n", self.dir, blocked)[2], ["No LinkedIn link found; add one link per line"])

    def test_cover_only_from_licdn_and_only_images(self):
        self.assertEqual(intake.cover(IMAGE, linkedin), (PNG, "png"))
        self.assertIsNone(intake.cover("https://example.com/a.png", linkedin))
        self.assertIsNone(intake.cover(IMAGE, lambda url: b"<html>"))

    def test_long_text_is_cut_at_a_word(self):
        self.assertEqual(intake._cut("one two three", 9), "one two…")

    def test_comment_does_not_mention_people(self):
        self.assertNotIn("@Ann", intake.comment(["Thanks @Ann"], [], []))

    def test_redirects_stay_on_host_and_off_the_login_wall(self):
        guard = intake._SameHostRedirects("www.linkedin.com")
        for url in ["https://evil.com/x", "https://www.linkedin.com/authwall?x", "http://www.linkedin.com/x"]:
            with self.assertRaises(intake.FetchError):
                guard.redirect_request(None, None, 302, "", {}, url)


if __name__ == "__main__":
    unittest.main()
