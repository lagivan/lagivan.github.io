"""Extract title, summary, image and date from LinkedIn Open Graph tags."""

import html
import re
from dataclasses import dataclass
from datetime import date, datetime
from html.parser import HTMLParser

from .net import FetchError, Fetcher, http_get
from .parse import Item

TITLE_MAX = 90
SUMMARY_MAX = 200
_IMAGE_PREFIX = "https://media.licdn.com/"

_SUFFIX_RE = re.compile(r"(?:\s*\|\s*(?:LinkedIn|\d+ comments?))+\s*$")
_PREFIX_RE = re.compile(r"^.+? on LinkedIn:\s*")
_HASHTAGS_RE = re.compile(r"(?:\s*#\w+)+\s*$")
_SENTENCE_RE = re.compile(r"[.?!](?:\s|$)")


@dataclass
class Metadata:
    title: str | None
    summary: str | None
    image_url: str | None
    published: date | None


class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = dict(attrs)
        key = a.get("property") or a.get("name")
        content = a.get("content")
        if key and content is not None:
            self.tags.setdefault(key, html.unescape(content))


def parse_og(page: str) -> dict[str, str]:
    parser = _MetaParser()
    parser.feed(page)
    return parser.tags


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _cut(text: str, limit: int) -> str:
    """Cut to at most `limit` chars at a sentence or word boundary, adding an ellipsis."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.start() + 1 for m in _SENTENCE_RE.finditer(head)]
    if ends and ends[-1] >= limit // 2:
        return head[: ends[-1]] + "…"
    if text[limit] != " " and " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:-") + "…"


def _split_title(text: str) -> tuple[str, str]:
    """Split text into (first sentence or line, remainder)."""
    text = text.strip()
    line, _, rest = text.partition("\n")
    m = _SENTENCE_RE.search(line)
    if m:
        first, rest = line[: m.start() + 1], line[m.start() + 1 :] + "\n" + rest
    else:
        first = line
    return _collapse(first), _collapse(rest)


def clean(kind: str, og: dict[str, str]) -> Metadata:
    title = _collapse(og.get("og:title", ""))
    title = _SUFFIX_RE.sub("", title)
    description = og.get("og:description", "").strip()
    published = None
    if kind == "post":
        title = _PREFIX_RE.sub("", title, count=1)
        if not description or title.startswith(_collapse(description)):
            source = title
        else:
            source = description
        source = _HASHTAGS_RE.sub("", source.strip())
        first, rest = _split_title(source)
        out_title = _cut(first, TITLE_MAX) if first else None
        out_summary = _cut(rest, SUMMARY_MAX) if rest else None
    else:
        out_title = title or None
        description = _collapse(description)
        out_summary = _cut(description, SUMMARY_MAX) if description else None
        raw = og.get("article:published_time", "")
        try:
            published = datetime.fromisoformat(raw).date() if raw else None
        except ValueError:
            published = None
    image = og.get("og:image", "")
    return Metadata(
        title=out_title,
        summary=out_summary,
        image_url=image if image.startswith(_IMAGE_PREFIX) else None,
        published=published,
    )


def fetch_metadata(item: Item, fetch: Fetcher | None = None) -> Metadata | None:
    if fetch is None:

        def fetch(url: str) -> tuple[bytes, str]:
            return http_get(
                url,
                allowed_hosts=lambda host: host == "www.linkedin.com",
                max_bytes=2_000_000,
            )

    try:
        body, _ = fetch(item.url)
    except FetchError:
        return None
    return clean(item.kind, parse_og(body.decode("utf-8", errors="replace")))
