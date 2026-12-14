"""Hugo leaf-bundle entries: discovery of existing ids and bundle writing."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_ID_LINE = re.compile(r"^linkedin_id:\s*(.+?)\s*$", re.MULTILINE)


@dataclass
class Entry:
    title: str
    date: datetime
    external_url: str
    kind: str
    summary: str | None
    linkedin_id: str
    source_issue: int


def existing_ids(content_dir: Path) -> set[str]:
    ids: set[str] = set()
    for index in content_dir.glob("*/index.md"):
        match = _ID_LINE.search(index.read_text(encoding="utf-8"))
        if not match:
            continue
        raw = match.group(1)
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw.strip("\"'")
        if isinstance(value, str):
            ids.add(value)
    return ids


def bundle_name(entry: Entry) -> str:
    return f"{entry.date:%Y-%m-%d}-{entry.linkedin_id[:60]}"


def _q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_bundle(content_dir: Path, entry: Entry, image: tuple[bytes, str] | None) -> Path:
    bundle = content_dir / bundle_name(entry)
    bundle.mkdir(parents=True, exist_ok=False)
    lines = [
        "---",
        f"title: {_q(entry.title)}",
        f"date: {_q(entry.date.strftime('%Y-%m-%dT%H:%M:%SZ'))}",
        f"external_url: {_q(entry.external_url)}",
        f"kind: {_q(entry.kind)}",
    ]
    if entry.summary is not None:
        lines.append(f"summary: {_q(entry.summary)}")
    lines += [
        f"linkedin_id: {_q(entry.linkedin_id)}",
        f"source_issue: {int(entry.source_issue)}",
        "---",
    ]
    (bundle / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if image is not None:
        data, ext = image
        (bundle / f"cover.{ext}").write_bytes(data)
    return bundle
