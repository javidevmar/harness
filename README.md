# Harness

A portable, project-agnostic, multi-runner harness for AI-assisted software
work.

It distills the Spec Driven Development (SDD) harness used in the **1poller**
project into a reusable package you can link or vendor into any repository. It
does not assume a language, framework, test runner or agent runtime: the project
adapter (`harness.config.json`) supplies the verification commands and declares
which runner integrations to install.

## What you get

- **A constitution** — `AGENTS.md` plus the `.agents/*.md` articles. Every agent
  reads the same rules, and any request that conflicts with them must be surfaced
  as an amendment.
- **Five roles** — `leader` (orchestrates), `spec-author` (writes the spec),
  `test-generator` (exclusive tests and RED contract), `implementer` (production
  to GREEN) and `reviewer` (read-only verdict). There is no git-handler agent.
- **Deterministic Git/GitHub** — `harness git prepare|commit|push|pr|sync-stack|sync-main`
  validates conventional commits and PR titles, refuses to run without
  `--approved`, and fails closed on dirty trees, divergence, force-pushes,
  auto-stash, reset and merges.
- **Mechanical test integrity** — `harness test-lock create` writes SHA-256
  baselines; `./init.sh` verifies them for every `in_progress` feature.
- **Progressive disclosure via skills** — EARS/slices, the TDD handoff, epics,
  session close, the final-state `review-checklist`, `gh-stack` and native
  orchestration each live in exactly one skill under `.agents/skills/`.
- **A feature queue** — `feature_list.json` with `pending → spec_ready →
  in_progress → done` (or `blocked`), effort lanes and optional epic grouping.
- **An SDD package per feature** — `specs/<NNN>_<name>/{requirements,design,tasks,tests}.md`.
  Requirements are strict EARS; `design.md` starts with the enforced `## Slice`
  contract and includes the enforced `## Dependencies` analysis (new dependency
  vs stdlib/existing code, add/replace/remove existing dependencies, consent);
  every `R<n>` maps to a test.
- **A bitácora** — `progress/current.md` while working, `progress/history.md`
  append-only after closing, `progress/active/<name>.md` for parallel work.
  Per-feature artifacts and locks are deleted at `done`.
- **Multi-runner installs** — `t3-code`, `antigravity`, `opencode`, `generic`.
  The core harness ships no OpenCode files; the adapter installs them only when
  requested.
- **Executable verification** — `./init.sh` validates the harness state, test
  locks, slices, traceability, protected paths and the project checks;
  `--strict` also fails on warnings.
- **Two human gates** — approve the spec before code (standard/complex); approve
  the working tree before commits.

## Quick start

### 0. Install the CLI and global `harness-init` skill on your machine (once)

Target repositories never vendor the `harness` CLI or global skills; install
them once on your machine:

```bash
mkdir -p ~/.local/bin ~/.agents/skills
ln -sf /path/to/harness/bin/harness ~/.local/bin/harness
ln -sfn /path/to/harness/global-skills/harness-init ~/.agents/skills/harness-init
# Optional for OpenCode global discovery:
mkdir -p ~/.config/opencode/skills
ln -sfn ~/.agents/skills/harness-init ~/.config/opencode/skills/harness-init
harness --version
```

The user-global `harness-init` skill guides agents through zero-assumption
repository onboarding using native user questions; targets automatically receive
the companion project-level `harness-sync` skill for guided updates.

### 1. Choose runners

`harness init` always asks for runners in a TTY and requires `--runners` in
non-interactive mode. There is no default runner.

| Runner | Installs |
| --- | --- |
| `t3-code` | `.agents/skills/harness-orchestrator/SKILL.md` for native `delegate_task` orchestration. |
| `antigravity` | The same skill for native `invoke_subagent` orchestration. |
| `opencode` | `.opencode/agents/` (five lean roles), `.opencode/commands/` and `opencode.json`. |
| `generic` | Only the runner-agnostic constitution, process skills and CLI. |

### Link mode (recommended for local work)

Keep the harness in one place and link its shared assets into the project:

```bash
cd /path/to/target
/path/to/harness/bin/harness init . --name my-project \
  --runners t3-code,opencode
# edit harness.config.json (real checks) and .agents/*.md
./init.sh
```

