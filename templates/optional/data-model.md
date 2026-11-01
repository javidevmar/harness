# Data model — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

Optional article: copy it with `harness init . --with data-model` or delete it
if the project does not persist data.

## Sources of truth

- ERD / diagram: TODO.
- Models: TODO.
- Migrations: TODO.
- Generated types or clients: TODO.

## Synchronization rule

Every schema change updates every source of truth in the same change:

1. TODO
2. TODO
3. TODO

Never hand-write DDL or edit an already-applied migration unless the project
convention explicitly allows it.

## Entities

| Entity | Purpose | Key constraints |
| --- | --- | --- |
| TODO | TODO | TODO |

## Out of scope

- TODO: data the project deliberately does not model.
