---
name: review-checklist
description: Final-state review criteria and verdict format for evaluating a feature before declaring it done. Use whenever reviewing an implemented feature, running the reviewer role, checking whether a working tree is ready to close or commit, or auditing test quality, vertical slice completeness, architecture compliance, and branch/PR evidence—even if the user only says "review this", "is it ready to ship", or "check before committing".
---

# Review checklist

Use this checklist as the `reviewer` (or before closing a feature) to evaluate
everything a mechanical script cannot judge. Always read
`.agents/checkpoints-project.md` alongside this skill when it exists in a target
repository.

## 1. Mechanical prerequisite (do not re-check by hand)

Run `./init.sh --strict` (and `validate.py --check-protected-paths` when
applicable). A green run already proves required files, runner config, valid
queue state, `## Slice` fields, `tests.md` requirement coverage, `test-lock`
SHA-256 integrity, unchecked task detection and project checks. Stop and reject
immediately if the gate is red; spend your review attention on semantic quality
below.

## 2. Test quality and vertical slice

- **Meaningful RED and assertions:** read `progress/tests_<name>.md` and the
  test files. Verify the original RED failed for missing behavior (not syntax or
  setup) and that assertions test real behavior rather than trivial tautologies
  or over-mocked internals.
- **Real traceability:** confirm each `R<n>` (or approved `acceptance` item for
  `quick` / `sdd: false`) is genuinely proven by the mapped test, not merely
  mentioned in `tests.md`.
- **Behavioral tests only:** reject tests that assert documentation contents,
  directory structure or filenames; `./init.sh` and review cover those.
- **Working vertical slice:** run or walk the `Demo` in `design.md` and confirm
  it crosses every declared layer, or that `Enabler: yes` justifies why the
  change cannot be sliced.

## 3. Architecture, safety and sources of truth

- **Repo rules:** verify modified files respect `.agents/architecture.md`,
  `.agents/conventions.md` and `.agents/style.md` (boundaries, naming, errors,
  logging).
- **Dependencies and hygiene:** no new dependency without explicit user consent;
  no secrets, debug prints, temporary files or context-free TODOs.
- **Synchronized truth:** when schema, models, migrations, docs or harness
  `templates/`/`adapters/` change, verify every counterpart updated in the same
  change. Inherited harness files must stay unmodified in targets.

## 4. Branch, PR and approval discipline

- **Branch provenance:** verify `feature/<name>`, base/predecessor choice and
  actual remote PR state (not ancestry alone, to catch squash/rebase merges).
  Same-epic features stay strictly sequential; one PR per feature.
- **Pending actions stay pending:** never demand publication before working-tree
  review, and reject any unapproved git/GitHub mutation.

## Verdict format

Write `progress/review_<name>.md` using this template (cite exact files and
lines; never edit code or tests yourself):

```markdown
# Review — feature <id> <name>

**Verdict:** APPROVED | CHANGES_REQUESTED

## Gate
- `./init.sh --strict`: pass | fail

## Traceability & test quality
- R1: [x] proven by `test_...` (`path:line`)

## Findings (file:line)
- (None, or route each defect explicitly: `leader -> test-generator` or `leader -> implementer`)

## Branch / PR evidence
- Branch, base/predecessor SHA, actual PR state (or pending approval).
```

Return exactly one line in chat: `APPROVED -> progress/review_<name>.md` or
`CHANGES_REQUESTED -> progress/review_<name>.md`.
