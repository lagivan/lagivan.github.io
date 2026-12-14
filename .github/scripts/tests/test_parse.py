import unittest
from datetime import date, datetime, timezone

from linkedin_intake.parse import (
    REASON_BAD_DATE,
    REASON_NOT_LINKEDIN,
    LineError,
    normalize_url,
    parse_issue_body,
    post_datetime,
)

POST = "https://www.linkedin.com/posts/lagivan_x-activity-7271835972403212345-AbCd"


class NormalizeUrlTest(unittest.TestCase):
    def test_normalize_posts_url(self):
        url = "https://www.linkedin.com/posts/lagivan_ai-rollout-activity-7270000000000000000-AbCd?utm_source=share"
        self.assertEqual(
            normalize_url(url),
            (
                "https://www.linkedin.com/posts/lagivan_ai-rollout-activity-7270000000000000000-AbCd/",
                "post",
                "7270000000000000000",
            ),
        )

    def test_normalize_feed_update_url(self):
        url = "https://linkedin.com/feed/update/urn:li:ugcPost:7270000000000000001"
        self.assertEqual(
            normalize_url(url),
            (
                "https://www.linkedin.com/feed/update/urn:li:ugcPost:7270000000000000001/",
                "post",
                "7270000000000000001",
            ),
        )

    def test_normalize_pulse_url(self):
        slug = "measure-adoption-not-output-ivan-lagunov-x1y2z"
        self.assertEqual(
            normalize_url(f"https://linkedin.com/pulse/{slug}/"),
            (f"https://www.linkedin.com/pulse/{slug}/", "article", slug),
        )

    def test_normalize_posts_url_without_text_slug(self):
        url = "https://www.linkedin.com/posts/lagivan_activity-7271835972403212345-AbCd"
        self.assertEqual(
            normalize_url(url),
            (f"{url}/", "post", "7271835972403212345"),
        )

    def test_normalize_posts_url_suffix_with_underscore_and_dash(self):
        url = "https://www.linkedin.com/posts/lagivan_x-activity-7271835972403212345-a_B-c"
        self.assertEqual(normalize_url(url), (f"{url}/", "post", "7271835972403212345"))

    def test_rejects_non_ascii_digits_in_id(self):
        arabic_indic = "\u0667" * 19
        for url in (
            f"https://www.linkedin.com/posts/lagivan_x-activity-{arabic_indic}-AbCd",
            f"https://www.linkedin.com/feed/update/urn:li:activity:{arabic_indic}",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                normalize_url(url)

    def test_normalize_percent_encoded_pulse_url(self):
        slug = "%D0%BF%D1%80%D0%B8%D0%B2%D0%B5%D1%82-ivan-lagunov-x1y2z"
        self.assertEqual(
            normalize_url(f"https://www.linkedin.com/pulse/{slug}"),
            (f"https://www.linkedin.com/pulse/{slug}/", "article", slug),
        )

    def test_rejects_other_urls(self):
        for url in (
            "http://www.linkedin.com/posts/lagivan_x-activity-7270000000000000000-AbCd",
            "https://lnkd.in/abc",
            "https://evil.com/posts/x-activity-7270000000000000000-a",
            "https://www.linkedin.com/in/lagivan",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                normalize_url(url)


class PostDatetimeTest(unittest.TestCase):
    def test_post_datetime(self):
        self.assertEqual(
            post_datetime(str((1733740800000 << 22) | 12345)),
            datetime(2024, 12, 9, 10, 40, tzinfo=timezone.utc),
        )
        with self.assertRaises(ValueError):
            post_datetime("1")


class ParseIssueBodyTest(unittest.TestCase):
    def test_parse_form_body(self):
        body = (
            "### LinkedIn link(s)\r\n\r\n"
            "- <https://www.linkedin.com/pulse/a-b-c/> | My title | | 2025-03-01  \r\n"
            "![img](https://github.com/user-attachments/assets/0f1e2d3c)\r\n"
            "_No response_\r\n"
        )
        items, errors = parse_issue_body(body)
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.kind, "article")
        self.assertEqual(item.linkedin_id, "a-b-c")
        self.assertEqual(item.title, "My title")
        self.assertIsNone(item.summary)
        self.assertEqual(item.date, date(2025, 3, 1))
        self.assertEqual(item.image_url, "https://github.com/user-attachments/assets/0f1e2d3c")

    def test_parse_img_tag_attachment(self):
        body = (
            f"{POST}\n"
            '<img width="600" alt="x" src="https://github.com/user-attachments/assets/abc">\n'
        )
        items, errors = parse_issue_body(body)
        self.assertEqual(errors, [])
        self.assertEqual(items[0].image_url, "https://github.com/user-attachments/assets/abc")

    def test_parse_bulleted_image_attaches(self):
        items, errors = parse_issue_body(f"- {POST}\n- ![x](https://github.com/user-attachments/assets/abc)")
        self.assertEqual(errors, [])
        self.assertEqual(items[0].image_url, "https://github.com/user-attachments/assets/abc")

    def test_img_tag_uses_src_not_data_src(self):
        body = (
            f"{POST}\n"
            '<img data-src="https://media.licdn.com/other" src="https://github.com/user-attachments/assets/abc">\n'
        )
        items, errors = parse_issue_body(body)
        self.assertEqual(errors, [])
        self.assertEqual(items[0].image_url, "https://github.com/user-attachments/assets/abc")

        items, _ = parse_issue_body(f'{POST}\n<img data-src="https://github.com/user-attachments/assets/abc">')
        self.assertIsNone(items[0].image_url)

    def test_image_without_preceding_link_is_ignored(self):
        items, errors = parse_issue_body("![x](https://github.com/user-attachments/assets/abc)")
        self.assertEqual((items, errors), ([], []))

    def test_parse_bad_date_and_junk(self):
        first = f"{POST} | | | 03/01/2025"
        items, errors = parse_issue_body(f"{first}\nhello")
        self.assertEqual(items, [])
        self.assertEqual(
            errors,
            [LineError(first, REASON_BAD_DATE), LineError("hello", REASON_NOT_LINKEDIN)],
        )

    def test_parse_dedupes_within_body(self):
        items, errors = parse_issue_body(f"{POST}\n{POST}?utm=1")
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)


if __name__ == "__main__":
    unittest.main()
