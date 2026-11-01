# Harness

A portable, project-agnostic harness for AI-assisted software work.

It distills the Spec Driven Development (SDD) harness used in the **1poller**
project into a reusable package you can link or vendor into any repository. The
harness does not assume a language, framework, or test runner: the project
adapter (`harness.config.json`) supplies the verification commands.

## What you get

- **A constitution** — `AGENTS.md` plus the `.agents/*.md` articles. Every
  agent reads the same rules, and any request that conflicts with them must be
  surfaced as an amendment.
- **Four agents** — `leader` (orchestrates), `spec-author` (writes the spec),
  `implementer` (TDD), `reviewer` (read-only verdict).
- **A feature queue** — `feature_list.json`, one feature at a time, with the
  states `pending → spec_ready → in_progress → done` (or `blocked`).
- **An SDD package per feature** — `specs/<NNN>_<name>/{requirements,design,tasks}.md`.
  Requirements are strict EARS; every requirement maps to a test or an
  approved, documented verification.
- **A bitácora** — `progress/current.md` while working, `progress/history.md`
  append-only after closing.
- **Executable verification** — `./init.sh` validates the harness state and runs
  the project checks configured in `harness.config.json`.
- **Two human gates** — approve the spec before code; approve the working tree
  before commits.

## Quick start

### Link mode (recommended for local work)

Keep the harness in one place and link its shared assets into the project:

```bash
# from the target repository
/path/to/harness/bin/harness init . --name my-project
# edit harness.config.json (real checks) and .agents/*.md
./init.sh
```

This creates the project-local state and a `.harness` symlink. Shared process
docs, agents, commands, `CHECKPOINTS.md` and `init.sh` point into the harness.
Add `.harness/` to `.gitignore` (the installer does it) and run `harness sync .`
after updating the harness.

After cloning a linked target, run `harness init .` to recreate `.harness` and
the shared symlinks; they are intentionally not committed.

### Vendor mode (self-contained)

Copy the shared assets into the project:

```bash
/path/to/harness/bin/harness init . --name my-project --mode vendor
# edit harness.config.json (real checks) and .agents/*.md
./init.sh
```

The project now owns its copy. Update it with `harness sync .` from the harness
repo, or re-run the installer with `--force`.

### This repository

This repository is the harness source and is self-hosted. Run:

```bash
./init.sh
```

## What gets installed

```text
target-repo/
├── AGENTS.md                 # project constitution / router (project-owned)
├── CHECKPOINTS.md            # final-state checklist (shared)
├── harness.config.json       # project adapter: checks, paths, gates
├── feature_list.json         # work queue (project-owned)
├── init.sh                   # executable gate (shared)
├── opencode.json             # default_agent: leader
├── .agents/
│   ├── specs.md              # SDD process (shared)
│   ├── architecture.md       # fill this in
│   ├── conventions.md        # fill this in
│   ├── style.md              # fill this in
│   ├── environment.md        # fill this in
│   ├── status.md             # fill this in
│   └── skills/README.md      # optional skills
├── .harness/                 # symlink (link mode) or local validator copy (vendor mode)
│   ├── bin/validate.py
│   └── schema/               # JSON schemas for the harness files
├── .opencode/
│   ├── agents/               # leader, spec-author, implementer, reviewer
│   └── commands/             # /next-feature, /close-session
├── progress/
│   ├── current.md            # live session log
│   └── history.md            # append-only log
└── specs/
    ├── _template/            # requirements, design, tasks
    └── <NNN>_<name>/         # one per SDD feature
```

## The loop

```text
pending
  │  [spec-author]
  ▼
spec_ready
  │  ⏸ HUMAN approves the spec
  ▼
in_progress
  │  [implementer → reviewer]
  ▼
⏸ USER reviews the uncommitted working tree
  │  OK
  ▼
atomic commits → done → bitácora
```

The leader stops at both gates. It never launches the implementer from
`pending` or `spec_ready`, and it never commits or pushes without explicit user
approval.

## Feature lifecycle

| State | Meaning |
| --- | --- |
| `pending` | No spec yet. The spec-author is the next actor. |
| `spec_ready` | Spec written. Waiting for human approval. Do not touch code. |
| `in_progress` | Spec approved. Implementer working. |
| `done` | Green checks, reviewer approved, user reviewed the working tree, commits made, session closed. |
| `blocked` | Stuck. The reason lives in `progress/current.md` or `progress/spec_<name>.md`. |

A feature is `sdd: true` when it needs the full spec. If the field is omitted,
`sdd.default` in `harness.config.json` applies (default `true`). Set
`sdd: false` for work that predates the harness or is genuinely trivial.

A feature entry looks like this:

```json
{
  "id": 4,
  "name": "user_login",
  "title": "User login",
  "description": "Email/password login with a session cookie.",
  "acceptance": [
    "valid credentials create a session",
    "invalid credentials return a generic error",
    "the session expires after the configured TTL"
  ],
  "initiative": "auth",
  "sdd": true,
  "status": "pending"
}
```

`initiative` is optional; use it when several features ship as a stack of
branches/PRs. `acceptance` is the input the spec-author must cover with
`R<n>` requirements.

## Configure verification

Edit `harness.config.json` in the target project:

