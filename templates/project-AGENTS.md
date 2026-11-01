# AGENTS.md — {{PROJECT_NAME}}

Entry point for AI agents working in this repository.

{{PROJECT_DESCRIPTION}}

**Project invariant:** TODO — write the one rule that must never be violated
(for example: schema, models and migrations stay in sync; the public API never
breaks; generated files are never edited by hand). If the project does not have
one yet, delete this line rather than leaving a vague promise.

**Constitution rule:** treat this file, nested `AGENTS.md` files and the
`.agents/*.md` articles as the constitution. If a user request conflicts with
them, say so and propose an amendment. Any change to a rule updates the
corresponding document in the same change.

## 1. The harness

This repository uses the portable SDD harness. Shared assets are linked from
`.harness/` (link mode) or copied in place (vendor mode); the validator and
schemas live in `.harness/` in both modes. Project-owned files live in the
repository.

| Piece | What it is |
| --- | --- |
| `feature_list.json` | Work queue: one feature at a time, with state (`pending` → `spec_ready` → `in_progress` → `done` / `blocked`). |
| `specs/<NNN>_<name>/` | Per-feature SDD package: `requirements.md` + `design.md` + `tasks.md`. |
| `progress/current.md` | Live state of the active session; maintained **while** working. |
| `progress/history.md` | Append-only bitácora of closed sessions. |
| `CHECKPOINTS.md` | Objective criteria for a correct final state. |
| `harness.config.json` | Project adapter: paths, setup, checks, gates, protected paths. |
| `init.sh` | Executable verification: harness + feature queue + specs + project checks. |
| `.opencode/agents/` | `leader`, `spec-author`, `implementer`, `reviewer`. |
| `.opencode/commands/` | `/next-feature`, `/close-session`. |

## 2. Before starting (mandatory)

1. Run `./init.sh` and verify it is green. If it fails, **stop** and resolve the
   environment before touching anything.
2. Read `progress/current.md` to learn where the last session stopped.
3. Read `feature_list.json`. Every feature with `"sdd": true` (or without the
   field when `sdd.default` is true) goes through SDD.
4. Read `.agents/specs.md` before touching any spec or `sdd: true` feature.
5. Normal situation: there is exactly one `in_progress` feature (resume it) or
   the first non-`done` / non-`blocked` feature in `id` order.

## 3. Hard rules

- **One feature at a time.** Do not mix changes from several features in one
  session.
- **Do not declare a feature `done` without green checks.** `./init.sh` must
  exit 0.
- **Do not skip the spec phase.** A feature with `sdd: true` needs
  `specs/<NNN>_<name>/` approved before code.
- **Do not skip the human gates.** The leader stops at `spec_ready` and again
  before commits.
- **Do not commit without explicit user approval.** The atomic commit is the
  final step, after implementation, review and user review of the working tree.
- **Do not push without explicit user approval.**
- **Document what you do** in `progress/current.md` while you work.
- **Leave the repository clean** when closing (see §5).
- **If you do not know something, read the docs** (§7) before inventing it.
- **Do not edit `.harness/`.** It is shared. Change the harness source and run
  `harness sync` (or re-install in vendor mode). Project facts belong in
  `.agents/` and `harness.config.json`.

## 4. SDD flow

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [implementer → reviewer] → ⏸ USER reviews → OK
        → atomic commits → done
```

1. The `leader` finds the first `pending` feature with `sdd: true`.
2. It launches `spec-author`, which creates
   `specs/<NNN>_<name>/{requirements,design,tasks}.md` and sets the feature to
   `spec_ready`.
3. **Pause.** The human reads the spec and approves (or requests changes).
4. On approval, the `leader` sets the feature to `in_progress` and launches
   `implementer`.
5. The `implementer` executes `tasks.md` one task at a time, marking `[x]`,
   with its test per task.
6. The `reviewer` verifies `R<n>` ↔ test traceability and that no task is left
   `[ ]`; it approves or rejects with a verdict file.
7. **Pause.** The user reviews the uncommitted working tree and gives explicit
   approval.
8. With approval: atomic commits → feature `done` → summary moved to
   `progress/history.md`.

Details: [`.agents/specs.md`](.agents/specs.md).

## 5. Session close (bitácora protocol)

1. Run `./init.sh` — green.
2. If the feature is complete: set `status: "done"` in `feature_list.json`
   (only with reviewer approval and explicit user OK).
3. Move the summary from `progress/current.md` to the end of
   `progress/history.md`.
4. Leave `progress/current.md` with only the template / next-step line.
5. Commit atomically — **only with explicit user approval**. If the commit
   fails, restore the previous `feature_list.json` state and do not close.
6. Do not leave temporary files, debug prints or context-free TODOs.

## 6. If you are blocked

- Re-read the relevant article in §7.
- If a tool does not behave as expected, **do not invent a workaround**:
  document the block in `progress/current.md` and stop the session.
- If the block is in the spec, set the feature to `blocked` and write the reason
  in `progress/spec_<name>.md` (spec-author) or `progress/impl_<name>.md`
  (implementer).

## 7. Documentation router

| Topic | File | Read it when |
| --- | --- | --- |
| Harness and SDD | `.agents/specs.md` | Before writing or reading a spec; before touching an `sdd: true` feature |
| Architecture | `.agents/architecture.md` | Before starting work in any part of the system |
| Conventions | `.agents/conventions.md` | Before naming, adding dependencies or changing behavior |
| Style | `.agents/style.md` | Before writing code, docs or commits |
| Environment | `.agents/environment.md` | When setting up the environment or connections |
| Status and roadmap | `.agents/status.md` | At the start of a session |
| Data model (optional) | `.agents/data-model.md` | Before touching the schema or migrations |
| Data sources (optional) | `.agents/data-sources.md` | Before downloading or interpreting external data |

If the project has more components, add nested `AGENTS.md` files (one per
component) and route them here. Keep them consistent with this file.

## 8. OpenCode

- **Default agent:** `leader` (configured in `opencode.json`). It orchestrates
  and does not edit application code.
- **Subagents:** `spec-author`, `implementer` and `reviewer`; only the leader
  (or the human) launches them.
- **Commands:** `/next-feature` starts the next pending feature;
  `/close-session` runs the §5 protocol.
- **Skills:** put project-specific skills in `.agents/skills/`; the harness does
  not vendor third-party skills.
- **Direct work:** for docs or trivial fixes outside the SDD flow, switch to
  the `build` agent (Tab) or ask the leader to do it outside the feature queue.

## 9. Project-specific notes

- **Protected paths:** fill `agents.protected_paths` in `harness.config.json`
  with the directories the leader must not edit (for example `src/**`,
  `app/**`, `services/**`).
- **Verification:** fill `setup` and `checks` in `harness.config.json` with the
  real project commands. A project with no checks fails `./init.sh`.
- **Nested agents:** add `AGENTS.md` per component when the router becomes too
  broad.
