#!/usr/bin/env python3
"""Tier 1 watermark delta gate: trim JSON records and report only new or changed ones.

Keeps a ledger of record fingerprints. A record is new if its id is unseen.
A record is changed if its trimmed-field fingerprint differs from the ledger.
Exits 0 with no stdout when there are 0 new or changed records (nothing for a
model to read, so a scheduled run can stop here at zero tokens).
Exits 0 and prints trimmed JSON when a delta exists.
Exits 1 on input errors.

Profiles live in profiles.example.json (or your own file passed with --profiles),
so you choose which 6 to 10 fields matter for each data source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_PROFILES = HERE / "profiles.example.json"


def load_profiles(path: Path) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[str, ...]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    profiles = {k: tuple(v) for k, v in (data.get("profiles") or {}).items()}
    aliases = {k: tuple(v) for k, v in (data.get("aliases") or {}).items()}
    if not profiles:
        raise ValueError("profiles file has no profiles")
    for name, fields in profiles.items():
        if "id" not in fields:
            raise ValueError(f"profile {name} must include id")
    return profiles, aliases


def pick(record: dict, field: str, aliases: dict[str, tuple[str, ...]]):
    for name in aliases.get(field, (field,)):
        if name in record and record[name] is not None:
            return record[name]
    if field in record:
        return record[field]
    return None


def trim(record: dict, fields: tuple[str, ...], aliases: dict[str, tuple[str, ...]]) -> dict:
    out = {field: pick(record, field, aliases) for field in fields}
    if "hash" in out and not out["hash"]:
        basis = str(out.get("url") or out.get("id") or "")
        out["hash"] = hashlib.sha256(basis.encode("utf-8")).hexdigest()
    return out


def fingerprint(trimmed: dict) -> str:
    blob = json.dumps(trimmed, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def load_records(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        for key in ("records", "items", "results", "data"):
            if isinstance(data.get(key), list):
                records = data[key]
                break
        else:
            raise ValueError("no record list")
    else:
        raise ValueError("unsupported json")
    if not all(isinstance(r, dict) for r in records):
        raise ValueError("records must be objects")
    return records


def load_ledger(path: Path) -> dict:
    if not path.is_file():
        return {"records": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"records": {}}
    data.setdefault("records", {})
    return data


def compute_delta(records, ledger, fields, aliases):
    known = ledger.get("records") or {}
    changed, next_known = [], dict(known)
    new_count = changed_count = 0
    for record in records:
        trimmed = trim(record, fields, aliases)
        rid = trimmed.get("id")
        if rid is None or rid == "":
            continue
        rid = str(rid)
        fp = fingerprint(trimmed)
        prev = known.get(rid)
        if prev == fp:
            continue
        changed.append({k: trimmed[k] for k in fields})
        if prev is None:
            new_count += 1
        else:
            changed_count += 1
        next_known[rid] = fp
    return changed, new_count, changed_count, next_known


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Watermark delta gate")
    parser.add_argument("--input", required=True, help="JSON file of records")
    parser.add_argument("--ledger", required=True, help="Watermark ledger JSON")
    parser.add_argument("--profile", required=True, help="Profile name from the profiles file")
    parser.add_argument("--profiles", default=str(DEFAULT_PROFILES), help="Profiles JSON file")
    parser.add_argument("--no-commit", action="store_true", help="Do not update the ledger")
    args = parser.parse_args(argv)

    try:
        profiles, aliases = load_profiles(Path(args.profiles))
        if args.profile not in profiles:
            raise ValueError("unknown profile")
        records = load_records(Path(args.input))
        ledger = load_ledger(Path(args.ledger))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}, separators=(",", ":")))
        return 1

    changed, new_count, changed_count, next_known = compute_delta(records, ledger, profiles[args.profile], aliases)
    if not changed:
        return 0

    if not args.no_commit:
        ledger_path = Path(args.ledger)
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps({"records": next_known}, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "gate": "delta_watermark_gate",
        "profile": args.profile,
        "delta": len(changed),
        "new": new_count,
        "changed": changed_count,
        "items": changed,
    }, separators=(",", ":"), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
