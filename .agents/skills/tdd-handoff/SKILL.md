---
name: tdd-handoff
description: Adversarial TDD test-generation, SHA-256 lock creation, handoff-by-reference, RED/GREEN implementation, and test-correction routing. Use whenever running test-generator or implementer, writing tests before production code, creating or verifying harness test-lock manifests, handing off a RED test contract, or handling test defects and REQUIREMENTS_MISSING/GATE_OPEN escalations—even if the user just says "write the tests first", "implement to green", or "lock the tests".
---

# TDD handoff

Run `harness` CLI commands from the repository root (`harness` is installed at
machine level on `PATH`, or `bin/harness` inside the harness source repo).

## Why ownership is split

Separating `test-generator` from `implementer` prevents the classic failure mode
where an agent silently weakens assertions or fixtures to turn failing tests
green. Only `test-generator` may create, modify or delete tests, fixtures,
snapshots, test assets, assertions, expected outputs, `progress/tests_<name>.md`,
`progress/tests_<name>.lock.json` and `specs/<NNN>_<name>/tests.md`. The sole
exception is the leader deleting transient artifacts at `done`.

Tests verify observable behavior only—never assert documentation text, directory
layout or filenames (`./init.sh` and review already handle those).

## Step 1 — test-generator: RED and lock

1. Read the approved scope: full spec (`requirements.md`, `design.md`,
   `tasks.md`) for SDD, or approved `acceptance` for `quick` / `sdd: false`.
2. Write the smallest behavioral tests covering the current coherent slice,
   reusing the project's existing test runner and helpers.
3. Run the test suite before touching production code. Confirm a **meaningful
   RED** caused by missing behavior (never a syntax error or broken setup).
   Docs-only work may record an explicitly approved N/A instead of fabricating a
   failing test.
4. Write the persistent contract to `progress/tests_<name>.md`: scope, `R<n>`
   (or acceptance) mapping, exact test paths/names/helpers, run commands and
   working directory, expected failures, actual RED output/exit codes and
   ownership inventory.
5. For SDD features, write `specs/<NNN>_<name>/tests.md` mapping every `R<n>`
   and `T<n>` to its proving test(s):
   ```markdown
   | Requirement | Task | Test(s) |
   | --- | --- | --- |
   | R1 | T1 | `test_login_ok` (`tests/test_login.py`) |
   ```
   - When recreating an **existing** lock, `--reason "<why>"` is required,
     increments `revision`, and appends `{"revision": <n>, "reason": "<why>"}`
     to `recreations` for reviewer audit. Only `test-generator` may recreate a
     lock.
6. Seal the tests mechanically so `./init.sh` can verify them automatically:
   ```bash
   harness test-lock create <name> --files <test-paths...> [--deleted <paths...>] \
     [--reason "<why>"]
   ```
   `create` overwrites `progress/tests_<name>.lock.json` in place (there are no
   `--handoff` or `--overwrite` flags); `progress/tests_<name>.md` and
   `specs/<NNN>_<name>/tests.md` are hashed automatically when present. Initial
   creation writes `revision: 1` and `recreations: []`.
7. Return exactly one marker in chat:
   - `THIS IS THE TESTS -> progress/tests_<name>.md`
   - `REQUIREMENTS_MISSING -> progress/tests_<name>.md` (scope lacks a needed
     requirement—document the gap, never invent it)
   - `GATE_OPEN -> progress/tests_<name>.md` (unapproved spec or unfinished
     predecessor gate—name the gate, never bypass it)

## Step 2 — leader: verify and forward by reference

Read `progress/tests_<name>.md` on disk and run `harness test-lock verify <name>`.
Forward **only the reference** (`THIS IS THE TESTS -> progress/tests_<name>.md`
+ lock verified) to `implementer` so tokens are not wasted duplicating the file
in chat. Escalations stop at the leader: clarify requirements with the human (or
amend via `spec-author`) on `REQUIREMENTS_MISSING`, and close open gates before
resuming on `GATE_OPEN`.

## Step 3 — implementer: GREEN without touching tests

1. Read `progress/tests_<name>.md` from disk and reproduce the recorded RED
   before editing production code.
2. Implement the minimum production change to reach GREEN. Never modify tests,
   fixtures, snapshots, assets, `tests.md`, the handoff or the lock—including
   via shell commands.
   - **Simplicity / Ponytail:** if the `ponytail` skill is available in the
     runtime, respect its active level (`lite`, `full`, `ultra`); otherwise
     apply a built-in YAGNI check (prefer stdlib/platform/existing helpers over
     new abstractions). Never let Ponytail touch, delete or weaken tests, nor
     silently drop an approved `R<n>`—if a requirement looks redundant, stop and
     request a spec amendment.
3. Run `./init.sh` (which runs `test-lock verify` and all project checks).
4. Write `progress/impl_<name>.md` recording the `R<n> → test` map, reproduced
   RED and final GREEN outputs, justification for any non-obvious abstraction
   (e.g., `R<n>`, architecture/security boundary, `Enabler: yes`), and any
   pending branch/PR actions.
5. Return one marker:
   - `implemented -> progress/impl_<name>.md`
   - `tests_requested -> progress/impl_<name>.md` (missing coverage or defective test)
   - `blocked -> progress/impl_<name>.md`

## Corrections

Route test defects or extra coverage through the leader back to
`test-generator`, which updates the tests, re-runs RED, refreshes `tests.md` and
recreates the lock with `--reason "<why>"` (recording the audit trail) before
`implementer` resumes. Lock recreation is exclusively `test-generator`'s
ownership; `implementer` must never regenerate it. Route production defects
back to `implementer`. Never allow unsupervised agent-to-agent loops.
