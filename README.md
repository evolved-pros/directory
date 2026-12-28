# Evolved Pros Directory

Public, MIT-licensed starter kits and operational templates from Evolved Pros. Built for teams running AI workflows who want deterministic guardrails, clean state files, and lower routine token burn.

## Starter Kits Included

| Kit | License | What it does |
|---|---|---|
| [`github-kits/01-tier1-zero-token-prefilters`](github-kits/01-tier1-zero-token-prefilters/) | MIT | Python stdlib pre-filter gates (delta watermark, site walk, RSS delta) designed to skip scheduled AI runs when nothing changed. |
| [`github-kits/06-truth-map-and-ops-state-kit`](github-kits/06-truth-map-and-ops-state-kit/) | MIT | Clean markdown schemas (`TRUTH-MAP`, `CHANGE-LOG`, `COMMS-FEED`, `ROUTINES`) and a deterministic state validator. |

## Verification & Sanitization Gate

Every commit and pull request runs `.github/workflows/sanitization-gate.yml` using `scripts/run-firewall.sh` (`gitleaks 8.30.1`, denylist checks, license checks, and unit/self-tests).

Run locally:

```bash
bash scripts/run-firewall.sh .
```

## License

MIT. See [`LICENSE`](LICENSE).
