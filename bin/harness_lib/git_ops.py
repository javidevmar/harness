"""Deterministic git / GitHub CLI executor for the harness.

Replaces the old LLM `github-handler` agent: every mutation requires an
explicit `approved=True` flag (the human gate), runs a fixed command and
returns `(ok, payload)` so the caller can print `OK` or `KO: <reason>`.

Subcommands:
    prepare     fetch, fast-forward the base branch and create the feature
                branch (or the next gh-stack layer)
    commit      stage the given paths (or commit --staged/--all-tracked)
    push        push the current branch, optionally through gh-stack
    pr          open the PR (or submit the stack) and set its title/body
    sync-stack  reconcile a gh-stack with GitHub; never auto-resolves conflicts
    sync-main   fast-forward or squash-merge-align the local base branch
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|refactor|test|chore|perf|ci|build|style)"
    r"(\([a-z0-9_./-]+\))?!?: .+$"
)
FEATURE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DEFAULT_PROTECTED = ("main", "master", "development")
DEFAULT_BRANCHES = ("development", "main", "master")
BRANCH_PREFIXES = ("feature", "chore", "fix", "docs", "refactor")

Result = tuple[bool, dict[str, Any]]


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args, cwd=cwd, check=False, capture_output=True, text=True
        )
    except OSError as exc:
        # Missing binary or working directory: fail closed like a CLI error.
        return subprocess.CompletedProcess(args, 127, "", str(exc))


def _out(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stdout or "").strip()


def _detail(result: subprocess.CompletedProcess[str]) -> str:
    return ((result.stderr or "") + (result.stdout or "")).strip() or "no output"


def _ok(**payload: Any) -> Result:
    return True, payload


def _ko(reason: str) -> Result:
    return False, {"reason": reason}


def _git(target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(["git", *args], target)


def _ref_exists(target: Path, ref: str) -> bool:
    return _git(target, "rev-parse", "--verify", "--quiet", ref).returncode == 0


def _local_branch(target: Path, name: str) -> bool:
    return _ref_exists(target, f"refs/heads/{name}")


def _remote_branch(target: Path, remote: str, name: str) -> bool:
    return _ref_exists(target, f"refs/remotes/{remote}/{name}")


def _read_config(target: Path) -> dict[str, Any]:
    path = target / "harness.config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _protected_branches(target: Path) -> set[str]:
    config = _read_config(target)
    git_config = config.get("git") if isinstance(config.get("git"), dict) else {}
    configured = git_config.get("protected_branches")
    names = set(DEFAULT_PROTECTED)
    if isinstance(configured, list):
        names.update(item for item in configured if isinstance(item, str) and item)
    return names


def _resolve_base(
    target: Path, remote: str | None
) -> tuple[str | None, str | None]:
    """Pick the base branch; returns (base, error)."""
    for candidate in ("development",):
        if _local_branch(target, candidate) or (
            remote and _remote_branch(target, remote, candidate)
        ):
            return candidate, None

    existing = [
        candidate
        for candidate in ("main", "master")
        if _local_branch(target, candidate)
        or (remote and _remote_branch(target, remote, candidate))
    ]
    if len(existing) == 1:
        return existing[0], None
    if len(existing) > 1:
        if not remote:
            return None, "ambiguous or missing base branch"
        symref = _run(["git", "ls-remote", "--symref", remote, "HEAD"], target)
        if symref.returncode == 0:
            for line in symref.stdout.splitlines():
                if line.startswith("ref:") and line.endswith("HEAD"):
                    parts = line.split()
                    if len(parts) >= 2:
                        name = parts[1].removeprefix("refs/heads/")
                        if name in existing:
                            return name, None
        return None, "ambiguous or missing base branch"
    return None, "ambiguous or missing base branch"


def _update_base(target: Path, base: str, remote: str | None) -> str | None:
    """Check out `base` and fast-forward it from the remote; returns error."""
    if not _local_branch(target, base):
        if not remote or not _remote_branch(target, remote, base):
            return f"base branch '{base}' does not exist"
        checkout = _git(
            target, "checkout", "-b", base, f"{remote}/{base}"
        )
        if checkout.returncode != 0:
            return f"git checkout failed: {_detail(checkout)}"
        return None

    checkout = _git(target, "checkout", base)
    if checkout.returncode != 0:
        return f"git checkout failed: {_detail(checkout)}"
    if remote and _remote_branch(target, remote, base):
        merge = _git(target, "merge", "--ff-only", f"{remote}/{base}")
        if merge.returncode != 0:
            return (
                f"base branch '{base}' has diverged from "
                f"'{remote}/{base}'"
            )
    return None


def _pr_state(target: Path, number: Any) -> str | None:
    result = _run(
        ["gh", "pr", "view", str(number), "--json", "state"], target
    )
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    return data.get("state") if isinstance(data, dict) else None


def _stack_chains(target: Path) -> list[dict[str, Any]] | None:
    view = _run(["gh", "stack", "view", "--json"], target)
    if view.returncode != 0:
        return None
    try:
        data = json.loads(view.stdout)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict):
        branches = data.get("branches")
    elif isinstance(data, list):
        branches = data
    else:
        branches = None
    if not isinstance(branches, list):
        return None
    return [item for item in branches if isinstance(item, dict)]


def _prepare_stack(
    target: Path, branch: str, base: str, remote: str | None
) -> Result:
    branches = _stack_chains(target) or []
    predecessor: dict[str, Any] | None = None
    for item in reversed(branches):
        name = item.get("name")
        if not isinstance(name, str) or name == branch:
            continue
        predecessor = item
        break

    if predecessor is not None:
        pr = predecessor.get("pr") if isinstance(predecessor.get("pr"), dict) else {}
        state = pr.get("state")
        number = pr.get("number")
        if state is None and number is not None:
            state = _pr_state(target, number)
        merged = predecessor.get("isMerged") is True or state == "MERGED"
        if not merged:
            name = predecessor["name"]
            checkout = _git(target, "checkout", name)
            if checkout.returncode != 0:
                return _ko(f"git checkout failed: {_detail(checkout)}")
            if remote and _remote_branch(target, remote, name):
                refresh = _git(target, "merge", "--ff-only", f"{remote}/{name}")
                if refresh.returncode != 0:
                    return _ko(
                        f"predecessor branch '{name}' has diverged from "
                        f"'{remote}/{name}'"
                    )
            add = _run(["gh", "stack", "add", branch], target)
            if add.returncode != 0:
                return _ko(f"gh stack add failed: {_detail(add)}")
            return _ok(stack={"mode": "add", "predecessor": name})

    checkout = _git(target, "checkout", base)
    if checkout.returncode != 0:
        return _ko(f"git checkout failed: {_detail(checkout)}")
    init = _run(["gh", "stack", "init", branch, "--base", base], target)
    if init.returncode != 0:
        return _ko(f"gh stack init failed: {_detail(init)}")
    return _ok(stack={"mode": "init", "base": base})


def git_prepare(
    target: Path,
    feature: str,
    *,
    initiative: str | None = None,
    remote: str | None = None,
    base: str | None = None,
    prefix: str = "feature",
    approved: bool = False,
) -> Result:
    """Prepare the feature branch (or epic stack layer) from an updated base."""
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    if prefix not in BRANCH_PREFIXES:
        return _ko(
            f"invalid branch prefix '{prefix}': choose from "
            f"{', '.join(BRANCH_PREFIXES)}"
        )
    if not FEATURE_NAME_RE.match(feature):
        return _ko(
            f"invalid feature name '{feature}': must match "
            "^[a-z0-9][a-z0-9_-]*$"
        )
    target = Path(target).resolve()
    status = _git(target, "status", "--porcelain")
    if status.returncode != 0:
        return _ko(f"not a git repository: {_detail(status)}")
    if status.stdout.strip():
        return _ko("working tree is dirty")

    chosen_remote = remote
    if chosen_remote is None:
        remotes_result = _git(target, "remote")
        if remotes_result.returncode != 0:
            return _ko(f"git remote failed: {_detail(remotes_result)}")
        remotes = [line.strip() for line in remotes_result.stdout.splitlines() if line.strip()]
        if len(remotes) > 1:
            return _ko("multiple remotes configured; pass --remote")
        if len(remotes) == 1:
            chosen_remote = remotes[0]
        elif base is None and not any(
            _local_branch(target, candidate) for candidate in DEFAULT_BRANCHES
        ):
            return _ko(
                "no git remote configured and no base branch specified"
            )

    if chosen_remote is not None:
        fetch = _git(target, "fetch", chosen_remote)
        if fetch.returncode != 0:
            return _ko(f"git fetch failed: {_detail(fetch)}")

    if base is None:
        resolved_base, error = _resolve_base(target, chosen_remote)
        if error or resolved_base is None:
            return _ko(error or "ambiguous or missing base branch")
    else:
        resolved_base = base
        if not _local_branch(target, resolved_base) and not (
            chosen_remote and _remote_branch(target, chosen_remote, resolved_base)
        ):
            return _ko(f"base branch '{resolved_base}' does not exist")

    error = _update_base(target, resolved_base, chosen_remote)
    if error:
        return _ko(error)
    base_sha = _out(_git(target, "rev-parse", resolved_base))

    branch = f"{prefix}/{feature}"
    if _local_branch(target, branch):
        return _ko(f"branch {branch} already exists")

    stack: dict[str, Any] | None = None
    if initiative:
        extension = _run(["gh", "extension", "list"], target)
        listing = (extension.stdout or "") + (extension.stderr or "")
        if extension.returncode != 0 or "gh-stack" not in listing:
            return _ko("gh-stack extension not installed")
        stack_ok, stack_payload = _prepare_stack(
            target, branch, resolved_base, chosen_remote
        )
        if not stack_ok:
            return False, stack_payload
        stack = stack_payload.get("stack")
    else:
        checkout = _git(target, "checkout", "-b", branch)
        if checkout.returncode != 0:
            return _ko(f"git checkout failed: {_detail(checkout)}")

    head_sha = _out(_git(target, "rev-parse", "HEAD"))
    return _ok(
        branch=branch,
        base=resolved_base,
        remote=chosen_remote,
        base_sha=base_sha,
        head_sha=head_sha,
        stack=stack,
    )


def git_commit(
    target: Path,
    message: str,
    *,
    files: list[str] | None = None,
    files_from_stdin: bool = False,
    staged: bool = False,
    all_tracked: bool = False,
    create_branch: str | None = None,
    approved: bool = False,
) -> Result:
    """Stage the approved paths and create the atomic commit.

    When `create_branch` is provided, safely create and switch to that new
    local branch from HEAD (preserving the staged changes) before committing.
    """
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    first_line = message.splitlines()[0] if message else ""
    if not CONVENTIONAL_RE.match(first_line):
        return _ko("commit message does not follow conventional commit format")
    modes = [bool(files), files_from_stdin, staged, all_tracked]
    if sum(modes) != 1:
        return _ko(
            "specify exactly one of --files, --files-from-stdin, --staged or "
            "--all-tracked"
        )
    if files_from_stdin:
        files = [
            line.strip() for line in sys.stdin.read().splitlines() if line.strip()
        ]
        if not files:
            return _ko("--files-from-stdin received no paths")

    target = Path(target).resolve()
    if create_branch is not None:
        if not create_branch or create_branch.startswith("-"):
            return _ko(f"invalid branch name '{create_branch}'")
        if create_branch in _protected_branches(target):
            return _ko(f"refusing to create protected branch '{create_branch}'")
        valid_ref = _git(target, "check-ref-format", "--branch", create_branch)
        if valid_ref.returncode != 0:
            return _ko(f"invalid branch name '{create_branch}'")
        if _local_branch(target, create_branch):
            return _ko(f"branch {create_branch} already exists")

    if staged:
        add = None
    elif files:
        add = _git(target, "add", "--", *files)
    else:
        add = _git(target, "add", "-u")
    if add is not None and add.returncode != 0:
        return _ko(f"git add failed: {_detail(add)}")

    staged = _git(target, "diff", "--cached", "--name-only")
    if staged.returncode != 0:
        return _ko(f"git diff --cached failed: {_detail(staged)}")
    if not staged.stdout.strip():
        return _ko("nothing staged to commit")

    if create_branch is not None:
        checkout = _git(target, "checkout", "-b", create_branch)
        if checkout.returncode != 0:
            return _ko(f"git checkout failed: {_detail(checkout)}")

    commit = _git(target, "commit", "-m", message)
    if commit.returncode != 0:
        return _ko(f"git commit failed: {_detail(commit)}")

    sha = _out(_git(target, "rev-parse", "HEAD"))
    branch = _out(_git(target, "branch", "--show-current"))
    return _ok(sha=sha, branch=branch, message=message)


def _merged_pr_number(target: Path, branch: str) -> int | None:
    """Return a merged PR number when `branch` has a merged PR and no open PR."""
    listed = _run(
        [
            "gh",
            "pr",
            "list",
            "--head",
            branch,
            "--state",
            "all",
            "--json",
            "number,state",
        ],
        target,
    )
    if listed.returncode != 0:
        return None
    try:
        prs = json.loads(listed.stdout or "[]")
    except json.JSONDecodeError:
        return None
    if not isinstance(prs, list):
        return None
    if any(isinstance(pr, dict) and pr.get("state") == "OPEN" for pr in prs):
        return None
    for pr in prs:
        if isinstance(pr, dict) and pr.get("state") == "MERGED":
            number = pr.get("number")
            if isinstance(number, int):
                return number
    return None


def git_push(
    target: Path,
    *,
    remote: str,
    stack: bool = False,
    approved: bool = False,
) -> Result:
    """Push the current branch; never a protected branch or merged-PR branch."""
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    target = Path(target).resolve()
    branch = _out(_git(target, "branch", "--show-current"))
    if not branch:
        return _ko("no current branch (detached HEAD)")
    if branch in _protected_branches(target):
        return _ko(f"refusing to push protected branch '{branch}'")
    if not stack:
        merged_pr = _merged_pr_number(target, branch)
        if merged_pr is not None:
            return _ko(
                f"branch '{branch}' already has a merged PR (#{merged_pr}); "
                "prepare a new branch from the updated base instead"
            )

    if stack:
        push = _run(["gh", "stack", "push", "--remote", remote], target)
    else:
        push = _git(target, "push", "-u", remote, branch)
    if push.returncode != 0:
        return _ko(f"push failed: {_detail(push)}")
    return _ok(remote=remote, branch=branch, stack=stack)


def _is_ancestor(target: Path, ancestor: str, descendant: str) -> bool:
    return (
        _git(
            target, "merge-base", "--is-ancestor", ancestor, descendant
        ).returncode
        == 0
    )


def _trunk_branches(target: Path) -> list[str]:
    return [name for name in DEFAULT_BRANCHES if _local_branch(target, name)]


def _nearest_unmerged_parent_features(
    target: Path, branch: str
) -> list[tuple[str, str]]:
    """Return nearest local `feature/<parent>` ancestors of HEAD outside trunk."""
    refs = _git(
        target, "for-each-ref", "--format=%(refname:short)", "refs/heads/feature/"
    )
    if refs.returncode != 0:
        return []
    trunk = _trunk_branches(target)
    candidates: list[tuple[str, str, int]] = []
    for ref in _out(refs).splitlines():
        ref = ref.strip()
        if not ref or ref == branch:
            continue
        parent = ref.removeprefix("feature/")
        if not parent or "/" in parent:
            continue
        if not _is_ancestor(target, ref, "HEAD"):
            continue
        if any(_is_ancestor(target, ref, trunk_ref) for trunk_ref in trunk):
            continue
        count = _git(target, "rev-list", "--count", f"{ref}..HEAD")
        try:
            distance = int(_out(count)) if count.returncode == 0 else 0
        except ValueError:
            distance = 0
        candidates.append((parent, ref, distance))
    if not candidates:
        return []
    nearest_distance = min(item[2] for item in candidates)
    nearest = [
        (parent, ref)
        for parent, ref, distance in candidates
        if distance == nearest_distance
    ]
    nearest.sort(key=lambda item: item[0])
    return nearest


def _configured_paths(target: Path) -> tuple[str, str]:
    config = _read_config(target)
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    feature_list = paths.get("feature_list")
    progress = paths.get("progress")
    feature_list = (
        feature_list.strip("/")
        if isinstance(feature_list, str) and feature_list.strip("/")
        else "feature_list.json"
    )
    progress = (
        progress.strip("/")
        if isinstance(progress, str) and progress.strip("/")
        else "progress"
    )
    return feature_list, progress


def _parent_done_error(
    target: Path, parent: str, ref: str, feature_list_path: str
) -> str | None:
    shown = _git(target, "show", f"{ref}:{feature_list_path}")
    if shown.returncode != 0:
        return None
    try:
        document = json.loads(shown.stdout)
    except json.JSONDecodeError:
        return f"parent branch '{ref}' has unreadable {feature_list_path}"
    if isinstance(document, dict):
        entries = document.get("features")
    else:
        entries = document
    if not isinstance(entries, list):
        return f"parent branch '{ref}' has invalid {feature_list_path}"
    entry = next(
        (
            item
            for item in entries
            if isinstance(item, dict) and item.get("name") == parent
        ),
        None,
    )
    if entry is None:
        return f"parent feature '{parent}' is not listed in {feature_list_path}"
    status = entry.get("status")
    if status != "done":
        return (
            f"parent feature '{parent}' is not done "
            f"(status: '{status}')"
        )
    return None


def _parent_artifacts_error(
    target: Path, parent: str, ref: str, progress_path: str
) -> str | None:
    listed = _git(
        target, "ls-tree", "-r", "--name-only", ref, "--", f"{progress_path}/"
    )
    if listed.returncode != 0:
        return None
    names = set(line.strip() for line in _out(listed).splitlines() if line.strip())
    artifacts = (
        f"{progress_path}/spec_{parent}.md",
        f"{progress_path}/tests_{parent}.md",
        f"{progress_path}/impl_{parent}.md",
        f"{progress_path}/review_{parent}.md",
        f"{progress_path}/tests_{parent}.lock.json",
        f"{progress_path}/active/{parent}.md",
    )
    for artifact in artifacts:
        if artifact in names:
            return (
                f"parent branch '{ref}' has leftover progress artifact "
                f"'{artifact}'"
            )
    return None


def _has_open_pr(target: Path, branch: str) -> bool:
    listed = _run(
        [
            "gh",
            "pr",
            "list",
            "--head",
            branch,
            "--state",
            "open",
            "--json",
            "number,url",
        ],
        target,
    )
    if listed.returncode != 0:
        return False
    try:
        prs = json.loads(listed.stdout or "[]")
    except json.JSONDecodeError:
        return False
    return isinstance(prs, list) and any(isinstance(pr, dict) for pr in prs)


def _parent_feature_guard_error(
    target: Path, branch: str, base: str | None, stack: bool
) -> str | None:
    parents = _nearest_unmerged_parent_features(target, branch)
    if not parents:
        return None
    feature_list_path, progress_path = _configured_paths(target)
    for parent, ref in parents:
        error = _parent_done_error(target, parent, ref, feature_list_path)
        if error:
            return error
        error = _parent_artifacts_error(target, parent, ref, progress_path)
        if error:
            return error
    if stack:
        return None
    trunk = set(DEFAULT_BRANCHES)
    if base in trunk:
        parent_branch = parents[0][1]
        return (
            f"branch contains unmerged commits from '{parent_branch}'; "
            f"target '{parent_branch}' as --base or use --stack"
        )
    for _, parent_branch in parents:
        if base == parent_branch and not _has_open_pr(target, parent_branch):
            return (
                f"parent branch '{parent_branch}' has no open PR; "
                "open the parent PR before opening a stacked PR"
            )
    return None


def git_pr(
    target: Path,
    *,
    title: str,
    body_file: Path,
    base: str | None = None,
    remote: str | None = None,
    stack: bool = False,
    approved: bool = False,
) -> Result:
    """Open the PR (or submit the stack) and verify its metadata."""
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    if not CONVENTIONAL_RE.match(title):
        return _ko("PR title does not follow conventional commit format")

    target = Path(target).resolve()
    body_path = Path(body_file).expanduser()
    if not body_path.is_absolute():
        body_path = target / body_path
    body_path = body_path.resolve()
    if not body_path.is_file():
        return _ko(f"PR body file not found: {body_path}")
    if not body_path.read_text(encoding="utf-8").strip():
        return _ko(f"PR body file is empty: {body_path}")

    branch = _out(_git(target, "branch", "--show-current"))
    if not branch:
        return _ko("no current branch (detached HEAD)")
    if not stack and not base:
        return _ko("--base is required without --stack")
    parent_error = _parent_feature_guard_error(target, branch, base, stack)
    if parent_error:
        return _ko(parent_error)

    if stack:
        if not remote:
            return _ko("--remote is required with --stack")
        submit = _run(
            ["gh", "stack", "submit", "--auto", "--open", "--remote", remote],
            target,
        )
        if submit.returncode == 9:
            return _ko("stacked PRs are not enabled on repository")
        if submit.returncode != 0:
            return _ko(f"gh stack submit failed: {_detail(submit)}")
        view = _run(["gh", "pr", "view", "--json", "number"], target)
        if view.returncode != 0:
            return _ko(f"gh pr view failed: {_detail(view)}")
        try:
            number = json.loads(view.stdout).get("number")
        except json.JSONDecodeError:
            number = None
        if number is None:
            return _ko("no PR found for the current branch")
        edit = _run(
            [
                "gh",
                "pr",
                "edit",
                str(number),
                "--title",
                title,
                "--body-file",
                str(body_path),
            ],
            target,
        )
        if edit.returncode != 0:
            return _ko(f"gh pr edit failed: {_detail(edit)}")
    else:
        create = _run(
            [
                "gh",
                "pr",
                "create",
                "--base",
                base or "",
                "--head",
                branch,
                "--title",
                title,
                "--body-file",
                str(body_path),
            ],
            target,
        )
        if create.returncode != 0:
            return _ko(f"gh pr create failed: {_detail(create)}")

    verify = _run(
        [
            "gh",
            "pr",
            "view",
            "--json",
            "state,baseRefName,headRefName,url,title",
        ],
        target,
    )
    if verify.returncode != 0:
        return _ko(f"gh pr view failed: {_detail(verify)}")
    try:
        data = json.loads(verify.stdout)
    except json.JSONDecodeError:
        return _ko("gh pr view returned invalid JSON")
    if not isinstance(data, dict):
        return _ko("gh pr view returned invalid metadata")
    return _ok(
        state=data.get("state"),
        base=data.get("baseRefName"),
        head=data.get("headRefName"),
        url=data.get("url"),
        title=data.get("title"),
    )


def git_sync_stack(
    target: Path, *, remote: str, approved: bool = False
) -> Result:
    """Reconcile a stack with GitHub; abort on conflict/divergence."""
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    target = Path(target).resolve()
    sync = _run(["gh", "stack", "sync", "--remote", remote], target)
    output = (sync.stdout or "") + (sync.stderr or "")
    if sync.returncode == 3 or "Sync aborted" in output:
        return _ko("stack sync aborted due to conflict or divergence")
    if sync.returncode != 0:
        return _ko(f"gh stack sync failed: {_detail(sync)}")
    return _ok(remote=remote, stack=True)


def _branch_worktree(target: Path, branch: str) -> Path | None:
    """Return the worktree path where `branch` is checked out, if any."""
    listing = _git(target, "worktree", "list", "--porcelain")
    if listing.returncode != 0:
        current = _out(_git(target, "branch", "--show-current"))
        return target if current == branch else None
    current_path: Path | None = None
    for line in (listing.stdout or "").splitlines():
        if line.startswith("worktree "):
            current_path = Path(line[len("worktree "):]).resolve()
        elif line.startswith("branch ") and line[len("branch "):].strip() == (
            f"refs/heads/{branch}"
        ):
            return current_path
    return None


def _sync_main_safe_to_align(
    target: Path, remote_ref: str, branch: str
) -> bool:
    """True when local `branch` carries no unmerged work beyond `remote_ref`."""
    if _git(target, "diff", "--quiet", remote_ref, branch).returncode == 0:
        return True

    cherry = _git(target, "cherry", remote_ref, branch)
    if cherry.returncode == 0 and not any(
        line.startswith("+") for line in (cherry.stdout or "").splitlines()
    ):
        return True

    merge_tree = _git(
        target, "merge-tree", "--write-tree", remote_ref, branch
    )
    if merge_tree.returncode != 0:
        return False
    lines = [
        line.strip()
        for line in (merge_tree.stdout or "").splitlines()
        if line.strip()
    ]
    if not lines:
        return False
    remote_tree = _git(target, "rev-parse", f"{remote_ref}^{{tree}}")
    return remote_tree.returncode == 0 and lines[0] == _out(remote_tree)


def git_sync_main(
    target: Path,
    *,
    remote: str | None = None,
    branch: str | None = None,
    approved: bool = False,
) -> Result:
    """Fast-forward or squash-merge-align a local branch to its remote."""
    if not approved:
        return _ko("explicit user approval (--approved) is required")
    target = Path(target).resolve()
    status = _git(target, "status", "--porcelain")
    if status.returncode != 0:
        return _ko(f"not a git repository: {_detail(status)}")
    if status.stdout.strip():
        return _ko("working tree is dirty")

    remotes_result = _git(target, "remote")
    if remotes_result.returncode != 0:
        return _ko(f"git remote failed: {_detail(remotes_result)}")
    remotes = [
        line.strip()
        for line in (remotes_result.stdout or "").splitlines()
        if line.strip()
    ]
    if remote is not None:
        if remote not in remotes:
            return _ko(f"remote '{remote}' is not configured")
        chosen_remote = remote
    else:
        if not remotes:
            return _ko("no git remote configured")
        if len(remotes) > 1:
            return _ko("multiple remotes configured; pass --remote")
        chosen_remote = remotes[0]

    fetch = _git(target, "fetch", chosen_remote)
    if fetch.returncode != 0:
        return _ko(f"git fetch failed: {_detail(fetch)}")

    if branch is None:
        resolved, error = _resolve_base(target, chosen_remote)
        if error or resolved is None:
            return _ko(error or "ambiguous or missing base branch")
    else:
        if branch.startswith("-") or _git(
            target, "check-ref-format", "--branch", branch
        ).returncode != 0:
            return _ko(f"invalid branch name '{branch}'")
        resolved = branch

    if not _local_branch(target, resolved):
        return _ko(f"local branch '{resolved}' does not exist")
    remote_ref = f"{chosen_remote}/{resolved}"
    if not _remote_branch(target, chosen_remote, resolved):
        return _ko(f"remote branch '{remote_ref}' does not exist")

    old_sha = _out(_git(target, "rev-parse", f"refs/heads/{resolved}"))
    remote_sha = _out(
        _git(target, "rev-parse", f"refs/remotes/{chosen_remote}/{resolved}")
    )
    if old_sha == remote_sha:
        return _ok(
            remote=chosen_remote,
            branch=resolved,
            mode="up_to_date",
            old_sha=old_sha,
            new_sha=old_sha,
        )

    worktree = _branch_worktree(target, resolved)
    if worktree is not None and worktree != target:
        return _ko(
            f"branch '{resolved}' is checked out in another worktree: "
            f"{worktree}"
        )
    checked_out_here = worktree == target

    if _git(
        target, "merge-base", "--is-ancestor", resolved, remote_ref
    ).returncode == 0:
        if checked_out_here:
            update = _git(target, "merge", "--ff-only", remote_ref)
        else:
            update = _git(target, "branch", "-f", resolved, remote_ref)
        if update.returncode != 0:
            return _ko(f"fast-forward failed: {_detail(update)}")
        return _ok(
            remote=chosen_remote,
            branch=resolved,
            mode="fast_forward",
            old_sha=old_sha,
            new_sha=_out(_git(target, "rev-parse", f"refs/heads/{resolved}")),
        )

    if not _sync_main_safe_to_align(target, remote_ref, resolved):
        return _ko(
            f"local branch '{resolved}' has unmerged changes not present in "
            f"'{remote_ref}'"
        )

    if checked_out_here:
        update = _git(target, "reset", "--hard", remote_ref)
    else:
        update = _git(target, "branch", "-f", resolved, remote_ref)
    if update.returncode != 0:
        return _ko(f"squash-merge alignment failed: {_detail(update)}")
    return _ok(
        remote=chosen_remote,
        branch=resolved,
        mode="squash_aligned",
        old_sha=old_sha,
        new_sha=_out(_git(target, "rev-parse", f"refs/heads/{resolved}")),
    )


def _emit(ok: bool, payload: dict[str, Any], json_mode: bool) -> int:
    if json_mode:
        if ok:
            document = {"status": "OK", **payload}
        else:
            document = {"status": "KO", "reason": payload.get("reason", "")}
        print(json.dumps(document, indent=2))
    elif ok:
        print("OK")
        print(json.dumps(payload, indent=2))
    else:
        print(f"KO: {payload.get('reason', 'unknown error')}")
    return 0 if ok else 1


def _common() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--target", default=".", help="target repository")
    common.add_argument(
        "--approved",
        action="store_true",
        help="the human explicitly approved this operation",
    )
    common.add_argument("--json", action="store_true", help="print pure JSON")
    return common


def _add_commands(sub: argparse._SubParsersAction) -> None:
    common = _common()

    prepare = sub.add_parser(
        "prepare",
        parents=[common],
        help="update the base branch and create the feature branch",
    )
    prepare.add_argument("feature_pos", nargs="?", help="feature name")
    prepare.add_argument("--feature", dest="feature_opt", help="feature name")
    prepare.add_argument("--initiative", help="epic name; build a gh stack")
    prepare.add_argument("--remote")
    prepare.add_argument("--base")
    prepare.add_argument(
        "--prefix",
        default="feature",
        choices=BRANCH_PREFIXES,
        help="branch name prefix (default: feature)",
    )

    commit = sub.add_parser(
        "commit", parents=[common], help="stage and create the atomic commit"
    )
    commit.add_argument("--message", "-m", required=True)
    commit.add_argument("--files", nargs="+")
    commit.add_argument(
        "--files-from-stdin",
        action="store_true",
        help="read newline-delimited paths from stdin",
    )
    commit.add_argument(
        "--staged",
        action="store_true",
        help="commit already-staged index entries without running git add",
    )
    commit.add_argument("--all-tracked", action="store_true")
    commit.add_argument(
        "--create-branch",
        help="create and switch to a new local branch from HEAD before committing",
    )

    push = sub.add_parser(
        "push", parents=[common], help="push the current branch"
    )
    push.add_argument("--remote", required=True)
    push.add_argument("--stack", action="store_true")

    pr = sub.add_parser(
        "pr", parents=[common], help="open or update the pull request"
    )
    pr.add_argument("--title", required=True)
    pr.add_argument("--body-file", required=True)
    pr.add_argument("--base")
    pr.add_argument("--remote")
    pr.add_argument("--stack", action="store_true")

    sync_stack = sub.add_parser(
        "sync-stack",
        parents=[common],
        help="reconcile a gh stack with GitHub",
    )
    sync_stack.add_argument("--remote", required=True)

    sync_main = sub.add_parser(
        "sync-main",
        parents=[common],
        help="fast-forward or squash-merge-align the local base branch",
    )
    sync_main.add_argument("--remote")
    sync_main.add_argument("--branch")


def _dispatch(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    command = args.git_command
    if command == "prepare":
        feature = args.feature_opt or args.feature_pos
        if not feature:
            return _emit(False, {"reason": "feature name is required (--feature <name>)"}, args.json)
        ok, payload = git_prepare(
            target,
            feature,
            initiative=args.initiative,
            remote=args.remote,
            base=args.base,
            prefix=args.prefix,
            approved=args.approved,
        )
    elif command == "commit":
        ok, payload = git_commit(
            target,
            args.message,
            files=args.files,
            files_from_stdin=args.files_from_stdin,
            staged=args.staged,
            all_tracked=args.all_tracked,
            create_branch=args.create_branch,
            approved=args.approved,
        )
    elif command == "push":
        ok, payload = git_push(
            target,
            remote=args.remote,
            stack=args.stack,
            approved=args.approved,
        )
    elif command == "pr":
        ok, payload = git_pr(
            target,
            title=args.title,
            body_file=Path(args.body_file),
            base=args.base,
            remote=args.remote,
            stack=args.stack,
            approved=args.approved,
        )
    elif command == "sync-stack":
        ok, payload = git_sync_stack(
            target, remote=args.remote, approved=args.approved
        )
    elif command == "sync-main":
        ok, payload = git_sync_main(
            target,
            remote=args.remote,
            branch=args.branch,
            approved=args.approved,
        )
    else:
        ok, payload = _ko(f"unknown git command: {command}")
    return _emit(ok, payload, args.json)


def register(subparsers: argparse._SubParsersAction) -> None:
    """Register `harness git ...` on the main CLI parser."""
    git = subparsers.add_parser(
        "git", help="deterministic git/GitHub operations (approval-gated)"
    )
    sub = git.add_subparsers(dest="git_command", required=True)
    _add_commands(sub)
    git.set_defaults(func=_dispatch)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="git_ops", description="Deterministic git/GitHub operations"
    )
    sub = parser.add_subparsers(dest="git_command", required=True)
    _add_commands(sub)
    args = parser.parse_args(argv)
    return _dispatch(args)


if __name__ == "__main__":
    sys.exit(main())
