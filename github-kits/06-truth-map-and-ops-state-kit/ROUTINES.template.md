# Routines Register

One row per scheduled or event-driven routine. Update the last run column after each real run, with proof from the run itself, not from the schedule.

## Columns

| Column | Meaning |
|---|---|
| Routine | Short unique name |
| Owner | Role responsible |
| Trigger | Cron with time zone, or the event that fires it |
| Purpose | What it produces |
| Output | Where the result lands |
| Quiet rule | What it does when nothing changed |
| Enabled | yes or no |
| Last run | YYYY-MM-DD HH:MM and result |

## Register

| Routine | Owner | Trigger | Purpose | Output | Quiet rule | Enabled | Last run |
|---|---|---|---|---|---|---|---|
| <routine-name> | <owner> | <schedule or event> | <purpose> | <output> | silent when nothing changed | yes | YYYY-MM-DD HH:MM ok |
