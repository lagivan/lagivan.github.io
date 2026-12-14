import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from linkedin_intake.entries import Entry, bundle_name, existing_ids, write_bundle

NASTY = 'He said: "ship it" \\ --- {{ .Site }} <script>'


def make(**kw):
    base = dict(
        title="T",
        date=datetime(2024, 12, 9, 10, 40, tzinfo=timezone.utc),
        external_url="https://www.linkedin.com/posts/x-activity-1/",
        kind="post",
        summary="S",
        linkedin_id="7271835972403212345",
        source_issue=7,
    )
    base.update(kw)
    return Entry(**base)


class EntriesTest(unittest.TestCase):
    def test_write_bundle_front_matter_is_safe(self):
        with tempfile.TemporaryDirectory() as d:
            entry = make(title=NASTY, summary=NASTY)
            bundle = write_bundle(Path(d), entry, (b"png", "png"))
            text = (bundle / "index.md").read_text(encoding="utf-8")
            self.assertTrue(text.endswith("---\n"))
            self.assertEqual(bundle.name, bundle_name(entry))
            self.assertEqual((bundle / "cover.png").read_bytes(), b"png")
            values = {}
            for line in text.split("\n")[1:-2]:
                key, _, raw = line.partition(": ")
                values[key] = json.loads(raw)
            self.assertEqual(values["title"], NASTY)
            self.assertEqual(values["summary"], NASTY)
            self.assertEqual(values["date"], "2024-12-09T10:40:00Z")
            self.assertEqual(values["source_issue"], 7)
            self.assertEqual(list(values)[:2], ["title", "date"])

    def test_summary_omitted_and_no_cover(self):
        with tempfile.TemporaryDirectory() as d:
            bundle = write_bundle(Path(d), make(summary=None), None)
            self.assertNotIn("summary:", (bundle / "index.md").read_text())
            self.assertEqual([p.name for p in bundle.iterdir()], ["index.md"])

    def test_existing_ids(self):
        with tempfile.TemporaryDirectory() as d:
            write_bundle(Path(d), make(), None)
            write_bundle(Path(d), make(linkedin_id="my-article"), None)
            self.assertEqual(existing_ids(Path(d)), {"7271835972403212345", "my-article"})

    def test_write_bundle_refuses_existing_dir(self):
        with tempfile.TemporaryDirectory() as d:
            bundle = write_bundle(Path(d), make(title="first"), None)
            with self.assertRaises(FileExistsError):
                write_bundle(Path(d), make(title="second"), (b"png", "png"))
            self.assertIn('"first"', (bundle / "index.md").read_text())
            self.assertEqual([p.name for p in bundle.iterdir()], ["index.md"])
