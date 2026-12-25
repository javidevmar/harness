#!/usr/bin/env python3
"""Validate an SDD harness installation and optionally run project checks.

Usage:
    python3 validate.py [ROOT] [--run-checks] [--strict]

The validator is deliberately dependency-free (Python standard library only).
It checks the hard structural rules of the harness; judgement rules live in
`.agents/skills/review-checklist/SKILL.md` and the reviewer agent.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

sys.dont_write_bytecode = True

DEFAULT_STATUSES = {"pending", "spec_ready", "in_progress", "done", "blocked"}
FEATURE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lock_path(target: Path, feature_name: str, progress_dir: Path) -> Path:
    """Return the test-lock manifest path for a feature."""
    return progress_dir / f"tests_{feature_name}.lock.json"


def verify_lock(target: Path, feature_name: str, progress_dir: Path) -> list[str]:
    """Return human-readable test-lock discrepancies; empty list means valid."""
    root = target.resolve()
    path = lock_path(root, feature_name, progress_dir)
    if not path.is_file():
        return [f"lock file not found: {path.relative_to(root).as_posix()}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return [f"lock file is unreadable: {exc}"]
    if not isinstance(data, dict):
        return ["lock file is not a JSON object"]

    problems: list[str] = []
    handoff = data.get("handoff_path")
    expected_handoff = data.get("handoff_sha256")
    if isinstance(expected_handoff, str):
        if not isinstance(handoff, str) or not handoff:
            problems.append("INVALID: handoff_sha256 without handoff_path")
        else:
            handoff_path = root / handoff
            if not handoff_path.is_file():
                problems.append(f"MISSING: {handoff} (handoff)")
            elif sha256_file(handoff_path) != expected_handoff:
                problems.append(f"MODIFIED: {handoff} (handoff)")

    files = data.get("files")
    if isinstance(files, dict):
        for relative, expected in sorted(files.items()):
            if not isinstance(relative, str) or not isinstance(expected, str):
                problems.append("INVALID: files entry must map path to sha256")
                continue
            file_path = root / relative
            if not file_path.is_file():
                problems.append(f"MISSING: {relative}")
            elif sha256_file(file_path) != expected:
                problems.append(f"MODIFIED: {relative}")

    deleted = data.get("deleted")
    if isinstance(deleted, list):
        for relative in deleted:
            if isinstance(relative, str) and (root / relative).exists():
                problems.append(f"RESURRECTED: {relative}")
    return problems
SPEC_DIR_RE = re.compile(r"^\d{3}_[a-z0-9][a-z0-9_-]*$")
SPEC_FILES = {"requirements", "design", "tasks", "tests"}
PROJECT_SIBLINGS = {
    ".agents/specs.md": ".agents/specs-project.md",
    ".agents/skills/review-checklist/SKILL.md": ".agents/checkpoints-project.md",
}
REQUIREMENT_RE = re.compile(r"^##\s+R(\d+)\b", re.MULTILINE)
TASK_RE = re.compile(r"^-\s+\[[ xX]\]\s+T(\d+)\b", re.MULTILINE)
UNCHECKED_TASK_RE = re.compile(r"^-\s+\[\s\]\s+T\d+\b", re.MULTILINE)
REQUIREMENT_REF_RE = re.compile(r"\bR(\d+)\b")
REQUIREMENT_RANGE_RE = re.compile(r"\bR(\d+)\s*[–-]\s*R(\d+)\b")
SLICE_HEADING_RE = re.compile(r"^##\s+Slice\b", re.MULTILINE | re.IGNORECASE)
SLICE_LABELS = ("entry point", "layers", "demo", "enabler")
DEPENDENCIES_HEADING_RE = re.compile(
    r"^##\s+Dependencies\b", re.MULTILINE | re.IGNORECASE
)
DEPENDENCY_LABELS = ("new dependency", "existing dependencies", "consent")
VALID_RUNNERS = {"t3-code", "antigravity", "opencode", "generic"}
VALID_ROLES = {
    "leader",
    "spec_author",
    "test_generator",
    "implementer",
    "reviewer",
}
VALID_TIERS = {"reasoning", "coding", "fast"}
VALID_EFFORTS = {"quick", "standard", "complex"}
VALID_THOUGHT_LEVELS = {"low", "medium", "high", "xhigh", "minimal"}
VALID_FEATURE_SOURCES = {"repo", "obsidian-kanban", "notion", "jira"}
FEATURE_SOURCE_REQUIRED = {
    "obsidian-kanban": "path",
    "notion": "database_id",
    "jira": "base_url",
}
CHECKPOINT_PLACEHOLDER = "(Add the first project-specific review checkpoint here.)"
THOUGHT_LEVEL_DOC_RE = re.compile(
    r"[\"'`]?thought_level[\"'`]?\s*[:=]\s*[\"'`]?([A-Za-z0-9_-]+)"
)


def referenced_requirements(text: str) -> set[int]:
    """Collect R<n> references, expanding ranges such as R1–R3."""
    referenced: set[int] = set()
    for start, end in REQUIREMENT_RANGE_RE.findall(text):
        first, last = int(start), int(end)
        if first <= last and last - first <= 100:
            referenced.update(range(first, last + 1))
    referenced.update(int(value) for value in REQUIREMENT_REF_RE.findall(text))
    return referenced

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
GREEN = "\033[0;32m" if USE_COLOR else ""
YELLOW = "\033[0;33m" if USE_COLOR else ""
RED = "\033[0;31m" if USE_COLOR else ""
CYAN = "\033[0;36m" if USE_COLOR else ""
RESET = "\033[0m" if USE_COLOR else ""


class Report:
    def __init__(self) -> None:
        self.failures = 0
        self.warnings = 0

    def section(self, title: str) -> None:
        print(f"\n{CYAN}-- {title} {RESET}")

    def ok(self, message: str) -> None:
        print(f"{GREEN}[OK]{RESET}    {message}")

    def warn(self, message: str) -> None:
        self.warnings += 1
        print(f"{YELLOW}[WARN]{RESET}  {message}")

    def fail(self, message: str) -> None:
        self.failures += 1
        print(f"{RED}[FAIL]{RESET}  {message}")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON: {exc}") from exc


def queue_enabled(config: dict[str, Any]) -> bool:
    """Targets use a feature queue by default; the harness source repo opts out."""
    return config.get("feature_queue", True) is not False


def project_sibling(relative: str) -> str | None:
    """Return the project-owned sibling of an inherited doc that has one."""
    return PROJECT_SIBLINGS.get(relative)


def installed_target(root: Path) -> bool:
    """The harness source repo has no `.harness`, so it needs no siblings."""
    harness_dir = root / ".harness"
    return harness_dir.exists() or harness_dir.is_symlink()


def normalize_commands(items: Any) -> list[dict[str, Any]]:
    """Accept strings or {name, command, required, timeout} objects."""
    if not isinstance(items, list):
        return []
    commands: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, str) and item.strip():
            commands.append(
                {"name": item, "command": item, "required": True, "timeout": None}
            )
            continue
        if not isinstance(item, dict):
            continue
        command = item.get("command")
        if not isinstance(command, str) or not command.strip():
            continue
        timeout = item.get("timeout")
        if not isinstance(timeout, int) or timeout <= 0:
            timeout = None
        commands.append(
            {
                "name": item.get("name") or command,
                "command": command,
                "required": item.get("required", True) is not False,
                "timeout": timeout,
            }
        )
    return commands


def run_commands(
    root: Path, commands: list[dict[str, Any]], label: str, report: Report
) -> None:
    if not commands:
        return
    for command in commands:
        report.section(f"{label}: {command['name']}")
        print(f"$ {command['command']}")
        try:
            result = subprocess.run(
                ["bash", "-c", command["command"]],
                cwd=root,
                timeout=command["timeout"],
            )
        except subprocess.TimeoutExpired:
            message = f"{label} '{command['name']}' timed out after {command['timeout']}s"
            if command["required"]:
                report.fail(message)
            else:
                report.warn(message)
            continue
        except OSError as exc:
            message = f"{label} '{command['name']}' could not run: {exc}"
            if command["required"]:
                report.fail(message)
            else:
                report.warn(message)
            continue

        if result.returncode == 0:
            report.ok(f"{label} '{command['name']}' passed")
        else:
            message = f"{label} '{command['name']}' failed (exit {result.returncode})"
            if command["required"]:
                report.fail(message)
            else:
                report.warn(message)


def check_required_files(root: Path, config: dict[str, Any], report: Report) -> None:
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    agents = paths.get("agents", ".agents")
    progress = paths.get("progress", "progress")
    specs = paths.get("specs", "specs")
    feature_list = paths.get("feature_list", "feature_list.json")

    required = [
        "AGENTS.md",
        "harness.config.json",
        "init.sh",
        f"{agents}/specs.md",
        f"{agents}/architecture.md",
        f"{agents}/conventions.md",
        f"{agents}/environment.md",
        ".agents/skills/README.md",
        ".agents/skills/review-checklist/SKILL.md",
        ".agents/skills/sdd-spec/SKILL.md",
        ".agents/skills/tdd-handoff/SKILL.md",
        ".agents/skills/epic-workflow/SKILL.md",
        ".agents/skills/session-close/SKILL.md",
        ".agents/skills/harness-sync/SKILL.md",
        ".agents/skills/gh-stack/SKILL.md",
        ".agents/skills/gh-stack/LICENSE",
        ".agents/skills/gh-stack/references/commands.md",
        ".agents/skills/gh-stack/references/stack-design.md",
        ".agents/skills/gh-stack/references/troubleshooting.md",
        f"{specs}/_template/requirements.md",
        f"{specs}/_template/design.md",
        f"{specs}/_template/tasks.md",
    ]
    runners = config.get("runners")
    active = (
        {item for item in runners if isinstance(item, str)}
        if isinstance(runners, list)
        else set()
    )
    if active & {"t3-code", "antigravity"}:
        required.append(".agents/skills/harness-orchestrator/SKILL.md")
    if "opencode" in active:
        required.extend(
            [
                "opencode.json",
                ".opencode/agents/leader.md",
                ".opencode/agents/spec-author.md",
                ".opencode/agents/test-generator.md",
                ".opencode/agents/implementer.md",
                ".opencode/agents/reviewer.md",
                ".opencode/commands/next-feature.md",
                ".opencode/commands/close-session.md",
            ]
        )
    if queue_enabled(config):
        required.extend(
            [feature_list, f"{progress}/current.md", f"{progress}/history.md"]
        )
    if installed_target(root):
        required.extend(PROJECT_SIBLINGS.values())

    missing = 0
    for relative in required:
        if (root / relative).is_file():
            continue
        missing += 1
        report.fail(f"missing required file: {relative}")
    if missing == 0:
        report.ok(f"required files present ({len(required)})")

    for relative in (
        "AGENTS.md",
        f"{agents}/specs.md",
        ".agents/skills/review-checklist/SKILL.md",
    ):
        path = root / relative
        if path.is_file() and not path.read_text(encoding="utf-8").strip():
            report.fail(f"file is empty: {relative}")


def validate_structure(
    root: Path, config: dict[str, Any], report: Report
) -> None:
    """Cheap layout/name checks; documentation is verified by review, not tests."""
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    specs_dir = root / paths.get("specs", "specs")
    if not specs_dir.is_dir():
        return
    problems = 0
    for child in sorted(specs_dir.iterdir()):
        if not child.is_dir() or child.name == "_template":
            continue
        if not SPEC_DIR_RE.match(child.name):
            report.fail(
                f"specs/{child.name}: folder must be '<NNN>_<snake_case name>'"
            )
            problems += 1
            continue
        if child.name.startswith("000_"):
            report.fail(f"specs/{child.name}: feature ids start at 001")
            problems += 1
        for item in sorted(child.iterdir()):
            if item.is_dir():
                report.fail(f"specs/{child.name}/{item.name}: unexpected directory")
                problems += 1
            elif (
                item.suffix == ".md"
                and item.stem not in SPEC_FILES
                and not item.stem.endswith("-project")
            ):
                report.warn(f"specs/{child.name}/{item.name}: unexpected spec file")
    if problems == 0:
        report.ok("spec folders follow <NNN>_<name>")


def validate_shared_docs(root: Path, report: Report) -> None:
    """Inherited docs are read-only; project additions use `-project` siblings."""
    harness_dir = root / ".harness"
    if harness_dir.is_symlink():
        report.ok("shared docs are symlinked into the harness source (read-only)")
        return
    marker_path = harness_dir / "VENDOR"
    if not marker_path.is_file():
        report.ok("not an installed target (harness source)")
        return
    try:
        marker = read_json(marker_path)
    except ValueError as exc:
        report.fail(str(exc))
        return
    shared = marker.get("shared") if isinstance(marker, dict) else None
    if not isinstance(shared, dict) or not shared:
        report.warn("no shared-file manifest; run `harness sync` to create it")
        return
    modified: list[str] = []
    for relative, expected in shared.items():
        path = root / relative
        if not path.is_file() or not isinstance(expected, str):
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            modified.append(relative)
    if not modified:
        report.ok(f"inherited docs unchanged ({len(shared)})")
        return
    for relative in sorted(modified):
        sibling = project_sibling(relative)
        if relative.startswith(".harness/") or sibling is None:
            hint = "run `harness sync` to restore it"
        else:
            hint = f"move project content to {sibling} and run `harness sync`"
        report.fail(f"inherited harness file was modified: {relative}; {hint}")


def validate_config(
    config: dict[str, Any], report: Report, require_checks: bool
) -> None:
    if not isinstance(config.get("project"), str) or not config["project"].strip():
        report.fail("harness.config.json: 'project' must be a non-empty string")

    version = config.get("harness_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 2:
        report.fail(
            "harness.config.json: 'harness_version' must be an integer >= 2"
        )

    runners = config.get("runners")
    if not isinstance(runners, list) or not runners:
        report.fail(
            'harness.config.json: "runners" must be a non-empty array'
        )
    else:
        invalid = [
            item
            for item in runners
            if not isinstance(item, str) or item not in VALID_RUNNERS
        ]
        if invalid:
            report.fail(
                "harness.config.json: invalid runner(s) "
                f"{invalid}; choose from: {', '.join(sorted(VALID_RUNNERS))}"
            )
        elif len(set(runners)) != len(runners):
            report.fail(
                'harness.config.json: "runners" must not contain duplicates'
            )
        else:
            report.ok(
                f"harness.config.json: runners {', '.join(runners)}"
            )

    checks = config.get("checks")
    if not isinstance(checks, list):
        report.fail("harness.config.json: 'checks' must be an array")
    else:
        normalized = normalize_commands(checks)
        if not normalized:
            message = (
                "harness.config.json: no checks configured; "
                "add at least one real project check before running the gate"
            )
            if require_checks:
                report.fail(message)
            else:
                report.warn(message)
        else:
            report.ok(f"harness.config.json: {len(normalized)} check(s) configured")

    setup = config.get("setup")
    if setup is not None and not isinstance(setup, list):
        report.fail("harness.config.json: 'setup' must be an array")

    worktree_copy = config.get("worktree_copy")
    if worktree_copy is not None:
        if not isinstance(worktree_copy, list):
            report.fail("harness.config.json: 'worktree_copy' must be an array")
        else:
            for item in worktree_copy:
                if not isinstance(item, str) or not item.strip():
                    report.fail(
                        "harness.config.json: worktree_copy entries "
                        "must be non-empty strings"
                    )
                    continue
                normalized = item.replace("\\", "/")
                parts = PurePosixPath(normalized).parts
                if (
                    Path(item).is_absolute()
                    or normalized.startswith("/")
                    or ".." in parts
                ):
                    report.fail(
                        "harness.config.json: worktree_copy path must be "
                        f"relative without '..': {item}"
                    )

    paths = config.get("paths")
    if paths is not None and not isinstance(paths, dict):
        report.fail("harness.config.json: 'paths' must be an object")

    agents = config.get("agents")
    if agents is not None and not isinstance(agents, dict):
        report.fail("harness.config.json: 'agents' must be an object")
    elif isinstance(agents, dict):
        max_in_progress = agents.get("max_features_in_progress", 1)
        if (
            not isinstance(max_in_progress, int)
            or isinstance(max_in_progress, bool)
            or max_in_progress < 1
        ):
            report.fail(
                "harness.config.json: agents.max_features_in_progress "
                "must be a positive integer"
            )
        roles = agents.get("roles")
        if roles is not None:
            if not isinstance(roles, dict):
                report.fail("harness.config.json: agents.roles must be an object")
            else:
                for role, settings in roles.items():
                    if role not in VALID_ROLES:
                        report.fail(
                            f"harness.config.json: agents.roles has unknown "
                            f"role '{role}'"
                        )
                        continue
                    if not isinstance(settings, dict):
                        report.fail(
                            f"harness.config.json: agents.roles.{role} "
                            "must be an object"
                        )
                        continue
                    tier = settings.get("tier")
                    if tier is not None and tier not in VALID_TIERS:
                        report.fail(
                            f"harness.config.json: agents.roles.{role}.tier "
                            "must be reasoning, coding or fast"
                        )
                    for key in ("model", "provider"):
                        value = settings.get(key)
                        if value is not None and not isinstance(value, str):
                            report.fail(
                                f"harness.config.json: agents.roles.{role}.{key} "
                                "must be a string"
                            )
                    options = settings.get("options")
                    if options is not None:
                        if not isinstance(options, dict):
                            report.fail(
                                f"harness.config.json: agents.roles.{role}.options "
                                "must be an object"
                            )
                        else:
                            for opt_key, opt_val in options.items():
                                if (
                                    not isinstance(opt_key, str)
                                    or not opt_key.strip()
                                    or not isinstance(opt_val, (str, bool))
                                ):
                                    report.fail(
                                        f"harness.config.json: agents.roles.{role}"
                                        f".options.{opt_key} must be a string or boolean"
                                    )
        tournament = agents.get("tournament")
        if tournament is not None:
            if not isinstance(tournament, dict):
                report.fail(
                    "harness.config.json: agents.tournament must be an object"
                )
            else:
                enabled = tournament.get("enabled")
                if enabled is not None and not isinstance(enabled, bool):
                    report.fail(
                        "harness.config.json: agents.tournament.enabled "
                        "must be a boolean"
                    )
                candidates = tournament.get("candidates")
                if candidates is not None and (
                    not isinstance(candidates, int)
                    or isinstance(candidates, bool)
                    or candidates < 1
                    or candidates > 3
                ):
                    report.fail(
                        "harness.config.json: agents.tournament.candidates "
                        "must be an integer between 1 and 3"
                    )
                efforts = tournament.get("efforts")
                if efforts is not None:
                    if not isinstance(efforts, list) or any(
                        not isinstance(item, str) or item not in VALID_EFFORTS
                        for item in efforts
                    ):
                        report.fail(
                            "harness.config.json: agents.tournament.efforts "
                            "must list values from quick, standard, complex"
                        )
                profiles = tournament.get("profiles")
                if profiles is not None:
                    if (
                        not isinstance(profiles, list)
                        or not profiles
                        or any(
                            not isinstance(item, str) or not item.strip()
                            for item in profiles
                        )
                    ):
                        report.fail(
                            "harness.config.json: agents.tournament.profiles "
                            "must be a non-empty array of strings"
                        )

    sdd = config.get("sdd")
    if sdd is not None and not isinstance(sdd, dict):
        report.fail("harness.config.json: 'sdd' must be an object")
    elif isinstance(sdd, dict) and not isinstance(sdd.get("default", True), bool):
        report.fail("harness.config.json: sdd.default must be a boolean")

    feature_queue = config.get("feature_queue")
    if feature_queue is not None and not isinstance(feature_queue, bool):
        report.fail("harness.config.json: 'feature_queue' must be a boolean")

    feature_source = config.get("feature_source")
    if feature_source is not None:
        validate_feature_source(feature_source, report)


def validate_feature_source(
    feature_source: Any, report: Report
) -> None:
    if not isinstance(feature_source, dict):
        report.fail("harness.config.json: 'feature_source' must be an object")
        return
    source_type = feature_source.get("type")
    if not isinstance(source_type, str) or source_type not in VALID_FEATURE_SOURCES:
        report.fail(
            "harness.config.json: feature_source.type must be one of: "
            + ", ".join(sorted(VALID_FEATURE_SOURCES))
        )
        return
    problems = 0
    required = FEATURE_SOURCE_REQUIRED.get(source_type)
    if required:
        value = feature_source.get(required)
        if not isinstance(value, str) or not value.strip():
            report.fail(
                "harness.config.json: feature_source."
                f"{required} must be a non-empty string for type "
                f"'{source_type}'"
            )
            problems += 1
    for key in (
        "path",
        "database_id",
        "token_env",
        "email_env",
        "api_base",
        "base_url",
        "project_key",
        "jql",
    ):
        if key not in feature_source or (key == required and problems):
            continue
        value = feature_source.get(key)
        if not isinstance(value, str) or not value.strip():
            report.fail(
                "harness.config.json: feature_source."
                f"{key} must be a non-empty string"
            )
            problems += 1
    status_map = feature_source.get("status_map")
    if status_map is not None:
        if not isinstance(status_map, dict):
            report.fail(
                "harness.config.json: feature_source.status_map must be an object"
            )
            problems += 1
        else:
            for key, value in status_map.items():
                if (
                    not isinstance(key, str)
                    or not key.strip()
                    or not isinstance(value, str)
                    or value not in DEFAULT_STATUSES
                ):
                    report.fail(
                        "harness.config.json: feature_source.status_map must map "
                        "non-empty status names to pending, spec_ready, "
                        "in_progress, done or blocked"
                    )
                    problems += 1
                    break
    field_map = feature_source.get("field_map")
    if field_map is not None:
        if not isinstance(field_map, dict):
            report.fail(
                "harness.config.json: feature_source.field_map must be an object"
            )
            problems += 1
        else:
            for key, value in field_map.items():
                if (
                    not isinstance(key, str)
                    or not key.strip()
                    or not isinstance(value, str)
                    or not value.strip()
                ):
                    report.fail(
                        "harness.config.json: feature_source.field_map must map "
                        "non-empty field names to non-empty strings"
                    )
                    problems += 1
                    break
    if problems == 0:
        report.ok(f"harness.config.json: feature_source {source_type}")


def validate_opencode(root: Path, report: Report) -> None:
    path = root / "opencode.json"
    if not path.is_file():
        return
    try:
        data = read_json(path)
    except ValueError as exc:
        report.fail(str(exc))
        return
    if not isinstance(data, dict):
        report.fail("opencode.json: expected a JSON object")
        return
    if data.get("default_agent") != "leader":
        report.warn("opencode.json: default_agent is not 'leader'")
    else:
        report.ok("opencode.json: default_agent is leader")


def validate_feature_list(
    root: Path, config: dict[str, Any], report: Report
) -> None:
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    feature_list_path = root / paths.get("feature_list", "feature_list.json")
    specs_dir = root / paths.get("specs", "specs")
    progress_dir = root / paths.get("progress", "progress")

    try:
        data = read_json(feature_list_path)
    except FileNotFoundError:
        report.fail(f"missing feature list: {feature_list_path}")
        return
    except ValueError as exc:
        report.fail(str(exc))
        return

    if not isinstance(data, dict):
        report.fail("feature_list.json: expected a JSON object")
        return

    project = data.get("project")
    if not isinstance(project, str) or not project.strip():
        report.fail("feature_list.json: 'project' must be a non-empty string")
    elif project != config.get("project"):
        report.warn(
            "feature_list.json project "
            f"'{project}' does not match harness.config.json "
            f"'{config.get('project')}'"
        )

    rules = data.get("rules") if isinstance(data.get("rules"), dict) else {}
    raw_allowed = rules.get("valid_status")
    if (
        isinstance(raw_allowed, list)
        and raw_allowed
        and all(isinstance(item, str) for item in raw_allowed)
    ):
        allowed = set(raw_allowed)
    else:
        allowed = set(DEFAULT_STATUSES)

    agents = config.get("agents") if isinstance(config.get("agents"), dict) else {}
    max_in_progress = agents.get("max_features_in_progress", 1)
    if not isinstance(max_in_progress, int) or max_in_progress < 1:
        max_in_progress = 1

    sdd = config.get("sdd") if isinstance(config.get("sdd"), dict) else {}
    sdd_default = sdd.get("default", True)
    if not isinstance(sdd_default, bool):
        sdd_default = True

    features = data.get("features")
    if not isinstance(features, list):
        report.fail("feature_list.json: 'features' must be an array")
        return
    if not features:
        report.warn("feature_list.json: the queue is empty")
        return

    seen_ids: set[int] = set()
    seen_names: set[str] = set()
    in_progress = 0
    failures_before = report.failures

    for index, feature in enumerate(features, start=1):
        if not isinstance(feature, dict):
            report.fail(f"feature #{index}: expected an object")
            continue

        feature_id = feature.get("id")
        name = feature.get("name")
        status = feature.get("status")
        label = f"feature {feature_id!r} ({name!r})"

        if (
            not isinstance(feature_id, int)
            or isinstance(feature_id, bool)
            or feature_id < 1
        ):
            report.fail(f"{label}: id must be a positive integer")
            continue
        if feature_id in seen_ids:
            report.fail(f"{label}: duplicate id")
        seen_ids.add(feature_id)

        if not isinstance(name, str) or not FEATURE_NAME_RE.match(name):
            report.fail(
                f"{label}: name must match ^[a-z0-9][a-z0-9_-]*$"
            )
            name_ok = False
        elif name in seen_names:
            report.fail(f"{label}: duplicate name")
            name_ok = False
        else:
            seen_names.add(name)
            name_ok = True

        if not isinstance(feature.get("title"), str) or not feature["title"].strip():
            report.fail(f"{label}: title must be a non-empty string")

        if not isinstance(status, str) or status not in allowed:
            report.fail(f"{label}: invalid status {status!r}")
            continue

        if status == "in_progress":
            in_progress += 1

        sdd_flag = feature.get("sdd", sdd_default)
        if not isinstance(sdd_flag, bool):
            report.fail(f"{label}: 'sdd' must be a boolean")
            sdd_flag = sdd_default

        effort = feature.get("effort", "standard")
        if not isinstance(effort, str) or effort not in VALID_EFFORTS:
            report.fail(
                f"{label}: 'effort' must be one of: quick, standard, complex"
            )
            effort = "standard"
        if effort == "quick":
            if feature.get("sdd") is True:
                report.fail(
                    f"{label}: effort 'quick' cannot be combined with sdd: true"
                )
            sdd_flag = False

        if status == "spec_ready" and not sdd_flag:
            report.fail(f"{label}: spec_ready requires sdd: true")

        acceptance = feature.get("acceptance")
        if status in {"pending", "in_progress", "done"} and not acceptance:
            if effort == "quick":
                report.fail(
                    f"{label}: effort 'quick' requires acceptance criteria"
                )
            else:
                report.warn(f"{label}: no acceptance criteria")

        if status == "blocked" and not feature.get("notes"):
            report.warn(f"{label}: blocked without a 'notes' reason")

        if status == "in_progress" and name_ok:
            lock = lock_path(root, name, progress_dir)
            if lock.is_file():
                for problem in verify_lock(root, name, progress_dir):
                    report.fail(f"{label}: test lock: {problem}")

        if not sdd_flag or status not in {"spec_ready", "in_progress", "done"}:
            continue
        if not name_ok:
            continue

        spec_dir = specs_dir / f"{feature_id:03d}_{name}"
        if not spec_dir.is_dir():
            report.fail(f"{label}: missing spec folder {spec_dir}")
            continue

        spec_files = {
            "requirements": spec_dir / "requirements.md",
            "design": spec_dir / "design.md",
            "tasks": spec_dir / "tasks.md",
        }
        missing = [key for key, path in spec_files.items() if not path.is_file()]
        for key in missing:
            report.fail(f"{label}: missing {spec_files[key]}")
        if missing:
            continue

        requirements_text = spec_files["requirements"].read_text(encoding="utf-8")
        design_text = spec_files["design"].read_text(encoding="utf-8")
        tasks_text = spec_files["tasks"].read_text(encoding="utf-8")

        requirement_ids = [int(value) for value in REQUIREMENT_RE.findall(requirements_text)]
        if not requirement_ids:
            report.fail(f"{label}: requirements.md has no '## R<n>' sections")
        if "MUST" not in requirements_text:
            report.warn(f"{label}: requirements.md has no MUST clause")
        if not design_text.strip():
            report.fail(f"{label}: design.md is empty")
        else:
            if not SLICE_HEADING_RE.search(design_text):
                report.fail(
                    f"{label}: design.md has no '## Slice' section"
                )
            lowered = design_text.lower()
            missing_labels = [
                needle for needle in SLICE_LABELS if needle not in lowered
            ]
            if missing_labels:
                report.fail(
                    f"{label}: design.md Slice is missing: "
                    f"{', '.join(missing_labels)}"
                )
            if not DEPENDENCIES_HEADING_RE.search(design_text):
                report.fail(
                    f"{label}: design.md has no '## Dependencies' section"
                )
            else:
                missing_dependency_labels = [
                    needle
                    for needle in DEPENDENCY_LABELS
                    if needle not in lowered
                ]
                if missing_dependency_labels:
                    report.fail(
                        f"{label}: design.md Dependencies is missing: "
                        f"{', '.join(missing_dependency_labels)}"
                    )

        task_ids = [int(value) for value in TASK_RE.findall(tasks_text)]
        if not task_ids:
            report.fail(f"{label}: tasks.md has no '- [ ] T<n>' tasks")

        if status == "done":
            unchecked = UNCHECKED_TASK_RE.findall(tasks_text)
            if unchecked:
                report.fail(
                    f"{label}: done feature still has {len(unchecked)} unchecked task(s)"
                )

        mentioned = referenced_requirements(tasks_text)
        for requirement_id in requirement_ids:
            if requirement_id not in mentioned:
                report.warn(
                    f"{label}: requirement R{requirement_id} is not referenced "
                    "by any task"
                )

        tests_path = spec_dir / "tests.md"
        lock_exists = (progress_dir / f"tests_{name}.lock.json").is_file()
        tests_required = status == "done" or (
            status == "in_progress" and lock_exists
        )
        if not tests_path.is_file():
            if tests_required:
                report.fail(f"{label}: missing {tests_path}")
        else:
            tests_text = tests_path.read_text(encoding="utf-8")
            tested = referenced_requirements(tests_text)
            for requirement_id in requirement_ids:
                if requirement_id not in tested:
                    report.fail(
                        f"{label}: requirement R{requirement_id} is not "
                        "covered by tests.md"
                    )

    if in_progress > max_in_progress:
        report.fail(
            f"{in_progress} features are in_progress (max {max_in_progress})"
        )
    elif report.failures == failures_before:
        report.ok(f"{len(features)} feature(s); {in_progress} in progress")


def validate_progress(root: Path, config: dict[str, Any], report: Report) -> None:
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    progress_dir = root / paths.get("progress", "progress")
    for name in ("current.md", "history.md"):
        path = progress_dir / name
        if path.is_file() and not path.read_text(encoding="utf-8").strip():
            report.fail(f"{progress_dir.name}/{name} is empty")
    current = progress_dir / "current.md"
    if current.is_file():
        text = current.read_text(encoding="utf-8")
        if "Feature in progress" not in text:
            report.warn("progress/current.md has no 'Feature in progress' line")

    agents = config.get("agents") if isinstance(config.get("agents"), dict) else {}
    max_in_progress = agents.get("max_features_in_progress", 1)
    if isinstance(max_in_progress, int) and max_in_progress > 1:
        active_dir = progress_dir / "active"
        if active_dir.is_dir():
            for path in sorted(active_dir.glob("*.md")):
                if not path.read_text(encoding="utf-8").strip():
                    report.fail(
                        f"{progress_dir.name}/active/{path.name} is empty"
                    )

    if not queue_enabled(config):
        return
    feature_list_path = root / paths.get("feature_list", "feature_list.json")
    try:
        data = read_json(feature_list_path)
    except (FileNotFoundError, ValueError):
        return
    if not isinstance(data, dict):
        return
    features = data.get("features")
    if not isinstance(features, list):
        return
    statuses: dict[str, str] = {}
    for feature in features:
        if not isinstance(feature, dict):
            continue
        name = feature.get("name")
        status = feature.get("status")
        if isinstance(name, str) and isinstance(status, str):
            statuses[name] = status

    artifacts: list[tuple[Path, str]] = []
    if progress_dir.is_dir():
        for prefix in ("spec", "tests", "impl", "review"):
            for path in sorted(progress_dir.glob(f"{prefix}_*.md")):
                if path.is_file():
                    artifacts.append((path, path.stem[len(prefix) + 1 :]))
        for path in sorted(progress_dir.glob("tests_*.lock.json")):
            if path.is_file():
                name = path.name[len("tests_") : -len(".lock.json")]
                artifacts.append((path, name))
        active_dir = progress_dir / "active"
        if active_dir.is_dir():
            for path in sorted(active_dir.glob("*.md")):
                if path.is_file():
                    artifacts.append((path, path.stem))

    allowed_statuses = {"spec_ready", "in_progress", "blocked"}
    for path, name in artifacts:
        status = statuses.get(name)
        if status in allowed_statuses:
            continue
        relative = path.relative_to(root).as_posix()
        if status is None:
            report.fail(
                f"{relative}: progress artifact for unknown feature '{name}' "
                "(not in feature_list.json)"
            )
        else:
            report.fail(
                f"{relative}: progress artifact for {status} feature '{name}' "
                "(allowed only for spec_ready, in_progress or blocked)"
            )


def _worktree_entries(root: Path) -> tuple[list[dict[str, str]], bool]:
    listed = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if listed.returncode != 0:
        return [], False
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
    return entries, True


def _local_branch_exists(root: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=root,
        check=False,
        capture_output=True,
    )
    return result.returncode == 0


def check_doctor_hygiene(
    root: Path, config: dict[str, Any], report: Report
) -> None:
    """Opt-in diagnostic checks emitted by `harness doctor` as warnings."""
    placeholder_path = root / ".agents" / "checkpoints-project.md"
    if placeholder_path.is_file():
        try:
            placeholder_text = placeholder_path.read_text(encoding="utf-8")
        except OSError as exc:
            report.warn(f".agents/checkpoints-project.md is unreadable: {exc}")
        else:
            if CHECKPOINT_PLACEHOLDER in placeholder_text:
                report.warn(
                    ".agents/checkpoints-project.md still contains the template "
                    "placeholder; add project-specific review checkpoints"
                )
            else:
                report.ok("checkpoints-project.md has project-specific content")

    entries, is_git = _worktree_entries(root)
    if not is_git:
        report.ok("worktree hygiene check skipped (not a git repository)")
    else:
        worktrees_root = Path(
            os.environ.get("HARNESS_WORKTREES_ROOT") or "~/.agents/worktrees"
        ).expanduser().resolve()
        toplevel = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
        )
        repo_name = (
            Path(toplevel.stdout.strip()).name
            if toplevel.returncode == 0 and toplevel.stdout.strip()
            else root.name
        )
        expected_parent = worktrees_root / repo_name
        default_branch = next(
            (
                candidate
                for candidate in ("development", "main", "master")
                if _local_branch_exists(root, candidate)
            ),
            None,
        )
        issues = 0
        linked = 0
        for index, entry in enumerate(entries):
            if index == 0 or "bare" in entry:
                continue
            raw_path = entry.get("worktree")
            if not raw_path:
                continue
            linked += 1
            path = Path(raw_path).expanduser()
            resolved = path.resolve(strict=False)
            branch_ref = entry.get("branch", "")
            branch = (
                branch_ref.removeprefix("refs/heads/")
                if branch_ref.startswith("refs/heads/")
                else None
            )
            label = f"linked worktree {resolved}" + (
                f" (branch {branch})" if branch else ""
            )
            try:
                resolved.relative_to(expected_parent)
                misplaced = False
            except ValueError:
                misplaced = True
            if misplaced:
                report.warn(
                    f"{label} is misplaced outside {expected_parent}"
                )
                issues += 1
            if "prunable" in entry or not path.exists():
                report.warn(f"{label} is orphaned or prunable on disk")
                issues += 1
            if branch and default_branch:
                merged = subprocess.run(
                    [
                        "git",
                        "merge-base",
                        "--is-ancestor",
                        branch,
                        default_branch,
                    ],
                    cwd=root,
                    check=False,
                    capture_output=True,
                )
                if merged.returncode == 0:
                    report.warn(
                        f"{label} branch is already merged into default "
                        f"branch '{default_branch}'"
                    )
                    issues += 1
        if issues == 0:
            report.ok(
                "no misplaced, orphaned or merged linked worktrees"
                if linked
                else "no linked worktrees"
            )

    agents = config.get("agents") if isinstance(config.get("agents"), dict) else {}
    roles = agents.get("roles") if isinstance(agents.get("roles"), dict) else {}
    configured_levels: set[str] = set()
    role_issues = 0
    for role in sorted(roles):
        settings = roles[role]
        if not isinstance(settings, dict):
            continue
        options = settings.get("options")
        if not isinstance(options, dict):
            continue
        if "thought_level" in options:
            level = options["thought_level"]
            if isinstance(level, str) and level:
                configured_levels.add(level)
            if not isinstance(level, str) or level not in VALID_THOUGHT_LEVELS:
                report.warn(
                    f"harness.config.json: agents.roles.{role}.options."
                    f"thought_level {level!r} is invalid; expected one of: "
                    f"{', '.join(sorted(VALID_THOUGHT_LEVELS))}"
                )
                role_issues += 1
        if "variant" in options:
            variant = options["variant"]
            if not isinstance(variant, str) or not variant.strip():
                report.warn(
                    f"harness.config.json: agents.roles.{role}.options.variant "
                    "must be a non-empty string"
                )
                role_issues += 1

    doc_path = root / ".agents" / "specs-project.md"
    if doc_path.is_file():
        try:
            doc_text = doc_path.read_text(encoding="utf-8")
        except OSError:
            doc_text = ""
        documented = sorted(set(THOUGHT_LEVEL_DOC_RE.findall(doc_text)))
        drift = [value for value in documented if value not in configured_levels]
        if drift:
            configured_label = ", ".join(sorted(configured_levels)) or "(none)"
            report.warn(
                ".agents/specs-project.md documents thought_level "
                f"{', '.join(drift)} but harness.config.json agents.roles "
                f"configures: {configured_label}"
            )
            role_issues += 1
    if role_issues == 0:
        report.ok("agents.roles options and specs-project.md thought_level consistent")


def matches_protected(path: str, pattern: str) -> bool:
    if fnmatch.fnmatchcase(path, pattern):
        return True
    try:
        if PurePosixPath(path).match(pattern):
            return True
    except ValueError:
        pass
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        if path == prefix or path.startswith(f"{prefix}/"):
            return True
    return False


def check_protected_paths(
    root: Path, config: dict[str, Any], report: Report
) -> None:
    agents = config.get("agents") if isinstance(config.get("agents"), dict) else {}
    patterns = agents.get("protected_paths")
    if not isinstance(patterns, list) or not patterns:
        report.ok("no protected paths configured")
        return
    patterns = [item for item in patterns if isinstance(item, str) and item]
    status = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if status.returncode != 0:
        report.warn("not a git repository; protected-path check skipped")
        return
    touched: list[tuple[str, str]] = []
    for line in status.stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip().strip('"')
        if not path:
            continue
        for pattern in patterns:
            if matches_protected(path, pattern):
                touched.append((path, pattern))
                break
    if touched:
        for path, pattern in touched:
            report.fail(
                f"protected path modified: {path} (matches {pattern})"
            )
    else:
        report.ok(f"protected paths untouched ({len(patterns)})")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate an SDD harness installation and optionally run checks."
    )
    parser.add_argument("root", nargs="?", default=".", help="target repository")
    parser.add_argument(
        "--run-checks",
        action="store_true",
        help="run setup commands and checks from harness.config.json",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat warnings as failures",
    )
    parser.add_argument(
        "--check-protected-paths",
        action="store_true",
        help="fail when the working tree modifies agents.protected_paths",
    )
    parser.add_argument(
        "--doctor-checks",
        action="store_true",
        help="emit opt-in diagnostic hygiene warnings (used by harness doctor)",
    )
    args = parser.parse_args()

    root = Path(args.root).expanduser().resolve()
    report = Report()
    print(f"{CYAN}SDD harness gate{RESET}  {root}")

    config_path = root / "harness.config.json"
    if not config_path.is_file():
        report.fail(f"missing harness.config.json in {root}")
        print(f"\n{RED}Harness not ready.{RESET}")
        return 1

    try:
        config = read_json(config_path)
    except ValueError as exc:
        report.fail(str(exc))
        print(f"\n{RED}Harness not ready.{RESET}")
        return 1

    if not isinstance(config, dict):
        report.fail("harness.config.json: expected a JSON object")
        print(f"\n{RED}Harness not ready.{RESET}")
        return 1

    setup = normalize_commands(config.get("setup"))
    checks = normalize_commands(config.get("checks"))

    if args.run_checks:
        run_commands(root, setup, "setup", report)

    report.section("Files")
    check_required_files(root, config, report)

    report.section("Structure")
    validate_structure(root, config, report)

    report.section("Shared docs")
    validate_shared_docs(root, report)

    report.section("Config")
    validate_config(config, report, require_checks=args.run_checks)

    runners = config.get("runners") if isinstance(config.get("runners"), list) else []
    if "opencode" in runners:
        report.section("OpenCode")
        validate_opencode(root, report)

    if args.check_protected_paths:
        report.section("Protected paths")
        check_protected_paths(root, config, report)

    if args.doctor_checks:
        report.section("Doctor")
        check_doctor_hygiene(root, config, report)

    report.section("Feature queue")
    if queue_enabled(config):
        validate_feature_list(root, config, report)

        report.section("Bitácora")
        validate_progress(root, config, report)
    else:
        report.ok("disabled (feature_queue: false)")

    if args.run_checks:
        report.section("Checks")
        if checks:
            run_commands(root, checks, "check", report)

    if args.strict and report.warnings:
        report.fail(f"strict mode: {report.warnings} warning(s)")

    print(f"\n{CYAN}Summary{RESET}")
    if report.failures == 0:
        print(f"{GREEN}[OK]{RESET}    harness ready ({report.warnings} warning(s))")
        return 0
    print(
        f"{RED}[FAIL]{RESET}  harness not ready "
        f"({report.failures} failure(s), {report.warnings} warning(s))"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
