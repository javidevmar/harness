# AGENTS.md — Harness

Entry point for AI agents working on the **harness source repository**.

This repository is not an application. It is a portable SDD harness that is
linked or vendored into other repositories. The source repo ships that workflow
and verifies it with `./init.sh`; it runs without a feature queue of its own
(`feature_queue: false`).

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
- **No queue of its own.** This repo edits harness assets directly
  (`feature_queue: false`, `sdd.default: false`). `feature_list.json`, `specs/`
  and `progress/` are project-owned files shipped to targets; the workflow is
  exercised by `bin/selftest.py` and `./init.sh`.

## 2. The harness pieces

| Piece | What it is |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Constitution and documentation router. |
| `feature_list.json` | Target-owned work queue: one feature at a time, with state. |
| [`specs/_template/`](specs/_template/) | Shipped spec templates (`requirements.md`, `design.md`, `tasks.md`); `test-generator` adds `tests.md` per feature. |
| `progress/current.md` | Target-owned live state of the active session. |
| `progress/history.md` | Target-owned append-only bitácora of closed sessions. |
| [`CHECKPOINTS.md`](CHECKPOINTS.md) | Objective criteria for a correct final state. |
| [`harness.config.json`](harness.config.json) | Project adapter: paths, setup, checks, gates. |
| [`init.sh`](init.sh) | Executable verification: harness assets + configured checks. |
| [`bin/harness`](bin/harness) | Installer/linker/sync/doctor for target repositories. |
| [`bin/validate.py`](bin/validate.py) | Harness validator and check runner. |
| [`bin/selftest.py`](bin/selftest.py) | One runnable check for the harness itself. |
| [`.opencode/agents/`](.opencode/agents/) | `leader`, `spec-author`, `test-generator`, `implementer`, `reviewer`, `github-handler`. |
| [`.opencode/commands/`](.opencode/commands/) | `/next-feature`, `/close-session`. |
| [`.agents/skills/gh-stack/`](.agents/skills/gh-stack/) | Official GitHub `gh-stack` skill, shipped to targets for initiative stacks. |
| [`templates/`](templates/) | Project-owned files rendered into target repos. |
| [`schema/`](schema/) | JSON schemas for the harness files. |

## 3. Before starting (mandatory)

1. Run `./init.sh` and verify it is green. Unexpected failures mean **stop** and
   fix the environment.
2. Read [`.agents/status.md`](.agents/status.md) and the documentation router
   (§8) before touching harness assets.
3. This repo has no feature queue (`feature_queue: false`): make one coherent
   change at a time, update the live doc and its `templates/` counterpart
   together, and leave `./init.sh` green.

## 4. Hard rules

- **One change at a time.** Do not mix unrelated changes in one session.
- **Keep `./init.sh` green.** It is the executable gate for this repository.
- **Slice vertically by default.** Prefer one thin, demoable end-to-end
  increment whose acceptance is observable behavior, not layer completion.
  Indivisible work ships as one feature with the reason in `design.md`. The
  slice contract and the exception live in [`.agents/specs.md`](.agents/specs.md).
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
- **Keep docs and templates in sync.** A rule change updates the live file and
  the matching `templates/` file in the same change.
- **Leave the repository clean** when closing (see §6).
- **If you do not know something, read the docs** (§8) before inventing it.
- **Shared harness assets are not project code.** In a linked target, do not
  edit `.harness/`; change the harness repo and run `harness sync`. Project
  facts belong in the target's `.agents/` and `harness.config.json`.
- **Inherited docs are read-only in targets.** The harness owns `CHECKPOINTS.md`,
  `.agents/specs.md`, the agent/command prompts, `init.sh` and
  `specs/_template/`. A target never edits them: project additions go in the
  `<doc>-project.md` sibling (`.agents/specs-project.md`,
  `CHECKPOINTS-project.md`), created by the installer and never overwritten by
  sync. `harness sync` restores inherited files and the validator rejects local
  edits.
- **Never test documentation, layout or file names.** Docs, directory structure
  and filenames are verified by review or the quick structural check in
  `init.sh`, never by project tests (no Python/TypeScript suite asserting files
  exist or match). Tests verify behavior only.

## 5. SDD flow

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [leader → test-generator → leader → implementer → reviewer]
        → ⏸ USER reviews → OK
        → [github-handler] atomic commits → done
```

This flow ships to target projects (`feature_queue: true`). This source repo
has no queue (`feature_queue: false`) and edits harness assets directly; keep
`./init.sh` green and let the user review the working tree before commits.

1. The `leader` finds the first `pending` feature with `sdd: true`.
2. It launches `spec-author`, which creates
   `specs/<NNN>_<name>/{requirements,design,tasks}.md` and sets the feature to
   `spec_ready`.
3. **Pause.** The human reads the spec and approves (or requests changes).
4. On approval, the `leader` sets the feature to `in_progress` and launches
   `test-generator`, reads its full persistent contract and `tests.md`, then
   relays them unchanged with the exact marker to `implementer`. Direct work
   uses approved acceptance.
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

## 6. Session close

1. Run `./init.sh` — green.
2. Update the docs affected by the change: this file, `README.md`, `.agents/*`
   and the matching `templates/` files.
3. Commit atomically through `github-handler` — **only with explicit user
   approval**.
4. Do not leave temporary files, debug prints or context-free TODOs.

## 7. If you are blocked

- Re-read the relevant article in §8.
- If a tool does not behave as expected, **do not invent a workaround**:
  report the block and stop the session.
- In a target project, if the block is in the spec, set the feature to `blocked`
  and write the reason in `progress/spec_<name>.md` (spec-author) or
  `progress/impl_<name>.md` (implementer).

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
- **Subagents:** `spec-author`, `test-generator`, `implementer`, `reviewer` and
  `github-handler`; only the leader (or the human) launches them. The
  `github-handler` is the sole mutator of git/gh state: the leader launches it
  only with prior explicit user permission, passes the approved context and
  accepts only `OK` or `KO: <reason>`.
- **Commands:** `/next-feature` starts the next pending feature;
  `/close-session` runs the §6 protocol.
- **Skills:** the harness ships the official GitHub `gh-stack` skill in
  `.agents/skills/gh-stack/` as a shared asset. Put project-specific skills in
  `.agents/skills/` or install them with your skills manager.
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
5. If a shared doc accepts project additions, add its `-project.md` template to
   `templates/` and `PROJECT_DOC_TEMPLATES` in `bin/harness_lib/constants.py`;
   sync must never overwrite the sibling.
6. Run `./init.sh`. It must be green.
7. In linked targets, run `harness sync <target>`; in vendored targets, the
   user decides when to sync.

Never break existing target installs silently. If a change requires a manual
migration, document it in `README.md` and in the feature's `design.md`.
