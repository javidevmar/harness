# Conventions

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Code style
is in [`style.md`](style.md).

These are the conventions of the harness source repository. Target projects get
a rendered version in `.agents/conventions.md`; fill that one with project
facts.

## Language

- Code identifiers, filenames, JSON keys and commit messages: English.
- Documentation: English by default. A target project may set
  `"language": "es"` (or another language) in `harness.config.json` and
  translate its project-owned docs, but shared harness assets stay English.
- Code comments and docstrings: English, concise.

## Naming

- Feature `name`: `snake_case`, unique, stable. It is part of the spec folder
  name (`<NNN>_<name>`), the branch (`feature/<name>`) and every per-feature
  artifact.
- Spec folder: three-digit zero-padded id + underscore + feature name
  (`006_polls_fetch`).
- Inherited harness docs are read-only in targets; project additions use the
  sibling `<doc>-project.md` in the same directory (`.agents/specs-project.md`,
  `.agents/checkpoints-project.md`).
- Target progress artifacts: `progress/impl_<name>.md`,
  `progress/review_<name>.md`, `progress/spec_<name>.md`,
  `progress/tests_<name>.md`, `progress/tests_<name>.lock.json` and
  `progress/active/<name>.md` for parallel work. The leader deletes the whole
  transient set when the feature reaches `done`; `specs/<NNN>_<name>/` and
  `progress/history.md` remain.
- Skills: directory `<skill-name>/SKILL.md`, frontmatter `name` matching the
  directory and a one-line `description` that says when to load it.
- Runner adapters: `adapters/<runner>/` in the harness source; installed files
  keep their runtime-native paths (`.opencode/agents/`, `opencode.json`).
- Python: modules and functions `snake_case`, classes `PascalCase`, constants
  `UPPER_SNAKE_CASE`.
- Shell: functions `snake_case`; environment variables `UPPER_SNAKE_CASE`.
- JSON: `camelCase` only where an external schema requires it; otherwise
  `snake_case` for harness-owned keys.

## Dependencies

- The harness itself has **zero third-party runtime dependencies**: Python
  standard library and bash only.
- Do not add a dependency to the harness to solve a problem a few lines of
  stdlib can solve.
- Before implementing any feature, analyze whether a new dependency is better
  than standard library/existing code, and whether adding, replacing or removing
  a new or existing dependency would improve the project. SDD features record
  the analysis in `design.md` `## Dependencies`; `quick` / `sdd: false` features
  record it in `progress/current.md` (or `progress/active/<name>.md`) before
  implementation.
- In a target project, no dependency is added, replaced or removed without
  explicit user consent. Propose it first: what problem it solves, why the
  standard library or an existing dependency is not enough, alternatives, and
  maintenance/security cost.
- Install or remove dependencies with the project's own package manager, never
  by hand.

## Errors and logging

- The harness fails closed: an invalid state, an unapproved mutation or a red
  required check exits non-zero.
- `harness git` prints exactly `OK` or `KO: <reason>`; callers stop on `KO` and
  never route around it.
- Validation messages use `[OK]`, `[WARN]` and `[FAIL]` prefixes and name the
  exact file or command.
- Do not swallow exceptions. If a command cannot run, report why and exit
  non-zero.
- Never log secrets, tokens, credentials or private keys.
- Target projects define their own logging convention in
  `.agents/conventions.md`; the harness does not impose one.

## Security

- Treat `harness.config.json` as trusted project configuration; do not execute
  config from untrusted sources.
- Do not print environment variable values or `.env` contents.
- Do not commit secrets, local databases, build outputs or agent caches.
- The validator must not write outside the target repository.
- `agents.protected_paths` are read-only; `validate.py
  --check-protected-paths` is the mechanical guard.

## Testing

- Only `test-generator` creates, edits or deletes tests, fixtures, snapshots,
  test assets, assertions, expected outputs, `specs/<NNN>_<name>/tests.md`,
  `progress/tests_<name>.md` and `progress/tests_<name>.lock.json`. Implementer
  reads and runs them only. Corrections and new coverage return through the
  leader to the generator before resume; see
  [tdd-handoff](skills/tdd-handoff/SKILL.md). The leader's closing cleanup
  deletes the transient set at `done`.
