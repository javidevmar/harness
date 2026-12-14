---
description: Start the next eligible feature through its harness effort lane
agent: leader
---

Load `.agents/skills/epic-workflow/SKILL.md` when an `initiative` or branch
work is involved.

- Resume the sole `in_progress` feature first; otherwise pick the first
  non-`done`/`blocked` feature in ascending `id`. Never parallelize features of
  one epic.
- `effort: quick`: skip `spec-author`; run `test-generator → implementer →
  reviewer` from approved `acceptance`, then the single human commit gate.
- Other efforts: `pending` → launch `spec-author` and stop at `spec_ready` for
  human approval. Then set `in_progress` → `test-generator` → locked handoff →
  `implementer` → `reviewer`. Never touch code before approval.
- Accept only path or marker results. Forward
  `THIS IS THE TESTS -> progress/tests_<name>.md` by reference after reading
  the contract and running `test-lock verify`; never forward escalations.
- On `APPROVED`, stop for the user's working-tree review. Commit only with
  explicit approval through `harness git commit ... --approved`.
