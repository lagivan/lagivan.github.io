"""Turn LinkedIn links from an "Add LinkedIn post" issue into content/linkedin/ bundles.

One link per line, optionally `link | title | summary | YYYY-MM-DD`. Standard library only.
Env: ISSUE_BODY, CONTENT_DIR, COMMENT_FILE, GITHUB_OUTPUT.
"""

import http.client
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

MAX_BYTES = 5_000_000
POST_PATH = re.compile(
    r"/posts/[\w%.-]+?[-_](?:activity|share|ugcPost)-(?P<id>[0-9]{19})-[\w-]+/?"
    r"|/feed/update/urn:li:(?:activity|share|ugcPost):(?P<urn>[0-9]{19})/?",
    re.ASCII,
)
ARTICLE_PATH = re.compile(r"/pulse/(?P<slug>[\w%-]{3,200})/?", re.ASCII)


class FetchError(Exception):
    pass


class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, host):
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urlsplit(newurl)
        if new.scheme != "https" or new.hostname != self.host or new.path.startswith(("/authwall", "/login")):
            raise FetchError(f"redirected to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_get(url):
    """GET an https URL, following redirects only within its host."""
    opener = urllib.request.build_opener(_SameHostRedirects(urlsplit(url).hostname))
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site-intake-bot)"})
    for attempt in (1, 2):  # retry once: responses are sometimes cut short
        time.sleep(attempt)  # a backfill fetches many pages in a row; don't get throttled
        try:
            with opener.open(request, timeout=15) as resp:
                body = resp.read(MAX_BYTES + 1)
            break
        except (OSError, http.client.HTTPException, ValueError) as e:
            if attempt == 2:
                raise FetchError(str(e)) from e
    if len(body) > MAX_BYTES:
        raise FetchError("response too large")
    return body


def parse_link(text):
    """Return (url, kind, id) for a LinkedIn post or article link, else None."""
    parts = urlsplit(text)
    if parts.scheme != "https" or parts.netloc.lower() not in ("linkedin.com", "www.linkedin.com"):
        return None
    url = "https://www.linkedin.com" + parts.path  # rebuilt from the validated path only
    if m := POST_PATH.fullmatch(parts.path):
        return url, "post", m["id"] or m["urn"]
    if m := ARTICLE_PATH.fullmatch(parts.path):
        return url, "article", m["slug"]
    return None


