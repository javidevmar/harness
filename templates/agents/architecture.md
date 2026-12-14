# Architecture — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

Fill this file before the first feature. Keep it short and true; delete sections
that do not apply. The harness process (`.agents/specs.md`, skills) and its
deterministic CLI are shared assets; this document describes **this project's**
system.

## System context

- What the system does, for whom, and what is out of scope.
- The main runtime(s): web app, API, worker, CLI, data pipeline, mobile, etc.

## Components

| Component | Responsibility | Path |
| --- | --- | --- |
| TODO | TODO | TODO |

## Data flow

```text
TODO: input → processing → storage → output
```

## Repository map

```text
.
├── TODO
```

## Boundaries and invariants

- TODO: what each layer may and may not do.
- TODO: what must never be duplicated or bypassed.
- TODO: source-of-truth rules (for example schema ↔ models ↔ migrations).

## Harness integration

- Runner(s) installed for this project: TODO (`t3-code`, `antigravity`,
  `opencode`, `generic`).
- `agents.protected_paths` in `harness.config.json`: TODO.
- Where the test lock and transient progress artifacts live: `progress/`.

## External dependencies

- TODO: services, APIs, databases, queues, third-party SDKs.

## Decisions

- TODO: decisions that are expensive to reverse, with the reason.
