#!/usr/bin/env python3
"""Tier 1 site walk gate.

Checks HTTP status, TLS certificate validity, latency, and keyword rules for
each property in a config file. Exits 0 with no stdout when every check is
green, so a scheduled monitor can stop before any model reads anything.
Exits 1 and prints a compact JSON delta on failure or regression.
"""
from __future__ import annotations

import argparse
import json
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).with_name("site_walk_gate.example.json")
USER_AGENT = "site-walk-gate/1.0"


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        cfg = json.load(fh)
    if not isinstance(cfg, dict) or not isinstance(cfg.get("properties"), list):
        raise SystemExit("config must be an object with a properties list")
    return cfg


def cert_days_left(hostname: str, port: int, timeout: float, warn_days: int = 7) -> tuple[bool, str]:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
    except Exception as exc:
        return False, type(exc).__name__
    not_after = cert.get("notAfter") if cert else None
    if not not_after:
        return False, "missing_notAfter"
    try:
        expires = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    except ValueError:
        return False, "bad_notAfter"
    days = (expires - datetime.now(timezone.utc)).total_seconds() / 86400
    if days < 0:
        return False, "expired"
    if days < warn_days:
        return False, f"expires_within_{warn_days}d"
    return True, "ok"


def fetch(url: str, timeout: float) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    started = time.perf_counter()
    status = None
    body = b""
    err = None
    final_url = url
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            final_url = resp.geturl()
            body = resp.read(500_000)
    except urllib.error.HTTPError as exc:
        status = exc.code
        final_url = exc.geturl() if hasattr(exc, "geturl") else url
        try:
            body = exc.read(200_000)
        except Exception:
            body = b""
        err = "HTTPError"
    except Exception as exc:
        err = type(exc).__name__
    latency_ms = int((time.perf_counter() - started) * 1000)
    return {
        "status": status,
        "latency_ms": latency_ms,
        "final_url": final_url,
        "text": body.decode("utf-8", errors="replace"),
        "error": err,
    }


def check_property(prop: dict, defaults: dict) -> list[dict]:
    name = prop.get("name") or prop.get("id") or "unnamed"
    url = prop["url"]
    timeout = float(prop.get("timeout_s", defaults.get("timeout_s", 15)))
    max_latency = int(prop.get("max_latency_ms", defaults.get("max_latency_ms", 8000)))
    expect_status = prop.get("expect_status", defaults.get("expect_status", [200]))
    if isinstance(expect_status, int):
        expect_status = [expect_status]

    result = fetch(url, timeout)
    reasons = []
    if result["error"] and result["status"] is None:
        reasons.append("fetch_error:" + result["error"])
    if result["status"] not in expect_status:
        reasons.append("status:" + str(result["status"]))
    if result["latency_ms"] > max_latency:
        reasons.append("latency_ms:" + str(result["latency_ms"]))

    ssl_note = "skipped"
    if url.lower().startswith("https://"):
        parsed = urllib.parse.urlparse(url)
        ok, ssl_note = cert_days_left(parsed.hostname or "", parsed.port or 443, timeout,
                                      int(prop.get("cert_warn_days", defaults.get("cert_warn_days", 7))))
        if not ok:
            reasons.append("ssl:" + ssl_note)

    text_lower = result["text"].lower()
    for kw in prop.get("require_keywords", []):
        if kw.lower() not in text_lower:
            reasons.append("missing_keyword:" + kw)
    for kw in prop.get("forbid_keywords", []):
        if kw.lower() in text_lower:
            reasons.append("forbidden_keyword:" + kw)

    if not reasons:
        return []
    return [{
        "property": name,
        "url": url,
        "status": result["status"],
        "latency_ms": result["latency_ms"],
        "ssl": ssl_note,
        "reasons": reasons,
    }]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Tier 1 site walk gate")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--url", action="append", default=[], help="Override: check this URL (repeatable)")
    parser.add_argument("--dry-run", action="store_true", help="Validate config only; no network")
    parser.add_argument("--simulate-fail", action="store_true", help="Force one simulated failure")
    parser.add_argument("--baseline", default="", help="Optional previous delta JSON for regression compare")
    args = parser.parse_args(argv)

    cfg_path = Path(args.config)
    if not cfg_path.is_file():
        print(json.dumps({"ok": False, "error": "config_missing", "config": cfg_path.name}, separators=(",", ":")))
        return 1
    try:
        cfg = load_config(cfg_path)
    except (SystemExit, ValueError):
        print(json.dumps({"ok": False, "error": "config_invalid"}, separators=(",", ":")))
        return 1
    props = list(cfg["properties"])
    if args.url:
        props = [{"name": u, "url": u, "require_keywords": []} for u in args.url]

    if args.dry_run and not args.simulate_fail:
        for prop in props:
            url = str(prop.get("url") or "")
            if not url.startswith(("http://", "https://")):
                print(json.dumps({"ok": False, "error": "missing_or_bad_url"}, separators=(",", ":")))
                return 1
        return 0

    failures: list[dict] = []
    if not args.dry_run:
        defaults = {k: cfg[k] for k in ("timeout_s", "max_latency_ms", "expect_status", "cert_warn_days") if k in cfg}
        for prop in props:
            failures.extend(check_property(prop, defaults))

    if args.simulate_fail:
        failures.append({
            "property": props[0].get("name") if props else "simulated",
            "url": props[0].get("url") if props else None,
            "status": 599,
            "latency_ms": None,
            "ssl": "simulated",
            "reasons": ["simulated_fail"],
        })

    if args.baseline and failures:
        try:
            prev = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
            prev_keys = {(f.get("property"), tuple(f.get("reasons") or [])) for f in prev.get("failures", [])}
            for item in failures:
                item["regression"] = (item.get("property"), tuple(item.get("reasons") or [])) not in prev_keys
        except Exception:
            pass

    if not failures:
        return 0

    print(json.dumps({
        "ok": False,
        "gate": "site_walk_gate",
        "failed": len(failures),
        "failures": failures,
    }, separators=(",", ":"), ensure_ascii=True))
    return 1


if __name__ == "__main__":
    sys.exit(main())
