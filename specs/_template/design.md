# Design — {{FEATURE_NAME}}

Feature `id {{FEATURE_ID}}`. Scope: TODO.

## Slice

- **Entry point:** TODO — how a user or the demo reaches this increment.
- **Layers:** TODO — layers traversed, in order.
- **Demo:** TODO — one executable command or scripted walkthrough.
- **Enabler:** TODO — `no`, or `yes` plus why this work cannot be sliced (and
  the next feature that consumes it, if any).

## Dependencies

Analyze dependencies before implementation; adding, replacing or removing one
requires explicit user consent.

- **New dependency:** none | add `<package>` — problem solved, why the standard
  library, existing dependencies or small direct code are not enough,
  maintenance/security cost and alternatives discarded.
- **Existing dependencies:** keep | add/replace/remove `<package>` — expected
  improvement for the project, migration/rollback cost, and whether it belongs
  to this feature or a follow-up.
- **Consent:** none | approved `<package>` | pending explicit user consent.

## Files

| Action | File | What changes |
| --- | --- | --- |
| create / modify | TODO | TODO |

## New signatures

- TODO: functions, classes, commands, endpoints, events.

## Data model (only if applicable)

- Source of truth 1: TODO.
- Source of truth 2: TODO.
- Migration / generated artifact: TODO.

## Decisions

- TODO: the decision and why.

## Discarded alternatives

1. TODO — why it was discarded.
2. TODO — why it was discarded.

## Harness impact (only if shared assets change)

- `templates/` files to update: TODO.
- Effect on existing target installs: TODO.
- Migration / sync instruction: TODO.
