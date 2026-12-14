# Environment — {{PROJECT_NAME}}

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

## Prerequisites

- TODO: runtimes, package managers, services, credentials.
- `git` and `gh`; add the `gh-stack` extension
  (`gh extension install github/gh-stack`) when the project uses `initiative`
  epics. Standalone features need only `gh`.
- Installed harness runner(s): TODO (`t3-code`, `antigravity`, `opencode`,
  `generic`).

## Setup

```bash
# TODO: one-time setup
```

## Verification

```bash
./init.sh
python3 .harness/bin/validate.py . --check-protected-paths
```

The real project commands live in `harness.config.json` (`setup` and `checks`).
Keep this document and the config in sync.

## Test lock and Git CLI

Requires the `harness` CLI installed at machine level on `PATH`:

```bash
harness test-lock create <name> --files <test-paths...>
harness test-lock verify <name>

harness git prepare <name> --remote origin --approved
harness git commit --message "feat: ..." --files <paths...> --approved
```

Every `harness git` operation needs prior explicit user permission for that
exact operation; `--approved` records it. Without it the CLI refuses.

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
