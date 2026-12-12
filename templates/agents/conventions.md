# Conventions — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md). Code style
is in [`style.md`](style.md).

Fill this file before the first feature. These rules are project facts, not
harness defaults.

## Language

- Code identifiers: TODO (usually English).
- Documentation language: TODO.
- Commit language: TODO.

## Naming

- Files, modules, classes, functions, database objects: TODO.
- Feature `name`: `snake_case`, unique, stable; it becomes part of
  `specs/<NNN>_<name>/`.
- Inherited harness docs are read-only; project additions use the sibling
  `<doc>-project.md` in the same directory (`.agents/specs-project.md`,
  `CHECKPOINTS-project.md`). Never edit the base file.

## Dependencies

- No dependency is added without explicit user consent.
- Propose: what problem it solves, why the standard library or an existing
  dependency is not enough, maintenance cost.
- Install with: TODO (the project's package manager).

## Errors and logging

- Error handling strategy: TODO.
- Logging levels and format: TODO.
- Environment variable for the level (for example `LOG_LEVEL`): TODO.
- Never log secrets or personal data.

## Security

- Trust boundaries: TODO.
- Secrets management: TODO.
- What must never reach the client: TODO.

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
- Documentation, directory structure and file names are never tested: verify
  them by review or the quick structural check in `init.sh`. Tests verify
  behavior only.
- Framework and command: TODO.
- Unit / integration / end-to-end split: TODO.
- Test data and fixtures: TODO.
- What can only be verified manually, and how it is documented: TODO.

## Data and schema (optional)

- If the project persists data, add `.agents/data-model.md`.
- Source-of-truth rule: TODO (for example ERD ↔ models ↔ migration).
- Migration policy: TODO (never edit an applied migration, etc.).

## Documentation

- Every behavior, CLI, schema or verification change updates the affected docs
  in the same change.
- `progress/current.md` is written while working; `progress/history.md` is
  append-only.
- Delete the feature's `progress/{spec,tests,impl,review}_<name>.md` artifacts
  when it reaches `done`; the spec folder and `history.md` are the record.

## Git

- Only `github-handler` executes state-changing git/gh commands. Other agents
  inspect read-only; the leader supplies the approved context and accepts only
  `OK` or `KO: <reason>` from it. Never launch it without prior explicit user
  permission, including branch preparation.
- Conventional commits, atomic, English: TODO if different. PR titles use the
  same conventional format as commit messages.
- Commit only with explicit user approval; never push without approval.
- Branch per feature: `feature/<name>`.
- Prefer updated `development`, otherwise `main`/`master`; optional `initiative`
  epics use ascending feature ids and one linear `gh stack`. Follow
  [branch preparation and PR policy](../.agents/specs.md#epics-and-stacked-prs)
  before edits; stop on dirty/divergent/ambiguous state, never discard work.
