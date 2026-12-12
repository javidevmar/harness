# Environment — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

## Prerequisites

- TODO: runtimes, package managers, services, credentials.
- `gh` plus the `gh-stack` extension (`gh extension install github/gh-stack`)
  when the project uses `initiative` epics; standalone features need only `gh`.

## Setup

```bash
# TODO: one-time setup
```

## Verification

```bash
./init.sh
```

The real project commands live in `harness.config.json` (`setup` and `checks`).
Keep this document and the config in sync.

## Services and data

- Database / queue / storage: TODO.
- How to start and reset them: TODO.
- Local fixtures or seed data: TODO.

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| TODO | TODO | TODO |

Never commit real secrets. Keep `.env.example` current.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| TODO | TODO |
