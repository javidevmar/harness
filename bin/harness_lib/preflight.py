"""Pre-reviewer mechanical checks for an SDD feature.

Subcommands:
    harness preflight <feature> [--target DIR] [--skip-init] [--json]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any

from .test_lock import FEATURE_NAME_RE, SPEC_DIR_RE, lock_path, verify_lock

UNCHECKED_TASK_RE = re.compile(r"^\s*-\s*\[\s\]\s*(T\d+)\b.*$", re.MULTILINE)
CHECKED_TASK_RE = re.compile(r"^\s*-\s*\[[xX]\]\s*T\d+\b", re.MULTILINE)
TEST_DIRS = {"tests", "test", "__tests__"}
TEST_BASENAME_PATTERNS = ("test_*.py", "*_test.py", "*.test.*", "*.spec.*")


def _read_config(target: Path) -> dict[str, Any]:
    path = target / "harness.config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _specs_name(target: Path) -> str:
    config = _read_config(target)
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    raw = paths.get("specs", "specs")
    return raw if isinstance(raw, str) and raw else "specs"


def _spec_dirs(target: Path, feature: str) -> list[Path]:
    specs = target / _specs_name(target)
    if not specs.is_dir():
        return []
    found: list[Path] = []
    for child in sorted(specs.iterdir()):
        if not child.is_dir() or not SPEC_DIR_RE.match(child.name):
            continue
        if child.name.split("_", 1)[1] == feature:
            found.append(child)
    return found


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1]
    return value


def _changed_paths(target: Path) -> tuple[list[str] | None, str | None]:
    """Return changed paths relative to HEAD, or (None, reason) if not a repo."""
    status = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=target,
        check=False,
        capture_output=True,
        text=True,
    )
    if status.returncode != 0:
        return None, "not a git repository; changed-test coverage skipped"
    changed: set[str] = set()
    for line in status.stdout.splitlines():
        if len(line) < 4:
            continue
        raw = line[3:].strip()
        if " -> " in raw:
            old, new = raw.split(" -> ", 1)
            changed.add(_unquote(old))
            changed.add(_unquote(new))
        else:
            changed.add(_unquote(raw))
    for args in (
        ["git", "diff", "--name-only", "HEAD"],
        ["git", "diff", "--cached", "--name-only"],
    ):
        result = subprocess.run(
            args,
            cwd=target,
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                if line.strip():
                    changed.add(_unquote(line))
    return sorted(path for path in changed if path), None


def _is_test_path(path: str, feature: str, specs_name: str) -> bool:
    pure = PurePosixPath(path)
    parts = pure.parts
    if not parts:
        return False
    if any(part in TEST_DIRS for part in parts[:-1]):
        return True
    name = parts[-1]
    if any(fnmatch.fnmatchcase(name, pattern) for pattern in TEST_BASENAME_PATTERNS):
        return True
    return (
        name == "tests.md"
        and len(parts) == 3
        and parts[0] == specs_name
        and bool(SPEC_DIR_RE.match(parts[1]))
        and parts[1].split("_", 1)[1] == feature
    )


def _manifest_lists(target: Path, feature: str) -> tuple[set[str], set[str]]:
    try:
        path = lock_path(target, feature)
    except ValueError:
        return set(), set()
    if not path.is_file():
        return set(), set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return set(), set()
    if not isinstance(data, dict):
        return set(), set()
    raw_files = data.get("files")
    files = (
        {key for key in raw_files if isinstance(key, str)}
        if isinstance(raw_files, dict)
        else set()
    )
    raw_deleted = data.get("deleted")
    deleted = (
        {item for item in raw_deleted if isinstance(item, str)}
        if isinstance(raw_deleted, list)
        else set()
    )
    return files, deleted


def check_tasks(target: Path, feature: str) -> dict[str, Any]:
    tasks_files = [
        spec_dir / "tasks.md"
        for spec_dir in _spec_dirs(target, feature)
        if (spec_dir / "tasks.md").is_file()
    ]
    if not tasks_files:
        return {
            "name": "tasks",
            "ok": True,
            "detail": "no spec tasks.md found; nothing to check",
        }
    issues: list[str] = []
    checked = 0
    for path in tasks_files:
        text = path.read_text(encoding="utf-8")
        checked += len(CHECKED_TASK_RE.findall(text))
        relative = path.relative_to(target).as_posix()
        for match in UNCHECKED_TASK_RE.finditer(text):
            line = match.group(0).strip()
            issues.append(f"{relative}: {match.group(1)} unchecked ({line})")
    if issues:
        return {
            "name": "tasks",
            "ok": False,
            "detail": f"{len(issues)} unchecked task(s)",
            "issues": issues,
        }
    return {
        "name": "tasks",
        "ok": True,
        "detail": f"all tasks checked ({checked})",
    }


def check_test_lock(target: Path, feature: str) -> dict[str, Any]:
    issues = list(verify_lock(target, feature))
    manifest_files, manifest_deleted = _manifest_lists(target, feature)
    changed, note = _changed_paths(target)
    changed_tests: list[str] = []
    if changed is None:
        detail = (
            f"{len(issues)} lock discrepancy(ies); {note}"
            if issues
            else f"test lock valid; {note}"
        )
    else:
        specs_name = _specs_name(target)
        for path in changed:
            if not _is_test_path(path, feature, specs_name):
                continue
            changed_tests.append(path)
            if path not in manifest_files and path not in manifest_deleted:
                issues.append(f"uncovered test file not in lock manifest: {path}")
        detail = (
            f"test lock valid; {len(changed_tests)} changed test file(s) covered"
        )
    if issues:
        return {
            "name": "test_lock",
            "ok": False,
            "detail": f"{len(issues)} test-lock issue(s)",
            "issues": issues,
        }
    return {"name": "test_lock", "ok": True, "detail": detail}


def check_init(target: Path, skip_init: bool) -> dict[str, Any]:
    if skip_init:
        return {
            "name": "init",
            "ok": True,
            "skipped": True,
            "detail": "skipped (--skip-init)",
        }
    init_script = target / "init.sh"
    if not init_script.is_file():
        return {
            "name": "init",
            "ok": False,
            "detail": "init.sh not found",
            "issues": [f"missing {init_script}"],
        }
    result = subprocess.run(
        ["bash", str(init_script), "--strict"],
        cwd=target,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return {"name": "init", "ok": True, "detail": "./init.sh --strict exit 0"}
    output = (result.stdout + result.stderr).strip()
    lines = [line for line in output.splitlines() if line.strip()]
    return {
        "name": "init",
        "ok": False,
        "detail": f"./init.sh --strict failed (exit {result.returncode})",
        "issues": lines[-10:],
    }


def run_preflight(
    target: Path, feature: str, skip_init: bool = False
) -> dict[str, Any]:
    checks = [
        check_tasks(target, feature),
        check_test_lock(target, feature),
        check_init(target, skip_init),
    ]
    ok = all(check["ok"] for check in checks)
    return {
        "status": "OK" if ok else "KO",
        "feature": feature,
        "target": str(target),
        "checks": checks,
    }


def _cmd_preflight(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    if not FEATURE_NAME_RE.match(args.feature):
        message = (
            f"invalid feature name {args.feature!r}: must match "
            "^[a-z0-9][a-z0-9_-]*$"
        )
        if args.json:
            print(json.dumps({"status": "KO", "reason": message}, indent=2))
        else:
            print(f"KO: {message}")
        return 1
    document = run_preflight(target, args.feature, args.skip_init)
    if args.json:
        print(json.dumps(document, indent=2))
    else:
        for check in document["checks"]:
            if check.get("skipped"):
                tag = "SKIP"
            else:
                tag = "PASS" if check["ok"] else "FAIL"
            print(f"[{tag}] {check['name']}: {check['detail']}")
            for issue in check.get("issues", []):
                print(f"  - {issue}")
        if document["status"] == "OK":
            print("OK: preflight passed")
        else:
            failed = sum(1 for check in document["checks"] if not check["ok"])
            print(f"KO: preflight failed ({failed} of {len(document['checks'])} checks)")
    return 0 if document["status"] == "OK" else 1


def register(subparsers: argparse._SubParsersAction) -> None:
    """Register `harness preflight <feature>` on the main CLI parser."""
    preflight = subparsers.add_parser(
        "preflight",
        help="run pre-reviewer checks (tasks, test lock coverage, ./init.sh --strict)",
    )
    preflight.add_argument("feature")
    preflight.add_argument("--target", default=".")
    preflight.add_argument(
        "--skip-init", action="store_true", help="skip ./init.sh --strict"
    )
    preflight.add_argument("--json", action="store_true", help="print pure JSON")
    preflight.set_defaults(func=_cmd_preflight)
