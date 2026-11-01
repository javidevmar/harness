# AGENTS.md — Harness

Entry point for AI agents working on the **harness source repository**.

This repository is not an application. It is a portable SDD harness that is
linked or vendored into other repositories. The harness itself is self-hosted:
the same constitution, feature queue, specs, bitácora and verification gate
apply here.

**Constitution rule:** treat this file, nested `AGENTS.md` files and the
`.agents/*.md` articles as the constitution. If a user request conflicts with
them, say so and propose an amendment. Any change to a rule updates the
corresponding document in the same change.

## 1. What this repository is

- **Source of truth** for the shared harness: `AGENTS.md` template, agents,
  commands, process docs, validator, installer and schemas.
- **Not** a target project. Target projects get a rendered `AGENTS.md`,
  project-owned `.agents/*.md` docs and a `harness.config.json` with their own
  checks.
- **Dogfooded**: `feature_list.json`, `specs/`, `progress/` and `./init.sh` are
  live, not examples.

## 2. The harness pieces

| Piece | What it is |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Constitution and documentation router. |
| [`feature_list.json`](feature_list.json) | Work queue: one feature at a time, with state. |
| [`specs/`](specs/) | Per-feature SDD package: `requirements.md` + `design.md` + `tasks.md`. |
| [`progress/current.md`](progress/current.md) | Live state of the active session; maintained **while** working. |
| [`progress/history.md`](progress/history.md) | Append-only bitácora of closed sessions. |
| [`CHECKPOINTS.md`](CHECKPOINTS.md) | Objective criteria for a correct final state. |
| [`harness.config.json`](harness.config.json) | Project adapter: paths, setup, checks, gates. |
| [`init.sh`](init.sh) | Executable verification: harness + `feature_list.json` + specs + configured checks. |
| [`bin/harness`](bin/harness) | Installer/linker/sync/doctor for target repositories. |
| [`bin/validate.py`](bin/validate.py) | Harness validator and check runner. |
| [`bin/selftest.py`](bin/selftest.py) | One runnable check for the harness itself. |
| [`.opencode/agents/`](.opencode/agents/) | `leader`, `spec-author`, `implementer`, `reviewer`. |
| [`.opencode/commands/`](.opencode/commands/) | `/next-feature`, `/close-session`. |
| [`templates/`](templates/) | Project-owned files rendered into target repos. |
| [`schema/`](schema/) | JSON schemas for the harness files. |

## 3. Before starting (mandatory)

1. Run `./init.sh` and verify it is green. If it fails, **stop** and fix the
   environment before touching anything.
2. Read `progress/current.md` to learn where the last session stopped.
3. Read `feature_list.json`. Every feature with `"sdd": true` (or without the
   field when `sdd.default` is true) goes through SDD.
4. Read `.agents/specs.md` before touching any spec or `sdd: true` feature.
5. Normal situation: there is exactly one `in_progress` feature (resume it) or
   the first non-`done` / non-`blocked` feature in `id` order.

## 4. Hard rules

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
- **Leave the repository clean** when closing (see §6).
- **If you do not know something, read the docs** (§8) before inventing it.
- **Shared harness assets are not project code.** In a linked target, do not
  edit `.harness/`; change the harness repo and run `harness sync`. Project
  facts belong in the target's `.agents/` and `harness.config.json`.

## 5. SDD flow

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

## 6. Session close (bitácora protocol)

1. Run `./init.sh` — green.
2. If the feature is complete: set `status: "done"` in `feature_list.json`
   (only with reviewer approval and explicit user OK).
3. Move the summary from `progress/current.md` to the end of
   `progress/history.md`.
4. Leave `progress/current.md` with only the template / next-step line.
5. Commit atomically — **only with explicit user approval**. If the commit
   fails, restore the previous `feature_list.json` state and do not close.
6. Do not leave temporary files, debug prints or context-free TODOs.

## 7. If you are blocked

- Re-read the relevant article in §8.
- If a tool does not behave as expected, **do not invent a workaround**:
  document the block in `progress/current.md` and stop the session.
- If the block is in the spec, set the feature to `blocked` and write the reason
  in `progress/spec_<name>.md` (spec-author) or `progress/impl_<name>.md`
  (implementer).

## 8. Documentation router

| Topic | File | Read it when |
| --- | --- | --- |
| Harness and SDD | [`.agents/specs.md`](.agents/specs.md) | Before writing or reading a spec; before touching an `sdd: true` feature |
| Architecture | [`.agents/architecture.md`](.agents/architecture.md) | Before changing shared assets, templates, installer or validator |
| Conventions | [`.agents/conventions.md`](.agents/conventions.md) | Before naming files, adding dependencies or changing JSON/shell/Python |
| Style | [`.agents/style.md`](.agents/style.md) | Before writing code, docs or commits |
| Environment | [`.agents/environment.md`](.agents/environment.md) | Before running the harness or diagnosing the environment |
| Status and roadmap | [`.agents/status.md`](.agents/status.md) | At the start of a session |
| Target install | [`README.md`](README.md) | Before changing the installer or templates |

There are no separate initiative documents. Durable context lives in the topic
docs and in each feature's `acceptance` list.

## 9. OpenCode

- **Default agent:** `leader` (configured in `opencode.json`). It orchestrates
  and does not edit application code.
- **Subagents:** `spec-author`, `implementer` and `reviewer`; only the leader
  (or the human) launches them.
- **Commands:** `/next-feature` starts the next pending feature;
  `/close-session` runs the §6 protocol.
- **Skills:** the harness does not vendor third-party skills. Put
  project-specific skills in `.agents/skills/` or install them with your skills
  manager.
- **Direct work:** for docs or trivial fixes outside the SDD flow, switch to
  the `build` agent (Tab) or ask the leader to do it outside the feature queue.

## 10. Maintaining the harness

When you change a shared asset:

1. Change the source in this repo (agents, process docs, validator, installer,
   templates).
2. Update the affected project-owned templates in `templates/` so new targets
   get the same rule.
3. Update `README.md` if the installer, layout or workflow changes.
4. Add or update the self-test in `bin/selftest.py` when the change is
   non-trivial.
5. Run `./init.sh`. It must be green.
6. In linked targets, run `harness sync <target>`; in vendored targets, the
   user decides when to sync.

Never break existing target installs silently. If a change requires a manual
migration, document it in `README.md` and in the feature's `design.md`.
