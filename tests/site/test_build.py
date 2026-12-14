"""Build the site against fixture content and check the rendered home page and feed."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HUGO = shutil.which("hugo")


def build(fixture):
    out = Path(tempfile.mkdtemp(prefix="site-test-"))
    result = subprocess.run(
        [HUGO, "--quiet", "--contentDir", str(FIXTURES / fixture), "-d", str(out)],
        cwd=REPO, capture_output=True, text=True,
    )
    return out, result


def items(html):
    return re.findall(r'<li class="?feed-item"?[ >]', html)


@unittest.skipUnless(HUGO, "hugo is not on PATH; skipping site build tests")
class SiteBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dirs = {}
        for name in ("seven", "five", "empty"):
            out, result = build(name)
            assert result.returncode == 0, result.stderr
            cls.dirs[name] = (out, result)

    @classmethod
    def tearDownClass(cls):
        for out, _ in cls.dirs.values():
            shutil.rmtree(out, ignore_errors=True)

    def read(self, name, path):
        return (self.dirs[name][0] / path).read_text(encoding="utf-8")

    def test_first_page_has_five_items_and_pager(self):
        html = self.read("seven", "index.html")
        self.assertEqual(len(items(html)), 5)
        self.assertRegex(html, r'rel="?next"?[^>]*href="?/page/2/|href="?/page/2/"?[^>]*rel="?next')
        self.assertNotIn("continue-reading", html)
        self.assertNotIn("blog.ivanlagunov.com/feeds", html)

    def test_second_page_has_rest(self):
        html = self.read("seven", "page/2/index.html")
        self.assertEqual(len(items(html)), 2)
        self.assertIn("rel=prev", html.replace('"', ""))

    def test_cover_becomes_webp_thumbnail(self):
        html = self.read("seven", "page/2/index.html")
        out = self.dirs["seven"][0]
        m = re.search(r'<img src="?([^" >]+\.webp)"? srcset="?([^">]+)"? width="?184"? height="?138"?', html)
        self.assertIsNotNone(m, "no 184x138 webp thumbnail found")
        urls = [m.group(1)] + [p.split()[0] for p in m.group(2).split(",")]
        self.assertEqual(len(set(urls)), 2)
        for url in urls:
            self.assertTrue(url.endswith(".webp"))
            self.assertTrue((out / url.lstrip("/")).is_file(), url)

    def test_corrupt_cover_falls_back_to_placeholder(self):
        out, result = self.dirs["seven"]
        self.assertEqual(result.returncode, 0)
        html = self.read("seven", "page/2/index.html")
        corrupt = next(i for i in re.split(r'<li class="?feed-item', html) if "Seven item 2" in i)
        self.assertIn("feed-ph", corrupt)

    def test_title_is_escaped(self):
        html = self.read("seven", "index.html")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_no_remote_images_or_inline_styles(self):
        out = self.dirs["seven"][0]
        for page in out.rglob("*.html"):
            html = page.read_text(encoding="utf-8")
            self.assertNotIn('src="http', html, page)
            self.assertNotIn('src=http', html, page)
            self.assertNotIn(' style="', html, page)

    def test_five_items_no_pager(self):
        html = self.read("five", "index.html")
        self.assertEqual(len(items(html)), 5)
        self.assertNotIn("feed-pager", html)
        self.assertNotIn("load-more", html)

    def test_load_more_script_included(self):
        html = self.read("seven", "index.html")
        self.assertRegex(html, r'<script src="?/js/load-more[^"> ]*\.js"? integrity="?sha[^>]*\bdefer\b')
        self.assertNotIn("load-more", self.read("seven", "page/2/index.html"))

    def test_empty_state(self):
        html = self.read("empty", "index.html")
        self.assertIn("Follow my posts on LinkedIn", html)
        self.assertNotIn("feed-pager", html)

    def test_rss_lists_items_with_summary(self):
        xml = self.read("seven", "feed.xml")
        self.assertEqual(xml.count("<item>"), 7)
        for link in re.findall(r"<link>([^<]*)</link>", xml)[1:]:
            self.assertTrue(link.startswith("https://www.linkedin.com/"), link)
        self.assertIn("<description>Summary with &lt;b&gt;tags&lt;/b&gt; &amp; ampersand</description>", xml)

    def test_nav_says_archive(self):
        html = self.read("seven", "index.html")
        self.assertRegex(html, r'href="?https://blog\.ivanlagunov\.com"?[^>]*>Archive<')
        self.assertNotIn(">Blog<", html)

    def test_bundles_not_rendered_as_pages(self):
        out = self.dirs["seven"][0]
        linkedin = out / "linkedin"
        if linkedin.exists():
            self.assertEqual(list(linkedin.rglob("*.html")), [])
            self.assertEqual([p for p in linkedin.rglob("cover.*")], [])


if __name__ == "__main__":
    unittest.main()