`--runners` is repeatable or comma-separated. The installer creates the
project-local state and a `.harness` symlink; shared docs, skills, the CLI and
`init.sh` resolve through it. Add `.harness/` to `.gitignore` (the installer
does it) and run `harness sync .` after updating the harness.

After cloning a linked target, run `harness init .` (with the same runners) to
recreate `.harness` and the shared symlinks; they are intentionally not
committed.

### Vendor mode (self-contained)

```bash
cd /path/to/target
/path/to/harness/bin/harness init . --name my-project --mode vendor \
  --runners t3-code
# edit harness.config.json (real checks) and .agents/*.md
./init.sh
```

The project owns its copy. `.harness/` contains only the standalone
`validate.py`, JSON schemas and `.harness/VENDOR` with the SHA-256 of every
inherited file (never the `harness` CLI, which stays installed at machine
level). Update with `harness sync .`, or re-run the installer with `--force`.

### Updating a vendored target (dedicated branch)

Recommended vendor upgrade flow:

1. Update the default branch in the target repository.
2. Create a dedicated branch:
   ```bash
   harness git prepare sync_harness --prefix chore --approved
   ```
3. Run `harness sync .`; it prints non-blocking `[warn]` lines when the target
   is on a protected branch or has uncommitted changes, then refreshes shared
   assets.
4. Reconcile any warnings and project files.
5. Run `./init.sh --strict`.
6. Open a PR and merge it into the default branch.

Link mode only needs a branch/PR when tracked files or symlinks change.

### This repository

This repository is the harness source. It runs with `feature_queue: false` and
`"runners": ["t3-code", "antigravity"]`: it ships the queue/spec/bitácora
workflow to targets instead of using it here. Run:

```bash
./init.sh
```

## Architecture

```text
                    harness source repository
        ┌──────────────────────────────────────────────────┐
        │ constitution template · process skills           │
        │ adapters/opencode · bin · templates · schema     │
        └───────────────────────┬──────────────────────────┘
                                │ harness init --runners ...
              ┌─────────────────┼──────────────────┐
              ▼                 ▼                  ▼
          t3-code           antigravity         opencode
     orchestrator skill  orchestrator skill  .opencode/ + opencode.json
              └─────────────────┼──────────────────┘
                                ▼
                       target repository
     AGENTS.md · harness.config.json · feature_list.json · specs/
     progress/ · .agents/ (docs + skills) · .harness/ (validate.py + schema)
                                │
                                ▼
                  ./init.sh + harness git ... --approved
```

## What gets installed

```text
target-repo/
├── AGENTS.md                 # project constitution / router (project-owned)
├── harness.config.json       # adapter: harness_version 2, runners, checks
├── feature_list.json         # work queue (project-owned)
├── init.sh                   # executable gate (inherited)
├── .agents/
│   ├── specs.md              # SDD process map (inherited)
│   ├── specs-project.md      # project additions to the SDD process
│   ├── checkpoints-project.md # project review checkpoints
│   ├── architecture.md       # fill this in
│   ├── conventions.md        # fill this in
│   ├── style.md              # fill this in
│   ├── environment.md        # fill this in
│   ├── status.md             # fill this in
│   └── skills/
│       ├── README.md
│       ├── sdd-spec/         # EARS, slices, design, tasks (shared)
│       ├── tdd-handoff/      # test contract, lock, corrections (shared)
│       ├── epic-workflow/    # sequential epics and PRs (shared)
│       ├── session-close/    # closing protocol (shared)
│       ├── review-checklist/ # final-state review criteria (shared)
│       ├── harness-sync/     # guided, zero-assumption sync skill (shared)
│       ├── gh-stack/         # official GitHub gh-stack skill (shared)
│       └── harness-orchestrator/   # t3-code / antigravity only
├── .harness/                 # symlink (link) or local copy (vendor)
│   ├── bin/validate.py       # standalone validator (CLI lives on machine PATH)
│   └── schema/
├── .opencode/                # only with the opencode runner
│   ├── agents/               # five lean roles, no github-handler
│   └── commands/             # /next-feature, /close-session
├── opencode.json             # only with the opencode runner
├── progress/
│   ├── current.md            # live session log
│   ├── history.md            # append-only log
│   └── active/               # parallel features only
└── specs/
    ├── _template/            # requirements, design, tasks
    └── <NNN>_<name>/         # one per SDD feature
```

## The loop

