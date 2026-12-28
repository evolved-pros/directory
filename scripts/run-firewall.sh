#!/usr/bin/env bash
# Run the 5-check sanitization and firewall gate.
# Usage: run-firewall.sh [TARGET_DIR] [extra firewall_check.py options]
# Default target: the staging folder that contains this scripts/ folder.
set -uo pipefail
if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
  rm -f gitleaks gitleaks.tgz
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1
if [ "$#" -ge 1 ] && [[ "$1" != --* ]]; then
  TARGET="$1"; shift
else
  TARGET="$(dirname "$HERE")"
fi
python3 "$HERE/firewall_check.py" "$TARGET" "$@"
exit $?
