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
| `specs/<NNN>_<name>/` | Per-feature SDD package: `requirements.md` + `design.md` + `tasks.md` + `tests.md` (test-generator). |
| `progress/current.md` | Live state of the active session; maintained **while** working. |
| `progress/history.md` | Append-only bitácora of closed sessions. |
| `CHECKPOINTS.md` | Objective criteria for a correct final state. |
| `harness.config.json` | Project adapter: paths, setup, checks, gates, protected paths. |
| `init.sh` | Executable verification: harness + feature queue + specs + project checks. |
| `.opencode/agents/` | `leader`, `spec-author`, `test-generator`, `implementer`, `reviewer`, `github-handler`. |
| `.opencode/commands/` | `/next-feature`, `/close-session`. |
| `.agents/skills/gh-stack/` | Official GitHub `gh-stack` skill for initiative stacks. |

## 2. Before starting (mandatory)

1. Run `./init.sh` and verify it is green. Unexpected failures mean **stop** and
   resolve the environment. A generator-recorded feature RED after a known-green
   pre-test gate follows [test handoff](.agents/specs.md#test-generation-and-handoff).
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
- **Slice vertically by default.** Prefer one thin, demoable end-to-end
  increment whose acceptance is observable behavior, not layer completion.
  Indivisible work ships as one feature with the reason in `design.md`. The
  slice contract and the exception live in [`.agents/specs.md`](.agents/specs.md).
- **Do not skip the human gates.** The leader stops at `spec_ready` and again
  before commits.
- **Git and GitHub mutations belong to `github-handler`.** Only it may create
  branches, stage, commit, push, tag or open/edit PRs. Other agents may inspect
  read-only (`git status`, `git diff`, `git log`, `gh pr view`); the leader
  passes the full context and accepts only `OK` or `KO: <reason>`. The leader
  never launches it without prior explicit user permission for the requested
  operation, including branch preparation. Merges, force-pushes and history
  rewrites require explicit user authorization for that exact action and are
  never implied by commit/push approval.
- **Do not commit without explicit user approval.** The atomic commit is the
  final step, after implementation, review and user review of the working tree;
  the leader executes it through `github-handler`.
- **Do not push without explicit user approval.**
- **Tests belong exclusively to `test-generator`.** Only it edits tests,
  fixtures, snapshots, test assets, assertions, expected outputs and the test
  handoff. Leader reads and forwards `THIS IS THE TESTS -> progress/tests_<name>.md`
  plus its full unchanged contract before implementer reproduces RED and changes
  only production to GREEN. Corrections/new coverage return through leader to
  generator; no role relaxes tests to pass. Missing requirements or open gates
  return `REQUIREMENTS_MISSING` / `GATE_OPEN` to the leader; nobody invents
  requirements or bypasses gates. See
  [test handoff](.agents/specs.md#test-generation-and-handoff).
- **Optional epics are sequential.** The same `initiative` groups features in
  ascending id order; finish predecessor review/user gates before the next
  feature, not necessarily its PR merge. Build one linear `gh stack` per epic
  through `github-handler`. Follow
  [epics and stacked PRs](.agents/specs.md#epics-and-stacked-prs) for safe branch
  preparation and one PR per feature, never an aggregate epic PR.
- **Document what you do** in `progress/current.md` while you work.
- **Leave the repository clean** when closing (see §5).
- **If you do not know something, read the docs** (§7) before inventing it.
- **Do not edit `.harness/`.** It is shared. Change the harness source and run
  `harness sync` (or re-install in vendor mode). Project facts belong in
  `.agents/` and `harness.config.json`.
- **Inherited docs are read-only.** `CHECKPOINTS.md`, `.agents/specs.md`, the
  agent/command prompts, `init.sh` and `specs/_template/` belong to the harness;
  never edit them. Project additions go in the `<doc>-project.md` sibling
  (`.agents/specs-project.md`, `CHECKPOINTS-project.md`). `harness sync`
  restores inherited files and the validator rejects local edits.
- **Never test documentation, layout or file names.** Docs, directory structure
  and filenames are verified by review or the quick structural check in
  `init.sh`, never by project tests. Tests verify behavior only.

## 4. SDD flow

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [leader → test-generator → leader → implementer → reviewer]
        → ⏸ USER reviews → OK
        → [github-handler] atomic commits → done
```

1. The `leader` finds the first `pending` feature with `sdd: true`.
2. It launches `spec-author`, which creates
   `specs/<NNN>_<name>/{requirements,design,tasks}.md` and sets the feature to
   `spec_ready`.
3. **Pause.** The human reads the spec and approves (or requests changes).
4. On approval, the `leader` sets the feature to `in_progress` and launches
   `test-generator`, reads its full persistent contract, then relays it unchanged
   with the exact marker to `implementer`. Authorized `sdd: false` work uses
   approved acceptance, without a spec; target SDD default remains true.
5. Each task cycles generator RED → leader handoff → implementer minimal GREEN.
   Implementer never edits tests and marks only implementation tasks; leader
   reflects generator task completion from its recorded evidence.
6. The `reviewer` verifies `R<n>` (or direct acceptance) ↔ test traceability in
   `tests.md`, meaningful RED/GREEN and unchanged tests against the handoff
   baseline, and no task is left `[ ]`; it approves or rejects with a verdict
   file.
7. **Pause.** The user reviews the uncommitted working tree and gives explicit
   approval.
8. With approval: the leader sets the feature to `done`, moves the summary to
   `progress/history.md`, deletes the feature's per-feature progress artifacts
   (`progress/{spec,tests,impl,review}_<name>.md`; git keeps them) and launches
   `github-handler` for the atomic commit.

Details: [`.agents/specs.md`](.agents/specs.md).

## 5. Session close (bitácora protocol)

1. Run `./init.sh` — green.
2. If the feature is complete: set `status: "done"` in `feature_list.json`
   (only with reviewer approval and explicit user OK).
3. Move the summary from `progress/current.md` to the end of
   `progress/history.md`.
4. Delete the feature's per-feature progress artifacts:
   `progress/spec_<name>.md`, `progress/tests_<name>.md`,
   `progress/impl_<name>.md` and `progress/review_<name>.md`. The spec folder
   and the `history.md` entry are the durable record; git keeps the removed
   files.
5. Leave `progress/current.md` with only the template / next-step line.
6. Commit atomically through `github-handler` — **only with explicit user
   approval**. If the commit fails, restore the previous `feature_list.json`
   state and the removed artifacts, and do not close.
7. Do not leave temporary files, debug prints or context-free TODOs.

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
| DATA model (optional) | `.agents/data-model.md` | Before touching the schema or migrations |
| Data sources (optional) | `.agents/data-sources.md` | Before downloading or interpreting external data |
| SDD project additions | `.agents/specs-project.md` | When the base SDD doc does not cover a project rule |

If the project has more components, add nested `AGENTS.md` files (one per
component) and route them here. Keep them consistent with this file.

## 8. OpenCode

- **Default agent:** `leader` (configured in `opencode.json`). It orchestrates
  and does not edit application code.
- **Subagents:** `spec-author`, `test-generator`, `implementer`, `reviewer` and
  `github-handler`; only the leader (or the human) launches them. The
  `github-handler` is the sole mutator of git/gh state: the leader launches it
  only with prior explicit user permission, passes the approved context and
  accepts only `OK` or `KO: <reason>`.
- **Commands:** `/next-feature` starts the next pending feature;
  `/close-session` runs the §5 protocol.
- **Skills:** the harness ships the official GitHub `gh-stack` skill in
  `.agents/skills/gh-stack/` as a shared asset; sync refreshes it. Put
  project-specific skills in `.agents/skills/`.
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
