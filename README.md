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
- **Six agents** — `leader` (orchestrates), `spec-author` (writes the spec),
  `test-generator` (exclusively writes tests/assets and records RED),
  `implementer` (production to GREEN), `reviewer` (read-only verdict) and
  `github-handler` (the only git/gh mutator; returns only OK or KO).
- **GitHub's official gh-stack skill** — shipped project-level in
  `.agents/skills/gh-stack/` and synced to targets, so
  `github-handler` drives initiative stacks with the correct non-interactive
  commands.
- **A feature queue** — `feature_list.json`, one feature at a time, with the
  states `pending → spec_ready → in_progress → done` (or `blocked`).
- **An SDD package per feature** — `specs/<NNN>_<name>/{requirements,design,tasks,tests}.md`
  (`tests.md` is the test-generator's requirement/task → tests table).
  Requirements are strict EARS; every requirement maps to a test or an
  approved, documented verification.
- **A bitácora** — `progress/current.md` while working, `progress/history.md`
  append-only after closing. Per-feature `progress/*_<name>.md` artifacts are
  deleted when the feature reaches `done`.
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

This repository is the harness source. It runs with `feature_queue: false`: it
ships the queue/spec/bitácora workflow to targets instead of using it here. Run:

```bash
./init.sh
```

## What gets installed

```text
target-repo/
├── AGENTS.md                 # project constitution / router (project-owned)
├── CHECKPOINTS.md            # final-state checklist (shared)
├── CHECKPOINTS-project.md    # project additions to the checklist
├── harness.config.json       # project adapter: checks, paths, gates
├── feature_list.json         # work queue (project-owned)
├── init.sh                   # executable gate (shared)
├── opencode.json             # default_agent: leader; git/gh mutation guard
├── .agents/
│   ├── specs.md              # SDD process (shared)
│   ├── specs-project.md      # project additions to the SDD process
│   ├── architecture.md       # fill this in
│   ├── conventions.md        # fill this in
│   ├── style.md              # fill this in
│   ├── environment.md        # fill this in
│   ├── status.md             # fill this in
│   └── skills/
│       ├── README.md         # optional skills
│       └── gh-stack/         # official GitHub gh-stack skill (shared)
├── .harness/                 # symlink (link mode) or local validator copy (vendor mode)
│   ├── bin/validate.py
│   └── schema/               # JSON schemas for the harness files
├── .opencode/
│   ├── agents/               # leader, spec-author, test-generator, implementer, reviewer, github-handler
│   └── commands/             # /next-feature, /close-session
├── progress/
│   ├── current.md            # live session log
│   └── history.md            # append-only log
└── specs/
    ├── _template/            # requirements, design, tasks, tests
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
  │  [leader → test-generator → leader → implementer → reviewer]
  ▼
⏸ USER reviews the uncommitted working tree
  │  OK
  ▼
github-handler: atomic commits → done → bitácora (progress/ artifacts removed)
```

The leader stops at both gates. It never launches the implementer from
`pending` or `spec_ready`, and it never mutates git or GitHub state itself.
Only `github-handler` may commit, push or open PRs, and only after explicit user
approval; the leader passes the complete approved context and accepts exactly
`OK` or `KO: <reason>`.

After approved scope, test-generator writes tests and meaningful RED, plus
`specs/<NNN>_<name>/tests.md` (requirement/task → tests) for SDD work, then
returns exactly `THIS IS THE TESTS -> progress/tests_<name>.md`. Leader reads
and forwards the entire unchanged persistent contract plus that marker, not a
summary. It lists exact paths/names/commands, requirements (or direct acceptance),
coverage, expected/actual RED and ownership inventory/file SHA-256 baselines.
Implementer reads it fully, reproduces RED, changes minimum production to GREEN
and verifies tests/handoff unchanged against that baseline, not HEAD. Only
generator edits tests, fixtures, snapshots, test assets, assertions, expected
outputs or the handoff, including corrections. Missing tests/new coverage or
reviewer test rejection stop implementation and return through leader to
generator; resume only with refreshed RED and full contract. `REQUIREMENTS_MISSING`
and `GATE_OPEN` escalations reach the leader, which clarifies or waits; nobody
invents requirements or bypasses gates. Production defects
return to implementer. Docs-only work may declare explicitly approved N/A, never
invent RED. See [test handoff](.agents/specs.md#test-generation-and-handoff).

## Git and GitHub operations

Only `github-handler` may change git or GitHub state. The leader never launches
it without prior explicit user permission for the requested operation,
including branch preparation. It inspects read-only, passes one complete
context block (operation order, worktree, branch/remote/base, files, commit
message, PR fields and the approval evidence), and accepts exactly `OK` or
`KO: <reason>`. The subagent runs on `opencode-go/deepseek-v4.1-flash#low`,
never edits files or runs tests, and never merges, force-pushes or rewrites
history without explicit authorization.

Global rules in `opencode.json` deny mutating `git`/`gh` commands to every other
agent while keeping read-only inspection (`git status`, `git diff`,
`gh pr view`) available. Shell is not a sandbox; the handler prompt is the
second gate. Never route around a `KO`.

## Feature lifecycle

| State | Meaning |
| --- | --- |
| `pending` | No spec yet. The spec-author is the next actor. |
| `spec_ready` | Spec written. Waiting for human approval. Do not touch code. |
| `in_progress` | Scope approved. Generator/implementer cycle active. |
| `done` | Green checks, reviewer approved, user reviewed the working tree, commits made, session closed and per-feature `progress/` artifacts deleted. |
| `blocked` | Stuck. The reason lives in `progress/current.md` or `progress/spec_<name>.md`. |

A feature is `sdd: true` when it needs the full spec. If the field is omitted,
`sdd.default` in `harness.config.json` applies (default `true`). Set
`sdd: false` for work that predates the harness or is genuinely trivial. This
source repository explicitly permits direct implementation (`sdd.default: false`)
from approved acceptance, without source specs; the same test handoff/review
rules apply. Target default remains `true`.

Target projects keep `feature_queue: true` (the default). Set it to `false` only
for a repository that ships process assets but does not run a queue, like this
source repo; the validator then skips the queue and bitácora files.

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
  "sdd": true,
  "status": "pending"
}
```

`initiative` is the optional epic identity: the same value groups features,
ordered strictly by ascending feature `id` (not array order). No extra epic
registry/schema is needed. `acceptance` describes observable behavior, never layer completion
such as "migration created" or "endpoint added"; it is the input the spec-author
must cover with `R<n>` requirements.

### Optional epics: sequential feature PRs

Generate specs AND implement tasks/features strictly sequentially, never in
parallel or ahead of the predecessor's review/user gates and authorized commits.
A blocked predecessor blocks its successors. Do not require its PR to merge:
unmerged parents form a linear stack, one branch/PR per feature, no aggregate epic PR.

Before writing feature files, fetch the selected remote and safely update the
local base with `git merge --ff-only <remote>/<base>`. Prefer `development` if
local or remote; otherwise `main`/`master` (the remote default resolves both).
Stop on dirty work, divergence or ambiguity; never reset, auto-stash or discard
work. The first `feature/<name>` starts from that updated base. An epic becomes
one linear `gh stack`: `github-handler` runs
`gh stack init feature/<name> --base <base>` for its first feature and
`gh stack add feature/<name>` for successors. Successors
start from the safely refreshed previous branch while unmerged, preserving local
reviewed commits; after merge, use the updated base. Check actual PR state, not
ancestry alone: squash/rebase merges do not preserve the original ancestry.

After expressly authorized pushes, `github-handler` creates the PRs: the bottom
PR targets the base and later PRs target the previous unmerged feature branch.
For an epic it runs `gh stack submit --auto --open --remote <remote>` and then
applies the conventional title/body supplied by the leader to every new PR;
standalone work uses `gh pr create --base <parent-or-base> --head feature/<name>`.
Each body identifies the epic, ordered feature chain/PR links, spec when
applicable and verification context.
When a parent merges, verify/reconcile the successor's remote PR base (retarget
when needed) and inspect the diff before proceeding. Never silently rewrite
published work. Commit/push approval remains required; no merge permission is
implied. `gh stack sync`/`rebase` rewrite published branches and run only with
explicit authorization for that exact action; conflicts and divergence stop the
handler instead of being auto-resolved. Stacked PRs must be enabled on the
repository; the harness ships the official skill in `.agents/skills/gh-stack/`.

Canonical safety, sequencing and evidence rules:
[epics and stacked PRs](.agents/specs.md#epics-and-stacked-prs).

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
  `.agents/specs.md`, `.agents/skills/README.md`, `.agents/skills/gh-stack/*`,
  `.opencode/agents/*`, `.opencode/commands/*`).

`CHECKPOINTS.md` and `.agents/specs.md` are inherited and read-only: project
additions go in their `-project.md` siblings, which the installer creates once
and sync never overwrites. In vendor mode `.harness/VENDOR` records the SHA-256
of every inherited file, so the validator rejects local edits and tells you to
move the content to the sibling.

Project-owned files (`AGENTS.md`, `feature_list.json`, `harness.config.json`,
`progress/`, `specs/`, `.agents/architecture.md`, etc.) are real files copied
from `templates/`. Existing project files are kept by default; `--force`
overwrites them (back up first).

Link mode is convenient while iterating on the harness. Vendor mode is better
for CI or for repos that must be self-contained: `.harness/` contains the
validator and schemas, and the shared docs/agents are copied into the repo.

If the target already has `AGENTS.md`, `opencode.json` or `.agents/*.md`, merge
the matching template manually.

For the epic workflow update, run `/path/to/harness/bin/harness sync <target>`
in either link or vendor mode to refresh shared process docs, prompts, commands
and checkpoints. Sync does **not** overwrite project-owned files: manually merge
the epic pointer from `templates/project-AGENTS.md` into target `AGENTS.md` and
the branch/PR rules from `templates/agents/{conventions,style}.md` into the
corresponding target `.agents/` docs, replacing conflicting old `main`-only rules.
Then run the target's `./init.sh`. New installs receive these templates directly;
existing feature queues/initiative values and target SDD default `true` are unchanged.

For the test-generator update, `harness sync <target>` installs/syncs the new
shared `.opencode/agents/test-generator.md` in link and vendor modes and refreshes
validator, prompts, process and checkpoints. It does NOT overwrite project-owned
`AGENTS.md`, conventions or existing `specs/_template/tasks.md`: manually merge
the matching constitution, testing ownership and task-allocation templates.
New installs receive them directly; no config/schema migration or SDD default
change is needed. Then run the target's `./init.sh`.

For the github-handler update, `harness sync <target>` installs/syncs the new
shared `.opencode/agents/github-handler.md` and refreshes the shared process
docs and checkpoints. `opencode.json`, `AGENTS.md` and
`.agents/{conventions,style}.md` are project-owned: manually merge the global
git/gh deny/read-only rules and the git-ownership rule. Without that merge
other agents keep their previous permissions even though the handler exists.
Then run the target's `./init.sh`.

For the gh-stack update (`1.2.0`), `harness sync <target>` installs the shared
`.agents/skills/gh-stack/` skill and refreshes the handler, leader, process
docs and checkpoints. `opencode.json` is project-owned: manually merge the
read-only `gh stack view --json` and `gh extension list` allows from
`templates/opencode.json`. Merge the stack rules into project-owned `AGENTS.md`
and `.agents/{conventions,style}.md` as well. Each machine that prepares epics
needs `gh extension install github/gh-stack`, and stacked PRs must be enabled
on the repository; standalone work is unchanged.

For the inherited-docs update (`1.1.0`), `harness sync <target>` creates the
missing `CHECKPOINTS-project.md` and `.agents/specs-project.md` siblings, records
inherited-file hashes in `.harness/VENDOR` (vendor mode) and refreshes the
validator. Legacy copy installs without that marker are detected and upgraded by
sync. Move any local edits to inherited docs into the siblings, then run
`./init.sh`; otherwise it fails with `inherited harness file was modified`.
Link mode is read-only by construction (symlinks).

Agent frontmatter allow/deny rules cover conventional test locations only
(`tests/`, `test/`, colocated `*.test.*`/`*.spec.*`/`test_*.py`, fixtures,
snapshots, test-assets and this harness's `bin/selftest.py`). During installation,
manually tailor generator allow rules and implementer deny rules for custom test
paths, preserving the final `.harness/**` deny. These edit rules are NOT complete
mechanical protection: shell is NOT sandboxed and ownership applies through all
tools. Shared prompts are refreshed by sync; retain/reapply project-specific
frontmatter tailoring explicitly (a linked edit changes shared source, so keep
project-local tailored copies/configuration rather than editing through links).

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
- **Agents** — the six prompts live in `.opencode/agents/`. Add deny rules for
  your source tree to the leader frontmatter if you want a mechanical guard;
  the prompts already treat `agents.protected_paths` as read-only. The
  spec-author is locked to spec/state artifacts, reviewer to its verdict,
  test-generator to conventional tests/assets plus its handoff, and
  github-handler to git/gh with no file edits. Tailor test frontmatter as
  described above; implementer never edits tests at any location.
- **Checks** — put the real commands in `harness.config.json`; keep `init.sh`
  generic.

## Repository layout (harness source)

```text
.
├── AGENTS.md                 # constitution for this repo
├── CHECKPOINTS.md            # shared final-state checklist
├── README.md
├── harness.config.json       # this repo's adapter (runs the self-test)
├── init.sh                   # generic executable gate
├── .agents/                  # articles, topic docs and the gh-stack skill
├── .opencode/                # shared agents and commands
├── bin/
│   ├── harness               # thin CLI entry (installer / linker / sync / doctor)
│   ├── harness_lib/          # CLI modules: constants, file ops, install, commands
│   ├── validate.py           # harness + check runner
│   └── selftest.py           # one runnable check for the harness itself
├── schema/                   # JSON schemas
├── specs/_template/          # spec template copied into targets
└── templates/                # project-owned files rendered for targets
```

## Design principles

1. **One feature at a time.** No mixed changes from different features.
2. **Spec before code.** `sdd: true` means `specs/<NNN>_<name>/` is approved
   before the implementer starts.
3. **Separate test ownership.** Generator RED, leader full handoff, implementer
   minimum GREEN; tests are tasks, not an afterthought.
4. **Results in files, not chat.** Subagents return one line with a path;
   `github-handler` returns only `OK` or `KO: <reason>` and the leader verifies
   the repository state.
5. **The bitácora is written while working.** `progress/current.md` is not a
   post-hoc summary.
6. **Two human gates.** Spec approval and working-tree approval.
7. **Executable truth.** `./init.sh` is the gate; opinions do not close features.
8. **The harness is portable.** Project-specific facts live in `.agents/` and
   `harness.config.json`, never hard-coded in agent prompts.
9. **Vertical slices by default.** A feature should be one thin, demoable
   end-to-end increment; a layer-by-layer plan is split when it can be. Work
   that cannot be divided ships as one feature with the reason in its spec.

## Requirements

- Python 3.10+ (stdlib only)
- Bash
- Git
- GitHub CLI (`gh`) for PR operations
- `gh-stack` extension for initiative stacks:
  `gh extension install github/gh-stack`
- OpenCode (optional; the `AGENTS.md` constitution works with any agent runner,
  but the agent and command files are OpenCode-flavored)
- macOS or Linux for link mode (Windows users should use vendor mode)

## Origin

The structure is based on the harness used in the **1poller** repository:
`AGENTS.md` as the constitution/router, `feature_list.json` as the queue,
`specs/<NNN>_<name>/` with EARS requirements, `progress/current.md` +
`progress/history.md` as the bitácora, `CHECKPOINTS.md`, `init.sh`, and the
original `leader` / `spec-author` / `implementer` / `reviewer` roles, now extended
with exclusive `test-generator` ownership.
