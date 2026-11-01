---
description: Start the next pending feature through the SDD flow (spec first)
agent: leader
---

Implement the next pending feature following the SDD flow in `AGENTS.md` and
`.agents/specs.md`.

- If the feature is `pending`: launch the `spec-author` and stop so the human
  can approve the spec.
- If the feature is `spec_ready`: do not touch code. Remind the human to review
  `specs/<NNN>_<name>/` and say "approved".
- If the feature is `in_progress`: ask whether to resume the implementer or
  abort.