```json
{
  "setup": ["npm ci"],
  "checks": [
    { "name": "lint", "command": "npm run lint", "required": true },
    { "name": "typecheck", "command": "npm run typecheck", "required": true },
    { "name": "tests", "command": "npm test -- --run", "required": true },
    { "name": "e2e (optional)", "command": "npm run test:e2e", "required": false }
  ],
  "agents": {
    "max_features_in_progress": 1,
    "protected_paths": ["src/**", "app/**"]
  }
}
```

`./init.sh` runs `setup`, validates the harness state, then runs every check.
`required: false` turns a failure into a warning. A target with an empty
`checks` array **fails the gate**: add at least one real check before closing a
feature. `harness doctor` still validates the structure without running checks.

## Daily commands

```bash
./init.sh                  # validate the harness + run project checks
./init.sh --strict         # warnings also fail

# harness source repository
python3 bin/validate.py .

# target repository
python3 .harness/bin/validate.py .
/path/to/harness/bin/harness doctor .

/path/to/harness/bin/harness init . --name my-project
/path/to/harness/bin/harness sync .
/path/to/harness/bin/harness doctor . --run-checks
```

Inside OpenCode, the default agent is `leader`. Use `/next-feature` to start
the next pending feature and `/close-session` to run the closing protocol.

## How linking works

In link mode the installer creates:

- `target/.harness` → the harness source directory;
- symlinks for the shared files (`CHECKPOINTS.md`, `init.sh`,
  `.agents/specs.md`, `.agents/skills/README.md`, `.opencode/agents/*`,
  `.opencode/commands/*`).

Project-owned files (`AGENTS.md`, `feature_list.json`, `harness.config.json`,
`progress/`, `specs/`, `.agents/architecture.md`, etc.) are real files copied
from `templates/`. Existing project files are kept by default; `--force`
overwrites them (back up first).

Link mode is convenient while iterating on the harness. Vendor mode is better
for CI or for repos that must be self-contained: `.harness/` contains the
validator and schemas, and the shared docs/agents are copied into the repo.

If the target already has `AGENTS.md`, `opencode.json` or `.agents/*.md`, merge
the matching template manually.

## Customize

- **Constitution** — edit `AGENTS.md` in the target project. Keep the hard rules;
  adapt the project sections, the documentation router and nested `AGENTS.md`
  files. If you change a shared process rule, change it in the harness repo and
  sync.
- **Project docs** — fill `.agents/architecture.md`, `conventions.md`,
  `style.md`, `environment.md` and `status.md` before the first feature.
  Optional `data-model.md` and `data-sources.md` can be copied with
  `--with data-model,data-sources`. For a large component, copy
  `templates/component-AGENTS.md` to `<component>/AGENTS.md` and route it from
  the root constitution.
- **Agents** — the four prompts live in `.opencode/agents/`. Add deny rules for
  your source tree to the leader frontmatter if you want a mechanical guard;
  the prompts already treat `agents.protected_paths` as read-only. The
  spec-author and reviewer are locked to the spec surface by default.
- **Checks** — put the real commands in `harness.config.json`; keep `init.sh`
  generic.

## Repository layout (harness source)

```text
.
├── AGENTS.md                 # constitution for this repo
├── CHECKPOINTS.md            # shared final-state checklist
├── README.md
├── feature_list.json         # this repo's queue
├── harness.config.json       # this repo's adapter (runs the self-test)
├── init.sh                   # generic executable gate
├── .agents/                  # expanded articles (specs, architecture, ...)
├── .opencode/                # shared agents and commands
├── bin/
│   ├── harness               # installer / linker / sync / doctor
│   ├── validate.py           # harness + check runner
│   └── selftest.py           # one runnable check for the harness itself
├── progress/                 # this repo's bitácora
├── schema/                   # JSON schemas
├── specs/_template/          # spec template copied into targets
└── templates/                # project-owned files rendered for targets
```

## Design principles

1. **One feature at a time.** No mixed changes from different features.
2. **Spec before code.** `sdd: true` means `specs/<NNN>_<name>/` is approved
   before the implementer starts.
3. **TDD where it applies.** Tests are tasks, not an afterthought.
4. **Results in files, not chat.** Subagents return one line with a path.
5. **The bitácora is written while working.** `progress/current.md` is not a
   post-hoc summary.
6. **Two human gates.** Spec approval and working-tree approval.
7. **Executable truth.** `./init.sh` is the gate; opinions do not close features.
8. **The harness is portable.** Project-specific facts live in `.agents/` and
   `harness.config.json`, never hard-coded in agent prompts.

## Requirements

- Python 3.10+ (stdlib only)
- Bash
- Git
- OpenCode (optional; the `AGENTS.md` constitution works with any agent runner,
  but the agent and command files are OpenCode-flavored)
- macOS or Linux for link mode (Windows users should use vendor mode)

## Origin

The structure is based on the harness used in the **1poller** repository:
`AGENTS.md` as the constitution/router, `feature_list.json` as the queue,
`specs/<NNN>_<name>/` with EARS requirements, `progress/current.md` +
`progress/history.md` as the bitácora, `CHECKPOINTS.md`, `init.sh`, and the
`leader` / `spec-author` / `implementer` / `reviewer` subagents.
