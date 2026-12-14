"""Turn LinkedIn links from an issue body into Hugo bundles under content/linkedin."""

import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .entries import Entry, existing_ids, write_bundle
from .images import download_image
from .metadata import Metadata, fetch_metadata
from .net import Fetcher
from .parse import Item, LineError, parse_issue_body, post_datetime

MARKER = "<!-- linkedin-intake -->"
LIVE_HEADING = "**Live on [ivanlagunov.com](https://ivanlagunov.com/)**"
NO_LINKS = "No LinkedIn link found — add one link per line"
DEFERRED = "not processed yet (time limit) — edit this issue to continue"
FETCH_PAUSE = 2.0  # seconds between links, so a large backfill isn't throttled by LinkedIn
TIME_BUDGET = 1200.0  # seconds; leaves room for commit and push within the job timeout


@dataclass
class Result:
    added: list[Entry] = field(default_factory=list)
    existing: list[Item] = field(default_factory=list)
    errors: list[LineError] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _needs_fetch(item: Item) -> bool:
    complete = item.title and item.summary and item.image_url
    if item.kind == "article" and item.date is None:
        return True
    return not complete


def run(
    body: str,
    issue_number: int,
    content_dir: Path,
    fetch: Fetcher | None = None,
    *,
    pause: float = 0.0,
    budget: float | None = None,
) -> Result:
    items, errors = parse_issue_body(body)
    result = Result(errors=list(errors))
    if not items and not errors:
        result.errors.append(LineError("", NO_LINKS))
    known = existing_ids(content_dir) if content_dir.is_dir() else set()
    start = time.monotonic()
    processed = 0

    for item in items:
        if item.linkedin_id in known:
            result.existing.append(item)
            continue
        if budget is not None and time.monotonic() - start >= budget:
            result.errors.append(LineError(item.line, DEFERRED))
            continue
        if processed and pause:
            time.sleep(pause)
        processed += 1
        try:
            outcome, note = _process(item, issue_number, content_dir, fetch)
        except (ValueError, OSError) as exc:
            # One bad link (odd id, network or disk trouble) must not stop the others
            outcome, note = LineError(item.line, f"couldn't process this link ({type(exc).__name__})"), None
        if isinstance(outcome, LineError):
            result.errors.append(outcome)
            continue
        if note:
            result.notes.append(note)
        known.add(item.linkedin_id)
        result.added.append(outcome)
    return result


def _process(
    item: Item, issue_number: int, content_dir: Path, fetch: Fetcher | None
) -> tuple[Entry | LineError, str | None]:
    """Write one item's bundle. Return (entry, optional note) or (error, None)."""
    meta = fetch_metadata(item, fetch) if _needs_fetch(item) else None
    meta = meta or Metadata(None, None, None, None)

    title = item.title or meta.title
    if not title:
        return LineError(item.line, f"LinkedIn didn't share a preview — add a title: `{item.url} | Your title`"), None
    summary = item.summary or meta.summary

    if item.kind == "post":
        moment = post_datetime(item.linkedin_id)
    else:
        day = item.date or meta.published
        if day is None:
            return LineError(item.line, f"article date unknown — add it: `{item.url} | | | YYYY-MM-DD`"), None
        moment = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)

    image = note = None
    image_url = item.image_url or meta.image_url
    if image_url:
        downloaded = download_image(image_url, fetch)
        if isinstance(downloaded, str):
            note = f"{title}: thumbnail skipped ({downloaded}), placeholder used"
        else:
            image = downloaded

    entry = Entry(
        title=title,
        date=moment,
        external_url=item.url,
        kind=item.kind,
        summary=summary,
        linkedin_id=item.linkedin_id,
        source_issue=issue_number,
    )
    write_bundle(content_dir, entry, image)
    return entry, note


def _safe(text: str) -> str:
    """Stop GitHub from notifying anyone mentioned in untrusted text."""
    return text.replace("@", "@\u200b")


def render_comment(result: Result, *, live: bool) -> str:
    out = [MARKER]
    if result.added:
        out += ["", LIVE_HEADING if live else "**Added**", ""]
        for e in result.added:
            out.append(f"- {_safe(e.title)} — {e.kind.capitalize()}, {e.date:%b %d, %Y}")
    if result.existing:
        out += ["", "**Already on the site**", ""]
        out += [f"- {_safe(i.url)}" for i in result.existing]
    if result.errors:
        out += ["", "**Needs attention** — edit this issue to fix; it re-runs automatically.", ""]
        out += [
            f"- `{_safe(err.line)}` → {_safe(err.reason)}" if err.line else f"- {_safe(err.reason)}"
            for err in result.errors
        ]
    if result.notes:
        out += ["", "**Notes**", ""]
        out += [f"- {_safe(n)}" for n in result.notes]
    return "\n".join(out) + "\n"


def commit_message(result: Result, issue_number: int) -> str:
    if len(result.added) == 1:
        e = result.added[0]
        message = f"Add LinkedIn {e.kind}: {e.title} (#{issue_number})"
    else:
        message = f"Add {len(result.added)} LinkedIn items (#{issue_number})"
    return " ".join(message.split())


def _write_env_file(var: str, text: str) -> None:
    path = os.environ.get(var)
    if path:
        Path(path).write_text(text, encoding="utf-8")


def main() -> int:
    issue_number = int(os.environ["ISSUE_NUMBER"])
    content_dir = Path(os.environ.get("CONTENT_DIR", "content/linkedin"))
    result = run(
        os.environ.get("ISSUE_BODY", ""), issue_number, content_dir, pause=FETCH_PAUSE, budget=TIME_BUDGET
    )

    _write_env_file("COMMENT_FILE", render_comment(result, live=False))
    _write_env_file("COMMENT_LIVE_FILE", render_comment(result, live=True))

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as fh:
            fh.write(f"added={len(result.added)}\n")
            fh.write(f"errors={len(result.errors)}\n")
            fh.write(f"commit_message={commit_message(result, issue_number)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
