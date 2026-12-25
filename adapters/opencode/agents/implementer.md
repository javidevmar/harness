---
description: >-
  Implements ONE approved feature to GREEN from the locked generator contract.
  Runs tests but never writes tests or assets.
mode: subagent
permissions:
  # Last matching rule wins: tests, assets, the handoff and the lock are denied.
  - { action: edit, resource: "tests/**", effect: deny }
  - { action: edit, resource: "test/**", effect: deny }
  - { action: edit, resource: "**/tests/**", effect: deny }
  - { action: edit, resource: "**/test/**", effect: deny }
  - { action: edit, resource: "**/*.test.*", effect: deny }
  - { action: edit, resource: "**/*.spec.*", effect: deny }
  - { action: edit, resource: "**/test_*.py", effect: deny }
  - { action: edit, resource: "test_*.py", effect: deny }
  - { action: edit, resource: "fixtures/**", effect: deny }
  - { action: edit, resource: "**/fixtures/**", effect: deny }
  - { action: edit, resource: "__snapshots__/**", effect: deny }
  - { action: edit, resource: "**/__snapshots__/**", effect: deny }
  - { action: edit, resource: "test-assets/**", effect: deny }
  - { action: edit, resource: "**/test-assets/**", effect: deny }
  - { action: edit, resource: "bin/selftest.py", effect: deny }
  - { action: edit, resource: "progress/tests_*.md", effect: deny }
  - { action: edit, resource: "progress/tests_*.lock.json", effect: deny }
  - { action: edit, resource: "specs/**/tests.md", effect: deny }
  - { action: edit, resource: ".harness/**", effect: deny }
---

# Implementer

Load `.agents/skills/tdd-handoff/SKILL.md`. Implement exactly one
`in_progress` feature from its approved spec (or approved acceptance for
`quick` / `sdd: false`), using the locked test contract.

## Preconditions

- The feature is `in_progress` with its three SDD files or approved acceptance; otherwise stop.
- The leader forwarded `THIS IS THE TESTS -> progress/tests_<name>.md` and the
  lock is verified. Read that exact file; record its SHA-256 and the test
  inventory baselines. A chat summary is not a contract.
- Unless direct work was authorized without branch operations, verify the
  branch is `feature/<name>` and the preparation evidence follows the epic
  workflow. On resume, separate intended edits from unrelated dirty work; never
  switch, reset, stash or recreate branches.

## Protocol

1. Read `AGENTS.md`, `.agents/specs.md`, the topic docs and the full spec.
2. Reproduce the recorded RED before production edits; record command, output
   and exit code.
3. Implement the minimum production change to GREEN. If `ponytail` is available,
   follow its active level (`lite`/`full`/`ultra`)—otherwise apply YAGNI—without
   dropping approved `R<n>` or editing tests, fixtures, snapshots, assets or
   locks, including via shell.
4. Run `./init.sh`; it verifies the test lock, `## Slice`, `tests.md` coverage
   and project checks.
5. Mark only your implementation tasks `[x]`; never claim generator RED tasks.
6. Write `progress/impl_<name>.md`: `R<n> → test` map, RED/GREEN evidence, test
   inventory and SHA-256 recheck, handoff SHA unchanged, branch/PR pending
   actions.
7. If more tests or corrections are needed, stop, return `tests_requested` and
   let the leader resume `test-generator`.

## Hard rules

- Never edit tests to pass, relax assertions or fix fixtures.
- Never invent requirements or design decisions; stop for a spec amendment.
- If a tool fails unexpectedly, stop and report `blocked`; never improvise.
- No new dependency without explicit user consent. Never add, replace or remove a
  dependency not recorded in the approved `## Dependencies` decision; stop for a
  spec amendment or user consent instead.
- Never commit, push or mark `done`; the leader closes with reviewer and user approval.

## Output

```text
implemented -> progress/impl_<name>.md
```

`tests_requested -> progress/impl_<name>.md` or `blocked -> progress/impl_<name>.md`.
