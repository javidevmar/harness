# Spec Driven Development (SDD)

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

## Structure

Every new feature with `"sdd": true` gets a dedicated folder as soon as it
leaves `pending`:

```text
specs/<NNN>_<name>/
├── requirements.md   # WHAT is needed (strict EARS)
├── design.md         # HOW it will be built (technical decisions)
└── tasks.md          # concrete, ordered steps
```

The folder name is `<NNN>_<name>`: the feature `id` from `feature_list.json`
with three digits (zero-padded) and its `name` field, for example
`specs/006_polls_fetch/`.

## Design context

There are no separate initiative documents. Durable context lives in the
**topic docs** (`.agents/*.md`, routed from [`../AGENTS.md`](../AGENTS.md) §8)
and in each feature's `acceptance` list in `feature_list.json`. The
`spec-author` reads those and absorbs into the spec whatever the feature needs;
a spec references only topic docs, sibling specs and code.

## Feature states

| State | Meaning |
| --- | --- |
| `pending` | No spec yet. The `spec-author` is the first actor. |
| `spec_ready` | Spec written. Waiting for human approval. Do not touch code. |
| `in_progress` | Spec approved. `implementer` working. |
| `done` | Green checks, `reviewer` approved, the user reviewed the working tree, commits made and session closed. |
| `blocked` | Stuck. The reason lives in `progress/current.md` or `progress/spec_<name>.md`. |

A feature is SDD when `"sdd": true`. If the field is omitted, `sdd.default` in
`harness.config.json` applies (default `true`). Set `"sdd": false` only for work
that predates the harness or is genuinely trivial; record the reason in the
feature description.

## The two human gates

The automatic flow stops **twice**:

1. **Before implementation:** when the `spec-author` finishes the three files,
   it sets the feature to `spec_ready` and stops. The human reads
   `specs/<NNN>_<name>/` and says "approved" (or requests changes). Only then
   does the `leader` transition `spec_ready → in_progress` and launch the
   `implementer`.
2. **Before committing:** when the `reviewer` approves, the changes stay in the
   **working tree, uncommitted**. The human reviews them and gives explicit
   approval. Atomic commits are the next step, but never without that approval.

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [implementer → reviewer] → ⏸ USER reviews → OK
        → atomic commits → done
```

## requirements.md — strict EARS

Each requirement is a numbered paragraph using one of these five patterns:

| Pattern | Template |
| --- | --- |
| **Ubiquitous** | `The system MUST <action>.` |
| **Event** | `WHEN <trigger>, the system MUST <action>.` |
| **State** | `WHILE <state>, the system MUST <action>.` |
| **Optional** | `WHERE <optional feature>, the system MUST <action>.` |
| **Unwanted** | `IF <unwanted event> THEN the system MUST <action>.` |

Hard rules:

- Every requirement has a stable id: `R1`, `R2`, …
- Every requirement MUST be verifiable by at least one concrete test, or by an
  explicitly approved and documented verification method (for example a
  migration check).
- Do not mix several `MUST` clauses in one requirement. Split it.
- Do not use weak verbs ("could", "may", "supports"). Use `MUST` / `MUST NOT`.
- Every criterion in the feature's `acceptance` list MUST be covered by at least
  one `R<n>`; close the file with the mapping table.

Example:

```markdown
## R1

WHEN the user runs `npm run ingest` with a new snapshot, the system MUST load
its records into the `silver` schema in one transaction.

## R2

IF the snapshot revision is older than the one already loaded THEN the system
MUST ignore it with a warning and exit with code 0.
```

## design.md — technical decisions

Capture **before** touching code:

- Which files are created or modified.
- Which new signatures appear (functions, classes, commands, endpoints).
- Which exceptions are reused or added.
- Which alternative was discarded and why (at least one).
- If the feature touches the data model: every source of truth that must stay in
  sync (for example ERD ↔ models ↔ migration), with the concrete change in each.
- If the feature touches a shared harness asset: what changes in `templates/`
  and how existing target installs are affected.

Lean on [`architecture.md`](architecture.md), [`conventions.md`](conventions.md)
and [`style.md`](style.md); `design.md` documents the points where the feature
touches the boundary of those rules.

## tasks.md — executable checklist

Discrete steps in order, each with a checkbox. Every task references at least
one `R<n>`.

```markdown
- [ ] T1 — Add `cmd_ingest` in `src/cli.py`. Covers: R1.
- [ ] T2 — Register the `ingest` subcommand. Covers: R1, R2.
- [ ] T3 — Add `test_ingest_*` in `tests/test_ingest.py`. Covers: R1–R3.
```

The `implementer` marks `[x]` as it completes each task. The validator rejects
a `done` feature that still has an unchecked `[ ]`. If a task cannot be
completed, amend the spec (with reviewer and human approval) instead of leaving
the box open.

## Traceability (hard rule)

- Every test affected by the feature MUST map to an `R<n>` from its spec.
- Every `R<n>` MUST have at least one concrete test or approved verification.
- The `reviewer` checks this correspondence explicitly and rejects if it is
  missing.
- The `implementer` documents the map in `progress/impl_<name>.md`:

```markdown
## Traceability
- R1 → `test_ingest_loads_snapshot`
- R2 → `test_ingest_ignores_older_revision`
```

## Changing an approved spec

- The spec is approved for implementation as written. If implementation reveals
  a missing requirement or a wrong design decision, **stop** and report.
- Do not silently invent requirements or design decisions. Propose an amendment
  to the spec; the human approves it; then continue.
- Record the amendment in `design.md` (decisions) and, if the acceptance list
  changes, in `feature_list.json`.

## When SDD does not apply

- Features with `"sdd": false`, including work that predates the harness.
- Trivial changes that do not reach feature level (typos, doc fixes): do them
  directly, without a spec.
- The process in this file is authoritative. Generic "spec-driven development"
  skills are orientation, not a replacement.
