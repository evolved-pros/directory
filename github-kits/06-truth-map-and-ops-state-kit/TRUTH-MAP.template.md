# Truth Map: <Area or Project Name>

Updated: YYYY-MM-DD (time zone) | Owner: <role or name>

A truth map says where the real facts for one area live, and which source wins when two sources disagree. Keep one file per area.

## 1. Where Live Facts Live

| Fact type | Source of truth | How to verify | Last verified |
|---|---|---|---|
| Current offer and pricing | <live page or system> | Open the live URL and read it | YYYY-MM-DD |
| Project status | <tracker or lane file> | Read the latest entry | YYYY-MM-DD |
| Decisions | <decisions log> | Find the latest signed decision | YYYY-MM-DD |
| Accounts and tools | <account list, no passwords> | Confirm access works | YYYY-MM-DD |

## 2. Conflict-Resolution Hierarchy (Highest Wins)

1. The owner's latest signed decision.
2. Live production state (live URL, live dashboard, merged and deployed commit).
3. The canonical context file for this area, plus the last 3 daily notes.
4. Local working notes and lane files.
5. Dashboards, pages, and summaries (views only). If a view disagrees with its source, the source wins.

## 3. Forbidden Stale Sources

- Memory or old chat summaries for prices, dates, or live copy.
- Drafts, previews, or staging URLs cited as live proof.
- Archived folders.
- Any number without a source and a date.

## 4. Open Questions

- <question> | Owner: <who> | Needed by: YYYY-MM-DD
