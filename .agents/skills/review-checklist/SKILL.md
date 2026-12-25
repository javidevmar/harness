---
name: review-checklist
description: "Final-state review criteria and verdict format for evaluating a feature before declaring it done, including stack-wide `stack-audit` for multi-PR stacks and periodic Ponytail Ultra (`ponytail-audit`) cross-cutting audits. Use whenever reviewing an implemented feature, running the reviewer role, checking whether a working tree is ready to close or commit, merging a multi-PR stack, running a repo-wide audit, or auditing test quality, vertical slice completeness, architecture compliance, code redundancy/simplicity (including ponytail-review), and branch/PR evidence—even if the user only says \"review this\", \"is it ready to ship\", \"check before committing\", \"audit the stack\", or \"audit the repo\"."
---

# Review checklist

Use this checklist as the `reviewer` (or before closing a feature) to evaluate
everything a mechanical script cannot judge. Always read
`.agents/checkpoints-project.md` alongside this skill when it exists in a target
repository.

## 1. Mechanical prerequisite (do not re-check by hand)

Before delegating `reviewer`, the leader runs `harness preflight <feature>`
(add `--target <repo>` when needed), which checks every spec task is `[x]`,
verifies the full `test-lock` manifest and that no changed/untracked test file
is missing from it, and runs `./init.sh --strict`. Then run
`./init.sh --strict` (and `validate.py --check-protected-paths` when
applicable). A green preflight already proves required files, runner config,
valid queue state, `## Slice` fields, `tests.md` requirement coverage,
`test-lock` SHA-256 integrity, checked tasks and project checks. Stop and
reject immediately if preflight or the gate is red; spend your review
attention on semantic quality below.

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
- **Dependencies and hygiene:** verify `## Dependencies` in `design.md` (or the
  pre-implementation record in `progress/current.md` / `active/<name>.md` for
  `quick` / `sdd: false`) analyzes adding, replacing or removing new or existing
  dependencies; fail on missing analysis or any dependency change without
  explicit user consent. No secrets, debug prints, temporary files or
  context-free TODOs.
- **Synchronized truth:** when schema, models, migrations, docs or harness
  `templates/`/`adapters/` change, verify every counterpart updated in the same
  change. Inherited harness files must stay unmodified in targets.
- **Bounded interactive checks:** wrap any interactive browser/server check
  (`agent-browser eval`, dev-server smoke checks, etc.) in an explicit shell
  timeout, never an unbounded async Promise. Before returning a verdict or
  handing control back, verify every spawned dev server, browser daemon and
  background task is terminated (no orphans left running).

## 4. Redundancy and simplicity (Ponytail-aware)

Evaluate whether any added code, abstraction or wrapper is redundant or
over-engineered relative to the diff and its immediate surrounding code (never
run repo-wide audits during a single feature review):

- **Skill and active level:** if `ponytail-review` (or `ponytail`) is available
  in the runtime, load it and calibrate strictness to its active level:
  - `lite`: flag only dead code, unused helpers/imports and obvious duplication.
  - `full`: enforce YAGNI—reject reinvented stdlib/platform features,
    speculative abstractions, unused options and unneeded dependencies.
  - `ultra`: strictest bar—every added file, helper or indirection must justify
    why a simpler direct/native implementation cannot satisfy the requirement.
  - **Not installed / `off`:** do not block; run a lightweight built-in YAGNI
    check (does native platform/stdlib or existing code already do this?).
- **Legitimate justifications (do not cut silently):** an apparent abstraction
  is justified when required by an approved `R<n>` / `acceptance` item (propose
  a spec amendment if it truly looks unnecessary), an architecture/security
  boundary in `.agents/architecture.md` or `## Slice`, or an explicit
  `Enabler: yes` in `design.md` with a named consumer. Never edit or simplify
  tests directly; route redundant tests to `leader -> test-generator`.

## 5. Branch, PR and approval discipline

- **Branch provenance:** verify `feature/<name>`, base/predecessor choice and
  actual remote PR state (not ancestry alone, to catch squash/rebase merges).
  Same-epic features stay strictly sequential; one PR per feature.
- **Pending actions stay pending:** never demand publication before working-tree
  review, and reject any unapproved git/GitHub mutation.

