# `bin/harness_lib/feature_sources.py`

Source file: [`bin/harness_lib/feature_sources.py`](../../bin/harness_lib/feature_sources.py)

## Purpose

Pluggable external feature-source sync for the harness. Reads an optional
`feature_source` object from `harness.config.json` (`type`: `repo` default,
`obsidian-kanban`, `notion`, or `jira`) and provides `harness features pull`
(materialize external items into `feature_list.json`) and approval-gated
`harness features push` (write local statuses back to the provider).

## Where It Runs

- **Machine-level CLI only** (registered under `harness features ...` via
  `cli.py`; also runnable standalone via
  `python3 bin/harness_lib/feature_sources.py ...`).
- **Never vendored** into target repositories.

## CLI / Entry Points & Flags

```bash
harness features pull [--target DIR] [--dry-run] [--json]
harness features push [--target DIR] [--feature NAME] [--dry-run] \
                      [--approved] [--json]
```

### `harness features pull` (`features_pull`)

| Flag | Default | Description |
| --- | --- | --- |
| `--target DIR` | `.` | Target repository containing `harness.config.json` and `feature_list.json`. |
| `--dry-run` | `false` | Compute the merged queue without writing `feature_list.json`. |
| `--json` | `false` | Emit pure JSON (`{"status": "OK", ...}` or `{"status": "KO", "reason": "..."}`). |

Behavior:

- `feature_source.type == "repo"` (or absent) is a no-op returning `OK`.
- Pulls external items from the configured provider and merges them into
  `feature_list.json` (path from `paths.feature_list`).
- Matches existing features by `external_id`, then by `name`, preserving local
  `id` and local fields such as `acceptance`, `notes`, `sdd`, and `effort`;
  assigns the next sequential integer `id` to new items.
- Writes normalized `feature_list.json` (preserving existing top-level fields
  and `project`) unless `--dry-run` is set, so `validate.py`, `init.sh` and
  skills keep working offline.

Provider configuration:

- **`obsidian-kanban`**: required `path` to a local Kanban `.md` file (relative
  to target or absolute). Parses `## <Column>` headings and `- [ ]` / `- [x]`
  cards (including inline `#tags` and indented description lines) into stable
  slug `name`, `title`, mapped `status`, `external_id`, optional
  `description`/`tags`.
- **`notion`**: required `database_id`; optional `token_env` (default
  `NOTION_API_KEY`), `api_base` (default `https://api.notion.com/v1`), and
  `field_map` (`title`, `status`, `description`, `effort`, `initiative`,
  `sdd`). Queries `POST <api_base>/databases/<database_id>/query` with Bearer
  auth and follows pagination; extracts property values and maps statuses.
- **`jira`**: required `base_url` and `project_key` (or `jql`); optional
  `email_env` (default `JIRA_EMAIL`), `token_env` (default `JIRA_API_TOKEN`),
  and `field_map`. Queries
  `GET <base_url>/rest/api/3/search/jql` with HTTP Basic auth and extracts
  summary, description (plain text or ADF), status, labels, external URL, and
  mapped fields.

Status mapping: optional `status_map` maps external column/status names
(case-insensitively) to harness statuses (`pending`, `spec_ready`,
`in_progress`, `done`, `blocked`), layered over sensible provider defaults.

### `harness features push` (`features_push`)

| Flag | Default | Description |
| --- | --- | --- |
| `--target DIR` | `.` | Target repository containing `harness.config.json` and `feature_list.json`. |
| `--feature NAME` | *(all features)* | Limit push to one feature by `name` or `external_id`; unknown names fail closed (`KO`). |
| `--dry-run` | `false` | Preview without writing the Kanban file or calling remote APIs. |
| `--approved` | `false` | Mandatory human-approval gate; without `--approved` or `--dry-run` returns `KO`. |
| `--json` | `false` | Emit pure JSON. |

Provider push behavior:

- **`obsidian-kanban`**: parses the Kanban `.md`, removes matching cards and
  re-inserts/updates them under the target status column (creating the column
  with pre-seeded heading when missing), setting `- [x]` for `done` and
  `- [ ]` otherwise, preserving tags.
- **`notion`**: `PATCH <api_base>/pages/<page_id>` updating the configured
  status property via `{"status": {"name": ...}}` using `external_id` as the
  page id.
- **`jira`**: looks up transitions at
  `GET <base_url>/rest/api/3/issue/<key>/transitions` and posts
  `{"transition": {"id": ...}}` to
  `POST <base_url>/rest/api/3/issue/<key>/transitions`.

### Key Module Exports

- `STATUSES`, `VALID_TYPES`, `DEFAULT_STATUS_MAP`, `PROVIDER_DEFAULT_EXTERNAL`,
  `SourceError`
- `features_pull(target, dry_run=False)` / `features_push(target, feature=None,
  dry_run=False, approved=False)` — return `Result = tuple[bool, dict[str,
  Any]]`.
- `register(subparsers)` — registers the `features` command group on `cli.py`.
- `main(argv=None)` — standalone CLI entry point.

## Inputs, Outputs & Exit Codes / Failure Modes

- **Inputs**: `harness.config.json` (`feature_source`), `feature_list.json`,
  provider files/APIs as configured, and environment variables referenced by
  `token_env`/`email_env`.
- **Human output**: `OK` plus a short summary of pulled/pushed features; on
  failure `KO: <reason>`.
- **JSON output**: `{"status": "OK", ...}` or `{"status": "KO", "reason": "..."}`.
- **Exit codes**: `0` on `OK`, `1` on `KO` (or argparse exit `2` on invalid CLI).
- **Fail-closed guarantees**: missing/invalid config, invalid provider type or
  required fields, missing token/email environment variables, HTTP/network/JSON
  failures, missing Kanban file, missing `external_id` on push, missing Jira
  transition, and unapproved push all return `KO` without writing or calling
  mutation endpoints. `--dry-run` never mutates local files or
  remote state.

## Dependencies / Relationships

- **Called by**: `cli.py` (via `feature_sources.register(sub)`), users/agents
  via `harness features ...`, and `bin/selftest.py`.
- **Calls**: Python stdlib `urllib.request`/`urllib.parse`/`urllib.error`,
  `json`, `os`, `re`, `base64`, and `pathlib`; reads/writes
  `feature_list.json` and the configured Obsidian Kanban Markdown file.

## Related Docs

- [CLI Overview & End-to-End Flow](../README.md)
- [`bin/harness_lib/cli.py`](cli.md)
- [`bin/validate.py`](validate.md)
- [`bin/selftest.py`](selftest.md)
