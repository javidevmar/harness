---
name: sdd-spec
description: "Author or amend Spec Driven Development (SDD) packages with strict EARS requirements, vertical slice contracts, dependency analysis (add, replace or remove new/existing dependencies), technical design decisions, and executable task checklists. Use whenever starting a pending standard or complex feature, writing per-feature spec folders under specs/, running the spec-author role, breaking a feature into walking-skeleton tasks, or proposing a spec amendment—even if the user only says 'write the spec', 'design this feature', or 'break down requirements'."
---

# SDD spec authoring

Create one folder per `standard` or `complex` feature: `specs/<NNN>_<name>/`,
where `<NNN>` is the zero-padded feature `id` and `<name>` matches
`feature_list.json` (for example `specs/006_polls_fetch/`). Author
`requirements.md`, `design.md` and `tasks.md`; `test-generator` writes
`tests.md` later once tests exist. `quick` effort features skip specs and work
directly from approved `acceptance`.

Read `AGENTS.md`, `.agents/specs.md`, the topic docs from the router and any
`-project.md` siblings first so the spec matches real repo boundaries instead of
inventing conventions. Inherited harness files are read-only in targets.

If `harness.config.json` configures a non-`repo` `feature_source`, the leader
refreshes the local queue with `harness features pull [--target DIR]` before
authoring or selecting the next feature; status updates are pushed back only
with `harness features push --approved` after explicit user approval.

## requirements.md — strict EARS

Write numbered requirements (`## R1`, `## R2`, ...) using one of the five EARS
patterns so every requirement is unambiguous and directly testable:

| Pattern | Template |
| --- | --- |
| Ubiquitous | `The system MUST <action>.` |
| Event | `WHEN <trigger>, the system MUST <action>.` |
| State | `WHILE <state>, the system MUST <action>.` |
| Optional | `WHERE <optional feature>, the system MUST <action>.` |
| Unwanted | `IF <unwanted event> THEN the system MUST <action>.` |

**Example:**
```markdown
## R1
WHEN a user submits valid credentials, the system MUST issue a signed session cookie.

## R2
IF credentials are invalid THEN the system MUST return HTTP 401 with one generic error message.
```

- Keep one `MUST` / `MUST NOT` clause per `R<n>` (split compound rules) and
  avoid weak verbs (`could`, `may`, `supports`).
- Every `R<n>` must be verifiable by a concrete test or an explicitly approved
  manual/migration check.
- Cover every original `acceptance` item with at least one `R<n>` and close the
  file with an `acceptance ↔ R<n>` table.

## design.md — slice first, then decisions

Place `## Slice` at the top of `design.md`, before `## Files`. `validate.py`
enforces all four fields because vertical slicing prevents horizontal
layer-by-layer work that cannot be demoed end to end:

| Field | What to specify |
| --- | --- |
| `Entry point` | How a user, CLI or caller reaches the increment. |
| `Layers` | Architectural layers traversed, in order. |
| `Demo` | One executable command or scripted walkthrough. |
| `Enabler` | `no`, or `yes` plus why it cannot be sliced and which feature consumes it. |

Split single-layer work into slices in `feature_list.json` when possible; if
truly indivisible (auth bootstrap, initial migration, refactor), record why in
`Enabler: yes`.

### Dependency analysis (`## Dependencies`)

Before implementation, analyze dependencies and record a `## Dependencies`
section with three labeled fields (`validate.py` enforces the heading and
labels):

- **New dependency:** evaluate whether adding a new dependency is better than
  the standard library, an existing dependency or a small direct
  implementation. If adding one, name it and record the problem solved, why the
  alternatives are insufficient, alternatives discarded, and maintenance and
  security cost; otherwise write `none`.
- **Existing dependencies:** consider whether adding, replacing or removing a
  new or existing dependency would improve the project. Record the decision
  (`keep`, or `add`/`replace`/`remove` with expected benefit, migration or
  rollback cost, and whether it belongs to this feature or a follow-up).
- **Consent:** `none`, `approved <package>` or `pending explicit user consent`.
  No dependency is added, replaced or removed without explicit user consent; a
  pending proposal waits at the spec approval gate and must not be installed or
  implemented before approval.

For `quick` / `sdd: false` features, record the same three points in
`progress/current.md` (or `progress/active/<name>.md`) before implementation.

Follow `## Slice` with the dependency analysis, then: files created or modified,
new signatures, exceptions, at least one discarded alternative with
justification, synchronized data-model sources of truth (if any) and
`templates/`/`adapters/` counterparts when editing shared harness assets.

## tasks.md — walking-skeleton checklist

- Make `T1` one walking skeleton crossing entry point → data → response
  (minimal, stubbed if needed), then widen it in `T2`, `T3`, ...
- Give every task `- [ ] T<n>` and explicit `Covers: R<n>` references.
- Generate tests per coherent slice (not a cold start per micro-task):
  `test-generator` writes RED, `tests.md` and `harness test-lock create`;
  `implementer` marks only implementation tasks `[x]`. Every task must be `[x]`
  before `done`.

## Amending an approved spec

If implementation uncovers a missing requirement or wrong design choice, stop
and propose an amendment rather than silently improvising—specs lose their value
if code drifts ahead of them. Record approved changes in `design.md` and, if
acceptance changed, `feature_list.json`.

## Output

Set the feature status to `spec_ready` in `feature_list.json` and reply with
exactly one line (never dump the spec text in chat):

```text
spec_ready -> specs/<NNN>_<name>/
```

If acceptance criteria are too incomplete to specify safely, write the concrete
questions in `progress/spec_<name>.md`, set `blocked` and reply:

```text
blocked -> progress/spec_<name>.md
```
