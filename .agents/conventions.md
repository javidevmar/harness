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
  name (`<NNN>_<name>`).
- Spec folder: three-digit zero-padded id + underscore + feature name
  (`006_polls_fetch`).
- Inherited harness docs are read-only in targets; project additions use the
  sibling `<doc>-project.md` in the same directory (`.agents/specs-project.md`,
  `CHECKPOINTS-project.md`).
- Target progress artifacts: `progress/impl_<name>.md`,
  `progress/review_<name>.md`, `progress/spec_<name>.md`,
  `progress/tests_<name>.md`. The leader deletes all four when the feature
  reaches `done`; `specs/<NNN>_<name>/` and `progress/history.md` remain.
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
- In a target project, no new dependency without explicit user consent. Propose
  it first: what problem it solves, why the standard library or an existing
  dependency is not enough, and the maintenance cost.
- Install dependencies with the project's own package manager, never by hand.

## Errors and logging

- The harness fails closed: an invalid state or a red required check exits
  non-zero.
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

## Testing

- Only `test-generator` creates, edits or deletes tests, fixtures, snapshots,
  test assets, assertions, expected outputs and `progress/tests_<name>.md`.
  Implementer reads/runs them only, reproduces contract RED, makes minimum
  production GREEN and verifies tests unchanged from generator SHA baselines.
  Test corrections/new coverage return through leader to generator before resume;
  see [test handoff](specs.md#test-generation-and-handoff). The leader's closing
  cleanup deletes the feature's whole progress artifacts at `done`.
- Tailor generator allow/implementer deny frontmatter for custom test paths.
  Conventional paths are not complete protection; shell is NOT sandboxed.
- The harness has one runnable self-check: `python3 bin/selftest.py`. It runs
  offline and covers link mode, vendor mode and the SDD spec gate.
- Non-trivial validator or installer logic gets an assertion in the self-test.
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

- Every change that alters behavior, the CLI, the data model, the harness layout
  or the verification commands updates the affected docs **in the same change**.
- Do not leave a rule only in a chat message. If it matters, it lives in the
  constitution, the topic docs or a spec.
- In target projects, `progress/current.md` is written while working, not
  reconstructed at the end.

## Git

- Only `github-handler` executes state-changing git/gh commands. Other agents
  inspect read-only; the leader supplies the approved context and accepts only
  `OK` or `KO: <reason>` from it. Never launch it without prior explicit user
  permission, including branch preparation.
- Conventional commits, imperative mood, English:
  `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
- PR titles follow the same conventional format as commit messages;
  `github-handler` rejects any other title with `KO`.
- Atomic commits: one purpose each.
- Commit only with explicit user approval. The working tree is the review
  artifact; the commit is the final step.
- Never push without explicit user approval.
- Branch per feature: `feature/<name>`. Prefer updated `development`, otherwise
  `main`/`master`; optional `initiative` epics use ascending feature ids and one
  linear `gh stack`. Follow
  [branch preparation and PR policy](../.agents/specs.md#epics-and-stacked-prs)
  before edits; stop on dirty/divergent/ambiguous state, never discard work.

## Harness maintenance

- Shared assets are changed in this repository, never in a linked target's
  `.harness/`.
- When a shared rule changes, update both the live file (for this repo) and the
  matching `templates/` file (for new targets).
- Existing target installs must not break silently. Document migrations in
  `README.md` and in the feature's `design.md`.
