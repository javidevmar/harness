# Spec Driven Development (SDD)

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

This workflow ships to target projects; the harness source repo runs with
`feature_queue: false`. Each procedure has one source of truth:

| Procedure | Skill |
| --- | --- |
| EARS, slice contract, design, tasks | [sdd-spec](skills/sdd-spec/SKILL.md) |
| Test contract, lock, corrections | [tdd-handoff](skills/tdd-handoff/SKILL.md) |
| Epics, branches, stacked PRs, `gh stack` | [epic-workflow](skills/epic-workflow/SKILL.md), [gh-stack](skills/gh-stack/SKILL.md) |
| Final-state review and verdict | [review-checklist](skills/review-checklist/SKILL.md) |
| Closing and cleanup | [session-close](skills/session-close/SKILL.md) |
| Native T3 Code/Antigravity orchestration | [harness-orchestrator](skills/harness-orchestrator/SKILL.md), with those runners |

## Structure

A `standard`/`complex` feature gets `specs/<NNN>_<name>/` (3-digit `id` + `name`,
e.g. `specs/006_polls_fetch/`) when it leaves `pending`: `requirements.md`
(strict EARS), `design.md` (`## Slice`: `Entry point`, `Layers`, `Demo`,
`Enabler`; `## Dependencies`: `New dependency`, `Existing dependencies`,
`Consent`; both enforced), `tasks.md` (`T1` walking skeleton) and `tests.md`
(R/T table). `quick` has no spec and cannot be `sdd: true`; `sdd: false` keeps
its mapping in the handoff only.

## Inherited docs and `-project` siblings

The harness owns this file, `.agents/skills/**`, `init.sh`, `specs/_template/`
and installed runner files. Targets never edit them (sync restores, the
validator rejects). Project additions go in `.agents/specs-project.md` (process)
and `.agents/checkpoints-project.md` (final-state review), created once and
never overwritten; specs need no sibling. For vendor harness updates, work on
a dedicated `chore/<name>` branch off the default branch and merge via PR.

## External feature sources

`harness.config.json` may set an optional `feature_source` (`type`: `repo`
default, `obsidian-kanban`, `notion` or `jira`; optional case-insensitive
`status_map` and provider `field_map`). `harness features pull [--target DIR]
[--dry-run] [--json]` materializes external items into `feature_list.json`,
preserving local `id` and local fields for matched `external_id` or `name`
(`repo` is a no-op). `harness features push [--feature NAME] --dry-run|--approved
[--json]` writes local statuses back to the external source and fails closed
without approval. `feature_list.json` stays the offline source of truth for SDD
and validation.

## Feature states

| State | Meaning |
| --- | --- |
| `pending` | No spec yet. `spec-author` is first, except in `quick`. |
| `spec_ready` | Spec written. Waiting for human approval. Do not touch code. |
| `in_progress` | Scope approved. Generator/implementer cycle active. |
| `done` | Green checks, reviewer approved, user reviewed, committed and closed. |
| `blocked` | Stuck. The reason lives in `progress/current.md` or `progress/spec_<name>.md`. |

A feature is SDD when `sdd: true`; omitted falls back to `sdd.default` (default
`true`). `sdd: false` is only for trivial or pre-harness work, with the reason
recorded. At `done` the leader deletes
`progress/{spec,tests,impl,review}_<name>.md`, `progress/tests_<name>.lock.json`
and `progress/active/<name>.md`; the spec folder and compact `history.md` entry
remain. This is the only exception to test-generator ownership.

## Effort lanes

`effort` in `feature_list.json` scales the flow; absent means `standard`.

| Effort | Flow |
| --- | --- |
| `quick` | 1–2 files with clear `acceptance`: `test-generator → implementer → reviewer`, one gate before commit, no spec (`sdd` is false). |
| `standard` | `spec-author → ⏸ → test-generator (slice + test-lock) → implementer → reviewer → ⏸ → harness git commit`. |
| `complex` | `standard` plus parallel read-only exploration before the spec and parallel multi-angle review. |

Tests are generated per coherent slice. Never launch the `implementer` while
`pending` or `spec_ready`; never skip the pre-commit gate.

## Safe parallelism

Read-only exploration and multi-angle review may always run in parallel.
Independent features (different or no `initiative`, no shared UI primitives or
BFF/domain contracts) may run in parallel only with
`agents.max_features_in_progress > 1`, each in its own worktree and
`progress/active/<name>.md`; same-epic work and one feature's specs/tasks never.
All project worktrees live under `~/.agents/worktrees/<repo>/<name>` (never in
sibling directories) and must be cleaned up immediately after each run finishes.
Optional Best-of-N `implementer` tournaments (`agents.tournament` in
`harness.config.json`, up to 3 parallel coding candidates against the same
locked RED tests, judged in one pass by `reviewer`) live in
[harness-orchestrator](skills/harness-orchestrator/SKILL.md).

## The two human gates

1. **Before implementation:** after `spec_ready`, the human approves the spec;
   only then does the leader set `in_progress` and launch `test-generator`.
2. **Before committing:** after `reviewer` approval the changes stay
   **uncommitted**; the human approves, then the leader runs
   `harness git commit ... --approved`.

`quick` keeps only the pre-commit gate; `complex` may add checkpoints.

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [leader → test-generator → leader → implementer → reviewer]
        → ⏸ USER reviews → OK
        → harness git commit (--approved) → done
```

## Traceability (hard rule)

- Every affected test maps to an `R<n>`, or approved acceptance for
  `quick`/`sdd: false` work.
- Every `R<n>` has a concrete test or approved verification; the validator fails
  when `tests.md` misses one.
- `progress/impl_<name>.md` carries the map; the `reviewer` verifies it and
  rejects when missing. Spec changes need explicit human approval.

## Test generation and handoff

Order: `leader → test-generator → leader → implementer → reviewer`. The generator
runs before any production code and exclusively writes tests, meaningful RED,
`progress/tests_<name>.md`, `tests.md` and the lock:

```bash
harness test-lock create <name> --files <test-paths...> [--deleted <paths...>]
harness test-lock verify <name>
```

It returns `THIS IS THE TESTS -> progress/tests_<name>.md` or the
`REQUIREMENTS_MISSING` / `GATE_OPEN` escalation. The leader verifies the lock and
forwards **by reference**. The implementer reproduces RED, changes only
production to GREEN and records `progress/impl_<name>.md`; corrections return
through the leader to the generator, which refreshes tests, RED, `tests.md` and
the lock. No role relaxes a test to pass; full procedure:
[tdd-handoff](skills/tdd-handoff/SKILL.md).

## Epics and stacked PRs

Features sharing an `initiative` form one epic, ordered strictly by ascending
feature `id`. Finish the predecessor's review/user gates, green checks and
authorized commits before its successor; its PR may stay unmerged. A blocked
predecessor blocks its successors; one epic never runs in parallel.

All mutations go through the machine-installed
`harness git <prepare|commit|push|pr|sync-stack|sync-main> ... --approved`
(`bin/harness` in the source repo), each only with prior
explicit user permission. The CLI fails closed on dirty trees, divergence,
force-pushes, stash, reset, merges and unexpected stack shapes, and prints `OK`
or `KO: <reason>`. One PR per feature, never an aggregate epic PR. Before
merging a multi-PR stack, run the mandatory `stack-audit` gate in
[review-checklist](skills/review-checklist/SKILL.md). Follow
[epic-workflow](skills/epic-workflow/SKILL.md).
