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

## Git

- Conventional commits, atomic, English: TODO if different.
- Commit only with explicit user approval; never push without approval.
- Branch per feature: `feature/<name>`.
