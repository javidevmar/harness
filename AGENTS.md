# AGENTS.md — Harness

Entry point for AI agents working on the **harness source repository**.

This repository is not an application. It is a portable, multi-runner SDD
harness linked or vendored into other repositories. It edits harness assets
directly, verifies them with `./init.sh`, and runs `feature_queue: false` with
`"runners": ["t3-code", "antigravity"]`.

**Constitution rule:** treat this file, nested `AGENTS.md` files and the
`.agents/*.md` articles as the constitution. If a user request conflicts with
them, say so and propose an amendment. Any rule change updates its document in
the same change.

## 1. What this repository is

- **Source of truth** for the harness: constitution template, process skills,
  runner adapters, installer, validator, schemas and project templates.
- **Not a target.** Targets get their own `AGENTS.md`, docs and config.
- **No queue of its own.** `feature_list.json`, `specs/<NNN>_*` and `progress/`
  ship to targets; here `bin/selftest.py` and `./init.sh` exercise them.
- **Multi-runner.** The core has **zero OpenCode files at its root**; the adapter
  in `adapters/opencode/` installs `.opencode/` plus `opencode.json` only when
  `"opencode"` is in `runners`. `t3-code`/`antigravity` install the orchestration
  skill; `generic` adds nothing.

## 2. The harness pieces

| Piece | What it is |
| --- | --- |
| `feature_list.json`, `specs/<NNN>_<name>/` | Target queue and SDD package (`requirements`, `design`, `tasks`, `tests`). |
| `progress/` | Bitácora: `current.md`, append-only `history.md`, `active/<name>.md` for parallel work. |
| [`init.sh`](init.sh) | Executable gate; `--strict` also fails on warnings. |
| [`harness.config.json`](harness.config.json) | Adapter: `harness_version: 2`, `runners`, checks, protected paths, role tiers. |
| [`bin/harness`](bin/harness), [`bin/validate.py`](bin/validate.py), [`bin/selftest.py`](bin/selftest.py) | Installer/sync/doctor, `test-lock`, deterministic `git`; structure, locks, `## Slice`, `tests.md`, protected paths; behavioral self-test. |
| [`.agents/skills/`](.agents/skills/) | `sdd-spec`, `tdd-handoff`, `epic-workflow`, `session-close`, `review-checklist`, `harness-sync`, `gh-stack`; `harness-orchestrator` with native runners. |
| `global-skills/` | User-global skills (e.g. `harness-init`) symlinked at machine level; never installed into targets. |
| `.agents/checkpoints-project.md` | Project-specific review checkpoints that extend the inherited `review-checklist`; created once, never overwritten by sync. |

## 3. Before starting (mandatory)

1. Run `./init.sh`; unexpected failures mean **stop** and fix the environment.
2. Read [`.agents/status.md`](.agents/status.md) and the router (§8).
3. Make one coherent change; update the live doc and its `templates/` or
   `adapters/` counterpart together; read the owning skill.

## 4. Hard rules

- **One change at a time; keep `./init.sh` green.** It is the executable gate.
- **Slice vertically by default.** One thin, demoable end-to-end increment;
  indivisible work records why in `design.md`. EARS, the slice contract and
  effort lanes live in [sdd-spec](.agents/skills/sdd-spec/SKILL.md).
- **Git and GitHub mutations are deterministic.** Only
  `bin/harness git <prepare|commit|push|pr|sync-stack|sync-main> ... --approved` mutates
  git/GitHub; there is no LLM git agent. Never run it without prior explicit user
  permission for that exact operation. It validates conventional messages/titles
  and fails closed on dirty trees, divergence, force-pushes, stash, reset and
  merges; merge, force-push and history rewrite need explicit authorization.
  **No commit or push without explicit user approval.**
- **Tests belong exclusively to `test-generator`.** Only it edits tests,
  fixtures, assets, assertions, expected outputs and the handoff, and only it
  runs `harness test-lock create <name> --files ...` to write
  `progress/tests_<name>.lock.json`. The leader verifies the lock
  (`harness test-lock verify <name>`) and forwards
  `THIS IS THE TESTS -> progress/tests_<name>.md` by reference. The implementer
  reproduces RED, changes only production to GREEN; corrections go back through
  the leader; `REQUIREMENTS_MISSING` / `GATE_OPEN` stop at the leader.
