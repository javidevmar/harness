---
description: Close a reviewed feature and session through the session-close skill
agent: leader
---

Load `.agents/skills/session-close/SKILL.md` and follow it.

- First require reviewer `APPROVED`, a green `./init.sh` and explicit user
  review of the uncommitted tree. Without that approval, change nothing.
- With approval: set `done`, append the compact history entry, delete
  `progress/{spec,tests,impl,review}_<name>.md`,
  `progress/tests_<name>.lock.json` and `progress/active/<name>.md`, then reset
  `progress/current.md`.
- Commit atomically only with explicit commit approval:
  `.harness/bin/harness git commit --message "<conventional>" --files <...>
  --approved` and require `OK`. Never push without separate approval.
