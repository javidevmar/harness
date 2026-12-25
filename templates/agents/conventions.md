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
  `specs/<NNN>_<name>/`, `feature/<name>` and every per-feature artifact.
- Inherited harness docs are read-only; project additions use the sibling
  `<doc>-project.md` in the same directory (`.agents/specs-project.md`,
  `.agents/checkpoints-project.md`). Never edit the base file.
- Transient artifacts: `progress/{spec,tests,impl,review}_<name>.md`,
  `progress/tests_<name>.lock.json` and `progress/active/<name>.md`; the leader
  deletes them at `done`.

## Dependencies

- Before implementation, analyze whether a new dependency is better than the
  standard library/existing code, and whether adding, replacing or removing a
  new or existing dependency would improve the project. Record it in
  `design.md` `## Dependencies` (or `progress/current.md` / `active/<name>.md`
  for `quick` / `sdd: false`).
- No dependency is added, replaced or removed without explicit user consent.
- Propose: what problem it solves, why the standard library or an existing
  dependency is not enough, alternatives, maintenance/security cost.
- Install or remove with: TODO (the project's package manager).

## Errors and logging

- Error handling strategy: TODO.
- Logging levels and format: TODO.
- Environment variable for the level (for example `LOG_LEVEL`): TODO.
- Never log secrets or personal data.

## Security

- Trust boundaries: TODO.
- Secrets management: TODO.
- What must never reach the client: TODO.
- Paths in `agents.protected_paths` are read-only; `validate.py
  --check-protected-paths` enforces it.

## Testing

- Only `test-generator` creates, edits or deletes tests, fixtures, snapshots,
  test assets, assertions, expected outputs, `tests.md`,
  `progress/tests_<name>.md` and `progress/tests_<name>.lock.json`. Implementer
  reads and runs them only. Corrections and new coverage return through the
  leader to the generator before resume; see
  [tdd-handoff](skills/tdd-handoff/SKILL.md). The leader's closing cleanup
  deletes the transient set at `done`.
- The generator locks the handoff with
  `harness test-lock create <name> --files <paths...>
  [--deleted <paths...>]`; `./init.sh` re-verifies every `in_progress` lock and
  fails on drift. Never regenerate a lock to hide a test edit.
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
- Each procedure has one source of truth in `.agents/skills/`; route to it, do
  not copy its steps.
- `progress/current.md` and `progress/active/<name>.md` are written while
  working; `progress/history.md` is append-only.
- Delete the feature's transient artifacts at `done`; the spec folder and
  `history.md` are the durable record.

## Git

- Only `harness git <prepare|commit|push|pr|sync-stack|sync-main> ...
  --approved` mutates git/GitHub state. Everyone else inspects read-only; the
  leader runs the CLI only with prior explicit user permission for that exact
  operation.
- Each operation needs its own approval; commit approval never authorizes a
  push, and no approval implies a merge or force-push.
- Conventional commits and PR titles, atomic, English: TODO if different. The
  CLI validates them mechanically.
- Commit only with explicit user approval; never push without approval.
- Branch per feature: `feature/<name>`.
- `prepare` prefers updated `development`, otherwise `main`/`master`; optional
  `initiative` epics use ascending feature ids and one linear `gh stack`. Follow
  [epic-workflow](skills/epic-workflow/SKILL.md) before edits; stop on
  dirty/divergent/ambiguous state, never discard work.
- Isolated worktrees: all project worktrees live under
  `~/.agents/worktrees/<repo>/<name>` (never in sibling folders next to the
  project), and every worktree is removed and pruned immediately after its run
  finishes (`git worktree list` must stay free of orphans).

## Runners

- Installed runners: TODO (`t3-code`, `antigravity`, `opencode`, `generic`).
- Never edit inherited adapter files; change the harness source and sync.
- Optional `agents.roles.<role>.tier` settings: TODO.
- Project-specific skills live in `.agents/skills/` and do not fork an inherited
  procedure.
