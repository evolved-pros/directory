# Truth Map and Ops State Kit

Public starter kit. License: MIT (see `LICENSE`). Optional second public starter.

Four markdown templates that keep a small operation honest about where facts live, what changed, what shipped, and which routines run. Plus a validator that checks the structure before you rely on the files.

## Files

| File | Purpose |
|---|---|
| `TRUTH-MAP.template.md` | Where the real facts for one area live, and which source wins when sources disagree. |
| `CHANGE-LOG.template.md` | Append-only log of rule, skill, routine, and process changes, with approver, test status, and revert path. |
| `COMMS-FEED.template.md` | One feed of shipped milestones for whoever writes communications. |
| `ROUTINES.template.md` | Register of scheduled and event-driven routines with trigger, output, quiet rule, and last real run. |
| `validate_ops_state.py` | Checks required headings, table columns, and fields. Fails on em or en dashes and secret-looking strings. |

## Requirements

Python 3.9 or newer, standard library only. Tested on Python 3.13 on Linux.

## Use

```bash
python3 validate_ops_state.py --self-test

# Copy the templates into your own notes folder and fill them in.
mkdir -p ../ops-state
cp *.template.md ../ops-state/

# Validate your filled-in copies. File names must start with the template name,
# for example TRUTH-MAP.sales.md or ROUTINES.md.
python3 validate_ops_state.py ../ops-state
```

Exit 0 means every recognized file passed and all four template types are present.

## Suggested rhythm

1. Write one truth map per area before you automate anything in it.
2. Add a change log line every time a rule, routine, or script changes, including how to undo it.
3. Append to the comms feed when something ships.
4. Review the routines register weekly and mark routines to keep, pause, or retire.
