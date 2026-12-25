# AGENTS.md — {{COMPONENT_NAME}}

> Copy this file to `<component>/AGENTS.md` and replace `{{COMPONENT_NAME}}`
> and `{{COMPONENT_PATH}}`.

Context for AI agents working in `{{COMPONENT_PATH}}`. Read the root
[`AGENTS.md`](../AGENTS.md) first; this file only adds component-specific facts.

The root constitution, `.agents/specs.md` and the
[`review-checklist`](../.agents/skills/review-checklist/SKILL.md) skill apply
here without exception. If a rule in this file conflicts with the root, the root
wins and this file must be fixed.

## What this component is

TODO: one paragraph. Its responsibility, its runtime, and what it does not do.

## Boundaries

- TODO: allowed dependencies and directions.
- TODO: what this component must never import, call or write.
- TODO: shared contracts it must respect.

## Files

- `TODO/` — TODO.
- `TODO/` — TODO.

## Commands

```bash
# TODO: setup, run, test, lint, build for this component
```

## Tests

- Framework and location: TODO.
- What must be tested here (and what belongs to another component): TODO.
- Fixtures and local data: TODO.

## Logging and errors

- TODO: component-specific logging/error rules that refine
  [`../.agents/conventions.md`](../.agents/conventions.md).

## Dependencies

- No new, replaced or removed dependency without explicit user consent. Record
  the add/replace/remove analysis in the feature spec `## Dependencies` first.
