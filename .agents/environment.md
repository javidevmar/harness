# Environment

Context for AI agents. General index: [`../AGENTS.md`](../AGENTS.md).

## Prerequisites

- **Python 3.10+** (standard library only; no virtualenv required for the
  harness itself).
- **Bash** (macOS or Linux). Windows users should use vendor mode; link mode
  depends on symlinks.
- **Git**.
- **GitHub CLI (`gh`)** and the `gh-stack` extension for epics
  (`gh extension install github/gh-stack`); standalone work needs only `gh`.
- **OpenCode** (optional): required for the `leader` / `spec-author` / `test-generator` /
  `implementer` / `reviewer` integration and the `/next-feature` /
  `/close-session` commands. The `AGENTS.md` constitution works with any agent
  runner that reads it.

## Verify the harness

```bash
./init.sh
```

This runs `bin/validate.py --run-checks`: structural validation plus the checks
in `harness.config.json` (for this repo, the self-test).

Run only the structural validator:

```bash
python3 bin/validate.py .
```

Run the self-test directly:

```bash
python3 bin/selftest.py
```

## Install into a target repository

From the target repository:

```bash
/path/to/harness/bin/harness init . --name my-project
# or self-contained:
/path/to/harness/bin/harness init . --name my-project --mode vendor
```

Then edit the generated `harness.config.json` and fill the project-owned
`.agents/*.md` docs.

## Sync and diagnose

```bash
/path/to/harness/bin/harness sync /path/to/project
/path/to/harness/bin/harness doctor /path/to/project --run-checks
```

`sync` refreshes shared assets without overwriting project-owned files. `doctor`
runs the validator.

## Environment variables

The harness needs none. Target projects may set their own in
`.agents/environment.md` and consume them in `harness.config.json` commands.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `validate.py not found` | Run `harness init` or `harness sync` in the target. |
| Broken symlinks after moving the harness repo | Run `harness sync <target>` from the new location. |
| `Permission denied` running `./init.sh` | `chmod +x init.sh`; the installer does this on init. |
| A required check fails | Fix the command in `harness.config.json` or the project. |
| `init.sh` fails with "no checks configured" | Add at least one real check to `harness.config.json`. |
| Windows cannot create symlinks | Use `--mode vendor`. |
