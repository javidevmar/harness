# Review — feature — split_harness_cli, direct work

**Verdict:** APPROVED

Direct work (`sdd: false`, `feature_queue: false`): reviewed against the
six-item approved acceptance, the constitution and `CHECKPOINTS.md`. No spec
folder is expected; this review artifact is temporary. Re-reviewed after the
CHANGES_REQUESTED verdict: the only new working-tree change is the docs-only
fix in `AGENTS.md`; `bin/harness` and every `bin/harness_lib/*.py` file are
byte-identical to the pre-fix snapshot (SHA-256 compared).

## Requirements ↔ tests traceability (approved acceptance)

- A1 split `bin/harness` into a thin entry + stdlib-only package: [x]
  497-line executable is now `bin/harness` (23 lines) importing
  `harness_lib.cli.main`; implementation is `bin/harness_lib/` (`__init__`,
  `constants`, `files`, `install`, `cli`), stdlib imports only.
- A2 behavior-preserving (subcommands/flags/outputs/exit codes; `--version`):
  [x] AST comparison shows all 22 old functions and 6 of 7 constants
  byte-for-byte identical (`ROOT` is the sole intentional change:
  `parents[2]`, verified to resolve to `/Users/javier/Developer/harness`).
  Differential old-vs-new runs in isolated copies produced identical
  stdout/stderr, exit codes and target trees for: `init` link and vendor,
  `sync`, `doctor`, `doctor --run-checks`, `doctor --strict`, `--with`,
  `--force`, self init/sync, non-target sync, unknown `--with`, bad `--mode`,
  divergent vendor sync, no args, `--version` and all `--help` screens.
  `--version` prints `harness 1.2.0`; `doctor .` is green; the entry stays
  mode 755 and works invoked by absolute path and through a symlink from
  another cwd.
- A3 `bin/validate.py` and `bin/selftest.py` untouched: [x]
  `git diff --exit-code -- bin/validate.py bin/selftest.py` is empty; blob
  hashes match HEAD (`06128eb…` and `febb914…`).
- A4 no new dependencies; Python 3.10+; style/conventions: [x]
  stdlib-only imports (`argparse`, `hashlib`, `json`, `os`, `shutil`,
  `subprocess`, `sys`, `datetime`, `pathlib`); no annotations requiring
  >3.10; snake_case modules/functions; module docstrings; the one 102-char
  line is moved verbatim from the old file; symtable check shows no
  unresolved globals.
- A5 docs updated in the same change: [x]
  `.agents/architecture.md` repository map (line 109), `README.md` source
  layout tree (line 416) and now `AGENTS.md:212` (§10 item 5), which points
  `PROJECT_DOC_TEMPLATES` at `bin/harness_lib/constants.py`. `grep -rn
  PROJECT_DOC_TEMPLATES` matches only the implementation, that pointer and
  this temporary review artifact.
- A6 `./init.sh` green; no tests for layout/file names: [x]
  `./init.sh` exits 0 on the final tree (selftest + validator + required
  check, 0 warnings). `git status` shows no added/modified test, fixture or
  spec file; `bin/selftest.py` already exercises the CLI end-to-end and was
  not edited.

## Tasks complete

N/A — direct work; no `specs/`/`tasks.md` exists and none is required.

## Checkpoints

- C1: [x] Required harness files present (validator: 27), six agents, two
  commands, `./init.sh` 0. Target-only sibling bullet N/A (source repo is not
  an installed target).
- C2: [x] N/A — `feature_queue: false`; no feature queue or bitácora in this
  source repo.
- C3: [x] Layers/boundaries follow the architecture: thin `bin/harness` entry,
  installer logic in `bin/harness_lib/`, installer lists do not include the
  package, vendor installs stay unchanged. Naming/logging/errors/style
  respected; stdlib only; no secrets, debug prints, temporary files or stale
  generated artifacts. Affected docs are now fully updated in the same change.
- C4: [x] `./init.sh` green including the `required: true` self-test; one real
  check configured; CLI behavior verified by the existing self-test plus the
  old-vs-new differential and AST identity recorded above. Test-generator
  handoff bullets N/A: direct work, no test changes. No test asserts docs,
  layout or file names.
- C5: [x] Working tree contains only the intended change (`bin/harness`,
  `bin/harness_lib/`, `AGENTS.md`, `README.md`,
  `.agents/architecture.md`) plus this required temporary review artifact;
  `__pycache__` is covered by `.gitignore`. No commit or push happened; both
  remain pending explicit user approval.
- C6: [x] N/A — direct work under `sdd.default: false`; no SDD feature, so the
  three spec files, `tests.md` and task checkboxes are not applicable.
- C7: [x] Branch/PR evidence below; epic/stack items not applicable for
  standalone direct work.

## Branch/PR evidence

- Branch `feature/split-harness-cli` at `2babca3` (same as local
  `origin/main`); upstream is `origin/main`; no commits ahead; `git ls-remote
  origin refs/heads/main` = `2babca3…`, so the base matches the remote.
- `gh pr list --head feature/split-harness-cli --state all` returns `[]`.
- No push or PR authorized yet — explicitly pending, not a defect. No epic,
  stack or predecessor gates apply; no state-changing git/gh commands were
  run by this review.

## Required changes (if any)

None.

## Non-blocking notes

- `bin/__pycache__/` and `bin/harness_lib/__pycache__/` exist from running the
  CLI but are ignored by `.gitignore:2`; do not stage them.
- With this machine's user-level ruff config (the repo has no lint config or
  lint check), `bin/harness`'s `from harness_lib.cli import main` after
  `sys.path.insert` is flagged by import-ordering lint. The insert must stay
  first for symlink/absolute-path execution; an optional `# noqa: E402` can be
  added if lint is introduced later.