- The generator locks the handoff with
  `harness test-lock create <name> --files <paths...> [--deleted <paths...>]`;
  `./init.sh` recomputes the SHA-256 baselines for every `in_progress` feature
  and fails on any drift. Never regenerate a lock to hide a test edit.
- Tailor generator allow/implementer deny frontmatter for custom test paths.
  Conventional paths are not complete protection; shell is NOT sandboxed.
- The harness has one runnable self-check: `python3 bin/selftest.py`. It runs
  offline and asserts behavior: install, sync, test-lock, git CLI, invariants,
  runners and effort lanes. It never asserts prose substrings.
- Non-trivial validator, installer, test-lock or git logic gets an assertion in
  the self-test.
- Target projects define their own test strategy in `.agents/conventions.md`
  and expose the command in `harness.config.json` `checks`.
- No unexplained skipped tests. If a test cannot run in an environment, make the
  reason explicit in the output.

## Data and schema (optional)

- If the project persists data, add `.agents/data-model.md` and document every
  source of truth that must stay in sync (for example ERD ↔ models ↔
  migrations).
- Never hand-write DDL or edit an already-applied migration unless the project's
  own convention explicitly allows it.

## Documentation

- Every change that alters behavior, the CLI, the data model, the harness layout,
  a skill or the verification commands updates the affected docs **in the same
  change**.
- Whenever any script under `bin/` or `bin/harness_lib/` is added, modified or
  removed, update `docs/README.md` and the matching per-script doc in
  `docs/scripts/` **in the same change**. `docs/` is source-repository-only and
  is always excluded from target installations.
- Each procedure has one source of truth: the owning skill. Route to it; do not
  copy its steps into the constitution or another article.
- Do not leave a rule only in a chat message. If it matters, it lives in the
  constitution, a skill or a spec.
- In target projects, `progress/current.md` and `progress/active/<name>.md` are
  written while working, not reconstructed at the end.

## Git

- Only `harness git <prepare|commit|push|pr|sync-stack|sync-main> ... --approved`
  executes state-changing git/gh work. Everyone else inspects read-only; the
  leader runs the CLI only with prior explicit user permission for that exact
  operation.
- `prepare`/`commit`/`push`/`pr`/`sync-stack`/`sync-main` are separate
  approvals. A commit approval never authorizes a push, and no approval implies
  a merge.
- Commit messages and PR titles are conventional, imperative, English:
  `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `perf:`, `ci:`,
  `build:`, `style:`. The CLI validates them mechanically and rejects anything
  else.
- Atomic commits: one purpose each; `commit --files` stages only the listed
  paths.
- Commit only with explicit user approval. The working tree is the review
  artifact; the commit is the final step.
- Never push without explicit user approval.
- Branch per feature: `feature/<name>`. `prepare` prefers updated `development`,
  otherwise `main`/`master`, and fails closed on dirty/divergent/ambiguous
  state. Optional `initiative` epics use ascending feature ids and one linear
  `gh stack`; follow [epic-workflow](skills/epic-workflow/SKILL.md).
- Isolated worktrees: all project worktrees live under
  `~/.agents/worktrees/<repo>/<name>` (never in sibling folders next to the
  project), and every worktree is removed and pruned immediately after its run
  finishes (`git worktree list` must stay free of orphans).

## Runners and adapters

- The core harness stays runner-neutral. Runtime-specific files live under
  `adapters/<runner>/` and are installed only when selected in `runners`.
- Never edit a target's installed adapter files; change the adapter in the
  harness source and sync.
- Five roles only: `leader`, `spec-author`, `test-generator`, `implementer`,
  `reviewer`. There is no git-handler agent.
- Native runners use the orchestrator skill and `agents.roles.<role>.tier`
  (`reasoning`, `coding`, `fast`); project-specific skills do not fork inherited
  procedures.

## Harness maintenance

- Shared assets are changed in this repository, never in a linked target's
  `.harness/`.
- When a shared rule changes, update both the live file (for this repo) and the
  matching `templates/` or `adapters/` file (for new targets).
- Any change to `bin/` or `bin/harness_lib/` must update `docs/` and
  `docs/scripts/` in the same change; `docs/` is never installed to targets.
- Existing target installs must not break silently. Document migrations in
  `README.md` and in the feature's `design.md`.
