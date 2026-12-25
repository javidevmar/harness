# Architecture

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

This article describes the harness source repository. Target projects get a
rendered version of this file in their own `.agents/architecture.md`; fill that
one with their system context, not with the harness internals.

## What this is

A portable, multi-runner SDD harness. It has two runtimes:

1. **Harness source** — this repository. It owns the shared process, skills,
   runner adapters, validator, installer and templates.
2. **Target project** — any repository that installs the harness in `link` or
   `vendor` mode with one or more runners. It owns its `feature_list.json`,
   `specs/`, `progress/`, project docs and `harness.config.json`.

The harness does not run application code. It provides process, skills, a
mechanical CLI and a verification gate; the target project supplies the actual
setup, lint, test and build commands.

## Components

| Component | Responsibility |
| --- | --- |
| `AGENTS.md` | Constitution and documentation router. |
| `.agents/specs.md` | SDD process map: structure, states, effort lanes, gates, traceability. |
| `.agents/skills/` | One source of truth per procedure: `sdd-spec`, `tdd-handoff`, `epic-workflow`, `session-close`, `review-checklist`, `harness-sync`, `gh-stack`, and `harness-orchestrator` for native runners. |
| `global-skills/` | User-global machine-level skills (`harness-init`); symlinked into `~/.agents/skills/` and always excluded from target installations. |
| `.agents/{architecture,conventions,style,environment,status}.md` | Topic docs; harness maintenance facts or project facts. |
| `adapters/opencode/` | Five lean OpenCode agents, two commands and `opencode.json`; installed only with the `opencode` runner. |
| `feature_list.json` (target) | Work queue with state, `effort` and optional `initiative`. |
| `specs/<NNN>_<name>/` (target) | Requirements, design (with `## Slice` and `## Dependencies`), tasks and the `tests.md` table. |
| `progress/` (target) | Live bitácora, append-only history, per-feature test contract/impl/review artifacts and `active/<name>.md`; transient files are deleted at `done`. |
| `harness.config.json` | Project adapter: `harness_version: 2`, `runners`, paths, setup, checks, gates, protected paths, role tiers. |
| `init.sh` | Thin executable gate; delegates to `bin/validate.py --run-checks`. |
| `bin/harness` | Installer/linker/sync/doctor plus `test-lock` and deterministic `git` operations. |
| `bin/harness_lib/` | Stdlib-only modules: constants, files, install, test-lock, git ops, CLI. |
| `bin/validate.py` | Structural validation, lock verification, `## Slice`, `## Dependencies`, `tests.md` coverage, optional protected-path check, check runner. |
| `bin/selftest.py` | Behavioral end-to-end check: install, sync, test-lock, git CLI, invariants, runners, effort lanes. |
| `docs/` (`docs/scripts/`) | Source-only CLI end-to-end guide and per-script reference; always excluded from target installations. |
| `*-project.md` (target) | Project-owned additions to inherited docs (`.agents/specs-project.md`, `.agents/checkpoints-project.md`); created once, never overwritten. |
| `templates/` | Project-owned files rendered into targets. |
| `schema/` | JSON schemas for `feature_list.json` and `harness.config.json`. |

## Data flow

### Target installation

```text
harness repo
  ├── shared core ─────────────────┐
  │   init.sh                      │
  │   specs.md + process skills    │
  │   validator / schemas          │
  ├── runner assets ───────────────┤
  │   t3-code/antigravity skill    │
  │   opencode agents + config     │
  └── project templates ───────────┤
                                   ▼
                          bin/harness init
                         (interactive runners
                          or --runners list)
                                   │
               ┌───────────────────┴───────────────────┐
               ▼                                       ▼
         link mode                               vendor mode
   .harness → harness repo              copies shared + runner assets
   symlinks for shared files            .harness/bin/validate.py + schema/
   project files rendered               project files rendered (no CLI copy)
   `-project.md` siblings               `.harness/VENDOR` hashes
```

### Feature lifecycle

```text
feature_list.json
      │
      ▼
specs/<NNN>_<name>/ ──approved──▶ generator RED + test-lock
      │                                  │
      │                                  ▼
      │                    leader verifies lock, forwards by reference
      │                                  │
      │                                  ▼
      │                          implementer GREEN
      │                                  │
      └──────────────┬───────────────────┘
                     ▼
                 ./init.sh
                     │
                     ▼
          progress/impl_<name>.md
          progress/review_<name>.md
                     │
                     ▼
          harness git commit --approved
                     │
                     ▼
          progress/history.md + done
          (transient progress artifacts + lock deleted)
```

## Repository map

