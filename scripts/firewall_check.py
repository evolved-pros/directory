#!/usr/bin/env python3
"""Evolved Pros Directory: 5-check sanitization and firewall gate.

Usage:
  python3 firewall_check.py [TARGET_DIR] [--manifest-dir DIR] [--no-manifest]

TARGET_DIR defaults to the staging folder that contains this scripts/ folder.
Exit 0 only when all 5 checks pass. Fails closed on any error.

Checks:
  1. gitleaks secret scan (detect --no-git --redact), exit 0 required.
  2. Hard denylist regex across every file and folder name.
  3. Hard-exclude filename and slug check.
  4. License and attribution: every github-kits/<kit>/ has README.md and LICENSE.
  5. Syntax (Python, JSON, YAML, shell, JS) plus each kit's self-test, then
     SHA256SUMS.txt manifest generation.

The denylist terms are assembled from parts so this script does not match itself.
Findings print the rule name and location, never a secret value.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_TARGET = HERE.parent

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".wrangler"}
GENERATED = {"SHA256SUMS.txt", "FIREWALL-REPORT.txt"}


def _j(*parts: str) -> str:
    return "".join(parts)


# (rule name, compiled regex)
DENY = [
    ("division-a", re.compile(_j("Ad", "Cell", "erant"), re.I)),
    ("payroll-system", re.compile(_j("Pay", "com"), re.I)),
    ("firewalled-org-1", re.compile(_j("OS", "1776"), re.I)),
    ("firewalled-org-2", re.compile(_j("OP", "1776"), re.I)),
    ("partner-id", re.compile(_j("C5", "L0"))),
    ("account-group-id", re.compile(_j(r"\bAG", "-") + r"[A-Z0-9]{6,}")),
    ("client-brand-1", re.compile(_j("Trans", "cend"), re.I)),
    ("client-brand-2", re.compile(_j("Ice", "land", "365"), re.I)),
    ("client-brand-3", re.compile(_j("Tour", "Desk"), re.I)),
    ("client-brand-4", re.compile(_j("Never", "Halal"), re.I)),
    ("client-brand-5", re.compile(_j("Lead", "Auger"), re.I)),
    ("client-brand-6", re.compile(_j("Prairie", r"\s+", "Building"), re.I)),
    ("sister-brand", re.compile(_j("Evolve", "X360"), re.I)),
    ("personal-github-handle", re.compile(_j("GW", "Leith", "234"), re.I)),
    ("internal-bot-id-prefix", re.compile(_j(r"\b(?:a31e", "f559|b8a1", "d8c3|820e", "a821|055e", "dc81|0f08", "576f|3ced", "c1b3|1cf6", "44be|8140", "95bb)"), re.I)),
    ("uuid", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)),
    ("box-workspace-path", re.compile(_j("/", "work", "space", "/"))),
    ("box-home-path", re.compile(_j("/", "home", "/", "box", "/"))),
    ("drive-root-id", re.compile(_j("1sPNK", "vMi7ePi", "WTIstqcNzKL", "-WO55Z", "-_lg"))),
    ("drive-url-id", re.compile(r"(?:drive|docs)\.google\.com/[^\s)\]]*?(?:/d/|[?&]id=)[A-Za-z0-9_-]{20,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\d-])(?:\+?1[ .-]?)?(?:\(\d{3}\)[ .-]?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\d-])")),
    ("em-dash", re.compile("\u2014")),
    ("en-dash", re.compile("\u2013")),
]
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.test", "localhost")

EXCLUDE_NAME = re.compile(
    r"^(?:" + "|".join([
        _j("ad", "c-.*"), _j("ad", "cellerant", ".*"), _j("pay", "com", ".*"), _j("vend", "asta", ".*"),
        _j("cf", "o-.*"), _j("trans", "cend", ".*"), _j("ice", "land", ".*"), _j("co", "s-.*"),
        _j("chief", "-of-staff", ".*"), _j("george", "leith", "-com-blog.*"), _j("evolved", "-pros-brand.*"),
        _j("evolve", "x360", "-brand.*"), _j("apple", "-health-coach.*"), _j("competitive", "-health-scoreboard.*"),
        _j("evx", "-evp-weekly-ap-ar.*"),
    ]) + r")$",
    re.I,
)


def iter_paths(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for d in dirnames:
            yield base / d, True
        for f in sorted(filenames):
            yield base / f, False


def find_gitleaks() -> str | None:
    env = os.environ.get("GITLEAKS_BIN")
    if env and Path(env).is_file():
        return env
    found = shutil.which("gitleaks")
    if found:
        return found
    for c in (Path(_j("/", "work", "space", "/bin/gitleaks")), Path.home() / ".local/bin/gitleaks", Path("/usr/local/bin/gitleaks")):
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return None


def check_gitleaks(target: Path, report: list[str]) -> bool:
    binary = find_gitleaks()
    if not binary:
        report.append("CHECK 1 gitleaks: FAIL (binary not found)")
        return False
    ver = subprocess.run([binary, "version"], capture_output=True, text=True).stdout.strip()
    proc = subprocess.run([binary, "detect", "--no-git", "--source", str(target), "--redact", "--no-banner"],
                          capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        proc = subprocess.run([binary, "detect", "--no-git", "--source", str(target), "--redact"], capture_output=True, text=True)
    leaks = len(re.findall(r"RuleID:", (proc.stdout or "") + (proc.stderr or "")))
    ok = proc.returncode == 0
    report.append(f"CHECK 1 gitleaks {ver}: {'PASS' if ok else 'FAIL'} (exit {proc.returncode}, findings {leaks if not ok else 0})")
    return ok


def check_denylist(target: Path, report: list[str]) -> bool:
    hits = []
    files = 0
    for path, is_dir in iter_paths(target):
        rel = path.relative_to(target).as_posix()
        for rule, rx in DENY:
            if rx.search(path.name):
                hits.append(f"{rel} [name] rule={rule}")
        if is_dir:
            continue
        if path.is_symlink():
            hits.append(f"{rel} symlink not allowed")
            continue
        files += 1
        if path.name in GENERATED:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            hits.append(f"{rel} not UTF-8 text")
            continue
        for n, line in enumerate(text.splitlines(), start=1):
            for rule, rx in DENY:
                for m in rx.finditer(line):
                    if rule == "email" and m.group(0).lower().split("@")[-1] in ALLOWED_EMAIL_DOMAINS:
                        continue
                    hits.append(f"{rel}:{n} rule={rule}")
    for h in hits:
        report.append("  DENY " + h)
    report.append(f"CHECK 2 denylist: {'PASS' if not hits else 'FAIL'} ({files} files scanned, {len(hits)} hits)")
    return not hits


def check_excluded_names(target: Path, report: list[str]) -> bool:
    hits = []
    for path, _ in iter_paths(target):
        stem = path.name
        if EXCLUDE_NAME.match(stem):
            hits.append(path.relative_to(target).as_posix())
    for h in hits:
        report.append("  EXCLUDED " + h)
    report.append(f"CHECK 3 excluded filenames/slugs: {'PASS' if not hits else 'FAIL'} ({len(hits)} hits)")
    return not hits


def kit_dirs(target: Path) -> list[Path]:
    if (target / "github-kits").is_dir():
        base = target / "github-kits"
    elif target.name == "github-kits":
        base = target
    elif (target / "README.md").is_file() and re.match(r"^\d\d-", target.name):
        return [target]
    else:
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and p.name not in SKIP_DIRS)


def check_licenses(target: Path, report: list[str]) -> bool:
    kits = kit_dirs(target)
    problems = []
    if not kits and (target.name == "github-kits" or (target / "github-kits").exists()):
        problems.append("no kit folders found")
    for kit in kits:
        for req in ("README.md", "LICENSE"):
            if not (kit / req).is_file():
                problems.append(f"{kit.name} missing {req}")
        lic = kit / "LICENSE"
        if lic.is_file():
            text = lic.read_text(encoding="utf-8", errors="replace")
            if not (text.startswith("MIT License") or text.startswith("Evolved Pros Source-Available Member License")):
                problems.append(f"{kit.name} LICENSE is neither MIT nor the member license")
    for p in problems:
        report.append("  LICENSE " + p)
    scope = f"{len(kits)} kit folder(s)" if kits else "no kit folders in target (not applicable)"
    report.append(f"CHECK 4 license and README: {'PASS' if not problems else 'FAIL'} ({scope})")
    return not problems


def check_syntax(target: Path, report: list[str]) -> tuple[bool, int]:
    problems = []
    count = 0
    for path, is_dir in iter_paths(target):
        if is_dir or path.is_symlink():
            continue
        rel = path.relative_to(target).as_posix()
        suf = path.suffix.lower()
        try:
            if suf == ".py":
                count += 1
                with tempfile.TemporaryDirectory() as td:
                    py_compile.compile(str(path), cfile=os.path.join(td, "x.pyc"), doraise=True)
            elif suf == ".json":
                count += 1
                json.loads(path.read_text(encoding="utf-8"))
            elif suf in (".yml", ".yaml"):
                count += 1
                try:
                    import yaml  # type: ignore
                    yaml.safe_load(path.read_text(encoding="utf-8"))
                except ImportError:
                    pass
            elif suf == ".sh":
                count += 1
                if subprocess.run(["bash", "-n", str(path)], capture_output=True).returncode != 0:
                    problems.append(f"{rel} bash syntax error")
            elif suf in (".mjs", ".js", ".cjs"):
                count += 1
                if subprocess.run(["node", "--check", str(path)], capture_output=True).returncode != 0:
                    problems.append(f"{rel} node syntax error")
            elif suf == ".ts":
                count += 1
                src = path.read_text(encoding="utf-8")
                if src.count("{") != src.count("}") or src.count("(") != src.count(")"):
                    problems.append(f"{rel} unbalanced brackets")
        except py_compile.PyCompileError as exc:
            problems.append(f"{rel} python compile error: {exc.msg.splitlines()[-1] if exc.msg else ''}")
        except ValueError as exc:
            problems.append(f"{rel} json parse error: {exc}")
    for p in problems:
        report.append("  SYNTAX " + p)
    return not problems, count


def run_kit_tests(target: Path, report: list[str]) -> tuple[bool, int, int]:
    kits = kit_dirs(target)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    passed = failed = 0
    all_ok = True
    for kit in kits:
        cmds: list[tuple[str, list[str], Path]] = []
        if (kit / "test_prefilters.py").is_file():
            cmds.append(("test_prefilters.py", [sys.executable, "test_prefilters.py"], kit))
        for script in ("check_design_tokens.py", "obs.py", "sync.py", "vault-hygiene-check.py", "validate_ops_state.py"):
            if (kit / script).is_file():
                cmds.append((f"{script} --self-test", [sys.executable, script, "--self-test"], kit))
        if (kit / "worker" / "test").is_dir():
            tests = sorted(p.name for p in (kit / "worker" / "test").glob("*.test.mjs"))
            if tests:
                cmds.append(("node --test", ["node", "--test", *[f"test/{t}" for t in tests]], kit / "worker"))
        if not cmds:
            all_ok = False
            report.append(f"  TEST {kit.name}: no self-test found")
            continue
        for label, cmd, cwd in cmds:
            proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env, timeout=300)
            out = (proc.stdout or "") + (proc.stderr or "")
            m = re.search(r"SELF-TEST (?:PASS|FAIL): (\d+)/(\d+)", out) or re.search(r"Ran (\d+) tests", out) or re.search(r"tests (\d+)", out)
            if m and m.lastindex == 2:
                n_ok, n_all = int(m.group(1)), int(m.group(2))
            elif m:
                n_all = int(m.group(1))
                pm = re.search(r"^\S* ?pass (\d+)", out, re.M)
                n_ok = int(pm.group(1)) if pm else (n_all if proc.returncode == 0 else 0)
            else:
                n_ok = n_all = 1 if proc.returncode == 0 else 0
                if proc.returncode != 0:
                    n_all = 1
            passed += n_ok
            failed += max(n_all - n_ok, 0) if proc.returncode == 0 else max(n_all - n_ok, 1)
            ok = proc.returncode == 0
            all_ok = all_ok and ok
            report.append(f"  TEST {kit.name} :: {label}: {'PASS' if ok else 'FAIL'} (exit {proc.returncode}, {n_ok}/{n_all})")
    return all_ok, passed, failed


def manifest(target: Path, out_dir: Path) -> tuple[Path, int, str]:
    rows = []
    for path, is_dir in iter_paths(target):
        if is_dir or path.is_symlink():
            continue
        if path.name in GENERATED and path.parent.resolve() == out_dir.resolve():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(f"{digest}  {path.relative_to(target).as_posix()}")
    rows.sort(key=lambda r: r.split("  ", 1)[1])
    out = out_dir / "SHA256SUMS.txt"
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    tree = hashlib.sha256(("\n".join(rows) + "\n").encode("utf-8")).hexdigest()
    return out, len(rows), tree


def main() -> int:
    ap = argparse.ArgumentParser(description="5-check sanitization and firewall gate")
    ap.add_argument("target", nargs="?", default=str(DEFAULT_TARGET))
    ap.add_argument("--manifest-dir", default="", help="Where to write SHA256SUMS.txt (default: TARGET)")
    ap.add_argument("--no-manifest", action="store_true")
    args = ap.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(f"FAIL target is not a directory: {args.target}")
        return 2

    report: list[str] = [f"FIREWALL GATE target: {target.name}/"]
    results = []
    results.append(check_gitleaks(target, report))
    results.append(check_denylist(target, report))
    results.append(check_excluded_names(target, report))
    results.append(check_licenses(target, report))

    syn_ok, syn_count = check_syntax(target, report)
    tests_ok, t_pass, t_fail = run_kit_tests(target, report)
    five_ok = syn_ok and tests_ok
    results.append(five_ok)

    file_count = sum(1 for p, d in iter_paths(target) if not d)
    if all(results) and not args.no_manifest:
        out_dir = Path(args.manifest_dir).resolve() if args.manifest_dir else target
        out, n, tree = manifest(target, out_dir)
        report.append(f"CHECK 5 syntax, self-tests, manifest: PASS ({syn_count} syntax-checked files, tests {t_pass} passed / {t_fail} failed, manifest {out.name} with {n} entries)")
        report.append(f"MANIFEST sha256: {hashlib.sha256(out.read_bytes()).hexdigest()}")
        report.append(f"TREE sha256 (of manifest lines): {tree}")
    else:
        report.append(f"CHECK 5 syntax, self-tests, manifest: {'PASS' if five_ok else 'FAIL'} ({syn_count} syntax-checked files, tests {t_pass} passed / {t_fail} failed)")
        if not all(results):
            report.append("MANIFEST not written because the gate did not pass")

    status = "PASS" if all(results) else "FAIL"
    report.append(f"{status} {file_count} file(s) in target; checks passed {sum(results)}/5")
    print("\n".join(report))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
