import unittest
from unittest import mock

from linkedin_intake import images
from linkedin_intake.net import FetchError, TooLarge

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8
U = "https://media.licdn.com/dms/image/x.jpg"


def _raiser(exc):
    def f(url):
        raise exc
    return f


class ImagesTest(unittest.TestCase):
    def test_sniff_types(self):
        self.assertEqual(images.sniff(b"\xff\xd8\xff\xe0abc"), "jpg")
        self.assertEqual(images.sniff(PNG), "png")
        self.assertEqual(images.sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "webp")
        self.assertIsNone(images.sniff(b"GIF89a"))

    def test_url_allowlist(self):
        self.assertTrue(images.image_url_allowed(U))
        self.assertTrue(images.image_url_allowed("https://github.com/user-attachments/assets/abc"))
        for bad in ("https://github.com/other/path", "http://media.licdn.com/x",
                    "https://media.licdn.com.evil.io/x"):
            self.assertFalse(images.image_url_allowed(bad), bad)

    def test_redirect_hosts(self):
        for ok in ("private-user-images.githubusercontent.com", "media.licdn.com", "github.com",
                   "github-production-user-asset-6210df.s3.amazonaws.com"):
            self.assertTrue(images.redirect_host_allowed(ok), ok)
        for bad in ("s3.amazonaws.com", "evil.githubusercontent.com.example", "evilgithub.com"):
            self.assertFalse(images.redirect_host_allowed(bad), bad)

    def test_host_not_allowed_skips_fetch(self):
        fetch = mock.Mock()
        self.assertEqual(images.download_image("https://evil.io/a.png", fetch), "image host not allowed")
        fetch.assert_not_called()

    def test_download_rejects_non_image(self):
        self.assertEqual(images.download_image(U, lambda u: (b"<html>", u)),
                         "not a JPEG, PNG or WebP image")

    def test_download_too_large(self):
        self.assertEqual(images.download_image(U, _raiser(TooLarge("big"))), "image larger than 5 MB")

    def test_injected_fetcher_cannot_bypass_cap(self):
        big = PNG + b"0" * images.MAX_IMAGE_BYTES
        self.assertEqual(images.download_image(U, lambda u: (big, u)), "image larger than 5 MB")

    def test_download_failed(self):
        self.assertEqual(images.download_image(U, _raiser(FetchError("x"))), "image download failed")

    def test_download_ok(self):
        self.assertEqual(images.download_image(U, lambda u: (PNG, u)), (PNG, "png"))

    def test_default_fetch_uses_guarded_http_get(self):
        with mock.patch.object(images, "http_get", return_value=(PNG, U)) as g:
            self.assertEqual(images.download_image(U), (PNG, "png"))
        kw = g.call_args.kwargs
        self.assertIs(kw["allowed_hosts"], images.redirect_host_allowed)
        self.assertEqual(kw["max_bytes"], images.MAX_IMAGE_BYTES)


if __name__ == "__main__":
    unittest.main()