## 6. Stack-wide audit (`stack-audit`)

Required before merging any multi-PR stack (`<trunk>..HEAD`, for example
`main..HEAD`); a per-PR `APPROVED` verdict is not sufficient. Run it on the
combined stack diff:

- **Ponytail (`full`):** audit the combined stack for duplicated/reinvented UI
  primitives, dead or redundant helpers and speculative abstractions introduced
  across features (upgrade to `ultra` when explicitly requested).
- **Cross-layer contract verification:** check that BFF/API validators and query
  helpers accept and reject the same inputs across features (a validator that
  accepts values the query helper rejects causes runtime 500s). Walk
  cross-feature integrations for regressions invisible inside a single PR.
- **Resolution:** route production fixes to `implementer` and test changes to
  `test-generator` (never edit tests inside an audit); consolidate duplicated
  primitives and reconcile validator/query contracts rather than merely noting
  them.
- **Gate:** run `./init.sh --strict`; record the audit result and evidence in
  `progress/review_<name>.md` (or the stack's closing history entry) and block
  the merge until every finding is fixed and the gate is green.

## 7. Ponytail Ultra periodic audit (`ponytail-audit`)

Periodic cross-cutting cleanup across siloed features/epics, or when the user
asks for a repo-wide Ponytail/Ultra audit. It is not a single-feature review;
apply the `ultra` bar (every added file, helper or abstraction must justify why
a simpler direct/native implementation cannot satisfy the requirement) and
never weaken or delete tests directly.

- **Phase 1 — 3 parallel read-only domain auditors:** launch three read-only
  auditors for (1) UI/frontend, (2) BFF/API/domain, and (3) infra/tests/docs
  plus `progress/` hygiene (adapt domain names to the repo). Each returns
  `file:line` evidence for dead/redundant code, wasted SSR/API queries, orphan
  `progress/` artifacts and factual doc drift; none edits files.
- **Phase 2 — consolidated pushback and triage (leader):** deduplicate findings,
  drop false positives and speculative cleanups, approve the remainder, and
  partition approved work into disjoint file-ownership domains so writers never
  overlap. Test changes route only through `test-generator`.
- **Phase 3 — parallel disjoint-domain implementers (`coding` tier):** launch
  one implementer per disjoint domain to apply approved cleanups in isolated
  worktrees, integrate/review the results, then run `./init.sh --strict` and
  final verification. Clean up worktrees and leave no orphan artifacts.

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

## Dependencies
- Analysis recorded (`## Dependencies` or quick progress record): yes | no
- Consent: none | approved `<package>` | unauthorized change found

## Redundancy & simplicity
- Level: `ponytail-review` (`lite` | `full` | `ultra`) | built-in YAGNI fallback
- Verdict: Clean | Justified | Redundant code found
- Notes: (what to cut + replacement, or why kept: `R<n>`, boundary, `Enabler: yes`)

## Findings (file:line)
- (None, or route each defect explicitly: `leader -> test-generator` or `leader -> implementer`)

## Branch / PR evidence
- Branch, base/predecessor SHA, actual PR state (or pending approval).
```

Return exactly one line in chat: `APPROVED -> progress/review_<name>.md` or
`CHANGES_REQUESTED -> progress/review_<name>.md`.

## Multi-candidate comparison (tournament mode)

When the leader supplies 2–3 passing `implementer` candidate diffs (already
verified GREEN with intact `test-lock`), compare them in one pass using this
strict tie-breaker order:

1. **Correctness & `R<n>` coverage** — no subtle spec gaps or brittle hacks.
2. **Simplicity & Ponytail** — shortest clean diff, lowest complexity, zero
   unjustified abstractions or redundant code.
3. **Architecture fit** — cleanest match with `.agents/architecture.md`,
   `conventions.md`, and `## Slice` boundaries.
4. **Edge-case resilience** — clear error handling without defensive bloat.

Record a compact comparison table in `progress/review_<name>.md` and return
either `WINNER: <candidate> -> progress/review_<name>.md` (when one candidate
clearly wins) or
`SYNTHESIS: base=<candidate> + take <specific piece> from <other> -> progress/review_<name>.md`
(when combining one concrete strength materially improves the result).
