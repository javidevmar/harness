# AGENTS.md — {{PROJECT_NAME}}

Entry point for AI agents working in this repository.

{{PROJECT_DESCRIPTION}}

**Project invariant:** TODO — write the one rule that must never be violated
(for example: schema, models and migrations stay in sync). Delete this line if
the project has none rather than leaving a vague promise.

**Constitution rule:** treat this file, nested `AGENTS.md` files and the
`.agents/*.md` articles as the constitution. If a user request conflicts with
them, say so and propose an amendment. Any rule change updates its document in
the same change.

## 1. The harness

This repository uses the portable, multi-runner SDD harness, linked from
`.harness/` (link mode) or copied in place (vendor mode). `harness.config.json`
records `"harness_version": 2`, the configured `runners` and the project checks.

| Piece | What it is |
| --- | --- |
| `feature_list.json` | Queue with state (`pending → spec_ready → in_progress → done/blocked`) and `effort`. |
| `specs/<NNN>_<name>/` | SDD package: `requirements`, `design` (with `## Slice` and `## Dependencies`), `tasks`, `tests`. |
| `progress/current.md`, `progress/active/<name>.md` | Live session state (serial or per parallel worktree), written while working. |
| `progress/history.md` | Append-only bitácora of closed sessions. |
| `init.sh` | Executable gate for structure, locks, slices and project checks (`--strict` fails on warnings). |
| `harness.config.json` | Adapter: runners, paths, setup, checks, protected paths, role tiers. |
| `.agents/skills/` | `sdd-spec`, `tdd-handoff`, `epic-workflow`, `session-close`, `review-checklist`, `harness-sync`, `gh-stack`; `harness-orchestrator` with T3 Code/Antigravity. |
| `.agents/specs-project.md`, `.agents/checkpoints-project.md` | Project-owned additions to the SDD process and the final-state review; created once, never overwritten. |
| `.opencode/`, `opencode.json` | Only with the `opencode` runner: five lean agents and two commands. |

## 2. Before starting (mandatory)

1. Run `./init.sh`; unexpected failures mean **stop** and fix the environment.
   A recorded feature RED after a known-green pre-test gate follows
   [tdd-handoff](.agents/skills/tdd-handoff/SKILL.md).
2. Read `progress/current.md` or `progress/active/<name>.md` for the last stop.
3. Read `feature_list.json` (`effort`, `sdd`) and `.agents/specs.md` plus the
   skill owning the procedure.
4. Resume the sole `in_progress` feature or pick the first eligible by `id`.

## 3. Hard rules

- **One feature at a time**, unless independent features run in isolated
  worktrees with `agents.max_features_in_progress > 1`.
- **No `done` without green checks.** `./init.sh` must exit 0, including
  `test-lock verify`. No spec skip: `standard`/`complex` need an approved spec;
  `quick` uses approved `acceptance` only.
- **Slice vertically by default.** One thin, demoable end-to-end increment, not
  layer completion; indivisible work records why in `design.md`. EARS, slices
  and tasks live in [sdd-spec](.agents/skills/sdd-spec/SKILL.md).
- **Dependencies are analyzed before implementation.** Evaluate whether adding
  a new dependency is better, and whether adding, replacing or removing a new
  or existing dependency improves the project. Record it in `design.md`
  `## Dependencies` (or `progress/current.md` for `quick` / `sdd: false`); no
  dependency change without explicit user consent ([sdd-spec](.agents/skills/sdd-spec/SKILL.md)).
- **Do not skip the human gates.** The leader stops at `spec_ready` and again
  before commits; `quick` keeps the pre-commit gate only.
- **Git and GitHub mutations are deterministic.** Only the machine-installed
  `harness git <prepare|commit|push|pr|sync-stack|sync-main> ... --approved`
  mutates git/GitHub; there is no LLM git agent. Never run it without prior
  explicit user permission for that operation. It validates conventional
  messages/titles and fails closed on dirty trees, divergence, force-pushes,
  stash, reset and merges; merge/force-push/history rewrite need explicit
  authorization. **No commit or push without explicit user approval.**
- **Tests belong exclusively to `test-generator`.** Only it edits tests,
  fixtures, assets, assertions, expected outputs and the handoff, and only it
  runs `harness test-lock create <name> --files ...` to write
  `progress/tests_<name>.lock.json`. The leader verifies the lock
  (`test-lock verify <name>`) and forwards
  `THIS IS THE TESTS -> progress/tests_<name>.md` by reference. The implementer
  reproduces RED, changes only production to GREEN; corrections go back through
  the leader; `REQUIREMENTS_MISSING` / `GATE_OPEN` stop at the leader.
