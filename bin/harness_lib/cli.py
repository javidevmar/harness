"""Command-line interface for the harness installer."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import feature_sources, git_ops, merge_driver, preflight, worktree
from .constants import HARNESS_VERSION, ROOT, TEMPLATES, VALID_RUNNERS
from .install import (
    detect_mode,
    install,
    parse_runners,
    parse_with,
    read_config,
    warn_divergent_shared,
    warn_vendor_sync_git_state,
)
from .test_lock import create_lock, verify_lock


def _invalid_runners() -> SystemExit:
    return SystemExit(
        'harness.config.json: set "runners" to a non-empty list of unique '
        f"values from: {', '.join(VALID_RUNNERS)}"
    )


def _prompt_runners() -> list[str]:
    print("Choose at least one runner:")
    for index, runner in enumerate(VALID_RUNNERS, start=1):
        print(f"  {index}. {runner}")
    while True:
        try:
            answer = input("runners (comma-separated): ")
        except EOFError:
            raise SystemExit(
                "--runners is required in non-interactive mode "
                f"(choose one or more of: {', '.join(VALID_RUNNERS)})"
            ) from None
        try:
            return parse_runners([answer])
        except SystemExit as exc:
            print(exc)


def _resolve_runners(values: list[str]) -> list[str]:
    if values:
        return parse_runners(values)
    if sys.stdin.isatty():
        return _prompt_runners()
    raise SystemExit(
        "--runners is required in non-interactive mode "
        f"(choose one or more of: {', '.join(VALID_RUNNERS)})"
    )


def _require_source_checkout(command: str) -> None:
    if not TEMPLATES.is_dir():
        raise SystemExit(
            f"harness {command} must be run from the machine-installed harness CLI "
            "pointing at the harness source repository."
        )


def cmd_init(args: argparse.Namespace) -> int:
    _require_source_checkout("init")
    target = Path(args.target).expanduser().resolve()
    if target == ROOT:
        print("This is the harness source repository (self-hosted).")
        print("Shared assets are already in place. Run ./init.sh to verify.")
        return 0
    if target.exists() and not target.is_dir():
        raise SystemExit(f"target is not a directory: {target}")
    runners = _resolve_runners(args.runners)
    name = args.name or target.name
    description = args.description or "TODO: describe this project."
    install(
        target,
        args.mode,
        runners,
        name,
        description,
        force_project=args.force,
        force_shared=args.force,
        with_optional=parse_with(args.with_),
    )
    print("\nNext:")
    print(f"  Runners: {', '.join(runners)}")
    print("  1. Fill AGENTS.md and the *-project.md siblings; inherited docs stay read-only.")
    print("  2. Fill harness.config.json checks, .agents/*.md and run ./init.sh.")
    print("  3. Start the next pending feature with your runner's leader agent.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    _require_source_checkout("sync")
    target = Path(args.target).expanduser().resolve()
    mode = detect_mode(target)
    if mode is None:
        raise SystemExit(f"not a harness target: {target}")
    if mode == "self":
        print("This is the harness source repository; nothing to sync.")
        return 0
    config = read_config(target)
    raw_runners = config.get("runners")
    if (
        not isinstance(raw_runners, list)
        or not raw_runners
        or not all(isinstance(item, str) for item in raw_runners)
        or len(set(raw_runners)) != len(raw_runners)
        or any(item not in VALID_RUNNERS for item in raw_runners)
    ):
        raise _invalid_runners()
    runners = parse_runners(raw_runners)
    name = config.get("project") or target.name
    description = config.get("description") or "TODO: describe this project."
    if mode == "vendor":
        warn_vendor_sync_git_state(target, config)
        warn_divergent_shared(target, runners)
    install(
        target,
        mode,
        runners,
        name,
        description,
        force_project=False,
        force_shared=True,
        with_optional=[],
    )
    print("\nShared assets refreshed. Project-owned files were not overwritten.")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    if target == ROOT:
        validator = ROOT / "bin" / "validate.py"
    else:
        validator = target / ".harness" / "bin" / "validate.py"
    if not validator.is_file():
        raise SystemExit(
            f"validator not found: {validator}. Run harness init/sync first."
        )
    command = [sys.executable, str(validator), str(target), "--doctor-checks"]
    if args.run_checks:
        command.append("--run-checks")
    if args.strict:
        command.append("--strict")
    return subprocess.run(command, check=False).returncode


def cmd_lock_create(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    try:
        path = create_lock(
            target, args.feature, args.files, args.deleted, reason=args.reason
        )
    except ValueError as exc:
        print(f"KO: {exc}")
        return 1
    print(f"OK: {path}")
    return 0


def cmd_lock_verify(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    problems = verify_lock(target, args.feature)
    if not problems:
        print("OK: test lock is valid")
        return 0
    for problem in problems:
        print(f"[FAIL] {problem}")
    print(f"KO: {len(problems)} test lock discrepancy(ies)")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Install, link, sync or diagnose the portable SDD harness.",
    )
    parser.add_argument("--version", action="version", version=f"harness {HARNESS_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="install the harness in a target repository")
    init.add_argument("target", nargs="?", default=".")
    init.add_argument("--name", help="project name (defaults to the target folder)")
    init.add_argument("--description", help="one-line project description")
    init.add_argument("--mode", choices=["link", "vendor"], default="link")
    init.add_argument(
        "--runners",
        action="append",
        default=[],
        help=(
            "runner integrations to install (repeatable or comma-separated): "
            f"{', '.join(VALID_RUNNERS)}"
        ),
    )
    init.add_argument(
        "--with",
        dest="with_",
        action="append",
        default=[],
        help="optional docs to copy: data-model,data-sources",
    )
    init.add_argument("--force", action="store_true", help="overwrite project files")
    init.set_defaults(func=cmd_init)

    sync = sub.add_parser("sync", help="refresh shared assets in a target")
    sync.add_argument("target", nargs="?", default=".")
    sync.set_defaults(func=cmd_sync)

    doctor = sub.add_parser("doctor", help="validate a target installation")
    doctor.add_argument("target", nargs="?", default=".")
    doctor.add_argument("--run-checks", action="store_true")
    doctor.add_argument("--strict", action="store_true")
    doctor.set_defaults(func=cmd_doctor)

    lock = sub.add_parser(
        "test-lock", help="create or verify the immutable test handoff"
    )
    lock_sub = lock.add_subparsers(dest="lock_command", required=True)
    lock_create = lock_sub.add_parser(
        "create",
        help="hash the test files and write the lock",
        description=(
            "Hash the test files and write "
            "progress/tests_<feature>.lock.json."
        ),
        epilog=(
            "Flags: <feature> --files F [F ...] [--deleted D ...] "
            "[--reason TEXT] [--target DIR]. "
            "progress/tests_<feature>.md and specs/<NNN>_<feature>/tests.md "
            "are hashed automatically (there are no --handoff or --overwrite "
            "flags; create overwrites the manifest in place). Recreating an "
            "existing lock requires --reason \"<why>\" and belongs exclusively "
            "to test-generator."
        ),
    )
    lock_create.add_argument("feature")
    lock_create.add_argument("--files", nargs="+", required=True)
    lock_create.add_argument("--deleted", nargs="+", default=[])
    lock_create.add_argument(
        "--reason",
        help=(
            "why test-generator is recreating an existing lock "
            "(required when the lock already exists)"
        ),
    )
    lock_create.add_argument("--target", default=".")
    lock_create.set_defaults(func=cmd_lock_create)
    lock_verify = lock_sub.add_parser(
        "verify", help="check the test files against the lock"
    )
    lock_verify.add_argument("feature")
    lock_verify.add_argument("--target", default=".")
    lock_verify.set_defaults(func=cmd_lock_verify)

    git_ops.register(sub)
    merge_driver.register(sub)
    worktree.register(sub)
    feature_sources.register(sub)
    preflight.register(sub)

    args = parser.parse_args()
    return args.func(args)