```text
.
├── AGENTS.md
├── README.md
├── harness.config.json
├── init.sh
├── .agents/                  # process + topic docs + skills
├── adapters/
│   └── opencode/             # agents, commands, opencode.json
├── bin/
│   ├── harness                 # thin CLI entry
│   ├── harness_lib/            # install/sync/doctor, test-lock, git
│   ├── selftest.py
│   └── validate.py
├── docs/                       # source-only CLI docs (excluded from targets)
│   ├── README.md               # end-to-end CLI lifecycle and module map
│   └── scripts/                # per-script docs for bin/ and bin/harness_lib/
├── global-skills/              # user-global skills (e.g. harness-init; excluded from targets)
├── schema/
├── specs/
│   └── _template/
└── templates/
    ├── AGENTS.md
    ├── feature_list.json
    ├── harness.config.json
    ├── agents/
    ├── optional/
    └── progress/
```

## Boundaries and invariants

- **Shared vs project-owned.** Shared assets are the process, skills, adapters,
  CLI, validator and `init.sh`. Project-owned assets are
  `AGENTS.md`, `feature_list.json`, `harness.config.json`, `.agents/*` topic
  docs, `specs/` and `progress/`. In link mode, shared assets are symlinks; in
  vendor mode, copies. Never silently overwrite project-owned files. The source
  repo runs `feature_queue: false`: it keeps no queue or bitácora files and
  validates them only for targets.
- **Runners are adapters, not the core.** The core harness has no OpenCode
  files at its root. Runner files are selected by `harness.config.json`
  `runners`; install and sync add exactly those files. A target never edits
  inherited adapter files.
- **The config is the only adapter.** Language, framework and model specifics
  belong in `harness.config.json` (`checks`, `agents.roles`), not in generic
  scripts or docs.
- **The constitution is executable where possible.** Structural rules are
  enforced by `bin/validate.py`: required files, config/runners, queue state,
  `## Slice`, `## Dependencies`, `tests.md` coverage, test-lock hashes and
  protected paths. Judgement
  rules are enforced by the reviewer through
  [review-checklist](skills/review-checklist/SKILL.md) and the project's
  `.agents/checkpoints-project.md`.
- **No application assumptions.** The harness must work for a Python service, a
  Next.js app, a Rust CLI or a docs repository.
- **No network in the self-test.** Harness validation runs offline.
- **Exclusive test ownership.** Only test-generator edits tests/assets and the
  contract, and only it creates the lock. The implementer changes production
  only. Edit rules are not a shell sandbox; see
  [tdd-handoff](skills/tdd-handoff/SKILL.md).
- **Deterministic mutations.** Only `harness git ... --approved` changes git or
  GitHub state. It validates messages/titles and fails closed; there is no LLM
  git agent and no merge implication.
- **Fail closed.** A missing spec, invalid status, failed lock, modified
  protected path or red required check exits non-zero.
- **Safe parallelism.** Read-only work may run in parallel; independent
  features (no shared UI primitives or BFF/domain contracts) only in isolated
  worktrees with a concurrency limit and `progress/active/<name>.md`. Same-epic
  work is sequential.

## External dependencies

- Python 3.10+ standard library.
- Bash.
- Git.
- GitHub CLI (`gh`) for PR operations.
- `gh-stack` extension for initiative stacks (`gh extension install
  github/gh-stack`); standalone work does not require it.
- A supported runner (`t3-code`, `antigravity`, `opencode`) is optional; the
  constitution works with any agent that reads `AGENTS.md`.

## Decisions

- **Single validator script.** `bin/validate.py` does structural validation and
  optionally runs setup/checks. `init.sh` stays a thin, portable wrapper.
- **Symlink by default.** It keeps one source of truth while iterating on the
  harness. Vendor mode exists for CI and self-contained repos.
- **Templates are project-owned.** Target repos must be able to edit their
  constitution, architecture, conventions and checks without forking the
  harness.
- **Runner adapters over prompts.** Runtime integrations live under
  `adapters/`, selected by config, so the core stays runner-neutral and a
  project can switch runners without carrying stale files.
- **Deterministic git CLI over an agent.** Conventional-format validation and
  the approval gate are mechanical and testable; no model judgment sits between
  the user and a mutation.
- **Locked test handoff.** SHA-256 baselines make "tests unchanged" objective
  and let the leader forward by reference instead of copying a long contract.
- **Progressive disclosure.** Long procedures live in skills; `specs.md` routes
  instead of duplicating them.
- **JSON schemas are documentation + editor support.** The validator does not
  depend on a JSON Schema library; it checks the hard rules directly.
