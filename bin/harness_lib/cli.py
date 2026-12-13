"""Command-line interface for the harness installer."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .constants import HARNESS_VERSION, ROOT
from .install import detect_mode, install, parse_with, read_config, warn_divergent_shared


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    if target == ROOT:
        print("This is the harness source repository (self-hosted).")
        print("Shared assets are already in place. Run ./init.sh to verify.")
        return 0
    if target.exists() and not target.is_dir():
        raise SystemExit(f"target is not a directory: {target}")
    name = args.name or target.name
    description = args.description or "TODO: describe this project."
    install(
        target,
        args.mode,
        name,
        description,
        force_project=args.force,
        force_shared=args.force,
        with_optional=parse_with(args.with_),
    )
    print("\nNext:")
    print("  1. Fill AGENTS.md and the *-project.md siblings; inherited docs stay read-only.")
    print("  2. Fill harness.config.json checks, .agents/*.md and run ./init.sh.")
    print("  3. In OpenCode, use /next-feature to start the next pending feature.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    mode = detect_mode(target)
    if mode is None:
        raise SystemExit(f"not a harness target: {target}")
    if mode == "self":
        print("This is the harness source repository; nothing to sync.")
        return 0
    config = read_config(target)
    name = config.get("project") or target.name
    description = config.get("description") or "TODO: describe this project."
    if mode == "vendor":
        warn_divergent_shared(target)
    install(
        target,
        mode,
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
    command = [sys.executable, str(validator), str(target)]
    if args.run_checks:
        command.append("--run-checks")
    if args.strict:
        command.append("--strict")
    return subprocess.run(command).returncode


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

    args = parser.parse_args()
    return args.func(args)