```text
pending
  │  [spec-author]                         quick lane skips this
  ▼
spec_ready
  │  ⏸ HUMAN approves the spec
  ▼
in_progress
  │  [leader → test-generator (RED + lock) → leader → implementer → reviewer]
  ▼
⏸ USER reviews the uncommitted working tree
  │  OK
  ▼
harness git commit --approved → done → bitácora (transient artifacts removed)
```

The leader stops at both gates. It never launches the implementer from `pending`
or `spec_ready`, and it never mutates git or GitHub state without the
deterministic CLI and explicit user approval.

### Effort lanes

`effort` in `feature_list.json` scales the flow. `standard` is the default when
the field is absent. `quick` cannot be combined with `sdd: true` and needs clear
`acceptance`.

| Effort | Flow |
| --- | --- |
| `quick` | 1–2 files: `test-generator → implementer → reviewer`, one human gate before commit, no spec. |
| `standard` | `spec-author → ⏸ → test-generator → implementer → reviewer → ⏸ → commit`. |
| `complex` | `standard` plus parallel read-only exploration before the spec and parallel multi-angle review. |

Tests are generated per coherent slice, not cold-started for every micro-task.

### Test integrity

After the generator writes tests and records meaningful RED:

```bash
harness test-lock create <name> --files tests/test_login.py \
  --deleted tests/test_legacy.py
harness test-lock verify <name>
```

`--files` lists every created or modified test asset; `--deleted` records
removals. Behavioral work always hashes its tests. The lock lives at
`progress/tests_<name>.lock.json`. The leader forwards
`THIS IS THE TESTS -> progress/tests_<name>.md` by reference after verifying the
lock; the implementer reads the contract from disk, reproduces RED and changes
only production to GREEN. `./init.sh` re-verifies every `in_progress` lock and
fails when a test byte changed.

### Safe parallelism

Read-only exploration and multi-angle review may always run in parallel.
Independent features (different or no `initiative`, no shared UI primitives or
BFF/domain contracts) may run in parallel only when
`agents.max_features_in_progress > 1`, each in its own isolated worktree and
recording `progress/active/<name>.md`. Features of one epic stay strictly
sequential. All project worktrees live under `~/.agents/worktrees/<repo>/<name>`
(never in sibling folders) and must be cleaned up immediately once each run ends.
Optionally enable `agents.tournament` in `harness.config.json` (`candidates: 2–3`,
`efforts: ["complex"]`) to run parallel coding `implementer` candidates against
the same locked RED tests and let `reviewer` pick the winner or synthesize the
best parts.

## Git and GitHub operations

All mutations go through the deterministic CLI, never direct `git`/`gh` calls:

```bash
harness git prepare <name> --remote origin --approved
harness git commit --message "feat: add login" \
  --files src/login.py tests/test_login.py --approved
harness git push --remote origin --approved
harness git pr --title "feat: add login" \
  --body-file .git/PR_BODY.md --remote origin --approved
harness git sync-stack --remote origin --approved
harness git sync-main --approved
```

- `--approved` is the human gate. Pass it only after explicit user permission
  for that exact operation, in this session; commit, push, PR, stack sync,
  main-branch alignment and merge are separate approvals.
- `prepare` requires a clean tree, fetches the selected remote, prefers
  `development` over `main`/`master`, verifies actual PR state (not ancestry
  alone) and creates `feature/<name>` or the next linear `gh stack` layer.
- `commit` stages only the listed files and creates one conventional commit
  (pass `--create-branch feature/<name>` to safely branch from `HEAD` before
  committing when reviewed edits sit on a base branch).
- `pr` creates one PR per feature, never an aggregate epic PR. `--stack` and
  `sync-stack` handle epic layers.
- `sync-main` safely aligns a local base branch to its fetched remote tracking
  branch (fast-forward or squash-merge-contained alignment), failing closed
  instead of raw `git reset --hard` on unmerged local commits.
- The CLI prints `OK` or `KO: <reason>` and exits non-zero on `KO`. Never route
  around a refusal.

## Feature lifecycle

| State | Meaning |
| --- | --- |
| `pending` | No spec yet. The spec-author is the next actor (except `quick`). |
| `spec_ready` | Spec written. Waiting for human approval. Do not touch code. |
| `in_progress` | Scope approved. Generator/implementer cycle active. |
| `done` | Green checks, reviewer approved, user reviewed the working tree, commits made, session closed and transient artifacts deleted. |
| `blocked` | Stuck. The reason lives in `progress/current.md` or `progress/spec_<name>.md`. |