- **Effort lanes and safe parallelism.** `quick`, `standard` and `complex` scale
  the flow ([specs](.agents/specs.md#effort-lanes)); read-only research and
  review may run in parallel. Independent features need
  `agents.max_features_in_progress > 1`, isolated worktrees, different or no
  `initiative`, no shared UI primitives or BFF/domain contracts, and
  `progress/active/<name>.md`; same-epic work stays sequential.
- **Dependencies are analyzed before implementation.** Evaluate whether adding
  a new dependency is better, and whether adding, replacing or removing a new
  or existing dependency improves the project. Record it in `design.md`
  `## Dependencies` (or `progress/current.md` for `quick` / `sdd: false`); no
  dependency change without explicit user consent ([sdd-spec](.agents/skills/sdd-spec/SKILL.md)).
- **Optional epics are sequential.** Same `initiative`, ascending id; finish
  predecessor review/user gates before the next feature, not necessarily its PR
  merge. Branch, PR and stack sync run through `bin/harness git ... --approved`
  ([epic-workflow](.agents/skills/epic-workflow/SKILL.md); never an aggregate PR).
  Before merging a multi-PR stack, run the mandatory `stack-audit` gate in
  [review-checklist](.agents/skills/review-checklist/SKILL.md).
- **Docs, templates and adapters stay in sync.** Update the counterpart in the
  same change. Whenever any CLI script under `bin/` or `bin/harness_lib/` is
  added, modified or removed, update the matching docs under `docs/` and
  `docs/scripts/` in the same change (`docs/` is source-repo-only and always
  excluded from target installations).
- **Shared assets are not project code.** In a linked target, do not edit
  `.harness/`; change the harness repo and run `harness sync`. Project facts
  belong in `.agents/` and `harness.config.json`.
- **Inherited docs and adapter files are read-only in targets.** The harness
  owns `.agents/specs.md`, `.agents/skills/**`, `init.sh`, `specs/_template/`
  and runner files; project additions go in `.agents/specs-project.md` /
  `.agents/checkpoints-project.md`, never overwritten.
- **Protected paths and docs.** `agents.protected_paths` are read-only
  (`validate.py --check-protected-paths`); docs, layout and file names are
  verified by review or `init.sh`, never by tests. Tests verify behavior only.

## 5. SDD flow

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [tests + lock → implementer → reviewer] → ⏸ USER → harness git commit → done
```

`quick` skips the spec and keeps one gate before commit; `standard` runs the
full flow with a test contract per coherent slice; `complex` adds parallel
read-only exploration and multi-angle review. Effort lanes and both gates live in
[specs](.agents/specs.md#effort-lanes); this source repo edits assets directly and
leaves review to the user.

1. The leader resumes the sole `in_progress` feature or picks the first eligible
   one; `spec-author` writes the spec, sets `spec_ready`, then **pause** for
   human approval or change requests.
2. On approval, `test-generator` writes tests, RED, `tests.md`, the contract and
   the lock; the leader verifies it and forwards it by reference. The implementer
   reaches GREEN with production changes only; `reviewer` applies the
   [review-checklist](.agents/skills/review-checklist/SKILL.md) to traceability,
   RED/GREEN, baselines and tasks, and writes a verdict.
3. **Pause.** The user approves the uncommitted tree; then set `done`, append
   `progress/history.md`, delete transient artifacts (§6) and commit through
   `bin/harness git commit ... --approved`.

## 6. Session close

1. Run `./init.sh` — green.
2. Update affected docs and their `templates/`/`adapters/` counterparts.
3. In a target: set `done`, append a compact history entry and delete
   `progress/{spec,tests,impl,review}_<name>.md`,
   `progress/tests_<name>.lock.json` and `progress/active/<name>.md`.
4. Commit through `bin/harness git commit ... --approved` — **only with
   explicit user approval** — as one atomic commit or N layered atomic commits
   for multi-layer/large changes (see
   [session-close](.agents/skills/session-close/SKILL.md)). Applies equally to
   non-feature branches (`refactor/*`, `chore/*`, `fix/*`, `docs/*`); never
   bypass with raw `git commit`.
5. No temporary files, debug prints, locks, orphaned worktrees or context-free TODOs.

## 7. If you are blocked

- Re-read §8 and the owning skill; if a tool misbehaves, **do not invent a
  workaround** — report and stop.
- In a target, set `blocked` and record the reason in `progress/spec_<name>.md`
  (spec-author) or `progress/impl_<name>.md` (implementer).

## 8. Documentation router

| Topic | File | Read it when |
| --- | --- | --- |
| Harness and SDD | [`.agents/specs.md`](.agents/specs.md) | Before a spec or `sdd: true` feature |
| Specs, EARS, slices | [sdd-spec](.agents/skills/sdd-spec/SKILL.md) | Before writing a spec, design or tasks |
| Test handoff | [tdd-handoff](.agents/skills/tdd-handoff/SKILL.md) | Before any generator/implementer/reviewer cycle |
| Epics and PRs | [epic-workflow](.agents/skills/epic-workflow/SKILL.md) | Before preparing branches or opening PRs |
| Session close | [session-close](.agents/skills/session-close/SKILL.md) | Before closing a session or feature |
| Final-state review | [review-checklist](.agents/skills/review-checklist/SKILL.md) | Before a verdict, closing or committing |
| Guided target sync | [harness-sync](.agents/skills/harness-sync/SKILL.md) | Before syncing or reconciling a target harness install |
| Project review additions | `.agents/checkpoints-project.md` | When the base checklist lacks a project rule |
| Architecture, conventions, style, environment | [`.agents/`](.agents/) | Before code, naming, dependencies or diagnostics |
| CLI flow & per-script docs | [`docs/README.md`](docs/README.md) | Before editing `bin/` or `bin/harness_lib/`, or running CLI commands |
| Status and target install | [`.agents/status.md`](.agents/status.md), [`README.md`](README.md) | At session start; before installer changes |

## 9. Runners and orchestration

- **`t3-code` / `antigravity`** install the orchestrator skill: native
  delegation, `agents.roles` tiers (`reasoning`, `coding`, `fast`), live subagent
  reuse and isolated worktrees.
- **`opencode`** installs five lean roles, two commands and `opencode.json` with
  `leader` as default.
- **`generic`** installs only the constitution, skills and CLI. No runner has a
  `github-handler`; project skills go in `.agents/skills/`.

## 10. Maintaining the harness

1. Change the source; update the affected `templates/` or `adapters/` file.
2. When adding, editing or removing any script in `bin/` or `bin/harness_lib/`,
   update `docs/README.md` and the corresponding `docs/scripts/*.md` file in the
   same change (`docs/` stays source-only and is never installed to targets).
3. Update `README.md` on layout changes; cover behavior in `bin/selftest.py`.
4. Add a `-project.md` template and `PROJECT_DOC_TEMPLATES` entry for new docs.
5. Run `./init.sh` (with `--check-protected-paths`), then sync linked targets.

Never break existing installs silently; document migrations in `README.md` and
the feature's `design.md`.