- **Effort lanes and safe parallelism.** `quick`, `standard` and `complex` scale
  the flow ([specs](.agents/specs.md#effort-lanes)). Read-only research and
  review may run in parallel. Independent features (different or no
  `initiative`) need `agents.max_features_in_progress > 1`, isolated worktrees,
  no shared UI primitives or BFF/domain contracts and
  `progress/active/<name>.md`; same-epic work stays sequential.
- **Optional epics are sequential.** Same `initiative`, ascending id; finish
  predecessor review/user gates before the next feature, not necessarily its PR
  merge. Branch, PR and stack sync run through `harness git ... --approved`
  ([epic-workflow](.agents/skills/epic-workflow/SKILL.md); never an aggregate PR).
  Before merging a multi-PR stack, run the mandatory `stack-audit` gate in
  [review-checklist](.agents/skills/review-checklist/SKILL.md).
- **Document while working** in `progress/current.md` or `active/<name>.md`; leave
  the repository clean when closing (§5).
- **Do not edit `.harness/`.** It is shared; change the harness source and run
  `harness sync` on a dedicated `chore/<name>` branch off the default branch,
  then merge via PR. Project facts belong in `.agents/` and `harness.config.json`.
- **Inherited docs and adapter files are read-only.** `.agents/specs.md`,
  `.agents/skills/**`, `init.sh`, `specs/_template/` and installed runner files.
  Add project rules in `.agents/specs-project.md` and project review checkpoints
  in `.agents/checkpoints-project.md`; sync restores the base and rejects local
  edits.
- **Protected paths and docs.** `agents.protected_paths` are read-only
  (`validate.py --check-protected-paths`); docs, layout and names are verified by
  review or `init.sh`, never by tests.

## 4. SDD flow

```text
pending → [spec-author] → spec_ready → ⏸ HUMAN → in_progress
        → [tests + lock → implementer → reviewer] → ⏸ USER → harness git commit → done
```

`quick` skips the spec and keeps one gate before commit; `standard` runs the
full flow with a test contract per coherent slice; `complex` adds parallel
read-only exploration and multi-angle review. Effort lanes, both gates and the
`leader → test-generator → leader → implementer → reviewer` cycle live in
[`.agents/specs.md`](.agents/specs.md) and the owning skills.

## 5. Session close

1. Run `./init.sh` — green.
2. Only with reviewer approval and explicit user OK: set `status: "done"` and
   append a compact entry to `progress/history.md`.
3. Delete `progress/spec_<name>.md`, `progress/tests_<name>.md`,
   `progress/impl_<name>.md`, `progress/review_<name>.md`,
   `progress/tests_<name>.lock.json` and `progress/active/<name>.md`; reset
   `progress/current.md` to its template or next-step line.
4. Commit through `harness git commit ... --approved` — **only with explicit
   user approval** — as one atomic commit or N layered atomic commits for
   multi-layer/large changes. Applies equally to non-feature branches
   (`refactor/*`, `chore/*`, `fix/*`, `docs/*`); never bypass with raw
   `git commit`. See [session-close](.agents/skills/session-close/SKILL.md).
   On `KO`, restore the previous state and do not close.
5. No temporary files, debug prints, orphaned worktrees or context-free TODOs.

## 6. If you are blocked

- Re-read §7 and the owning skill; if a tool misbehaves, **do not invent a
  workaround** — document it and stop.
- If the block is in the spec, set `blocked` and record the reason in
  `progress/spec_<name>.md` (spec-author) or `progress/impl_<name>.md`.

## 7. Documentation router

| Topic | File | Read it when |
| --- | --- | --- |
| Harness and SDD | `.agents/specs.md` | Before a spec or `sdd: true` feature |
| Specs, EARS, slices | `.agents/skills/sdd-spec/SKILL.md` | Before writing a spec, design or tasks |
| Test handoff | `.agents/skills/tdd-handoff/SKILL.md` | Before any generator/implementer/reviewer cycle |
| Epics and PRs | `.agents/skills/epic-workflow/SKILL.md` | Before preparing branches or opening PRs |
| Session close | `.agents/skills/session-close/SKILL.md` | Before closing a session or feature |
| Final-state review | `.agents/skills/review-checklist/SKILL.md` | Before a verdict, closing or committing |
| Guided harness sync | `.agents/skills/harness-sync/SKILL.md` | Before syncing or upgrading the harness in this repo |
| Architecture, conventions, style, environment | `.agents/*.md` | Before code, naming, dependencies or setup |
| Status and project additions | `.agents/status.md`, `.agents/specs-project.md`, `.agents/checkpoints-project.md` | At session start; when the base process or checklist lacks a project rule |
| Data model / sources (optional) | `.agents/data-model.md`, `.agents/data-sources.md` | Before schema, migrations or external data |

Add nested `AGENTS.md` files for extra components and route them here.

## 8. Runners and orchestration

- `harness.config.json` lists the installed `runners`: `t3-code`,
  `antigravity`, `opencode`, `generic`.
- **T3 Code / Antigravity:** `.agents/skills/harness-orchestrator/SKILL.md` maps
  the five roles to native subagents, routes `agents.roles.<role>.tier`
  (`reasoning`, `coding`, `fast`), reuses live subagents and uses isolated
  worktrees for independent parallel work.
- **OpenCode:** `.opencode/agents/` holds the five lean roles and
  `/next-feature` / `/close-session`; `opencode.json` sets `leader` as default.
- **Generic:** only the constitution, skills and CLI.
- No `github-handler` exists; git mutations are CLI operations after approval.
  Project-specific skills go in `.agents/skills/`.

## 9. Project-specific notes

- **Protected paths:** fill `agents.protected_paths` in `harness.config.json`.
- **Verification:** fill `setup` and `checks`; a project with no checks fails
  `./init.sh`.
- **Roles:** optionally set `agents.roles.<role>.tier` for native orchestration.