A feature is `sdd: true` when it needs the full spec. If the field is omitted,
`sdd.default` in `harness.config.json` applies (default `true`). Set `sdd: false`
for work that predates the harness or is genuinely trivial. This source
repository explicitly permits direct implementation (`sdd.default: false`) from
approved acceptance; the same test handoff, lock and review rules apply. Target
default remains `true`.

A feature entry looks like this:

```json
{
  "id": 4,
  "name": "user_login",
  "title": "User login",
  "description": "Email/password login with a session cookie.",
  "acceptance": [
    "valid credentials open the dashboard",
    "invalid credentials show one generic error",
    "the session expires after the configured TTL and returns to the login screen"
  ],
  "initiative": "auth",
  "effort": "standard",
  "sdd": true,
  "status": "pending"
}
```

`initiative` is the optional epic identity: the same value groups features,
ordered strictly by ascending feature `id` (not array order). `acceptance`
describes observable behavior, never layer completion such as "migration
created"; it is what the spec must cover with `R<n>` requirements.

At `done`, the leader deletes `progress/{spec,tests,impl,review}_<name>.md`,
`progress/tests_<name>.lock.json` and `progress/active/<name>.md`. The spec
folder and a compact `progress/history.md` entry are the durable record; git
keeps the deleted files.

### Optional epics: sequential feature PRs

Generate specs AND implement features strictly sequentially: never in parallel
or ahead of the predecessor's review/user gates and authorized commits. A blocked
predecessor blocks its successors. Its PR need not merge: unmerged parents form
a linear stack, one branch/PR per feature, no aggregate epic PR.

Branch preparation, PR creation and stack sync use `harness git` with the safety
rules above. One linear `gh stack` per epic; each successor starts from the
safely refreshed previous branch while unmerged, or from the updated base after
merge. Check actual PR state, not ancestry: squash/rebase merges do not preserve
ancestry. When a parent merges, reconcile/retarget the successor and inspect the
diff before proceeding. Before merging a multi-PR stack, run the mandatory
`stack-audit` gate in
[review-checklist](.agents/skills/review-checklist/SKILL.md).

Canonical workflow and approval rules:
[epic-workflow](.agents/skills/epic-workflow/SKILL.md).

## Configure verification

Edit `harness.config.json` in the target project:

```json
{
  "$schema": "./.harness/schema/harness.config.schema.json",
  "project": "my-project",
  "description": "One line.",
  "harness_version": 2,
  "runners": ["t3-code", "opencode"],
  "language": "en",
  "feature_queue": true,
  "setup": ["npm ci"],
  "checks": [
    { "name": "lint", "command": "npm run lint", "required": true },
    { "name": "typecheck", "command": "npm run typecheck", "required": true },
    { "name": "tests", "command": "npm test -- --run", "required": true }
  ],
  "git": {
    "require_user_approval": true,
    "protected_branches": ["main"],
    "commit_style": "conventional"
  },
  "agents": {
    "max_features_in_progress": 1,
    "protected_paths": ["src/**", "app/**"],
    "roles": {
      "leader": { "tier": "reasoning" },
      "spec_author": { "tier": "reasoning" },
      "test_generator": { "tier": "coding" },
      "implementer": { "tier": "coding" },
      "reviewer": { "tier": "reasoning" }
    }
  },
  "sdd": {
    "default": true,
    "require_human_spec_approval": true,
    "require_human_commit_approval": true
  }
}
```

`agents.roles` is optional; each role accepts `tier` (`reasoning`, `coding`,
`fast`), `provider`, `model` and `options` (a map of provider-specific effort or
variant flags such as `{"thought_level": "high"}` or `{"variant": "max"}`).
Native T3 Code/Antigravity orchestration passes those fields directly to
`delegate_task`; omitted settings fall back to the runner default.

`./init.sh` runs `setup`, validates the harness state and then runs every check.
`required: false` turns a failure into a warning. A target with an empty
`checks` array **fails the gate**: add at least one real check before closing a
feature. `harness doctor` still validates the structure without running checks.

## Daily commands

```bash
./init.sh                  # validate harness + lock + checks
./init.sh --strict         # warnings also fail
python3 .harness/bin/validate.py . --check-protected-paths

# target repository
/path/to/harness/bin/harness sync .
/path/to/harness/bin/harness doctor . --run-checks

# harness source repository
python3 bin/validate.py .
python3 bin/selftest.py
```

