"""Parse LinkedIn intake issue bodies and normalize LinkedIn URLs."""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

REASON_NOT_LINKEDIN = "not a LinkedIn post or article link"
REASON_BAD_DATE = "date must be YYYY-MM-DD"

_HOSTS = {"linkedin.com", "www.linkedin.com"}
_POST_RE = re.compile(
    r"/posts/(?P<slug>[A-Za-z0-9_%.-]+?)(?P<sep>[-_])activity-(?P<id>[0-9]{19})"
    r"-(?P<suffix>[A-Za-z0-9_-]+)/?"
)
_FEED_RE = re.compile(r"/feed/update/urn:li:(?P<type>activity|share|ugcPost):(?P<id>[0-9]{19})/?")
_PULSE_RE = re.compile(r"/pulse/(?P<slug>[A-Za-z0-9%-]{3,200})/?")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((?P<url>[^)\s]+)[^)]*\)")
_IMG_TAG_RE = re.compile(r"<img\b[^>]*?\ssrc=[\"'](?P<url>[^\"']+)[\"'][^>]*>", re.IGNORECASE)
_BULLET_RE = re.compile(r"^[-*]\s+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

_EARLIEST = datetime(2003, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Item:
    url: str
    kind: str  # "post" | "article"
    linkedin_id: str
    title: str | None
    summary: str | None
    date: date | None
    image_url: str | None
    line: str


@dataclass(frozen=True)
class LineError:
    line: str
    reason: str


def normalize_url(raw: str) -> tuple[str, str, str]:
    """Return (normalized_url, kind, linkedin_id) or raise ValueError."""
    parts = urlsplit(raw.strip())
    if parts.scheme != "https" or parts.netloc.lower() not in _HOSTS:
        raise ValueError(REASON_NOT_LINKEDIN)
    path = parts.path
    base = "https://www.linkedin.com"
    if m := _POST_RE.fullmatch(path):
        slug, sep, post_id, suffix = m["slug"], m["sep"], m["id"], m["suffix"]
        return f"{base}/posts/{slug}{sep}activity-{post_id}-{suffix}/", "post", post_id
    if m := _FEED_RE.fullmatch(path):
        return f"{base}/feed/update/urn:li:{m['type']}:{m['id']}/", "post", m["id"]
    if m := _PULSE_RE.fullmatch(path):
        return f"{base}/pulse/{m['slug']}/", "article", m["slug"]
    raise ValueError(REASON_NOT_LINKEDIN)


def post_datetime(activity_id: str) -> datetime:
    """Decode the UTC timestamp embedded in a LinkedIn activity id."""
    try:
        millis = int(activity_id) >> 22
        moment = datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
    except (ValueError, OverflowError, OSError) as exc:
        raise ValueError(f"invalid activity id: {activity_id!r}") from exc
    if not _EARLIEST <= moment <= datetime.now(timezone.utc) + timedelta(days=1):
        raise ValueError(f"activity id out of range: {activity_id!r}")
    return moment


def _image_url(line: str) -> str | None:
    if line.startswith("!["):
        m = _MD_IMAGE_RE.match(line)
    elif line.lower().startswith("<img"):
        m = _IMG_TAG_RE.match(line)
    else:
        return None
    return m["url"] if m else None


def _field(value: str) -> str | None:
    return value.strip() or None


def parse_issue_body(body: str) -> tuple[list[Item], list[LineError]]:
    items: list[Item] = []
    errors: list[LineError] = []
    seen: set[str] = set()
    last_index: int | None = None  # index in items of the nearest preceding link

    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line == "_No response_":
            continue

        image = _image_url(_BULLET_RE.sub("", line))
        if image is not None:
            if last_index is not None:
                items[last_index] = _with_image(items[last_index], image)
            continue

        fields = [f.strip() for f in _BULLET_RE.sub("", line).split("|", 3)]
        fields += [""] * (4 - len(fields))
        url_text, title, summary, date_text = fields
        if url_text.startswith("<") and url_text.endswith(">"):
            url_text = url_text[1:-1].strip()

        try:
            url, kind, linkedin_id = normalize_url(url_text)
        except ValueError:
            errors.append(LineError(line, REASON_NOT_LINKEDIN))
            last_index = None
            continue

        parsed_date = None
        if date_text:
            try:
                if not _DATE_RE.fullmatch(date_text):
                    raise ValueError(date_text)
                parsed_date = date.fromisoformat(date_text)
            except ValueError:
                errors.append(LineError(line, REASON_BAD_DATE))
                last_index = None
                continue

        if linkedin_id in seen:
            last_index = None
            continue
        seen.add(linkedin_id)
        items.append(
            Item(
                url=url,
                kind=kind,
                linkedin_id=linkedin_id,
                title=_field(title),
                summary=_field(summary),
                date=parsed_date,
                image_url=None,
                line=line,
            )
        )
        last_index = len(items) - 1

    return items, errors


def _with_image(item: Item, image_url: str) -> Item:
    return replace(item, image_url=image_url)
