"""Deterministic worktree creation and cleanup for the harness CLI.

Subcommands:
    create  create an isolated worktree under the worktrees root, copy the
            configured local-only files (e.g. `.env`) and run `setup`
    clean   prune stale worktrees and remove clean linked worktrees whose
            branch is already merged into the default branch
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

Result = tuple[bool, dict[str, Any]]
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
DEFAULT_BRANCHES = ("development", "main", "master")


def _run(args: list[str], cwd: Path, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(
            args, 124, exc.stdout or "", f"command timed out after {timeout}s"
        )
    except OSError as exc:
        return subprocess.CompletedProcess(args, 127, "", str(exc))


def _out(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stdout or "").strip()


def _detail(result: subprocess.CompletedProcess[str]) -> str:
    return ((result.stderr or "") + (result.stdout or "")).strip() or "no output"


def _git(target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(["git", *args], target)


def _ok(**payload: Any) -> Result:
    return True, payload


def _ko(reason: str, **extra: Any) -> Result:
    return False, {"reason": reason, **extra}


def _default_root() -> Path:
    configured = os.environ.get("HARNESS_WORKTREES_ROOT")
    return Path(configured or "~/.agents/worktrees").expanduser().resolve()


def _read_config(target: Path) -> dict[str, Any]:
    path = target / "harness.config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _safe_relative(repo_root: Path, relative: Any) -> Path | None:
    """Resolve a relative path inside repo_root, rejecting escapes."""
    if not isinstance(relative, str) or not relative.strip():
        return None
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        return None
    root = repo_root.resolve()
    candidate = repo_root / rel
    try:
        resolved = candidate.resolve(strict=False)
        resolved.relative_to(root)
    except (OSError, ValueError):
        return None
    if resolved == root:
        return None
    return candidate


def _normalize_commands(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    commands: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, str) and item.strip():
            commands.append(
                {"name": item, "command": item, "timeout": None}
            )
            continue
        if not isinstance(item, dict):
            continue
        command = item.get("command")
        if not isinstance(command, str) or not command.strip():
            continue
        timeout = item.get("timeout")
        if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
            timeout = None
        commands.append(
            {
                "name": item.get("name") or command,
                "command": command,
                "timeout": timeout,
            }
        )
    return commands


def _local_branch(target: Path, branch: str) -> bool:
    return (
        _git(target, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode
        == 0
    )


def _worktree_entries(target: Path) -> tuple[list[dict[str, str]], str | None]:
    listed = _git(target, "worktree", "list", "--porcelain")
    if listed.returncode != 0:
        return [], _detail(listed)
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for raw in (listed.stdout or "").splitlines():
        line = raw.rstrip()
        if not line:
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    if current:
        entries.append(current)
    return entries, None


def worktree_create(
    target: Path,
    name: str,
    *,
    base: str | None = None,
    branch: str | None = None,
    root: str | None = None,
    skip_setup: bool = False,
) -> Result:
    """Create a git worktree, copy worktree_copy paths and run setup."""
    if not NAME_RE.match(name):
        return _ko(
            f"invalid worktree name '{name}': must match ^[a-z0-9][a-z0-9_-]*$"
        )
    target = Path(target).expanduser().resolve()
    inside = _git(target, "rev-parse", "--show-toplevel")
    if inside.returncode != 0:
        return _ko(f"not a git repository: {_detail(inside)}")
    repo_root = Path(_out(inside)).resolve()

    root_path = (
        Path(root).expanduser().resolve() if root else _default_root()
    )
    dest = root_path / repo_root.name / name
    if dest.exists() or dest.is_symlink():
        return _ko(f"worktree destination already exists: {dest}")

    branch_name = branch or f"feature/{name}"
    if not branch_name or branch_name.startswith("-"):
        return _ko(f"invalid branch name '{branch_name}'")
    valid = _git(repo_root, "check-ref-format", "--branch", branch_name)
    if valid.returncode != 0:
        return _ko(f"invalid branch name '{branch_name}'")

    if base is not None:
        verify_base = _git(
            repo_root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"
        )
        if verify_base.returncode != 0:
            return _ko(f"base ref '{base}' does not exist")
        base_ref = base
    else:
        base_ref = "HEAD"
        if (
            _git(
                repo_root,
                "rev-parse",
                "--verify",
                "--quiet",
                "HEAD^{commit}",
            ).returncode
            != 0
        ):
            base_ref = ""
            for candidate in DEFAULT_BRANCHES:
                if _local_branch(repo_root, candidate):
                    base_ref = candidate
                    break
            if not base_ref:
                return _ko("cannot resolve base ref (repository has no commits)")

    base_sha_result = _git(
        repo_root, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"
    )
    if base_sha_result.returncode != 0:
        return _ko(f"cannot resolve base ref '{base_ref}'")
    base_sha = _out(base_sha_result)

    entries, error = _worktree_entries(repo_root)
    if error:
        return _ko(f"git worktree list failed: {error}")
    branch_ref = f"refs/heads/{branch_name}"
    for entry in entries:
        if entry.get("branch") == branch_ref:
            return _ko(
                f"branch {branch_name} is already checked out in worktree "
                f"{entry.get('worktree')}"
            )

    dest.parent.mkdir(parents=True, exist_ok=True)
    if _local_branch(repo_root, branch_name):
        added = _git(
            repo_root, "worktree", "add", str(dest), branch_name
        )
    else:
        added = _git(
            repo_root,
            "worktree",
            "add",
            "-b",
            branch_name,
            str(dest),
            base_sha,
        )
    if added.returncode != 0:
        return _ko(f"git worktree add failed: {_detail(added)}")

    config = _read_config(target)
    if not config:
        config = _read_config(repo_root)

    copied: list[str] = []
    skipped: list[str] = []
    declared = config.get("worktree_copy")
    if not isinstance(declared, list):
        declared = []
    for relative in declared:
        source = _safe_relative(repo_root, relative)
        if source is None:
            return _ko(
                f"invalid worktree_copy path '{relative}': must stay inside the repository"
            )
        if not source.exists() and not source.is_symlink():
            notice = f"worktree_copy path missing, skipping: {relative}"
            print(f"[warn]   {notice}", file=sys.stderr)
            skipped.append(str(relative))
            continue
        destination = dest / Path(relative)
        try:
            if source.is_dir():
                shutil.copytree(
                    source,
                    destination,
                    dirs_exist_ok=True,
                    symlinks=True,
                )
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        except OSError as exc:
            return _ko(f"failed to copy '{relative}' into worktree: {exc}")
        copied.append(Path(relative).as_posix())

    setup_commands = _normalize_commands(config.get("setup"))
    ran: list[str] = []
    if not skip_setup:
        for command in setup_commands:
            result = _run(
                ["bash", "-c", command["command"]],
                dest,
                timeout=command["timeout"],
            )
            if result.returncode != 0:
                return _ko(
                    f"setup command '{command['name']}' failed "
                    f"(exit {result.returncode}): {_detail(result)}"
                )
            ran.append(command["command"])

    return _ok(
        path=str(dest.resolve()),
        branch=branch_name,
        base=base if base is not None else base_ref,
        copied=copied,
        skipped=skipped,
        setup=ran,
        setup_skipped=skip_setup,
    )


def _default_branch(target: Path) -> str | None:
    for candidate in DEFAULT_BRANCHES:
        if _local_branch(target, candidate):
            return candidate
    return None


def worktree_clean(
    target: Path,
    *,
    root: str | None = None,
    dry_run: bool = False,
    approved: bool = False,
) -> Result:
    """Remove clean merged/stale linked worktrees; refuse dirty ones."""
    if not approved and not dry_run:
        return _ko("explicit user approval (--approved) or --dry-run is required")
    target = Path(target).expanduser().resolve()
    if _git(target, "rev-parse", "--git-dir").returncode != 0:
        return _ko(f"not a git repository: {target}")

    mutable = approved and not dry_run
    root_path = Path(root).expanduser().resolve() if root else None
    toplevel_result = _git(target, "rev-parse", "--show-toplevel")
    active = (
        Path(_out(toplevel_result)).resolve()
        if toplevel_result.returncode == 0 and _out(toplevel_result)
        else target
    )

    entries, error = _worktree_entries(target)
    if error:
        return _ko(f"git worktree list failed: {error}")

    default_branch = _default_branch(target)
    removed: list[str] = []
    would_remove: list[str] = []
    skipped: list[dict[str, str]] = []
    candidates: list[tuple[Path, str | None, bool]] = []
    errors: list[str] = []

    for index, entry in enumerate(entries):
        if index == 0 or "bare" in entry:
            continue
        raw_path = entry.get("worktree")
        if not raw_path:
            continue
        path = Path(raw_path).expanduser()
        resolved = path.resolve(strict=False)
        if resolved == active or resolved == target:
            continue
        if root_path is not None:
            try:
                resolved.relative_to(root_path)
            except ValueError:
                continue
        branch_ref = entry.get("branch", "")
        branch = (
            branch_ref.removeprefix("refs/heads/")
            if branch_ref.startswith("refs/heads/")
            else None
        )
        missing = not path.exists() or "prunable" in entry
        if missing:
            candidates.append((path, branch, True))
            continue

        status = _git(path, "status", "--porcelain")
        if status.returncode != 0:
            skipped.append(
                {
                    "path": str(resolved),
                    "branch": branch or "",
                    "reason": "git status failed",
                }
            )
            continue
        if status.stdout.strip():
            skipped.append(
                {
                    "path": str(resolved),
                    "branch": branch or "",
                    "reason": "dirty",
                }
            )
            continue

        merged = bool(
            branch
            and default_branch
            and _git(
                target, "merge-base", "--is-ancestor", branch, default_branch
            ).returncode
            == 0
        )
        if merged:
            candidates.append((path, branch, False))
        else:
            skipped.append(
                {
                    "path": str(resolved),
                    "branch": branch or "",
                    "reason": (
                        "detached HEAD"
                        if not branch
                        else "branch not merged"
                    ),
                }
            )

    for path, branch, missing in candidates:
        display = str(path.resolve(strict=False))
        if not mutable:
            would_remove.append(display)
            continue
        if missing:
            continue
        removed_worktree = _git(target, "worktree", "remove", str(path))
        if removed_worktree.returncode != 0:
            errors.append(
                f"git worktree remove failed for {path}: "
                f"{_detail(removed_worktree)}"
            )
            skipped.append(
                {
                    "path": display,
                    "branch": branch or "",
                    "reason": "remove failed",
                }
            )
        else:
            removed.append(display)

    if mutable:
        pruned = _git(target, "worktree", "prune")
        if pruned.returncode != 0:
            errors.append(f"git worktree prune failed: {_detail(pruned)}")
        else:
            for path, _branch, missing in candidates:
                if missing:
                    removed.append(str(path.resolve(strict=False)))

    payload = {
        "dry_run": dry_run,
        "default_branch": default_branch,
        "removed": removed,
        "would_remove": would_remove,
        "skipped": skipped,
    }
    if errors:
        return _ko("; ".join(errors), **payload)
    return _ok(**payload)


def _emit_create(ok: bool, payload: dict[str, Any], json_mode: bool) -> int:
    if json_mode:
        document = (
            {"status": "OK", **payload}
            if ok
            else {"status": "KO", "reason": payload.get("reason", "")}
        )
        print(json.dumps(document, indent=2))
    elif ok:
        print("OK")
        print(f"worktree: {payload['path']}")
        print(f"branch: {payload['branch']}")
        print(f"base: {payload['base']}")
        print("copied: " + (", ".join(payload["copied"]) or "(none)"))
        if payload["skipped"]:
            print("skipped: " + ", ".join(payload["skipped"]))
        if payload["setup_skipped"]:
            print("setup: (skipped)")
        else:
            print("setup: " + ("; ".join(payload["setup"]) or "(none)"))
    else:
        print(f"KO: {payload.get('reason', 'unknown error')}")
    return 0 if ok else 1


def _emit_clean(ok: bool, payload: dict[str, Any], json_mode: bool) -> int:
    if json_mode:
        document = (
            {"status": "OK", **payload}
            if ok
            else {"status": "KO", **payload}
        )
        print(json.dumps(document, indent=2))
    elif ok:
        print("OK")
        if payload["dry_run"]:
            print("dry run: no changes made")
        for path in payload["removed"]:
            print(f"removed: {path}")
        for path in payload["would_remove"]:
            print(f"would remove: {path}")
        for item in payload["skipped"]:
            print(
                f"skipped: {item['path']} "
                f"({item['reason']})"
            )
        if not (
            payload["removed"]
            or payload["would_remove"]
            or payload["skipped"]
        ):
            print("no removable worktrees")
    else:
        for item in payload.get("skipped", []):
            print(f"skipped: {item['path']} ({item['reason']})")
        for path in payload.get("removed", []):
            print(f"removed: {path}")
        print(f"KO: {payload.get('reason', 'unknown error')}")
    return 0 if ok else 1


def _cmd_create(args: argparse.Namespace) -> int:
    ok, payload = worktree_create(
        Path(args.target),
        args.name,
        base=args.base,
        branch=args.branch,
        root=args.root,
        skip_setup=args.skip_setup,
    )
    return _emit_create(ok, payload, args.json)


def _cmd_clean(args: argparse.Namespace) -> int:
    ok, payload = worktree_clean(
        Path(args.target),
        root=args.root,
        dry_run=args.dry_run,
        approved=args.approved,
    )
    return _emit_clean(ok, payload, args.json)


def register(subparsers: argparse._SubParsersAction) -> None:
    """Register `harness worktree ...` on the main CLI parser."""
    worktree = subparsers.add_parser(
        "worktree", help="deterministic git worktree creation and cleanup"
    )
    sub = worktree.add_subparsers(dest="worktree_command", required=True)

    create = sub.add_parser(
        "create", help="create a worktree, copy local files and run setup"
    )
    create.add_argument("name")
    create.add_argument("--base")
    create.add_argument("--branch")
    create.add_argument("--target", default=".")
    create.add_argument("--root")
    create.add_argument("--skip-setup", action="store_true")
    create.add_argument("--json", action="store_true")
    create.set_defaults(func=_cmd_create)

    clean = sub.add_parser(
        "clean", help="remove clean merged/stale linked worktrees"
    )
    clean.add_argument("--target", default=".")
    clean.add_argument("--root")
    clean.add_argument("--dry-run", action="store_true")
    clean.add_argument("--approved", action="store_true")
    clean.add_argument("--json", action="store_true")
    clean.set_defaults(func=_cmd_clean)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="worktree", description="Deterministic git worktree operations"
    )
    sub = parser.add_subparsers(dest="worktree_command", required=True)
    # Reuse register by wrapping a dummy subparser-less parser is awkward;
    # call handlers through a small local parser mirror instead.
    create = sub.add_parser("create")
    create.add_argument("name")
    create.add_argument("--base")
    create.add_argument("--branch")
    create.add_argument("--target", default=".")
    create.add_argument("--root")
    create.add_argument("--skip-setup", action="store_true")
    create.add_argument("--json", action="store_true")
    create.set_defaults(func=_cmd_create)
    clean = sub.add_parser("clean")
    clean.add_argument("--target", default=".")
    clean.add_argument("--root")
    clean.add_argument("--dry-run", action="store_true")
    clean.add_argument("--approved", action="store_true")
    clean.add_argument("--json", action="store_true")
    clean.set_defaults(func=_cmd_clean)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