Inside T3 Code or Antigravity, use the `harness-orchestrator` skill. Inside
OpenCode, the default agent is `leader`; `/next-feature` starts the next pending
feature and `/close-session` runs the closing protocol.

## Runners

### T3 Code

The installer adds the orchestrator skill, which maps roles to `delegate_task`
subagents, routes `agents.roles` tiers, reuses live subagents for corrections and
uses `isolation: "worktree"` only for independent parallel features. Results
come from files, never chat summaries.

### Antigravity

The same skill maps roles to `invoke_subagent`, resumes live children with
`send_message`, and uses `workspace: "share"` for isolated parallel worktrees.

### OpenCode

The adapter installs the five lean agents, the two commands and
`opencode.json` with `leader` as default agent. No `github-handler` exists; git
mutations are CLI operations gated by explicit approval.

### Generic

Any agent runner that reads `AGENTS.md` can follow the constitution and skills;
only the CLI and process assets are installed.

## How linking works

In link mode the installer creates:

- `target/.harness` → the harness source directory;
- symlinks for the shared files (`init.sh`, `.agents/specs.md`,
  `.agents/skills/**`, and the selected runner files:
  `.opencode/agents/*`, `.opencode/commands/*`,
  `.agents/skills/harness-orchestrator/SKILL.md`).

`init.sh`, `.agents/specs.md`, `.agents/skills/**` and adapter-installed files
are inherited and read-only. Project additions go in the `-project.md` siblings
(`.agents/specs-project.md`, `.agents/checkpoints-project.md`), which the
installer creates once and sync never overwrites. In vendor mode
`.harness/VENDOR` records the SHA-256 of every inherited file, so the validator
rejects local edits and tells you to move content to the sibling.

Project-owned files (`AGENTS.md`, `feature_list.json`, `harness.config.json`,
`progress/`, `specs/`, `.agents/architecture.md`, etc.) are copied from
`templates/`. Existing project files are kept by default; `--force` overwrites
them (back up first).

Link mode is convenient while iterating on the harness. Vendor mode is better
for CI or repos that must be self-contained. Windows should use vendor mode.

If the target already has `AGENTS.md`, `opencode.json` or `.agents/*.md`, merge
the matching template manually; sync does not overwrite project-owned files.

## Migrating from v1.2

v2.0 is a breaking upgrade of the runtime layer; project content is preserved.

1. **Config** — set `"harness_version": 2` and add a non-empty `"runners"` list
   (`t3-code`, `antigravity`, `opencode`, `generic`). Optionally add
   `agents.roles.<role>.tier`. `harness init` and `harness sync` refuse a config
   without runners.
2. **Install** — re-run `harness init . --runners <list>` (or `harness sync .`)
   from the v2 harness. Link mode recreates `.harness`; vendor mode refreshes
   the CLI, validator and shared skills.
3. **Remove the old git agent** — delete any `github-handler` agent file and any
   project rule that launches it. Git operations now go through
   `harness git ... --approved`. Without this cleanup the old prompt remains
   stale even though nothing routes to it.
4. **Drop an unused OpenCode install** — if `opencode` is not in `runners`,
   delete the old `.opencode/` and `opencode.json` by hand; the installer never
   deletes files it did not create. Keep them only by adding the runner.
5. **Project-owned docs** — manually merge the v2 rules into `AGENTS.md` and
   `.agents/*.md`: deterministic git, test-lock, effort lanes, safe
   parallelism, skills routing. `harness sync` refreshes inherited files only.
6. **Checkpoints** — delete the old root `CHECKPOINTS.md` and move any
   `CHECKPOINTS-project.md` to `.agents/checkpoints-project.md`. The final-state
   review now lives in the inherited `review-checklist` skill; `./init.sh
   --strict` covers the mechanical checks.
7. **Open SDD features** — add `## Slice` with `Entry point`, `Layers`, `Demo`
   and `Enabler`, and `## Dependencies` with `New dependency`,
   `Existing dependencies` and `Consent`, to each `design.md`; create
   `tests.md`; run `harness test-lock create` for every `in_progress` feature.
   The validator fails otherwise.
8. **Epics** — existing `gh stack` work is untouched. Run
   `gh extension install github/gh-stack` once per machine and keep stacked PRs
   enabled on the repository.