class _Page(HTMLParser):
    """Meta tags, plus the text of an article's body blocks."""

    def __init__(self):
        super().__init__()
        self.tags, self.body, self.in_body = {}, [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("content") is not None:
            self.tags.setdefault(a.get("property") or a.get("name"), a["content"])
        self.in_body = self.in_body or a.get("data-test-id") == "publishing-text-block"
        if self.in_body and tag in ("p", "li", "h2", "h3"):
            self.body.append(" ")

    def handle_endtag(self, tag):
        self.in_body = self.in_body and tag != "div"

    def handle_data(self, data):
        if self.in_body:
            self.body.append(data)


def _squash(text):
    return " ".join(text.split())


def _cut(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def preview(kind, html):
    """Title, summary, image, canonical link and (articles) publish date from a LinkedIn page."""
    parser = _Page()
    parser.feed(html)
    og = parser.tags
    title = re.sub(r"(\s*\|\s*(LinkedIn|\d+ comments?))+$", "", _squash(og.get("og:title", "")))
    meta = {"image": og.get("og:image"), "link": parse_link(og.get("og:url", ""))}
    if kind == "post":
        # Posts have no title: use the first line or sentence of the text
        title = re.sub(r"^.+? on LinkedIn:\s*", "", title, count=1)
        text = max(title, og.get("og:description", "").strip(), key=len)
        text = re.sub(r"(\s*#\w+)+$", "", text)
        first, _, rest = re.sub(r"\n|(?<=[.!?])\s", "\0", text, count=1).partition("\0")
        meta["title"] = _cut(_squash(first), 90)
        meta["summary"] = _cut(_squash(rest), 200)
        meta["text"] = _cut(_squash(text), 200)  # the summary when you give the title
    else:
        meta["title"] = title
        body = re.sub(r"\s+(?=[,.;:!?])", "", _squash("".join(parser.body)))
        meta["summary"] = _cut(body or _squash(og.get("og:description", "")), 200)
        try:
            meta["date"] = datetime.fromisoformat(re.search(r'"datePublished":\s*"([^"]+)"', html)[1])
        except (TypeError, ValueError):
            pass
    return meta


def cover(url, fetch):
    """Return (bytes, extension) for a LinkedIn image, else None (the site shows a placeholder)."""
    if not (url or "").startswith("https://media.licdn.com/"):
        return None
    try:
        data = fetch(url)
    except FetchError:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return data, "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return data, "webp"
    return None


def run(body, content_dir, fetch=http_get):
    """Add a bundle per new link. Return (added, existing, errors) as lists of comment lines."""
    known = {p.parent.name[11:] for p in content_dir.glob("*/index.md")}  # YYYY-MM-DD-<id>
    added, existing, errors = [], [], []
    for line in body.splitlines():
        line = line.strip().lstrip("-* ")
        if not line or line.startswith("#"):
            continue
        link, title, summary, day = (part.strip() for part in (line.split("|", 3) + ["", "", ""])[:4])
        parsed = parse_link(link)
        if not parsed:
            errors.append(f"`{line}` → not a LinkedIn post or article link")
            continue
        url, kind, lid = parsed
        if lid in known:
            existing.append(url)
            continue
        try:
            date = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc) if day else None
        except ValueError:
            errors.append(f"`{line}` → date must be YYYY-MM-DD")
            continue
        try:
            meta = preview(kind, fetch(url).decode("utf-8", "replace"))
        except FetchError:
            meta = {}
        if meta.get("link") and meta["link"][1] == kind:
            url, _, lid = meta["link"]  # LinkedIn's own link: one id per post, whichever link you pasted
            if lid in known:
                existing.append(url)
                continue
        given, title = title, title or meta.get("title")
        if not title:
            errors.append(f"`{line}` → LinkedIn didn't share a preview; add a title: `{url} | Your title`")
            continue
        if kind == "post":
            date = date or datetime.fromtimestamp((int(lid) >> 22) / 1000, timezone.utc)
        date = date or meta.get("date")
        if not date:
            errors.append(f"`{line}` → article date unknown; add it: `{url} | | | YYYY-MM-DD`")
            continue

        front = {"title": title, "date": date.isoformat(timespec="seconds"), "external_url": url, "kind": kind}
        if summary := summary or (given and meta.get("text")) or meta.get("summary"):
            front["summary"] = summary
        bundle = content_dir / f"{date:%Y-%m-%d}-{lid}"
        bundle.mkdir(parents=True)
        (bundle / "index.md").write_text(json.dumps(front, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if image := cover(meta.get("image"), fetch):
            (bundle / f"cover.{image[1]}").write_bytes(image[0])
        known.add(lid)
        added.append(f"{title} — {kind.capitalize()}, {date:%b %d, %Y}")
    if not (added or existing or errors):
        errors.append("No LinkedIn link found; add one link per line")
    return added, existing, errors


def comment(added, existing, errors):
    out = []
    for heading, lines in (
        ("**Added**", added),
        ("**Already on the site**", existing),
        ("**Needs attention** — edit this issue to fix; it re-runs automatically.", errors),
    ):
        if lines:
            out += [heading, "", *(f"- {line}" for line in lines), ""]
    return "\n".join(out).replace("@", "@​")  # don't notify people named in post text


def main():
    added, existing, errors = run(os.environ["ISSUE_BODY"], Path(os.environ["CONTENT_DIR"]))
    Path(os.environ["COMMENT_FILE"]).write_text(comment(added, existing, errors), encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(f"added={len(added)}\nerrors={len(errors)}\n")


if __name__ == "__main__":
    main()
