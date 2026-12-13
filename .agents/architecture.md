# Architecture

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

This article describes the harness source repository. Target projects get a
rendered version of this file in their own `.agents/architecture.md`; fill that
one with their system context, not with the harness internals.

## What this is

A portable SDD harness. It has two runtimes:

1. **Harness source** — this repository. It owns the shared process, agents,
   commands, validator, installer and templates.
2. **Target project** — any repository that installs the harness in `link` or
   `vendor` mode. It owns its `feature_list.json`, `specs/`, `progress/`,
   project docs and `harness.config.json`.

The harness does not run application code. It provides process, prompts and a
verification gate; the target project supplies the actual setup, lint, test and
build commands.

## Components

| Component | Responsibility |
| --- | --- |
| `AGENTS.md` | Constitution and documentation router. |
| `.agents/specs.md` | SDD process: states, EARS, gates, traceability. |
| `.agents/architecture.md`, `conventions.md`, `style.md`, `environment.md`, `status.md` | Topic docs; project facts or harness maintenance facts. |
| `.opencode/agents/*.md` | Six agents: leader, spec-author, test-generator, implementer, reviewer, github-handler. |
| `.opencode/commands/*.md` | Session entry points. |
| `.agents/skills/gh-stack/` | Official GitHub `gh-stack` skill (shared asset, synced to targets). |
| `feature_list.json` (target) | Work queue and feature metadata. |
| `specs/<NNN>_<name>/` (target) | Requirements, design, tasks and the tests table for one feature. |
| `progress/` (target) | Live bitácora + append-only history + per-feature test-contract/impl/review artifacts, deleted when the feature is `done`. |
| `harness.config.json` | Project adapter: paths, setup, checks, gates, protected paths. |
| `init.sh` | Thin executable gate; delegates to `bin/validate.py --run-checks`. |
| `bin/validate.py` | Structural validation + configured setup/check runner. |
| `bin/harness` | Installer/linker/sync/doctor for target repositories. |
| `bin/selftest.py` | End-to-end check of the installer and validator. |
| `*-project.md` (target) | Project-owned additions to inherited docs (`.agents/specs-project.md`, `CHECKPOINTS-project.md`); created once, never overwritten. |
| `templates/` | Project-owned files rendered into targets. |
| `schema/` | JSON schemas for `feature_list.json` and `harness.config.json`. |

## Data flow

### Target installation

```text
harness repo
  ├── shared assets ──────────────┐
  │   AGENTS.md template          │
  │   agents / commands / skills  │
  │   process docs                │
  │   validator / schemas         │
  └── project templates ─────────┤
                                  ▼
                         bin/harness init
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
        link mode                               vendor mode
   .harness → harness repo              copies shared assets
   symlinks for shared files            + .harness/bin/validate.py
   project files rendered               project files rendered
   `-project.md` siblings               `.harness/VENDOR` hashes
                                        inherited files
```

### Feature lifecycle

```text
feature_list.json
      │
      ▼
specs/<NNN>_<name>/  ──approved──▶  generator RED → leader handoff → implementation GREEN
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
          github-handler: commit/push/PR
                     │
                     ▼
          progress/history.md + done
          (per-feature progress artifacts deleted)
```

## Repository map

```text
.
├── AGENTS.md
├── CHECKPOINTS.md
├── README.md
├── harness.config.json
├── init.sh
├── .agents/                  # process + topic docs
├── .opencode/
│   ├── agents/
│   └── commands/
├── bin/
│   ├── harness                 # thin CLI entry
│   ├── harness_lib/            # installer/sync/doctor modules
│   ├── selftest.py
│   └── validate.py
├── schema/
├── specs/
│   └── _template/
└── templates/
    ├── AGENTS.md
    ├── feature_list.json
    ├── harness.config.json
    ├── opencode.json
    ├── agents/
    ├── optional/
    └── progress/
```

## Boundaries and invariants

- **Shared vs project-owned.** Shared assets are the process, agents, commands,
  validator, `CHECKPOINTS.md` and `init.sh`. Project-owned assets are
  `AGENTS.md`, `feature_list.json`, `harness.config.json`, `.agents/*` topic
  docs, `specs/` and `progress/`. In link mode, shared assets are symlinks; in
  vendor mode, they are copies. Never silently overwrite project-owned files.
  The source repo runs `feature_queue: false`: it keeps none of the queue or
  bitácora files, and validates them only for targets.
- **The config is the only adapter.** Language and framework specifics belong in
  `harness.config.json` checks, not in generic scripts or agent prompts.
- **The constitution is executable where possible.** Structural rules are
  enforced by `bin/validate.py`; judgement rules are enforced by the reviewer
  and `CHECKPOINTS.md`.
- **No application assumptions.** The harness must work for a Python service, a
  Next.js app, a Rust CLI or a docs repository.
- **No network in the self-test.** The harness validation must run offline.
- **Exclusive test ownership.** Only test-generator edits tests/assets/handoff;
  implementer changes production only. Conventional edit rules are not a shell
  sandbox; see [test handoff](specs.md#test-generation-and-handoff).
- **Exclusive git/gh mutation.** Only `github-handler` changes branches, commits,
  pushes or PRs; every other agent is limited to read-only inspection. The
  leader supplies the approved context and accepts only `OK` or `KO: <reason>`.
  Shell is not sandboxed; the global `opencode.json` deny rules are a guardrail.
- **Fail closed.** A missing spec, an invalid status or a red required check
  exits non-zero.

## External dependencies

- Python 3.10+ standard library.
- Bash.
- Git.
- GitHub CLI (`gh`) for PR operations.
- `gh-stack` extension for initiative stacks (`gh extension install
  github/gh-stack`); standalone work does not require it.
- OpenCode for the agent/command integration (optional for the constitution).

## Decisions

- **Single validator script.** `bin/validate.py` does structural validation and
  optionally runs setup/checks. `init.sh` stays a thin, portable wrapper.
- **Symlink by default.** It keeps one source of truth while iterating on the
  harness. Vendor mode exists for CI and self-contained repos.
- **Templates are project-owned.** Target repos must be able to edit their
  constitution, architecture, conventions and checks without forking the
  harness.
- **JSON schemas are documentation + editor support.** The validator does not
  depend on a JSON Schema library; it checks the hard rules directly.