9. **Verify** — `./init.sh` must be green, including test-lock verification and
   the optional `--check-protected-paths`.

## Customize

- **Constitution** — edit `AGENTS.md` in the target project. Keep the hard rules;
  adapt the project sections, the documentation router and nested `AGENTS.md`
  files. Shared rule changes belong in the harness repo and sync.
- **Project docs** — fill `.agents/architecture.md`, `conventions.md`,
  `style.md`, `environment.md` and `status.md` before the first feature.
  Optional `data-model.md` and `data-sources.md` can be copied with
  `--with data-model,data-sources`. For a large component, copy
  `templates/component-AGENTS.md` to `<component>/AGENTS.md` and route it from
  the root constitution.
- **Review checkpoints** — keep project-owned closing conditions in
  `.agents/checkpoints-project.md`; the inherited `review-checklist` skill
  defines the judgment criteria and verdict format.
- **Skills** — inherited procedures live in `.agents/skills/`; change them in
  the harness source and sync. Put project-specific skills in the same directory
  under a new name.
- **Checks** — put the real commands in `harness.config.json`; keep `init.sh`
  generic.

## Repository layout (harness source)

```text
.
├── AGENTS.md                 # constitution for this repo
├── README.md
├── harness.config.json       # this repo's adapter (runs the self-test)
├── init.sh                   # generic executable gate
├── .agents/                  # articles, topic docs and process skills
├── adapters/
│   └── opencode/             # five agents, commands, opencode.json
├── bin/
│   ├── harness               # thin CLI entry
│   ├── harness_lib/          # install, sync, test-lock, git modules
│   ├── validate.py           # harness + lock + slice + checks
│   └── selftest.py           # behavioral self-check
├── docs/                     # source-only CLI docs (always excluded from targets)
│   ├── README.md             # end-to-end CLI guide and architecture map
│   └── scripts/              # per-script docs for bin/ and bin/harness_lib/
├── global-skills/            # user-global skills (harness-init; excluded from targets)
├── schema/                   # JSON schemas
├── specs/_template/          # spec template copied into targets
└── templates/                # project-owned files rendered for targets
```

For the full CLI lifecycle walkthrough and per-script reference, see
[`docs/README.md`](docs/README.md).

## Design principles

1. **One feature at a time**, unless independent features run in isolated
   worktrees under an explicit concurrency limit.
2. **Spec before code.** `standard`/`complex` means the spec is approved before
   the implementer starts; `quick` uses approved acceptance.
3. **Separate test ownership.** Generator RED and a locked contract, implementer
   minimum GREEN; tests are tasks, not an afterthought.
4. **Results in files, not chat.** Roles return one line with a path; the
   leader verifies the lock and reads the artifact.
5. **Deterministic mutations.** Git/GitHub changes are mechanical CLI operations
   with a human approval gate, never model judgment.
6. **The bitácora is written while working.** `progress/current.md` and
   `progress/active/<name>.md` are not post-hoc summaries.
7. **Two human gates.** Spec approval (standard/complex) and working-tree
   approval before commit.
8. **Executable truth.** `./init.sh` is the gate; opinions do not close features.
9. **Progressive disclosure.** Procedures live once in skills; the constitution
   routes, it does not repeat.
10. **The harness is portable.** Project facts live in `.agents/` and
    `harness.config.json`; runner differences live in adapters.

## Requirements

- Python 3.10+ (stdlib only)
- Bash
- Git
- GitHub CLI (`gh`) for PR operations
- `gh-stack` extension for initiative stacks:
  `gh extension install github/gh-stack`
- macOS or Linux for link mode (Windows should use vendor mode)
- A supported runner is optional; the constitution works with any agent that
  reads `AGENTS.md`.

## Origin

The structure is based on the harness used in the **1poller** repository:
`AGENTS.md` as the constitution/router, `feature_list.json` as the queue,
`specs/<NNN>_<name>/` with EARS requirements, `progress/current.md` +
`progress/history.md` as the bitácora, `init.sh`, and the original `leader` /
`spec-author` / `implementer` / `reviewer` roles, now extended with exclusive
`test-generator` ownership and a multi-runner runtime. Its original root
`CHECKPOINTS.md` was replaced in v2.0 by the inherited `review-checklist` skill,
with project additions in `.agents/checkpoints-project.md`.
