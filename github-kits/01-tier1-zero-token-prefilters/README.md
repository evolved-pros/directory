# Tier 1 Zero-Token Pre-Filter Kit

Public starter kit. License: MIT (see `LICENSE`).

**Recommended Jan 8 Mastermind #1 GitHub Starter Kit drop, paired with the GTM and Sales Execution Bot.** Members who run GTM, outbound, or watch bots can put one of these gates in front of each scheduled check, so the model wakes only when something actually changed.

These gates are designed to skip runs when nothing changed. We have not published a measured token saving for member setups, so treat any percentage as something to measure on your own routines.

## What is inside

| File | What it does |
|---|---|
| `delta_watermark_gate.py` | Compares JSON records (CRM rows, scoreboard rows, brand mentions) with a ledger. Silent when nothing is new or changed. Prints only the trimmed new or changed records. |
| `profiles.example.json` | Field profiles for the delta gate: `crm-pipeline`, `scoreboard`, `brand-mentions`. Copy it and edit the fields to fit your data. |
| `site_walk_gate.py` | Checks HTTP status, TLS certificate expiry, latency, and required or forbidden keywords for each site in a config. Silent when every check is green. |
| `site_walk_gate.example.json` | Example site list. Replace the example URLs with your own. |
| `rss_delta_gate.py` | Reads RSS or Atom feeds and prints only items not seen before, trimmed to 7 fields. |
| `test_prefilters.py` | Test suite for all three gates. Uses a local HTTP server, no internet needed. |
| `fixtures/` | Sample inputs used by the tests. |

## Requirements

- Python 3.9 or newer, standard library only. No packages to install.
- Tested on Python 3.13 on Linux.

## Quick start

```bash
# 1. Prove the kit works on your machine
python3 test_prefilters.py

# 2. Watch a CRM export for new or changed deals
python3 delta_watermark_gate.py --input crm_export.json --ledger state/crm_ledger.json --profile crm-pipeline

# 3. Check your sites (validate the config first)
python3 site_walk_gate.py --config site_walk_gate.example.json --dry-run
python3 site_walk_gate.py --config site_walk_gate.example.json

# 4. Watch a feed for new posts
python3 rss_delta_gate.py --feed https://example.com/feed.xml --ledger state/feed_seen.json
```

## How to wire it to a bot or routine

1. Schedule the gate, not the model. Run the gate from cron, a CI job, or your automation tool.
2. If the gate prints nothing and exits 0, stop. Do not wake the model.
3. If the gate prints JSON, pass only that JSON to the model as the input for its summary or draft.
4. If the gate exits 1, something broke (bad input, missing config, unreachable feed). Alert a human instead of asking the model to guess.

Use `--no-commit` to preview a delta without updating the ledger.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Nothing changed (no output), or a delta was printed |
| 1 | Input, config, or fetch error, or (site walk gate) at least one failed check |

## Custom profiles

Each profile lists the fields to keep. Keep 6 to 10 decision-relevant fields. `aliases` maps alternate field names (for example `lastTouch`) onto one canonical field. Every profile must include `id`.
