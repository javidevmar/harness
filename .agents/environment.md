# Environment

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

## Prerequisites

- **Python 3.10+** (standard library only; no virtualenv required for the
  harness itself).
- **Bash** (macOS or Linux). Windows should use vendor mode; link mode depends
  on symlinks.
- **Git**.
- **GitHub CLI (`gh`)** and the `gh-stack` extension for epics
  (`gh extension install github/gh-stack`); standalone work needs only `gh`.
- **A runner is optional.** `t3-code`, `antigravity` and `opencode` get native
  integration; `generic` keeps only the constitution and CLI. The `AGENTS.md`
  constitution works with any agent runner that reads it.

## Verify the harness

```bash
./init.sh
```

This runs `bin/validate.py --run-checks`: structural validation, test-lock
verification for `in_progress` features, `## Slice`, `## Dependencies` and
`tests.md` checks, the project checks in `harness.config.json` (for this repo,
the self-test).

Run only the structural validator, optionally with the protected-path guard:

```bash
python3 bin/validate.py .
python3 bin/validate.py . --check-protected-paths
```

Run the behavioral self-test directly:

```bash
python3 bin/selftest.py
```

## Install the CLI on your machine

Install `harness` once at machine level (never vendored into target repos):

```bash
mkdir -p ~/.local/bin
ln -sf /path/to/harness/bin/harness ~/.local/bin/harness
harness --version
```

## Install into a target repository

From the target repository:

```bash
harness init . --name my-project
# or non-interactive / self-contained:
harness init . --name my-project --mode vendor --runners t3-code,opencode
```

`harness init` always asks for runners in a TTY; non-interactive use requires
`--runners` (repeatable or comma-separated). Then edit the generated
`harness.config.json` and fill the project-owned `.agents/*.md` docs.

## Sync and diagnose

```bash
/path/to/harness/bin/harness sync /path/to/project
/path/to/harness/bin/harness doctor /path/to/project --run-checks
```

`sync` refreshes shared assets and the selected runner files without overwriting
project-owned files. `doctor` runs the validator.

## Daily CLI

Use the machine-installed `harness` binary on `PATH` (or `bin/harness` inside
the harness source repo). Target repos never vendor the CLI; `.harness/` holds
only the standalone `validate.py` and schemas.

```bash
harness test-lock create <name> --files <test-paths...> [--deleted <paths...>]
harness test-lock verify <name>

harness git prepare <name> --remote origin --approved
harness git commit --message "feat: ..." --files <paths...> --approved
harness git push --remote origin --approved
harness git pr --title "feat: ..." --body-file <path> --remote origin --approved
harness git sync-stack --remote origin --approved
harness git sync-main --approved
```

Every `harness git` operation needs prior explicit user permission for that
exact operation; `--approved` is the record of that permission. Without it the
CLI refuses. Run `harness git <operation> --help` for the full flags.

## Environment variables

The harness needs none. Target projects may set their own in
`.agents/environment.md` and consume them in `harness.config.json` commands.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `runners is required in non-interactive mode` | Pass `--runners` to `harness init`. |
| `unknown runner(s)` | Use `t3-code`, `antigravity`, `opencode` or `generic`. |
| Missing runner files after switching runners | Re-run `harness init`/`harness sync` with the new `--runners`; remove old adapter files by hand. |
| `test lock` failure | A test byte changed after the lock. Return to `test-generator`; never regenerate the lock to hide the edit. |
| `KO: working tree is dirty` | Commit or discard intentionally; the CLI never stashes or resets. |
| `KO: branch has diverged` | Fetch and reconcile with explicit approval; do not force-push. |
| Protected-path failure | Move the change out of `agents.protected_paths` or get explicit user approval to change the config. |
| `validate.py not found` | Run `harness init` or `harness sync` in the target. |
| Broken symlinks after moving the harness repo | Run `harness sync <target>` from the new location. |
| `Permission denied` running `./init.sh` | `chmod +x init.sh`; the installer does this on init. |
| A required check fails | Fix the command in `harness.config.json` or the project. |
| `init.sh` fails with "no checks configured" | Add at least one real check to `harness.config.json`. |
| Windows cannot create symlinks | Use `--mode vendor`. |
