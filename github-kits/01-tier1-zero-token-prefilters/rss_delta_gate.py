#!/usr/bin/env python3
"""Tier 1 RSS/Atom delta gate.

Deduplicates feed items by URL hash against a seen-ledger and trims each
net-new item to 7 fields: title, url, pubDate, source, category, summary_200c, hash.
Exits 0 with no stdout when there are 0 net-new items.
Exits 0 and prints trimmed JSON when net-new items exist, after recording them.
Exits 1 on input or parse errors.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FIELDS = ("title", "url", "pubDate", "source", "category", "summary_200c", "hash")
USER_AGENT = "rss-delta-gate/1.0"


def strip_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child_text(node: ET.Element, names: tuple[str, ...]) -> str:
    for child in list(node):
        if local(child.tag) in names:
            if child.text and child.text.strip():
                return child.text.strip()
            href = child.attrib.get("href")
            if href:
                return href.strip()
    return ""


def item_link(node: ET.Element) -> str:
    link = child_text(node, ("link",))
    if link:
        return link
    for child in list(node):
        if local(child.tag) == "link" and child.attrib.get("href"):
            return child.attrib["href"].strip()
    return child_text(node, ("guid", "id"))


def parse_feed(xml_bytes: bytes, source_hint: str) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    channel_title = ""
    for child in list(root):
        if local(child.tag) == "channel":
            channel_title = child_text(child, ("title",))
            break
    if not channel_title:
        channel_title = child_text(root, ("title",))
    source = source_hint or channel_title or "unknown"

    items = []
    for node in root.iter():
        if local(node.tag) not in ("item", "entry"):
            continue
        url = item_link(node)
        summary = child_text(node, ("description", "summary", "content"))
        items.append({
            "title": child_text(node, ("title",)),
            "url": url,
            "pubDate": child_text(node, ("pubDate", "published", "updated", "date")),
            "source": source,
            "category": child_text(node, ("category",)),
            "summary_200c": strip_html(summary)[:200],
            "hash": hashlib.sha256(url.encode("utf-8")).hexdigest(),
        })
    return items


def load_ledger(path: Path) -> dict:
    if not path.is_file():
        return {"seen": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {"seen": data}
    if not isinstance(data, dict):
        return {"seen": []}
    data.setdefault("seen", [])
    return data


def read_source(path_or_url: str) -> bytes:
    if path_or_url.startswith(("http://", "https://")):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    return Path(path_or_url).read_bytes()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="RSS/Atom delta gate")
    parser.add_argument("--feed", action="append", required=True, help="RSS/Atom file or URL. Repeatable.")
    parser.add_argument("--ledger", required=True, help="Seen-ledger JSON path")
    parser.add_argument("--source", default="", help="Source label override")
    parser.add_argument("--no-commit", action="store_true", help="Do not update the ledger")
    args = parser.parse_args(argv)

    ledger_path = Path(args.ledger)
    try:
        ledger = load_ledger(ledger_path)
        seen = set(ledger.get("seen") or [])
        items = []
        for feed in args.feed:
            items.extend(parse_feed(read_source(feed), args.source))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}, separators=(",", ":")))
        return 1

    fresh, batch_seen = [], set()
    for item in items:
        h = item["hash"]
        if not item["url"] or h in seen or h in batch_seen:
            continue
        batch_seen.add(h)
        fresh.append({k: item[k] for k in FIELDS})

    if not fresh:
        return 0

    if not args.no_commit:
        ledger["seen"] = sorted(seen | batch_seen)
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"gate": "rss_delta_gate", "new": len(fresh), "items": fresh},
                     separators=(",", ":"), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
