"""Thumbnail download with host allowlist, size cap and magic-byte type check."""

import re
from urllib.parse import urlsplit

from .net import FetchError, Fetcher, TooLarge, http_get

MAX_IMAGE_BYTES = 5_242_880
_URL_PREFIXES = (
    "https://media.licdn.com/",
    "https://github.com/user-attachments/assets/",
)
_S3_HOST = re.compile(r"^github-production-user-asset-[0-9a-f]+\.s3\.amazonaws\.com$")


def image_url_allowed(url: str) -> bool:
    return url.startswith(_URL_PREFIXES)


def redirect_host_allowed(host: str) -> bool:
    host = host.lower()
    return (
        host in ("media.licdn.com", "github.com")
        or host.endswith(".githubusercontent.com")
        or bool(_S3_HOST.match(host))
    )


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def download_image(url: str, fetch: Fetcher | None = None) -> tuple[bytes, str] | str:
    if not image_url_allowed(url):
        return "image host not allowed"
    try:
        if fetch is None:
            data, _ = http_get(
                url, allowed_hosts=redirect_host_allowed, max_bytes=MAX_IMAGE_BYTES
            )
        else:
            data, _ = fetch(url)
    except TooLarge:
        return "image larger than 5 MB"
    except FetchError:
        return "image download failed"
    if len(data) > MAX_IMAGE_BYTES:
        return "image larger than 5 MB"
    ext = sniff(data)
    if ext is None:
        return "not a JPEG, PNG or WebP image"
    return data, ext
