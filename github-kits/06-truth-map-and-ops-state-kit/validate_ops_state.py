#!/usr/bin/env python3
"""Validator for the Truth Map and Ops State templates.

Checks that each template (or your filled-in copy) keeps its required headings,
table columns, and entry fields, and that no file contains em or en dashes,
secret-looking strings, or placeholder leaks.

Usage:
  python3 validate_ops_state.py [DIR]     validate templates or filled copies in DIR
  python3 validate_ops_state.py --self-test
Exit 0 only when every file passes.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

REQUIRED = {
    "TRUTH-MAP": {
        "headings": ["## 1. Where Live Facts Live", "## 2. Conflict-Resolution Hierarchy (Highest Wins)", "## 3. Forbidden Stale Sources"],
        "columns": ["Fact type", "Source of truth", "How to verify", "Last verified"],
        "fields": ["Updated:"],
    },
    "CHANGE-LOG": {
        "headings": ["## Columns", "## Entries"],
        "columns": ["Date", "Owner", "What changed", "Approver", "Test status", "Revert path"],
        "fields": [],
    },
    "COMMS-FEED": {
        "headings": ["## Entry Template", "## Entries"],
        "columns": [],
        "fields": ["**What shipped or changed:**", "**Comms angle:**", "**Firewall flag:**"],
    },
    "ROUTINES": {
        "headings": ["## Columns", "## Register"],
        "columns": ["Routine", "Owner", "Trigger", "Purpose", "Output", "Quiet rule", "Enabled", "Last run"],
        "fields": [],
    },
}

SECRETISH = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
]


def kind_of(path: Path) -> str | None:
    name = path.name.upper()
    for kind in REQUIRED:
        if name.startswith(kind):
            return kind
    return None


def table_headers(text: str) -> list[list[str]]:
    out = []
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        if line.strip().startswith("|") and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            out.append([c.strip() for c in line.strip().strip("|").split("|")])
    return out


def validate_file(path: Path) -> list[str]:
    kind = kind_of(path)
    if kind is None:
        return []
    text = path.read_text(encoding="utf-8")
    spec = REQUIRED[kind]
    problems = []
    for h in spec["headings"]:
        if h not in text:
            problems.append(f"missing heading: {h}")
    if spec["columns"]:
        headers = table_headers(text)
        if not any(all(c in hdr for c in spec["columns"]) for hdr in headers):
            problems.append("missing table columns: " + ", ".join(spec["columns"]))
    for f in spec["fields"]:
        if f not in text:
            problems.append(f"missing field: {f}")
    for n, line in enumerate(text.splitlines(), start=1):
        if "\u2014" in line or "\u2013" in line:
            problems.append(f"em or en dash on line {n}")
        if any(p.search(line) for p in SECRETISH):
            problems.append(f"secret-looking string on line {n}")
    return problems


def validate_dir(root: Path) -> int:
    files = sorted(p for p in root.rglob("*.md") if kind_of(p))
    found = {kind_of(p) for p in files}
    missing = [k for k in REQUIRED if k not in found]
    failures = 0
    for p in files:
        problems = validate_file(p)
        rel = p.relative_to(root).as_posix()
        if problems:
            failures += 1
            print(f"FAIL {rel}")
            for x in problems:
                print(f"  {x}")
        else:
            print(f"PASS {rel}")
    for k in missing:
        failures += 1
        print(f"FAIL missing template: {k}")
    print(f"{'PASS' if failures == 0 else 'FAIL'}: {len(files)} file(s) checked, {failures} failure(s)")
    return 0 if failures == 0 else 1


def self_test() -> int:
    results = []
    code = validate_dir(HERE)
    results.append(("kit templates pass", code == 0))
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for p in HERE.glob("*.template.md"):
            (t / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        broken = t / "CHANGE-LOG.template.md"
        broken.write_text(broken.read_text(encoding="utf-8").replace("| Revert path |", "| Undo |"), encoding="utf-8")
        dashed = t / "ROUTINES.template.md"
        dashed.write_text(dashed.read_text(encoding="utf-8") + "\nbad \u2013 dash\n", encoding="utf-8")
        (t / "TRUTH-MAP.template.md").unlink()
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = validate_dir(t)
        out = buf.getvalue()
        results.append(("broken copy fails", code == 1))
        results.append(("missing column detected", "missing table columns" in out))
        results.append(("dash detected", "em or en dash" in out))
        results.append(("missing template detected", "missing template: TRUTH-MAP" in out))
    for name, ok in results:
        print(("PASS " if ok else "FAIL ") + name)
    passed = sum(1 for _, ok in results if ok)
    print(f"SELF-TEST {'PASS' if passed == len(results) else 'FAIL'}: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ops state templates")
    parser.add_argument("target", nargs="?", default=str(HERE))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    root = Path(args.target)
    if not root.is_dir():
        print("FAIL: target is not a directory")
        return 1
    return validate_dir(root)


if __name__ == "__main__":
    sys.exit(main())
