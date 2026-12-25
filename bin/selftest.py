#!/usr/bin/env python3
"""Offline behavioral self-test for the portable SDD harness (v2.0).

Every scenario runs inside a TemporaryDirectory. The test makes no network or
GitHub API calls and mutates no repository outside its scratch directories.

Coverage is behavioral only: schema parsing, mandatory runner selection, every
runner adapter in vendor/link modes, sync ownership and recovery, the strict
gate, the test-lock lifecycle, validator invariants, effort lanes, parallel
progress, protected paths, the feature_list.json merge driver and the
approval-gated deterministic git CLI.
Documentation, layout and file names are verified by review, not by this test.

Usage:
    python3 bin/selftest.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "bin" / "harness"
VALIDATE = ROOT / "bin" / "validate.py"
PYTHON = sys.executable

sys.path.insert(0, str(ROOT / "bin"))
from harness_lib.constants import (  # noqa: E402
    EXCLUDED_SOURCE_PATHS,
    is_excluded_source_path,
)
from validate import referenced_requirements  # noqa: E402

AGENTS = {
    "leader",
    "spec-author",
    "test-generator",
    "implementer",
    "reviewer",
}
COMMANDS = {"next-feature", "close-session"}
SMOKE_CHECK = [
    {
        "name": "smoke",
        "command": "python3 -c \"print('ok')\"",
        "required": True,
    }
]
SLICE = (
    "# Design\n\n"
    "## Slice\n\n"
    "- **Entry point:** CLI `demo`.\n"
    "- **Layers:** CLI, service, filesystem.\n"
    "- **Demo:** `python3 demo.py`.\n"
    "- **Enabler:** no.\n\n"
    "## Dependencies\n\n"
    "- **New dependency:** none — standard library suffices.\n"
    "- **Existing dependencies:** keep.\n"
    "- **Consent:** none.\n"
)


# --------------------------------------------------------------------------
# Process and filesystem helpers
# --------------------------------------------------------------------------


def run(
    args: list[Any],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(item) for item in args],
        cwd=cwd,
        env=env,
        input=input_text,
        stdin=None if input_text is not None else subprocess.DEVNULL,
        text=True,
        capture_output=True,
    )


def harness_path_env() -> dict[str, str]:
    """Environment with harness source `bin/` on PATH for git merge drivers."""
    path = f"{ROOT / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"
    return {**os.environ, "PATH": path}


def output(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


def expect(result: subprocess.CompletedProcess[str], needle: str) -> None:
    haystack = output(result)
    assert needle in haystack, f"expected {needle!r}; output was:\n{haystack}"


def must_run(
    args: list[Any],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd, env, input_text)
    assert result.returncode == 0, (
        f"command failed ({result.returncode}): {' '.join(map(str, args))}\n"
        f"{output(result)}"
    )
    return result


def must_fail(
    args: list[Any],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd, env, input_text)
    assert result.returncode != 0, (
        f"command should have failed: {' '.join(map(str, args))}\n"
        f"{output(result)}"
    )
    return result


def present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def assert_file(target: Path, relative: str) -> None:
    assert (target / relative).is_file(), f"missing file: {relative}"


def assert_absent(target: Path, relative: str) -> None:
    assert not present(target / relative), f"must not be installed: {relative}"


def assert_not_opencode(target: Path) -> None:
    assert_absent(target, ".opencode")
    assert_absent(target, "opencode.json")


def assert_not_orchestrator(target: Path) -> None:
    assert_absent(target, ".agents/skills/harness-orchestrator")


def assert_shared(path: Path, source: Path, mode: str) -> None:
    assert path.read_bytes() == source.read_bytes(), f"shared asset changed: {path}"
    assert path.is_symlink() == (mode == "link"), f"wrong install mode: {path}"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def edit_json(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    data = read_json(path)
    change(data)
    write_json(path, data)


def feature(**values: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": 1,
        "name": "demo_feature",
        "title": "Demo feature",
        "acceptance": ["it works"],
        "status": "pending",
    }
    data.update(values)
    return data


def set_features(target: Path, features: list[dict[str, Any]]) -> None:
    edit_json(
        target / "feature_list.json",
        lambda data: data.__setitem__("features", features),
    )


def set_checks(target: Path, checks: list[dict[str, Any]] | None = None) -> None:
    edit_json(
        target / "harness.config.json",
        lambda data: data.__setitem__(
            "checks", SMOKE_CHECK if checks is None else checks
        ),
    )


def set_max_in_progress(target: Path, limit: int) -> None:
    def change(data: dict[str, Any]) -> None:
        data.setdefault("agents", {})["max_features_in_progress"] = limit

    edit_json(target / "harness.config.json", change)


def set_protected_paths(target: Path, patterns: list[str]) -> None:
    def change(data: dict[str, Any]) -> None:
        data.setdefault("agents", {})["protected_paths"] = patterns

    edit_json(target / "harness.config.json", change)


def install_target(
    base: Path, folder: str, runners: str = "t3-code", mode: str = "vendor"
) -> Path:
    target = base / folder
    target.mkdir()
    must_run(
        [
            PYTHON,
            HARNESS,
            "init",
            target,
            "--name",
            folder,
            "--description",
            "Demo project",
            "--mode",
            mode,
            "--runners",
            runners,
        ]
    )
    set_checks(target)
    set_features(target, [feature()])
    return target


def sync(target: Path) -> subprocess.CompletedProcess[str]:
    return must_run([PYTHON, HARNESS, "sync", target])


def validate(target: Path, *flags: str) -> list[Any]:
    return [PYTHON, VALIDATE, target, *flags]


def installed_validate(target: Path, *flags: str) -> list[Any]:
    return [PYTHON, target / ".harness/bin/validate.py", target, *flags]


def init_sh(target: Path, *flags: str) -> list[Any]:
    return ["bash", target / "init.sh", *flags]


def git(
    target: Path,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return must_run(["git", *args], cwd=target, env=env)


def write_spec(
    target: Path,
    feature_id: int,
    name: str,
    requirements: tuple[str, ...] = ("R1",),
    with_tests: bool = True,
) -> Path:
    spec = target / "specs" / f"{feature_id:03d}_{name}"
    spec.mkdir(parents=True)
    body = "# Requirements\n\n" + "".join(
        f"## {item}\n\nThe system MUST work ({item}).\n\n"
        for item in requirements
    )
    (spec / "requirements.md").write_text(body, encoding="utf-8")
    (spec / "design.md").write_text(SLICE, encoding="utf-8")
    refs = ", ".join(requirements)
    (spec / "tasks.md").write_text(
        f"# Tasks\n\n- [x] T1 — Do it. Covers: {refs}.\n", encoding="utf-8"
    )
    if with_tests:
        (spec / "tests.md").write_text(
            f"# Tests\n\n- `test_demo` covers {refs}.\n", encoding="utf-8"
        )
    return spec


# --------------------------------------------------------------------------
# 1. Schema and helper sanity
# --------------------------------------------------------------------------


def check_schema_and_helpers() -> None:
    assert referenced_requirements("Covers: R1–R3") == {1, 2, 3}
    assert referenced_requirements("R1, R4-R5") == {1, 4, 5}
    schemas = sorted((ROOT / "schema").glob("*.json"))
    assert schemas, "no schema files found"
    for schema in schemas:
        json.loads(schema.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# 2. Mandatory non-interactive runner selection
# --------------------------------------------------------------------------


def check_runner_selection(base: Path) -> None:
    target = base / "runner-gate"
    target.mkdir()
    missing = must_fail([PYTHON, HARNESS, "init", target])
    expect(missing, "--runners")
    assert not present(target / "AGENTS.md"), "init ran without --runners"
    assert not present(target / ".harness"), "init ran without --runners"

    invalid = must_fail(
        [PYTHON, HARNESS, "init", target, "--runners", "invalid"]
    )
    expect(invalid, "unknown runner")
    assert not present(target / "AGENTS.md"), "invalid runner installed files"
    assert not present(target / ".harness"), "invalid runner installed files"


# --------------------------------------------------------------------------
# 3. Runner adapters and installation modes
# --------------------------------------------------------------------------


def check_t3_code_vendor(base: Path) -> None:
    target = install_target(base, "t3-vendor")
    core = [
        "AGENTS.md",
        "harness.config.json",
        "feature_list.json",
        "init.sh",
        "progress/current.md",
        "progress/history.md",
        ".agents/specs.md",
        ".agents/specs-project.md",
        ".agents/checkpoints-project.md",
        ".agents/architecture.md",
        ".agents/conventions.md",
        ".agents/style.md",
        ".agents/environment.md",
        ".agents/status.md",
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
        "specs/_template/requirements.md",
        "specs/_template/design.md",
        "specs/_template/tasks.md",
    ]
    for relative in core:
        assert_file(target, relative)
    assert_absent(target, "CHECKPOINTS.md")
    assert_absent(target, "CHECKPOINTS-project.md")
    assert_shared(
        target / ".agents/skills/review-checklist/SKILL.md",
        ROOT / ".agents/skills/review-checklist/SKILL.md",
        "vendor",
    )
    assert_shared(target / ".agents/specs.md", ROOT / ".agents/specs.md", "vendor")
    assert_shared(
        target / ".agents/skills/harness-orchestrator/SKILL.md",
        ROOT / ".agents/skills/harness-orchestrator/SKILL.md",
        "vendor",
    )
    assert_not_opencode(target)

    for relative in ("bin/validate.py", "VENDOR"):
        assert_file(target, f".harness/{relative}")
    assert_absent(target, ".harness/bin/harness")
    assert_absent(target, ".harness/bin/harness_lib")
    for source in sorted((ROOT / "schema").glob("*.json")):
        installed = target / ".harness/schema" / source.name
        assert installed.is_file(), f"missing vendored schema: {source.name}"
        assert installed.read_bytes() == source.read_bytes()
    marker = read_json(target / ".harness/VENDOR")
    assert marker["mode"] == "vendor"
    assert marker["runners"] == ["t3-code"]
    assert ".harness/bin/validate.py" in marker["shared"]
    assert ".harness/bin/harness" not in marker["shared"]

    must_run(installed_validate(target))
    must_run(init_sh(target, "--strict"))

    # Sync removes any legacy vendored CLI copies; CLI stays at machine level.
    stale_cli = target / ".harness/bin/harness"
    stale_cli.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    stale_lib = target / ".harness/bin/harness_lib"
    stale_lib.mkdir()
    (stale_lib / "legacy.py").write_text("x = 1\n", encoding="utf-8")
    sync(target)
    assert_absent(target, ".harness/bin/harness")
    assert_absent(target, ".harness/bin/harness_lib")
    must_run(installed_validate(target))

    # No configured checks fails the gate with and without --strict.
    set_checks(target, [])
    for flags in ((), ("--strict",)):
        failed = must_fail(["bash", target / "init.sh", *flags], cwd=target)
        expect(failed, "no checks configured")
    set_checks(target)
    must_run(init_sh(target, "--strict"))

    # Sync protects project-owned files and restores inherited docs.
    owned = [
        "AGENTS.md",
        ".agents/conventions.md",
        ".agents/checkpoints-project.md",
        ".agents/specs-project.md",
    ]
    for relative in owned:
        with (target / relative).open("a", encoding="utf-8") as handle:
            handle.write("\nProject-owned marker.\n")
    sync(target)
    for relative in owned:
        text = (target / relative).read_text(encoding="utf-8")
        assert "Project-owned marker." in text, f"sync overwrote {relative}"

    checklist = target / ".agents/skills/review-checklist/SKILL.md"
    with checklist.open("a", encoding="utf-8") as handle:
        handle.write("\nLocal edit.\n")
    modified = must_fail(validate(target))
    expect(
        modified,
        "inherited harness file was modified: "
        ".agents/skills/review-checklist/SKILL.md",
    )
    expect(modified, "move project content to .agents/checkpoints-project.md")
    sync(target)
    assert checklist.read_bytes() == (
        ROOT / ".agents/skills/review-checklist/SKILL.md"
    ).read_bytes(), "sync did not restore the inherited doc"
    assert read_json(target / ".harness/VENDOR")["mode"] == "vendor"
    must_run(validate(target))


def check_antigravity_link(base: Path) -> None:
    target = install_target(base, "antigravity-link", "antigravity", "link")
    assert (target / ".harness").is_symlink(), ".harness must be a link"
    assert (target / ".harness").resolve() == ROOT.resolve()
    for relative in (
        "AGENTS.md",
        ".agents/skills/review-checklist/SKILL.md",
        "init.sh",
        ".agents/specs.md",
        ".agents/skills/sdd-spec/SKILL.md",
        ".agents/skills/harness-orchestrator/SKILL.md",
    ):
        assert_file(target, relative)
    assert_absent(target, "CHECKPOINTS.md")
    assert_absent(target, "CHECKPOINTS-project.md")
    for relative in (
        ".agents/skills/review-checklist/SKILL.md",
        "init.sh",
        ".agents/specs.md",
        ".agents/skills/sdd-spec/SKILL.md",
        ".agents/skills/harness-orchestrator/SKILL.md",
    ):
        assert (target / relative).is_symlink(), f"not symlinked: {relative}"
    assert_shared(
        target / ".agents/skills/harness-orchestrator/SKILL.md",
        ROOT / ".agents/skills/harness-orchestrator/SKILL.md",
        "link",
    )
    assert_not_opencode(target)
    must_run(validate(target))
    must_run(init_sh(target, "--strict"))

    # A cloned target can lose .harness and carry a stale shared symlink.
    specs = target / ".agents/specs.md"
    specs.unlink()
    specs.symlink_to("wrong.md")
    (target / ".harness").unlink()
    must_run([PYTHON, HARNESS, "init", target, "--runners", "antigravity"])
    assert (target / ".harness").is_symlink(), "init must restore .harness"
    assert (target / ".harness").resolve() == ROOT.resolve()
    assert specs.is_symlink(), "init must restore the shared symlink"
    assert specs.resolve() == (ROOT / ".agents/specs.md").resolve()
    assert (
        target / ".agents/skills/harness-orchestrator/SKILL.md"
    ).is_symlink()
    must_run(validate(target))
    must_run(init_sh(target, "--strict"))


def check_opencode(base: Path) -> None:
    for mode in ("vendor", "link"):
        target = install_target(base, f"opencode-{mode}", "opencode", mode)
        config = read_json(target / "opencode.json")
        assert config.get("default_agent") == "leader"
        agents = target / ".opencode/agents"
        assert {path.stem for path in agents.glob("*.md")} == AGENTS
        assert_absent(target, ".opencode/agents/github-handler.md")
        assert {
            path.stem for path in (target / ".opencode/commands").glob("*.md")
        } == COMMANDS
        assert_not_orchestrator(target)

        relatives = [f".opencode/agents/{name}.md" for name in sorted(AGENTS)]
        relatives += [f".opencode/commands/{name}.md" for name in sorted(COMMANDS)]
        for relative in relatives:
            source = ROOT / "adapters/opencode" / relative.removeprefix(
                ".opencode/"
            )
            assert_shared(target / relative, source, mode)

        must_run(validate(target))
        must_run(init_sh(target, "--strict"))

        leader = agents / "leader.md"
        source_leader = ROOT / "adapters/opencode/agents/leader.md"
        leader.unlink()
        missing = must_fail(installed_validate(target))
        expect(missing, "missing required file: .opencode/agents/leader.md")
        assert source_leader.is_file(), "the shared adapter was deleted"
        sync(target)
        assert leader.read_bytes() == source_leader.read_bytes()
        assert leader.is_symlink() == (mode == "link"), (
            f"sync changed the {mode} install mode"
        )
        must_run(installed_validate(target))
        must_run(init_sh(target, "--strict"))


def check_generic(base: Path) -> None:
    target = install_target(base, "generic-link", "generic", "link")
    assert (target / ".harness").is_symlink()
    assert (target / ".agents/skills/sdd-spec/SKILL.md").is_symlink()
    assert (target / ".agents/specs.md").is_symlink()
    assert_not_opencode(target)
    assert_not_orchestrator(target)
    must_run(init_sh(target, "--strict"))


def check_optional_project_docs(base: Path) -> None:
    target = install_target(base, "optional-docs-vendor")
    for relative in (".agents/style.md", ".agents/status.md"):
        assert_file(target, relative)
        (target / relative).unlink()
    passed = must_run(validate(target, "--strict"))
    expect(passed, "harness ready (0 warning(s))")
    assert "[FAIL]" not in output(passed), output(passed)
    assert "[WARN]" not in output(passed), output(passed)


def check_combined(base: Path) -> None:
    target = install_target(
        base, "combined-vendor", "t3-code,antigravity,opencode", "vendor"
    )
    orchestrator = target / ".agents/skills/harness-orchestrator/SKILL.md"
    assert orchestrator.is_file()
    assert not orchestrator.is_symlink()
    assert orchestrator.read_bytes() == (
        ROOT / ".agents/skills/harness-orchestrator/SKILL.md"
    ).read_bytes()
    assert (target / "opencode.json").is_file()
    assert {
        path.stem for path in (target / ".opencode/agents").glob("*.md")
    } == AGENTS
    assert_absent(target, ".opencode/agents/github-handler.md")
    marker = read_json(target / ".harness/VENDOR")
    assert marker["runners"] == ["t3-code", "antigravity", "opencode"]
    shared = marker["shared"]
    assert list(shared).count(
        ".agents/skills/harness-orchestrator/SKILL.md"
    ) == 1, "the orchestrator skill must be deduplicated"
    must_run(init_sh(target, "--strict"))


def check_docs_excluded(base: Path) -> None:
    assert (ROOT / "docs").is_dir(), "harness source docs/ directory is missing"
    assert (ROOT / "global-skills" / "harness-init" / "SKILL.md").is_file(), (
        "global-skills/harness-init/SKILL.md is missing"
    )
    assert "docs" in EXCLUDED_SOURCE_PATHS
    assert "global-skills" in EXCLUDED_SOURCE_PATHS
    assert is_excluded_source_path("docs")
    assert is_excluded_source_path("docs/README.md")
    assert is_excluded_source_path("docs/scripts/cli.md")
    assert is_excluded_source_path("global-skills")
    assert is_excluded_source_path("global-skills/harness-init/SKILL.md")
    assert is_excluded_source_path("bin/harness")
    assert is_excluded_source_path("bin/harness_lib/cli.py")
    assert is_excluded_source_path("bin/selftest.py")
    assert not is_excluded_source_path("bin/validate.py")
    assert not is_excluded_source_path(".agents/specs.md")

    for mode in ("vendor", "link"):
        target = install_target(
            base, f"docs-excluded-{mode}", "t3-code,opencode", mode
        )
        for _phase in ("init", "sync"):
            assert_absent(target, "docs")
            assert_absent(target, "global-skills")
            assert_absent(target, ".agents/skills/harness-init")
            assert_file(target, ".agents/skills/harness-sync/SKILL.md")
            if mode == "vendor":
                assert_absent(target, ".harness/docs")
                assert_absent(target, ".harness/global-skills")
                marker = read_json(target / ".harness/VENDOR")
                excluded_keys = [
                    key
                    for key in marker["shared"]
                    if key == "docs"
                    or key.startswith("docs/")
                    or key == ".harness/docs"
                    or key.startswith(".harness/docs/")
                    or key == "global-skills"
                    or key.startswith("global-skills/")
                    or key == ".harness/global-skills"
                    or key.startswith(".harness/global-skills/")
                    or "harness-init" in key
                ]
                assert not excluded_keys, (
                    f"VENDOR shared must exclude docs/ and global-skills/: {excluded_keys}"
                )
            if _phase == "init":
                sync(target)


def check_obsolete_cleanup(base: Path) -> None:
    # 1. Vendor mode: manifest-diff cleanup removes unmodified obsolete files,
    #    preserves locally edited obsolete files, ignores path escapes, and
    #    never touches project-owned local skills.
    target = install_target(
        base, "cleanup-vendor", "t3-code,opencode", "vendor"
    )
    local_skill = target / ".agents/skills/my-project-skill/SKILL.md"
    local_skill.parent.mkdir(parents=True, exist_ok=True)
    local_skill.write_text("# Project local skill\n", encoding="utf-8")

    # Simulate an unmodified obsolete inherited skill and a modified one.
    old_clean = target / ".agents/skills/deprecated-skill/SKILL.md"
    old_clean.parent.mkdir(parents=True, exist_ok=True)
    old_clean_bytes = b"# Old skill\n"
    old_clean.write_bytes(old_clean_bytes)

    old_dirty = target / ".agents/skills/edited-old-skill/SKILL.md"
    old_dirty.parent.mkdir(parents=True, exist_ok=True)
    old_dirty.write_text("# Edited locally\n", encoding="utf-8")

    marker_path = target / ".harness/VENDOR"
    marker = read_json(marker_path)
    marker["shared"][".agents/skills/deprecated-skill/SKILL.md"] = hashlib.sha256(
        old_clean_bytes
    ).hexdigest()
    marker["shared"][".agents/skills/edited-old-skill/SKILL.md"] = hashlib.sha256(
        b"# Original unedited content\n"
    ).hexdigest()
    marker["shared"]["../outside.txt"] = "0" * 64
    write_json(marker_path, marker)

    # Also remove "opencode" from runners to test runner-removal cleanup.
    config = read_json(target / "harness.config.json")
    config["runners"] = ["t3-code"]
    write_json(target / "harness.config.json", config)

    result = sync(target)
    expect(result, "[clean]  .agents/skills/deprecated-skill/SKILL.md")
    expect(result, "[clean]  .opencode/agents/leader.md")
    expect(
        result,
        "obsolete inherited file has local changes, keeping: "
        ".agents/skills/edited-old-skill/SKILL.md",
    )
    expect(result, "ignoring invalid manifest path during cleanup: ../outside.txt")

    assert_absent(target, ".agents/skills/deprecated-skill")
    assert_absent(target, ".opencode/agents/leader.md")
    assert_absent(target, ".opencode/agents")
    assert_absent(target, ".opencode/commands")
    assert_file(target, ".agents/skills/edited-old-skill/SKILL.md")
    assert_file(target, ".agents/skills/my-project-skill/SKILL.md")
    assert_file(target, "opencode.json")  # project-owned, never deleted
    updated_marker = read_json(marker_path)
    assert ".agents/skills/deprecated-skill/SKILL.md" not in updated_marker["shared"]
    assert ".opencode/agents/leader.md" not in updated_marker["shared"]
    must_run(init_sh(target, "--strict"))

    # 2. Link mode: removing a runner unlinks stale symlinks pointing into ROOT.
    link_target = install_target(
        base, "cleanup-link", "t3-code,opencode", "link"
    )
    assert (link_target / ".opencode/agents/leader.md").is_symlink()
    link_config = read_json(link_target / "harness.config.json")
    link_config["runners"] = ["t3-code"]
    write_json(link_target / "harness.config.json", link_config)
    link_sync = sync(link_target)
    expect(link_sync, "[clean]  .opencode/agents/leader.md (runner removed)")
    assert_absent(link_target, ".opencode/agents/leader.md")
    assert_absent(link_target, ".opencode/agents")
    assert_absent(link_target, ".opencode/commands")
    assert_file(link_target, "opencode.json")
    must_run(init_sh(link_target, "--strict"))


def check_vendor_sync_git_state(base: Path) -> None:
    target = install_target(base, "vendor-git-state", "t3-code", "vendor")
    git(target, "init", "-b", "main")
    git(target, "config", "user.name", "Harness Test")
    git(target, "config", "user.email", "test@example.invalid")
    git(target, "add", "-A")
    git(target, "commit", "-m", "chore: baseline")

    clean_main = sync(target)
    expect(clean_main, "syncing vendor harness on protected branch 'main'")
    assert "uncommitted changes" not in output(clean_main), output(clean_main)

    untracked = target / "untracked.txt"
    untracked.write_text("dirty\n", encoding="utf-8")
    dirty = sync(target)
    expect(dirty, "target working tree has uncommitted changes")
    untracked.unlink()

    git(target, "checkout", "-b", "chore/sync_harness")
    clean_branch = sync(target)
    assert "syncing vendor harness on protected branch" not in output(
        clean_branch
    ), output(clean_branch)
    assert "uncommitted changes" not in output(clean_branch), output(
        clean_branch
    )


# --------------------------------------------------------------------------
# 4. Test-lock lifecycle
# --------------------------------------------------------------------------


def check_test_lock(base: Path) -> None:
    target = install_target(base, "lock-vendor")
    write_spec(target, 1, "demo_feature")
    test_file = target / "tests/test_demo.py"
    test_file.parent.mkdir()
    test_file.write_text(
        "def test_demo():\n    assert True\n", encoding="utf-8"
    )
    handoff = target / "progress/tests_demo_feature.md"
    handoff.write_text("# Handoff\n\nTHIS IS THE TESTS\n", encoding="utf-8")
    set_features(
        target, [feature(name="demo_feature", sdd=True, status="in_progress")]
    )
    harness = [PYTHON, HARNESS]
    lock = target / "progress/tests_demo_feature.lock.json"

    created = must_run(
        [
            *harness,
            "test-lock",
            "create",
            "demo_feature",
            "--files",
            "tests/test_demo.py",
            "--target",
            target,
        ]
    )
    expect(created, "OK:")
    assert lock.is_file(), "test-lock create did not write the lock"
    document = read_json(lock)
    assert document["feature"] == "demo_feature"
    assert set(document["files"]) == {
        "tests/test_demo.py",
        "specs/001_demo_feature/tests.md",
    }, document["files"]
    assert document["handoff_path"] == "progress/tests_demo_feature.md"
    assert document["handoff_sha256"]
    assert document["deleted"] == []
    assert document["revision"] == 1, document
    assert document["recreations"] == [], document

    # Recreating an existing lock without --reason fails closed with a hint.
    recreate_args = [
        *harness,
        "test-lock",
        "create",
        "demo_feature",
        "--files",
        "tests/test_demo.py",
        "--target",
        target,
    ]
    missing_reason = must_fail(recreate_args)
    expect(missing_reason, "only test-generator may recreate it")
    expect(missing_reason, "--reason")
    expect(missing_reason, "--overwrite")
    expect(missing_reason, "--handoff")
    expect(missing_reason, "hashed automatically")
    blank_reason = must_fail([*recreate_args, "--reason", "   "])
    expect(blank_reason, "only test-generator may recreate it")
    assert read_json(lock)["revision"] == 1

    # Recreating with --reason bumps revision and records the audit trail.
    recreated = must_run(
        [*recreate_args, "--reason", "fix flaky fixture"]
    )
    expect(recreated, "OK:")
    recreated_doc = read_json(lock)
    assert recreated_doc["revision"] == 2, recreated_doc
    assert recreated_doc["recreations"] == [
        {"revision": 2, "reason": "fix flaky fixture"}
    ], recreated_doc

    verify = [*harness, "test-lock", "verify", "demo_feature", "--target", target]
    must_run(verify)
    must_run(installed_validate(target))

    # A single-byte tamper of a locked test fails both checks.
    original = test_file.read_bytes()
    test_file.write_bytes(original + b"\n")
    tampered = must_fail(verify)
    expect(tampered, "MODIFIED: tests/test_demo.py")
    tampered_validate = must_fail(installed_validate(target))
    expect(tampered_validate, "MODIFIED: tests/test_demo.py")
    test_file.write_bytes(original)
    must_run(verify)
    must_run(installed_validate(target))

    # The handoff document is locked too.
    original_handoff = handoff.read_bytes()
    handoff.write_bytes(original_handoff + b"\n")
    tampered_handoff = must_fail(verify)
    expect(tampered_handoff, "MODIFIED: progress/tests_demo_feature.md (handoff)")
    expect(must_fail(installed_validate(target)), "handoff")
    handoff.write_bytes(original_handoff)
    must_run(verify)
    must_run(installed_validate(target))

    # A locked deleted file must stay deleted.
    must_run(
        [
            *harness,
            "test-lock",
            "create",
            "demo_feature",
            "--files",
            "tests/test_demo.py",
            "--deleted",
            "tests/test_gone.py",
            "--reason",
            "record removed legacy test",
            "--target",
            target,
        ]
    )
    must_run(verify)
    deleted_doc = read_json(lock)
    assert deleted_doc["revision"] == 3, deleted_doc
    assert [entry["reason"] for entry in deleted_doc["recreations"]] == [
        "fix flaky fixture",
        "record removed legacy test",
    ], deleted_doc
    gone = target / "tests/test_gone.py"
    gone.write_text("def test_gone():\n    pass\n", encoding="utf-8")
    resurrected = must_fail(verify)
    expect(resurrected, "RESURRECTED: tests/test_gone.py")
    expect(must_fail(installed_validate(target)), "RESURRECTED")
    gone.unlink()
    must_run(verify)
    must_run(installed_validate(target))

    # Paths may never escape the target.
    escaped = must_fail(
        [
            *harness,
            "test-lock",
            "create",
            "demo_feature",
            "--files",
            "../outside.py",
            "--reason",
            "verify path escape still fails",
            "--target",
            target,
        ]
    )
    expect(escaped, "path escapes target")
    must_run(verify)

    # Closing a feature forbids every per-feature artifact.
    set_features(
        target, [feature(name="demo_feature", sdd=True, status="done")]
    )
    leftover_lock = must_fail(installed_validate(target))
    expect(leftover_lock, "tests_demo_feature.lock.json")
    for prefix in ("spec", "tests", "impl", "review"):
        (target / f"progress/{prefix}_demo_feature.md").write_text(
            "# Feature artifact\n", encoding="utf-8"
        )
    active = target / "progress/active/demo_feature.md"
    active.parent.mkdir()
    active.write_text("# Active work\n", encoding="utf-8")
    leftovers = must_fail(installed_validate(target))
    for name in (
        "spec_demo_feature.md",
        "tests_demo_feature.md",
        "impl_demo_feature.md",
        "review_demo_feature.md",
        "tests_demo_feature.lock.json",
        "active/demo_feature.md",
    ):
        expect(leftovers, name)
    for prefix in ("spec", "tests", "impl", "review"):
        (target / f"progress/{prefix}_demo_feature.md").unlink()
    active.unlink()
    lock.unlink()
    must_run(installed_validate(target))


def check_preflight(base: Path) -> None:
    target = install_target(base, "preflight-vendor")
    set_features(
        target,
        [feature(name="preflight_demo", sdd=True, status="in_progress")],
    )
    spec = write_spec(target, 1, "preflight_demo")
    locked_test = target / "tests/test_demo.py"
    locked_test.parent.mkdir()
    locked_test.write_text("def test_demo():\n    assert True\n", encoding="utf-8")
    unlocked_test = target / "tests/test_unlocked.py"
    unlocked_test.write_text("def test_unlocked():\n    assert True\n", encoding="utf-8")
    (target / "progress/tests_preflight_demo.md").write_text(
        "# Handoff\n\nTHIS IS THE TESTS\n", encoding="utf-8"
    )
    harness = [PYTHON, HARNESS]
    create_args = [
        *harness,
        "test-lock",
        "create",
        "preflight_demo",
        "--files",
        "tests/test_demo.py",
        "--target",
        target,
    ]
    must_run(create_args)
    git(target, "init", "-b", "main")
    git(target, "config", "user.name", "Harness Test")
    git(target, "config", "user.email", "test@example.invalid")
    git(target, "add", "-A")
    git(target, "commit", "-m", "chore: baseline")

    preflight = [*harness, "preflight", "preflight_demo", "--target", target]

    # Unchecked spec task fails clearly.
    tasks_file = spec / "tasks.md"
    original_tasks = tasks_file.read_text(encoding="utf-8")
    tasks_file.write_text(
        original_tasks + "- [ ] T2 — Later. Covers: R1.\n", encoding="utf-8"
    )
    unchecked = must_fail([*preflight, "--skip-init", "--json"])
    assert unchecked.returncode == 1
    unchecked_doc = json.loads(unchecked.stdout)
    assert unchecked_doc["status"] == "KO", unchecked_doc
    task_check = {
        item["name"]: item for item in unchecked_doc["checks"]
    }["tasks"]
    assert not task_check["ok"], task_check
    assert any("T2" in issue for issue in task_check["issues"]), task_check
    assert {item["name"]: item for item in unchecked_doc["checks"]}["init"][
        "skipped"
    ] is True
    tasks_file.write_text(original_tasks, encoding="utf-8")

    # A modified test file missing from the lock manifest fails coverage.
    unlocked_test.write_text(
        "def test_unlocked():\n    assert False\n", encoding="utf-8"
    )
    uncovered = must_fail([*preflight, "--skip-init", "--json"])
    assert uncovered.returncode == 1
    uncovered_doc = json.loads(uncovered.stdout)
    assert uncovered_doc["status"] == "KO", uncovered_doc
    lock_check = {
        item["name"]: item for item in uncovered_doc["checks"]
    }["test_lock"]
    assert not lock_check["ok"], lock_check
    assert any(
        "tests/test_unlocked.py" in issue for issue in lock_check["issues"]
    ), lock_check
    unlocked_test.write_text(
        "def test_unlocked():\n    assert True\n", encoding="utf-8"
    )

    # All tasks checked, modified test file locked, and ./init.sh --strict green.
    locked_test.write_text(
        "def test_demo():\n    assert True\n    # covered\n", encoding="utf-8"
    )
    must_run(
        [
            *create_args,
            "--reason",
            "preflight locked test update",
        ]
    )
    passed = must_run([*preflight, "--json"])
    assert passed.returncode == 0
    passed_doc = json.loads(passed.stdout)
    assert passed_doc["status"] == "OK", passed_doc
    assert all(item["ok"] for item in passed_doc["checks"]), passed_doc


# --------------------------------------------------------------------------
# 5. SDD invariants
# --------------------------------------------------------------------------


def check_sdd_invariants(base: Path) -> None:
    target = install_target(base, "sdd-vendor")
    set_features(
        target,
        [feature(name="sdd_demo", title="SDD demo", sdd=True, status="spec_ready")],
    )
    expect(must_fail(validate(target)), "missing spec folder")

    spec = target / "specs/001_sdd_demo"
    spec.mkdir(parents=True)
    (spec / "requirements.md").write_text(
        "# Requirements\n\n"
        "## R1\n\nThe system MUST work.\n\n"
        "## R2\n\nThe system MUST also work.\n",
        encoding="utf-8",
    )
    (spec / "tasks.md").write_text(
        "# Tasks\n\n- [x] T1 — Do it. Covers: R1, R2.\n", encoding="utf-8"
    )
    (spec / "design.md").write_text("# Design\n\nNo slice yet.\n", encoding="utf-8")
    expect(must_fail(validate(target)), "no '## Slice' section")

    (spec / "design.md").write_text(
        "# Design\n\n"
        "## Slice\n\n"
        "- **Entry point:** CLI.\n"
        "- **Layers:** CLI, service.\n"
        "- **Demo:** `demo`.\n",
        encoding="utf-8",
    )
    expect(must_fail(validate(target)), "Slice is missing: enabler")

    (spec / "design.md").write_text(
        "# Design\n\n"
        "## Slice\n\n"
        "- **Entry point:** CLI.\n"
        "- **Layers:** CLI, service.\n"
        "- **Demo:** `demo`.\n"
        "- **Enabler:** no.\n",
        encoding="utf-8",
    )
    expect(must_fail(validate(target)), "no '## Dependencies' section")

    (spec / "design.md").write_text(
        "# Design\n\n"
        "## Slice\n\n"
        "- **Entry point:** CLI.\n"
        "- **Layers:** CLI, service.\n"
        "- **Demo:** `demo`.\n"
        "- **Enabler:** no.\n\n"
        "## Dependencies\n\n"
        "- **New dependency:** none.\n",
        encoding="utf-8",
    )
    expect(
        must_fail(validate(target)),
        "Dependencies is missing: existing dependencies, consent",
    )

    (spec / "design.md").write_text(SLICE, encoding="utf-8")
    must_run(validate(target))

    set_features(
        target,
        [feature(name="sdd_demo", title="SDD demo", sdd=True, status="done")],
    )
    missing_tests = must_fail(validate(target))
    expect(missing_tests, "missing")
    expect(missing_tests, "tests.md")

    (spec / "tests.md").write_text(
        "# Tests\n\n- `test_work` covers R1.\n", encoding="utf-8"
    )
    uncovered = must_fail(validate(target))
    expect(uncovered, "requirement R2 is not covered by tests.md")
    (spec / "tests.md").write_text(
        "# Tests\n\n- `test_work` covers R1 and R2.\n", encoding="utf-8"
    )
    must_run(validate(target))

    with (spec / "tasks.md").open("a", encoding="utf-8") as handle:
        handle.write("- [ ] T2 — Later. Covers: R2.\n")
    expect(must_fail(validate(target)), "unchecked task")
    (spec / "tasks.md").write_text(
        (spec / "tasks.md")
        .read_text(encoding="utf-8")
        .replace("- [ ] T2", "- [x] T2"),
        encoding="utf-8",
    )
    must_run(validate(target))


# --------------------------------------------------------------------------
# 6. Effort lanes and parallel progress
# --------------------------------------------------------------------------


def check_efforts(base: Path) -> None:
    target = install_target(base, "effort-link", "generic", "link")
    set_features(target, [feature(name="quick_pass", effort="quick")])
    must_run(validate(target))
    assert not (target / "specs/001_quick_pass").exists(), (
        "quick effort must not require a spec folder"
    )

    set_features(
        target, [feature(name="quick_pass", effort="quick", sdd=True)]
    )
    expect(
        must_fail(validate(target)),
        "cannot be combined with sdd: true",
    )

    set_features(
        target, [feature(name="quick_pass", effort="quick", acceptance=[])]
    )
    expect(
        must_fail(validate(target)),
        "effort 'quick' requires acceptance criteria",
    )

    set_features(target, [feature(name="bad_effort", effort="invalid")])
    expect(must_fail(validate(target)), "'effort' must be one of")

    # Role options accept string/boolean maps and reject other types.
    set_features(target, [feature(name="quick_pass", effort="quick")])

    def set_role(role_cfg: dict[str, Any]) -> None:
        edit_json(
            target / "harness.config.json",
            lambda data: data.setdefault("agents", {})
            .setdefault("roles", {})
            .__setitem__("implementer", role_cfg),
        )

    set_role(
        {
            "tier": "coding",
            "provider": "opencode",
            "model": "opencode-go/deepseek-v4.1-flash",
            "options": {"variant": "max", "fast": False},
        }
    )
    must_run(validate(target))

    set_role({"tier": "coding", "options": ["max"]})
    expect(
        must_fail(validate(target)),
        "agents.roles.implementer.options must be an object",
    )

    set_role({"tier": "coding", "options": {"variant": 3}})
    expect(
        must_fail(validate(target)),
        "agents.roles.implementer.options.variant must be a string or boolean",
    )

    # Restore valid role, then validate agents.tournament settings.
    set_role({"tier": "coding"})

    def set_tournament(tournament_cfg: Any) -> None:
        edit_json(
            target / "harness.config.json",
            lambda data: data.setdefault("agents", {}).__setitem__(
                "tournament", tournament_cfg
            ),
        )

    set_tournament(
        {
            "enabled": True,
            "candidates": 3,
            "efforts": ["complex"],
            "profiles": ["minimal", "idiomatic", "defensive"],
        }
    )
    must_run(validate(target))

    set_tournament({"enabled": True, "candidates": 4})
    expect(
        must_fail(validate(target)),
        "agents.tournament.candidates must be an integer between 1 and 3",
    )

    set_tournament({"enabled": True, "candidates": True})
    expect(
        must_fail(validate(target)),
        "agents.tournament.candidates must be an integer between 1 and 3",
    )

    set_tournament({"enabled": True, "efforts": ["invalid"]})
    expect(
        must_fail(validate(target)),
        "agents.tournament.efforts must list values from quick, standard, complex",
    )

    set_tournament({"enabled": True, "profiles": []})
    expect(
        must_fail(validate(target)),
        "agents.tournament.profiles must be a non-empty array of strings",
    )


def check_parallel(base: Path) -> None:
    target = install_target(base, "parallel-link", "generic", "link")
    set_max_in_progress(target, 2)
    active = target / "progress/active"
    active.mkdir()
    for name in ("alpha", "beta"):
        (active / f"{name}.md").write_text("# Work\n", encoding="utf-8")
    set_features(
        target,
        [
            feature(id=1, name="alpha", sdd=False, status="in_progress"),
            feature(id=2, name="beta", sdd=False, status="in_progress"),
            feature(id=3, name="gamma", sdd=False),
        ],
    )
    must_run(validate(target))

    (active / "alpha.md").write_text("", encoding="utf-8")
    expect(
        must_fail(validate(target)), "progress/active/alpha.md is empty"
    )
    (active / "alpha.md").write_text("# Work\n", encoding="utf-8")
    must_run(validate(target))

    set_features(
        target,
        [
            feature(id=1, name="alpha", sdd=False, status="in_progress"),
            feature(id=2, name="beta", sdd=False, status="in_progress"),
            feature(id=3, name="gamma", sdd=False, status="in_progress"),
        ],
    )
    expect(
        must_fail(validate(target)), "3 features are in_progress (max 2)"
    )


def check_orphan_progress(base: Path) -> None:
    target = install_target(base, "orphan-progress", "generic", "link")
    write_spec(target, 3, "spec_ready_feat")
    set_features(
        target,
        [
            feature(id=1, name="done_feat", sdd=False, status="done"),
            feature(id=2, name="pending_feat", sdd=False, status="pending"),
            feature(
                id=3, name="spec_ready_feat", sdd=True, status="spec_ready"
            ),
            feature(id=4, name="in_progress_feat", sdd=False, status="in_progress"),
            feature(
                id=5,
                name="blocked_feat",
                sdd=False,
                status="blocked",
                notes="waiting on dependency",
            ),
        ],
    )
    valid_artifacts = (
        "progress/spec_spec_ready_feat.md",
        "progress/review_in_progress_feat.md",
        "progress/impl_blocked_feat.md",
        "progress/active/in_progress_feat.md",
        "progress/active/blocked_feat.md",
    )
    for relative in valid_artifacts:
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Feature artifact\n", encoding="utf-8")
    must_run(validate(target))

    orphans = (
        (
            "progress/impl_done_feat.md",
            "done feature 'done_feat'",
        ),
        (
            "progress/review_pending_feat.md",
            "pending feature 'pending_feat'",
        ),
        (
            "progress/spec_ghost_feat.md",
            "unknown feature 'ghost_feat'",
        ),
        (
            "progress/tests_ghost_feat.lock.json",
            "unknown feature 'ghost_feat'",
        ),
        (
            "progress/active/ghost_feat.md",
            "unknown feature 'ghost_feat'",
        ),
    )
    for relative, message in orphans:
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Orphan artifact\n", encoding="utf-8")
        result = must_fail(validate(target))
        expect(result, relative)
        expect(result, message)
        path.unlink()
        must_run(validate(target))
    for relative in valid_artifacts:
        (target / relative).unlink()


# --------------------------------------------------------------------------
# 7. Protected paths
# --------------------------------------------------------------------------


def check_protected_paths(base: Path) -> None:
    target = install_target(base, "protected-vendor")
    set_protected_paths(target, ["src/**"])
    git(target, "init", "-b", "main")
    git(target, "config", "user.name", "Harness Test")
    git(target, "config", "user.email", "test@example.invalid")
    git(target, "add", "-A")
    git(target, "commit", "-m", "chore: baseline")

    must_run(validate(target, "--check-protected-paths"))
    source = target / "src"
    source.mkdir()
    (source / "app.py").write_text("print('app')\n", encoding="utf-8")
    modified = must_fail(validate(target, "--check-protected-paths"))
    expect(modified, "protected path modified: src/app.py")
    must_run(validate(target))

    (source / "app.py").unlink()
    source.rmdir()
    docs = target / "docs"
    docs.mkdir()
    (docs / "note.md").write_text("# Note\n", encoding="utf-8")
    untouched = must_run(validate(target, "--check-protected-paths"))
    expect(untouched, "protected paths untouched")


# --------------------------------------------------------------------------
# 8. feature_list.json merge driver
# --------------------------------------------------------------------------


def check_feature_list_merge_driver(base: Path) -> None:
    rule = "feature_list.json merge=harness-feature-list"
    driver = "harness merge-driver feature-list %O %A %B"

    # init and sync configure .gitattributes and local git config in a repo.
    target = base / "merge-driver-repo"
    target.mkdir()
    git(target, "init", "-b", "main")
    git(target, "config", "user.name", "Harness Test")
    git(target, "config", "user.email", "test@example.invalid")
    must_run(
        [
            PYTHON,
            HARNESS,
            "init",
            target,
            "--name",
            "merge-driver",
            "--description",
            "Demo project",
            "--mode",
            "vendor",
            "--runners",
            "generic",
        ]
    )
    set_checks(target)
    set_features(
        target,
        [
            feature(id=1, name="first", title="First", status="pending"),
            feature(id=2, name="second", title="Second", status="pending"),
        ],
    )

    attributes = target / ".gitattributes"
    assert attributes.is_file(), "init did not create .gitattributes"
    assert rule in attributes.read_text(encoding="utf-8").splitlines()
    assert git(
        target, "config", "--local", "--get", "merge.harness-feature-list.name"
    ).stdout.strip() == "Harness feature_list.json merge driver"
    assert git(
        target, "config", "--local", "--get", "merge.harness-feature-list.driver"
    ).stdout.strip() == driver

    # sync preserves existing .gitattributes content, avoids duplicates and
    # re-applies missing git config.
    with attributes.open("a", encoding="utf-8") as handle:
        handle.write("*.png binary\n")
    git(target, "config", "--local", "--unset", "merge.harness-feature-list.driver")
    sync(target)
    lines = attributes.read_text(encoding="utf-8").splitlines()
    assert lines.count(rule) == 1, lines
    assert "*.png binary" in lines, lines
    assert git(
        target, "config", "--local", "--get", "merge.harness-feature-list.driver"
    ).stdout.strip() == driver
    sync(target)
    lines = attributes.read_text(encoding="utf-8").splitlines()
    assert lines.count(rule) == 1, lines
    assert "*.png binary" in lines, lines

    # Non-git targets still get .gitattributes and skip git config cleanly.
    non_git = base / "merge-driver-nongit"
    non_git.mkdir()
    must_run(
        [
            PYTHON,
            HARNESS,
            "init",
            non_git,
            "--name",
            "non-git",
            "--description",
            "Demo project",
            "--mode",
            "link",
            "--runners",
            "generic",
        ]
    )
    assert rule in (non_git / ".gitattributes").read_text(
        encoding="utf-8"
    ).splitlines()

    git(target, "add", "-A")
    git(target, "commit", "-m", "chore: baseline")

    # Two branches append different features, advance the same status and edit
    # different fields of the same feature: merge cleanly with status precedence.
    git(target, "checkout", "-b", "feature/a")
    data = read_json(target / "feature_list.json")
    data["features"][0]["status"] = "in_progress"
    data["features"][1]["title"] = "Second A"
    data["features"].append(feature(id=3, name="gamma", title="Gamma"))
    write_json(target / "feature_list.json", data)
    git(target, "add", "feature_list.json")
    git(target, "commit", "-m", "feat: branch a")

    git(target, "checkout", "main")
    git(target, "checkout", "-b", "feature/b")
    data = read_json(target / "feature_list.json")
    data["features"][0]["status"] = "done"
    data["features"][1]["acceptance"] = ["changed by b"]
    data["features"].append(feature(id=4, name="delta", title="Delta"))
    write_json(target / "feature_list.json", data)
    git(target, "add", "feature_list.json")
    git(target, "commit", "-m", "feat: branch b")

    git(target, "checkout", "feature/a")
    git(
        target,
        "merge",
        "--no-edit",
        "feature/b",
        env=harness_path_env(),
    )
    merged_text = (target / "feature_list.json").read_text(encoding="utf-8")
    assert merged_text.endswith("\n")
    merged = read_json(target / "feature_list.json")
    assert [item["id"] for item in merged["features"]] == [1, 2, 3, 4]
    by_id = {item["id"]: item for item in merged["features"]}
    assert by_id[1]["status"] == "done", by_id[1]
    assert by_id[2]["title"] == "Second A", by_id[2]
    assert by_id[2]["acceptance"] == ["changed by b"], by_id[2]
    assert by_id[3]["name"] == "gamma"
    assert by_id[4]["name"] == "delta"

    # Rebase another branch onto feature/a: appends and status precedence merge.
    git(target, "checkout", "main")
    git(target, "checkout", "-b", "feature/c")
    data = read_json(target / "feature_list.json")
    data["features"][0]["status"] = "spec_ready"
    data["features"].append(feature(id=5, name="epsilon", title="Epsilon"))
    write_json(target / "feature_list.json", data)
    git(target, "add", "feature_list.json")
    git(target, "commit", "-m", "feat: branch c")
    must_run(
        ["git", "rebase", "feature/a"], cwd=target, env=harness_path_env()
    )
    rebased = read_json(target / "feature_list.json")
    assert [item["id"] for item in rebased["features"]] == [1, 2, 3, 4, 5]
    assert rebased["features"][0]["status"] == "done"

    # A true conflict on the same non-status field fails closed without
    # corrupting <ours>, and git surfaces a regular merge conflict.
    conflict = base / "merge-driver-conflict"
    conflict.mkdir()
    base_file = conflict / "base.json"
    ours_file = conflict / "ours.json"
    theirs_file = conflict / "theirs.json"
    write_json(base_file, [feature(id=1, title="Base")])
    write_json(ours_file, [feature(id=1, title="Ours")])
    write_json(theirs_file, [feature(id=1, title="Theirs")])
    original_ours = ours_file.read_bytes()
    failed = must_fail(
        [
            PYTHON,
            HARNESS,
            "merge-driver",
            "feature-list",
            base_file,
            ours_file,
            theirs_file,
        ]
    )
    expect(failed, "conflicting values for feature 1 field 'title'")
    assert ours_file.read_bytes() == original_ours, "driver corrupted <ours>"

    git(target, "checkout", "main")
    git(target, "checkout", "-b", "feature/d")
    data = read_json(target / "feature_list.json")
    data["features"][0]["title"] = "Title D"
    write_json(target / "feature_list.json", data)
    git(target, "add", "feature_list.json")
    git(target, "commit", "-m", "feat: branch d")
    git(target, "checkout", "main")
    git(target, "checkout", "-b", "feature/e")
    data = read_json(target / "feature_list.json")
    data["features"][0]["title"] = "Title E"
    write_json(target / "feature_list.json", data)
    git(target, "add", "feature_list.json")
    git(target, "commit", "-m", "feat: branch e")
    git(target, "checkout", "feature/d")
    merge_conflict = run(
        ["git", "merge", "--no-edit", "feature/e"],
        cwd=target,
        env=harness_path_env(),
    )
    assert merge_conflict.returncode != 0, output(merge_conflict)
    expect(merge_conflict, "CONFLICT")
    git(target, "merge", "--abort")


# --------------------------------------------------------------------------
# 9. Deterministic git CLI (offline bare remote + clone)
# --------------------------------------------------------------------------


def check_git_cli(base: Path) -> None:
    seed = base / "git-seed"
    seed.mkdir()
    git(seed, "init", "-b", "main")
    git(seed, "config", "user.name", "Harness Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / "README.md").write_text("base\n", encoding="utf-8")
    git(seed, "add", "README.md")
    git(seed, "commit", "-m", "chore: init")
    git(seed, "branch", "development")

    remote = base / "git-remote.git"
    must_run(["git", "init", "--bare", "-b", "main", remote])
    git(seed, "remote", "add", "origin", remote)
    git(seed, "push", "origin", "main", "development")

    work = base / "git-work"
    must_run(["git", "clone", remote, work])
    git(work, "config", "user.name", "Harness Test")
    git(work, "config", "user.email", "test@example.invalid")

    command = [PYTHON, HARNESS, "git"]
    unapproved = must_fail(
        [*command, "prepare", "demo_feat", "--target", work]
    )
    expect(unapproved, "explicit user approval")

    (work / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    dirty = must_fail(
        [*command, "prepare", "demo_feat", "--target", work, "--approved"]
    )
    expect(dirty, "working tree is dirty")
    (work / "dirty.txt").unlink()

    prepared = must_run(
        [
            *command,
            "prepare",
            "--feature",
            "demo_feat",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    payload = json.loads(prepared.stdout)
    assert payload["status"] == "OK", payload
    assert payload["base"] == "development", payload
    assert payload["branch"] == "feature/demo_feat", payload
    assert payload["remote"] == "origin", payload
    assert git(work, "branch", "--show-current").stdout.strip() == (
        "feature/demo_feat"
    )

    (work / "demo.txt").write_text("demo\n", encoding="utf-8")
    non_conventional = must_fail(
        [
            *command,
            "commit",
            "--message",
            "bad message",
            "--files",
            "demo.txt",
            "--target",
            work,
            "--approved",
        ]
    )
    expect(non_conventional, "conventional commit")

    committed = must_run(
        [
            *command,
            "commit",
            "--message",
            "feat: add demo",
            "--files",
            "demo.txt",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    commit = json.loads(committed.stdout)
    assert commit["status"] == "OK", commit
    assert commit["branch"] == "feature/demo_feat", commit
    assert git(work, "rev-parse", "HEAD").stdout.strip() == commit["sha"]

    pushed = must_run(
        [
            *command,
            "push",
            "--remote",
            "origin",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    assert json.loads(pushed.stdout)["status"] == "OK"
    remote_head = must_run(
        ["git", "--git-dir", remote, "rev-parse", "refs/heads/feature/demo_feat"]
    ).stdout.strip()
    assert remote_head == commit["sha"], "push did not reach the bare remote"

    git(work, "checkout", "development")
    protected = must_fail(
        [*command, "push", "--remote", "origin", "--target", work, "--approved"]
    )
    expect(protected, "refusing to push protected branch 'development'")

    # Committing dirty work on a base branch can safely create a new branch.
    dev_head = git(work, "rev-parse", "development").stdout.strip()
    (work / "dirty_branch.txt").write_text("from dirty\n", encoding="utf-8")
    protected_create = must_fail(
        [
            *command,
            "commit",
            "--create-branch",
            "main",
            "--message",
            "feat: refuse protected branch",
            "--files",
            "dirty_branch.txt",
            "--target",
            work,
            "--approved",
        ]
    )
    expect(protected_create, "refusing to create protected branch 'main'")

    branched = must_run(
        [
            *command,
            "commit",
            "--create-branch",
            "feature/from_dirty",
            "--message",
            "feat: commit on new branch",
            "--files",
            "dirty_branch.txt",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    branched_payload = json.loads(branched.stdout)
    assert branched_payload["status"] == "OK", branched_payload
    assert branched_payload["branch"] == "feature/from_dirty", branched_payload
    assert git(work, "branch", "--show-current").stdout.strip() == "feature/from_dirty"
    assert git(work, "rev-parse", "development").stdout.strip() == dev_head

    (work / "another.txt").write_text("dup\n", encoding="utf-8")
    existing_create = must_fail(
        [
            *command,
            "commit",
            "--create-branch",
            "feature/from_dirty",
            "--message",
            "feat: reject existing branch",
            "--files",
            "another.txt",
            "--target",
            work,
            "--approved",
        ]
    )
    expect(existing_create, "branch feature/from_dirty already exists")

    (work / "another.txt").unlink()

    # --files-from-stdin handles literal bracket paths without shell expansion.
    bracket_rel = "web/app/elecciones/[id]/page.tsx"
    bracket_file = work / bracket_rel
    bracket_file.parent.mkdir(parents=True)
    bracket_file.write_text("export default function Page() {}\n", encoding="utf-8")
    empty_stdin = must_fail(
        [
            *command,
            "commit",
            "--message",
            "feat: reject empty stdin",
            "--files-from-stdin",
            "--target",
            work,
            "--approved",
        ],
        input_text="\n   \n",
    )
    expect(empty_stdin, "--files-from-stdin received no paths")
    stdin_commit = must_run(
        [
            *command,
            "commit",
            "--message",
            "feat: add bracket route",
            "--files-from-stdin",
            "--target",
            work,
            "--approved",
            "--json",
        ],
        input_text=f"\n  {bracket_rel}  \n\n",
    )
    assert json.loads(stdin_commit.stdout)["status"] == "OK", stdin_commit.stdout
    show = git(work, "show", "--name-only", "--pretty=format:", "HEAD")
    assert bracket_rel in show.stdout, show.stdout

    # --staged commits already-staged entries and fails closed when empty.
    (work / "staged.txt").write_text("staged\n", encoding="utf-8")
    (work / "unstaged.txt").write_text("unstaged\n", encoding="utf-8")
    git(work, "add", "staged.txt")
    staged_commit = must_run(
        [
            *command,
            "commit",
            "--message",
            "feat: commit staged only",
            "--staged",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    assert json.loads(staged_commit.stdout)["status"] == "OK", staged_commit.stdout
    show = git(work, "show", "--name-only", "--pretty=format:", "HEAD")
    assert "staged.txt" in show.stdout, show.stdout
    assert "unstaged.txt" not in show.stdout, show.stdout
    nothing_staged = must_fail(
        [
            *command,
            "commit",
            "--message",
            "feat: nothing staged",
            "--staged",
            "--target",
            work,
            "--approved",
        ]
    )
    expect(nothing_staged, "nothing staged to commit")

    # Conflicting staging flags fail closed.
    conflict = must_fail(
        [
            *command,
            "commit",
            "--message",
            "feat: conflicting flags",
            "--staged",
            "--files",
            "unstaged.txt",
            "--target",
            work,
            "--approved",
        ]
    )
    expect(conflict, "specify exactly one of --files")
    (work / "unstaged.txt").unlink()
    must_fail(
        [
            *command,
            "prepare",
            "sync_harness",
            "--prefix",
            "bad",
            "--target",
            work,
            "--approved",
        ]
    )
    chore_prepared = must_run(
        [
            *command,
            "prepare",
            "sync_harness",
            "--prefix",
            "chore",
            "--target",
            work,
            "--approved",
            "--json",
        ]
    )
    chore_payload = json.loads(chore_prepared.stdout)
    assert chore_payload["status"] == "OK", chore_payload
    assert chore_payload["branch"] == "chore/sync_harness", chore_payload
    assert git(work, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == (
        "chore/sync_harness"
    )

    # Merged-PR push guard: refuse pushing to a branch whose PR is already MERGED
    # unless an OPEN PR exists for that branch.
    fake_bin = base / "fake-gh-bin"
    fake_bin.mkdir()
    fake_gh = fake_bin / "gh"
    fake_gh.write_text(
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "print(os.environ.get('FAKE_GH_JSON', '[]'))\n",
        encoding="utf-8",
    )
    fake_gh.chmod(0o755)
    base_env = {**os.environ, "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}"}

    merged_push = subprocess.run(
        [
            str(PYTHON),
            str(HARNESS),
            "git",
            "push",
            "--remote",
            "origin",
            "--target",
            str(work),
            "--approved",
        ],
        capture_output=True,
        text=True,
        env={**base_env, "FAKE_GH_JSON": '[{"number": 7, "state": "MERGED"}]'},
    )
    assert merged_push.returncode != 0, merged_push.stdout + merged_push.stderr
    expect(merged_push, "already has a merged PR (#7)")

    open_push = subprocess.run(
        [
            str(PYTHON),
            str(HARNESS),
            "git",
            "push",
            "--remote",
            "origin",
            "--target",
            str(work),
            "--approved",
        ],
        capture_output=True,
        text=True,
        env={
            **base_env,
            "FAKE_GH_JSON": '[{"number": 7, "state": "MERGED"}, {"number": 8, "state": "OPEN"}]',
        },
    )
    assert open_push.returncode == 0, open_push.stdout + open_push.stderr


def check_git_pr_parent_guard(base: Path) -> None:
    repo = base / "pr-guard-repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Harness Test")
    git(repo, "config", "user.email", "test@example.invalid")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    write_json(
        repo / "feature_list.json",
        {
            "features": [
                feature(id=1, name="parent", status="pending"),
                feature(id=2, name="child", status="pending"),
            ]
        },
    )
    git(repo, "add", "README.md", "feature_list.json")
    git(repo, "commit", "-m", "chore: init")

    git(repo, "checkout", "-b", "feature/parent")
    (repo / "parent.txt").write_text("parent\n", encoding="utf-8")
    write_json(
        repo / "feature_list.json",
        {
            "features": [
                feature(id=1, name="parent", status="in_progress"),
                feature(id=2, name="child", status="pending"),
            ]
        },
    )
    git(repo, "add", "parent.txt", "feature_list.json")
    git(repo, "commit", "-m", "feat: parent work")

    git(repo, "checkout", "-b", "feature/child")
    (repo / "child.txt").write_text("child\n", encoding="utf-8")
    git(repo, "add", "child.txt")
    git(repo, "commit", "-m", "feat: child work")

    body = base / "pr-guard-body.md"
    body.write_text("PR body\n", encoding="utf-8")

    fake_bin = base / "fake-gh-parent-bin"
    fake_bin.mkdir()
    fake_gh = fake_bin / "gh"
    fake_gh.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "args = sys.argv[1:]\n"
        "if 'pr' in args and 'list' in args:\n"
        "    head = args[args.index('--head') + 1] if '--head' in args else ''\n"
        "    open_heads = [h for h in os.environ.get('FAKE_GH_OPEN_HEADS', '').split(',') if h]\n"
        "    if head in open_heads:\n"
        "        print(json.dumps([{'number': 3, 'url': 'https://example.invalid/pr/3'}]))\n"
        "    else:\n"
        "        print('[]')\n"
        "    sys.exit(0)\n"
        "if 'pr' in args and 'view' in args:\n"
        "    print(json.dumps({'state': 'OPEN', "
        "'baseRefName': os.environ.get('FAKE_GH_BASE', ''), "
        "'headRefName': 'feature/child', "
        "'url': 'https://example.invalid/pr/4', "
        "'title': 'feat: child'}))\n"
        "    sys.exit(0)\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    fake_gh.chmod(0o755)
    base_env = {
        **os.environ,
        "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
    }
    command = [
        PYTHON,
        HARNESS,
        "git",
        "pr",
        "--title",
        "feat: child",
        "--body-file",
        body,
        "--target",
        repo,
        "--approved",
        "--json",
    ]

    def pr(
        *extra: Any, open_heads: str = "", gh_base: str = "main"
    ) -> subprocess.CompletedProcess[str]:
        return run(
            [*command, *extra],
            env={
                **base_env,
                "FAKE_GH_OPEN_HEADS": open_heads,
                "FAKE_GH_BASE": gh_base,
            },
        )

    in_progress = pr("--base", "feature/parent", open_heads="feature/parent")
    assert in_progress.returncode != 0, output(in_progress)
    expect(in_progress, "parent feature 'parent' is not done")
    expect(in_progress, "in_progress")

    git(repo, "checkout", "feature/parent")
    write_json(
        repo / "feature_list.json",
        {
            "features": [
                feature(id=1, name="parent", status="done"),
                feature(id=2, name="child", status="pending"),
            ]
        },
    )
    (repo / "progress").mkdir()
    (repo / "progress/impl_parent.md").write_text("handoff\n", encoding="utf-8")
    git(repo, "add", "feature_list.json", "progress/impl_parent.md")
    git(repo, "commit", "-m", "chore: mark parent done")
    git(repo, "checkout", "feature/child")
    git(repo, "rebase", "feature/parent")
    leftover = pr("--base", "feature/parent", open_heads="feature/parent")
    assert leftover.returncode != 0, output(leftover)
    expect(leftover, "leftover progress artifact")
    expect(leftover, "progress/impl_parent.md")

    git(repo, "checkout", "feature/parent")
    git(repo, "rm", "progress/impl_parent.md")
    git(repo, "commit", "-m", "chore: clean parent artifacts")
    git(repo, "checkout", "feature/child")
    git(repo, "rebase", "feature/parent")
    trunk_base = pr("--base", "main", open_heads="feature/parent")
    assert trunk_base.returncode != 0, output(trunk_base)
    expect(
        trunk_base,
        "branch contains unmerged commits from 'feature/parent'; "
        "target 'feature/parent' as --base or use --stack",
    )

    no_pr = pr("--base", "feature/parent", open_heads="")
    assert no_pr.returncode != 0, output(no_pr)
    expect(no_pr, "parent branch 'feature/parent' has no open PR")

    succeeded = pr(
        "--base",
        "feature/parent",
        open_heads="feature/parent",
        gh_base="feature/parent",
    )
    assert succeeded.returncode == 0, output(succeeded)
    payload = json.loads(succeeded.stdout)
    assert payload["status"] == "OK", payload
    assert payload["base"] == "feature/parent", payload
    assert payload["head"] == "feature/child", payload


def check_git_sync_main(base: Path) -> None:
    seed = base / "sync-main-seed"
    seed.mkdir()
    git(seed, "init", "-b", "main")
    git(seed, "config", "user.name", "Harness Test")
    git(seed, "config", "user.email", "test@example.invalid")
    (seed / "README.md").write_text("base\n", encoding="utf-8")
    git(seed, "add", "README.md")
    git(seed, "commit", "-m", "chore: init")

    remote = base / "sync-main-remote.git"
    must_run(["git", "init", "--bare", "-b", "main", remote])
    git(seed, "remote", "add", "origin", remote)
    git(seed, "push", "origin", "main")

    work = base / "sync-main-work"
    must_run(["git", "clone", remote, work])
    git(work, "config", "user.name", "Harness Test")
    git(work, "config", "user.email", "test@example.invalid")
    upstream = base / "sync-main-upstream"
    must_run(["git", "clone", remote, upstream])
    git(upstream, "config", "user.name", "Harness Test")
    git(upstream, "config", "user.email", "test@example.invalid")

    command = [PYTHON, HARNESS, "git"]

    unapproved = must_fail([*command, "sync-main", "--target", work])
    expect(unapproved, "explicit user approval")

    (work / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    dirty = must_fail(
        [*command, "sync-main", "--target", work, "--approved"]
    )
    expect(dirty, "working tree is dirty")
    (work / "dirty.txt").unlink()

    old_sha = git(work, "rev-parse", "main").stdout.strip()
    (upstream / "ff.txt").write_text("ff\n", encoding="utf-8")
    git(upstream, "add", "ff.txt")
    git(upstream, "commit", "-m", "chore: ff commit")
    git(upstream, "push", "origin", "main")
    remote_sha = git(upstream, "rev-parse", "main").stdout.strip()

    synced = must_run(
        [*command, "sync-main", "--target", work, "--approved", "--json"]
    )
    payload = json.loads(synced.stdout)
    assert payload["status"] == "OK", payload
    assert payload["mode"] == "fast_forward", payload
    assert payload["old_sha"] == old_sha, payload
    assert payload["new_sha"] == remote_sha, payload
    assert git(work, "rev-parse", "main").stdout.strip() == remote_sha
    assert (work / "ff.txt").is_file()

    up_to_date = must_run(
        [*command, "sync-main", "--target", work, "--approved", "--json"]
    )
    assert json.loads(up_to_date.stdout)["mode"] == "up_to_date"

    # Simulate a squash merge on origin/main followed by an extra commit.
    (work / "squash.txt").write_text("squashed change\n", encoding="utf-8")
    git(work, "add", "squash.txt")
    git(work, "commit", "-m", "feat: local squash candidate")
    local_squash_sha = git(work, "rev-parse", "main").stdout.strip()
    (upstream / "squash.txt").write_text("squashed change\n", encoding="utf-8")
    git(upstream, "add", "squash.txt")
    git(upstream, "commit", "-m", "feat: squash merged")
    (upstream / "after_squash.txt").write_text("follow-up\n", encoding="utf-8")
    git(upstream, "add", "after_squash.txt")
    git(upstream, "commit", "-m", "chore: after squash")
    git(upstream, "push", "origin", "main")
    squash_remote_sha = git(upstream, "rev-parse", "main").stdout.strip()

    aligned = must_run(
        [*command, "sync-main", "--target", work, "--approved", "--json"]
    )
    aligned_payload = json.loads(aligned.stdout)
    assert aligned_payload["status"] == "OK", aligned_payload
    assert aligned_payload["mode"] == "squash_aligned", aligned_payload
    assert aligned_payload["old_sha"] == local_squash_sha, aligned_payload
    assert aligned_payload["new_sha"] == squash_remote_sha, aligned_payload
    assert git(work, "rev-parse", "main").stdout.strip() == squash_remote_sha
    assert (work / "squash.txt").is_file()
    assert (work / "after_squash.txt").is_file()

    # Genuinely unmerged local changes fail closed and leave main untouched.
    (work / "local_only.txt").write_text("local work\n", encoding="utf-8")
    git(work, "add", "local_only.txt")
    git(work, "commit", "-m", "feat: unmerged local work")
    local_only_sha = git(work, "rev-parse", "main").stdout.strip()
    (upstream / "remote_only.txt").write_text("remote work\n", encoding="utf-8")
    git(upstream, "add", "remote_only.txt")
    git(upstream, "commit", "-m", "chore: remote follow-up")
    git(upstream, "push", "origin", "main")

    refused = must_fail(
        [*command, "sync-main", "--target", work, "--approved"]
    )
    expect(
        refused,
        "local branch 'main' has unmerged changes not present in 'origin/main'",
    )
    assert git(work, "rev-parse", "main").stdout.strip() == local_only_sha
    assert (work / "local_only.txt").is_file()
    assert not (work / "remote_only.txt").exists()


# --------------------------------------------------------------------------
# 10. Worktree CLI
# --------------------------------------------------------------------------


def check_worktree_cli(base: Path) -> None:
    config_target = install_target(base, "worktree-config", "generic", "link")
    edit_json(
        config_target / "harness.config.json",
        lambda data: data.__setitem__("worktree_copy", ["../escape"]),
    )
    expect(
        must_fail(validate(config_target)),
        "worktree_copy path must be relative without '..'",
    )

    repo = base / "wt-repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Harness Test")
    git(repo, "config", "user.email", "test@example.invalid")
    (repo / ".gitignore").write_text(".env\nsetup.txt\n", encoding="utf-8")
    (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (repo / "app.txt").write_text("base\n", encoding="utf-8")
    write_json(
        repo / "harness.config.json",
        {
            "project": "wt-repo",
            "harness_version": 2,
            "runners": ["generic"],
            "setup": ["printf 'bootstrapped\\n' > setup.txt"],
            "worktree_copy": [".env", "missing.env"],
            "checks": [{"name": "noop", "command": "true", "required": True}],
        },
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "chore: baseline")

    root = base / "wt-root"
    invalid = must_fail(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "create",
            "../escape",
            "--target",
            repo,
            "--root",
            root,
        ]
    )
    expect(invalid, "invalid worktree name")

    created = must_run(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "create",
            "merged",
            "--target",
            repo,
            "--root",
            root,
            "--json",
        ]
    )
    payload = json.loads(created.stdout)
    dest = root / "wt-repo" / "merged"
    assert payload["status"] == "OK", payload
    assert Path(payload["path"]).resolve() == dest.resolve()
    assert payload["branch"] == "feature/merged", payload
    assert ".env" in payload["copied"], payload
    assert "missing.env" in payload["skipped"], payload
    assert payload["setup"] == ["printf 'bootstrapped\\n' > setup.txt"], payload
    expect(created, "missing.env")
    assert (dest / ".env").read_text(encoding="utf-8") == "SECRET=1\n"
    assert (dest / "setup.txt").read_text(encoding="utf-8") == "bootstrapped\n"
    assert git(dest, "branch", "--show-current").stdout.strip() == "feature/merged"
    assert git(dest, "status", "--porcelain").stdout.strip() == ""

    (dest / "feature.txt").write_text("merged\n", encoding="utf-8")
    git(dest, "add", "feature.txt")
    git(dest, "commit", "-m", "feat: merged work")
    git(repo, "merge", "--no-edit", "feature/merged")

    dirty_dest = root / "wt-repo" / "dirty"
    must_run(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "create",
            "dirty",
            "--target",
            repo,
            "--root",
            root,
            "--skip-setup",
            "--json",
        ]
    )
    (dirty_dest / "dirty_work.txt").write_text("committed\n", encoding="utf-8")
    git(dirty_dest, "add", "dirty_work.txt")
    git(dirty_dest, "commit", "-m", "feat: dirty work")
    git(repo, "merge", "--no-edit", "feature/dirty")
    (dirty_dest / "dirty_work.txt").write_text("uncommitted\n", encoding="utf-8")

    orphan_dest = root / "wt-repo" / "orphan"
    must_run(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "create",
            "orphan",
            "--target",
            repo,
            "--root",
            root,
            "--skip-setup",
            "--json",
        ]
    )
    shutil.rmtree(orphan_dest)

    dry = must_run(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "clean",
            "--target",
            repo,
            "--root",
            root,
            "--dry-run",
            "--json",
        ]
    )
    dry_payload = json.loads(dry.stdout)
    assert dry_payload["status"] == "OK", dry_payload
    assert dry_payload["dry_run"] is True, dry_payload
    would = {Path(path).resolve() for path in dry_payload["would_remove"]}
    assert dest.resolve() in would, dry_payload
    assert orphan_dest.resolve() in would, dry_payload
    assert dirty_dest.resolve() not in would, dry_payload
    assert any(
        item["reason"] == "dirty" for item in dry_payload["skipped"]
    ), dry_payload
    assert dest.is_dir() and dirty_dest.is_dir()

    unapproved = must_fail(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "clean",
            "--target",
            repo,
            "--root",
            root,
        ]
    )
    expect(unapproved, "--approved")
    assert dest.is_dir()

    cleaned = must_run(
        [
            PYTHON,
            HARNESS,
            "worktree",
            "clean",
            "--target",
            repo,
            "--root",
            root,
            "--approved",
            "--json",
        ]
    )
    clean_payload = json.loads(cleaned.stdout)
    assert clean_payload["status"] == "OK", clean_payload
    removed = {Path(path).resolve() for path in clean_payload["removed"]}
    assert dest.resolve() in removed, clean_payload
    assert orphan_dest.resolve() in removed, clean_payload
    assert not dest.exists()
    assert dirty_dest.is_dir()
    assert any(
        item["path"] == str(dirty_dest.resolve())
        and item["reason"] == "dirty"
        for item in clean_payload["skipped"]
    ), clean_payload
    listing = git(repo, "worktree", "list", "--porcelain").stdout
    remaining = [
        line for line in listing.splitlines() if line.startswith("worktree ")
    ]
    assert len(remaining) == 2, listing


# --------------------------------------------------------------------------
# 11. Doctor hygiene warnings
# --------------------------------------------------------------------------


def check_doctor_hygiene(base: Path) -> None:
    target = install_target(base, "doctor-hygiene", "generic", "link")
    doctor = [PYTHON, HARNESS, "doctor", target]
    checkpoints = target / ".agents/checkpoints-project.md"
    specs_project = target / ".agents/specs-project.md"
    config_path = target / "harness.config.json"

    checkpoints.write_text(
        "# Project checkpoints\n\n- [ ] Custom project checkpoint.\n",
        encoding="utf-8",
    )

    clean = must_run(doctor)
    expect(clean, "0 warning(s)")
    assert "[WARN]" not in output(clean), output(clean)

    # Placeholder checkpoints-project.md warns without blocking doctor.
    checkpoints.write_text(
        "# Project checkpoints\n\n"
        "- [ ] (Add the first project-specific review checkpoint here.)\n",
        encoding="utf-8",
    )
    placeholder = must_run(doctor)
    expect(placeholder, "[WARN]")
    expect(placeholder, "checkpoints-project.md still contains the template placeholder")
    checkpoints.write_text(
        "# Project checkpoints\n\n- [ ] Custom project checkpoint.\n",
        encoding="utf-8",
    )

    # Invalid role option values warn without blocking doctor.
    original_config = config_path.read_bytes()
    edit_json(
        config_path,
        lambda data: data["agents"]["roles"].__setitem__(
            "implementer",
            {
                "tier": "coding",
                "options": {"thought_level": "extreme", "variant": ""},
            },
        ),
    )
    invalid_role = must_run(doctor)
    expect(invalid_role, "[WARN]")
    expect(invalid_role, "thought_level 'extreme' is invalid")
    expect(invalid_role, "options.variant must be a non-empty string")

    # thought_level drift between specs-project.md and roles also warns.
    config_path.write_bytes(original_config)
    edit_json(
        config_path,
        lambda data: data["agents"]["roles"].__setitem__(
            "implementer",
            {"tier": "coding", "options": {"thought_level": "high"}},
        ),
    )
    original_specs_project = specs_project.read_bytes()
    specs_project.write_text(
        "# SDD — doctor-hygiene additions\n\n"
        '- Use `thought_level: "medium"` for implementers.\n',
        encoding="utf-8",
    )
    drift = must_run(doctor)
    expect(drift, "[WARN]")
    expect(drift, "specs-project.md documents thought_level medium")
    expect(drift, "configures: high")
    config_path.write_bytes(original_config)
    specs_project.write_bytes(original_specs_project)

    must_run(doctor)

    # Misplaced and already-merged linked worktrees warn without blocking.
    git(target, "init", "-b", "main")
    git(target, "config", "user.name", "Harness Test")
    git(target, "config", "user.email", "test@example.invalid")
    git(target, "add", "-A")
    git(target, "commit", "-m", "chore: baseline")
    clean_git = must_run(doctor)
    expect(clean_git, "0 warning(s)")

    wt_root = base / "doctor-wt-root"
    outside = base / "doctor-misplaced"
    git(target, "worktree", "add", "-b", "feature/misplaced", str(outside))

    merged = wt_root / target.name / "merged"
    merged.parent.mkdir(parents=True)
    git(target, "worktree", "add", "-b", "feature/merged", str(merged))
    (merged / "merged.txt").write_text("merged\n", encoding="utf-8")
    git(merged, "add", "merged.txt")
    git(merged, "commit", "-m", "feat: merged work")
    git(target, "merge", "--no-edit", "feature/merged")

    worktree_env = {**os.environ, "HARNESS_WORKTREES_ROOT": str(wt_root)}
    worktree_warnings = must_run(doctor, env=worktree_env)
    expect(worktree_warnings, "is misplaced outside")
    expect(worktree_warnings, "branch is already merged into default branch 'main'")
    expect(worktree_warnings, "[WARN]")


# --------------------------------------------------------------------------
# 12. External feature sources
# --------------------------------------------------------------------------


def start_mock_server(
    responder: Callable[[str, str, dict[str, str], str], tuple[int, dict[str, Any]]],
) -> tuple[HTTPServer, list[dict[str, Any]], int]:
    """Serve mock JSON responses on a loopback ephemeral port."""
    requests: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            headers = {key.lower(): value for key, value in self.headers.items()}
            requests.append(
                {"method": method, "path": self.path, "headers": headers, "body": raw}
            )
            status, payload = responder(method, self.path, headers, raw)
            data = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, requests, int(server.server_address[1])


def stop_mock_server(server: HTTPServer) -> None:
    server.shutdown()
    server.server_close()


def set_feature_source(target: Path, source: dict[str, Any] | None) -> None:
    def change(data: dict[str, Any]) -> None:
        if source is None:
            data.pop("feature_source", None)
        else:
            data["feature_source"] = source

    edit_json(target / "harness.config.json", change)


def check_feature_sources(base: Path) -> None:
    # validate.py checks feature_source type and provider-required fields.
    target = install_target(base, "feature-source-validate", "generic", "link")
    set_feature_source(target, {"type": "bogus"})
    invalid_type = must_fail(validate(target))
    expect(invalid_type, "feature_source.type must be one of")

    set_feature_source(target, {"type": "obsidian-kanban"})
    expect(
        must_fail(validate(target)),
        "feature_source.path must be a non-empty string",
    )
    set_feature_source(target, {"type": "notion"})
    expect(
        must_fail(validate(target)),
        "feature_source.database_id must be a non-empty string",
    )
    set_feature_source(target, {"type": "jira"})
    expect(
        must_fail(validate(target)),
        "feature_source.base_url must be a non-empty string",
    )
    set_feature_source(target, {"type": "repo"})
    must_run(validate(target))
    set_feature_source(target, None)
    must_run(validate(target))

    # Obsidian Kanban: pull materializes the local queue, push is approval-gated
    # and moves/updates the card into the target column.
    kanban_target = install_target(base, "features-kanban", "generic", "link")
    edit_json(
        kanban_target / "harness.config.json",
        lambda data: data.setdefault("sdd", {}).__setitem__("default", False),
    )
    board = kanban_target / "board.md"
    board.write_text(
        "---\n"
        "kanban-plugin: board\n"
        "---\n"
        "\n"
        "## Todo\n"
        "\n"
        "- [ ] Build login flow #auth\n"
        "- [ ] Polish docs\n"
        "\n"
        "## Done\n"
        "\n"
        "- [x] Ship scaffold\n",
        encoding="utf-8",
    )
    set_feature_source(
        kanban_target, {"type": "obsidian-kanban", "path": "board.md"}
    )
    pulled = must_run(
        [
            PYTHON,
            HARNESS,
            "features",
            "pull",
            "--target",
            kanban_target,
            "--json",
        ]
    )
    pulled_payload = json.loads(pulled.stdout)
    assert pulled_payload["status"] == "OK", pulled_payload
    assert pulled_payload["type"] == "obsidian-kanban", pulled_payload
    assert pulled_payload["count"] == 3, pulled_payload
    queue = read_json(kanban_target / "feature_list.json")
    by_name = {item["name"]: item for item in queue["features"]}
    assert set(by_name) == {"build_login_flow", "polish_docs", "ship_scaffold"}
    assert by_name["build_login_flow"]["title"] == "Build login flow"
    assert by_name["build_login_flow"]["status"] == "pending"
    assert by_name["build_login_flow"]["external_id"] == "build_login_flow"
    assert by_name["build_login_flow"]["tags"] == ["auth"]
    assert by_name["ship_scaffold"]["status"] == "done"

    # Matching by external_id/name preserves local id and local fields.
    first_id = by_name["build_login_flow"]["id"]
    for item in queue["features"]:
        if item["name"] == "build_login_flow":
            item["acceptance"] = ["login works"]
            item["notes"] = "local note"
            item["effort"] = "quick"
            item["sdd"] = False
    write_json(kanban_target / "feature_list.json", queue)
    must_run(
        [
            PYTHON,
            HARNESS,
            "features",
            "pull",
            "--target",
            kanban_target,
            "--json",
        ]
    )
    re_pulled = read_json(kanban_target / "feature_list.json")["features"]
    merged = {item["name"]: item for item in re_pulled}["build_login_flow"]
    assert merged["id"] == first_id, merged
    assert merged["acceptance"] == ["login works"], merged
    assert merged["notes"] == "local note", merged
    assert merged["effort"] == "quick", merged
    assert merged["sdd"] is False, merged
    must_run(validate(kanban_target))

    unapproved = must_fail(
        [PYTHON, HARNESS, "features", "push", "--target", kanban_target]
    )
    expect(unapproved, "KO:")
    expect(unapproved, "explicit user approval")
    assert "- [ ] Build login flow #auth" in board.read_text(encoding="utf-8")

    edit_json(
        kanban_target / "feature_list.json",
        lambda data: next(
            item.__setitem__("status", "done")
            for item in data["features"]
            if item["name"] == "build_login_flow"
        ),
    )
    pushed = must_run(
        [
            PYTHON,
            HARNESS,
            "features",
            "push",
            "--target",
            kanban_target,
            "--approved",
            "--json",
        ]
    )
    pushed_payload = json.loads(pushed.stdout)
    assert pushed_payload["status"] == "OK", pushed_payload
    assert "build_login_flow" in pushed_payload["pushed"], pushed_payload
    rendered = board.read_text(encoding="utf-8")
    todo_part, done_part = rendered.split("## Done", 1)
    assert "Build login flow" not in todo_part, rendered
    assert "- [x] Build login flow #auth" in done_part, rendered
    assert "- [ ] Polish docs" in todo_part, rendered
    assert "- [x] Ship scaffold" in done_part, rendered

    # Notion pull against an offline loopback mock server.
    notion_target = install_target(base, "features-notion", "generic", "link")

    def notion_responder(
        method: str, path: str, headers: dict[str, str], body: str
    ) -> tuple[int, dict[str, Any]]:
        assert method == "POST", method
        assert path.endswith("/databases/db123/query"), path
        return 200, {
            "object": "list",
            "has_more": False,
            "results": [
                {
                    "id": "page-1",
                    "url": "https://notion.so/page-1",
                    "properties": {
                        "Name": {
                            "type": "title",
                            "title": [{"plain_text": "Login flow"}],
                        },
                        "Status": {"type": "status", "status": {"name": "In progress"}},
                        "Description": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "Implement login"}],
                        },
                        "Effort": {"type": "select", "select": {"name": "standard"}},
                        "Initiative": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "auth"}],
                        },
                        "SDD": {"type": "checkbox", "checkbox": False},
                    },
                },
                {
                    "id": "page-2",
                    "url": "https://notion.so/page-2",
                    "properties": {
                        "Name": {
                            "type": "title",
                            "title": [{"plain_text": "Logout flow"}],
                        },
                        "Status": {"type": "status", "status": {"name": "Done"}},
                        "Description": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "Cleanup session"}],
                        },
                        "Effort": {"type": "select", "select": {"name": "complex"}},
                        "Initiative": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "auth"}],
                        },
                        "SDD": {"type": "checkbox", "checkbox": False},
                    },
                },
            ],
        }

    notion_server, notion_requests, notion_port = start_mock_server(notion_responder)
    try:
        set_feature_source(
            notion_target,
            {
                "type": "notion",
                "database_id": "db123",
                "api_base": f"http://127.0.0.1:{notion_port}/v1",
                "token_env": "TEST_NOTION_TOKEN",
                "field_map": {
                    "title": "Name",
                    "status": "Status",
                    "description": "Description",
                    "effort": "Effort",
                    "initiative": "Initiative",
                    "sdd": "SDD",
                },
            },
        )
        notion_env = {**os.environ, "TEST_NOTION_TOKEN": "notion-secret"}
        notion_pull = must_run(
            [
                PYTHON,
                HARNESS,
                "features",
                "pull",
                "--target",
                notion_target,
                "--json",
            ],
            env=notion_env,
        )
        notion_payload = json.loads(notion_pull.stdout)
        assert notion_payload["status"] == "OK", notion_payload
        assert notion_payload["type"] == "notion", notion_payload
        notions = {
            item["name"]: item
            for item in read_json(notion_target / "feature_list.json")["features"]
        }
        login = notions["login_flow"]
        assert login["title"] == "Login flow", login
        assert login["status"] == "in_progress", login
        assert login["external_id"] == "page-1", login
        assert login["external_url"] == "https://notion.so/page-1", login
        assert login["description"] == "Implement login", login
        assert login["effort"] == "standard", login
        assert login["initiative"] == "auth", login
        assert login["sdd"] is False, login
        assert notions["logout_flow"]["status"] == "done"
        assert notion_requests, "Notion mock server received no request"
        assert notion_requests[0]["headers"]["authorization"] == "Bearer notion-secret"
        must_run(validate(notion_target))
    finally:
        stop_mock_server(notion_server)

    # Jira pull against an offline loopback mock server.
    jira_target = install_target(base, "features-jira", "generic", "link")

    def jira_responder(
        method: str, path: str, headers: dict[str, str], body: str
    ) -> tuple[int, dict[str, Any]]:
        assert method == "GET", method
        assert path.startswith("/rest/api/3/search/jql?"), path
        return 200, {
            "issues": [
                {
                    "key": "HI-101",
                    "fields": {
                        "summary": "Jira login",
                        "description": {
                            "type": "doc",
                            "version": 1,
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {"type": "text", "text": "Jira description"}
                                    ],
                                }
                            ],
                        },
                        "status": {"name": "To Do"},
                        "customfield_100": {"value": "complex"},
                        "customfield_101": {"value": "auth"},
                        "customfield_102": False,
                    },
                },
                {
                    "key": "HI-102",
                    "fields": {
                        "summary": "Jira logout",
                        "description": "Plain logout",
                        "status": {"name": "In Progress"},
                        "customfield_102": False,
                    },
                },
            ]
        }

    jira_server, jira_requests, jira_port = start_mock_server(jira_responder)
    try:
        set_feature_source(
            jira_target,
            {
                "type": "jira",
                "base_url": f"http://127.0.0.1:{jira_port}",
                "project_key": "HI",
                "email_env": "TEST_JIRA_EMAIL",
                "token_env": "TEST_JIRA_TOKEN",
                "field_map": {
                    "effort": "customfield_100",
                    "initiative": "customfield_101",
                    "sdd": "customfield_102",
                },
            },
        )
        jira_env = {
            **os.environ,
            "TEST_JIRA_EMAIL": "test@example.invalid",
            "TEST_JIRA_TOKEN": "jira-secret",
        }
        jira_pull = must_run(
            [
                PYTHON,
                HARNESS,
                "features",
                "pull",
                "--target",
                jira_target,
                "--json",
            ],
            env=jira_env,
        )
        jira_payload = json.loads(jira_pull.stdout)
        assert jira_payload["status"] == "OK", jira_payload
        assert jira_payload["type"] == "jira", jira_payload
        jiras = {
            item["name"]: item
            for item in read_json(jira_target / "feature_list.json")["features"]
        }
        jira_login = jiras["jira_login"]
        assert jira_login["title"] == "Jira login", jira_login
        assert jira_login["status"] == "pending", jira_login
        assert jira_login["external_id"] == "HI-101", jira_login
        assert jira_login["external_url"] == (
            f"http://127.0.0.1:{jira_port}/browse/HI-101"
        ), jira_login
        assert jira_login["description"] == "Jira description", jira_login
        assert jira_login["effort"] == "complex", jira_login
        assert jira_login["initiative"] == "auth", jira_login
        assert jira_login["sdd"] is False, jira_login
        assert jiras["jira_logout"]["status"] == "in_progress"
        assert jiras["jira_logout"]["description"] == "Plain logout"
        assert jira_requests, "Jira mock server received no request"
        assert jira_requests[0]["path"].startswith("/rest/api/3/search/jql?")
        assert "project" in jira_requests[0]["path"]
        assert jira_requests[0]["headers"]["authorization"].startswith("Basic ")
        must_run(validate(jira_target))
    finally:
        stop_mock_server(jira_server)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------


def main() -> int:
    print("selftest: schema and requirement helpers")
    check_schema_and_helpers()

    checks: tuple[tuple[str, Callable[[Path], None]], ...] = (
        ("mandatory runner selection", check_runner_selection),
        ("t3-code vendor install", check_t3_code_vendor),
        ("antigravity link install", check_antigravity_link),
        ("opencode vendor and link installs", check_opencode),
        ("generic install", check_generic),
        ("optional project docs", check_optional_project_docs),
        ("combined runner install", check_combined),
        ("docs excluded from targets", check_docs_excluded),
        ("obsolete file cleanup on sync", check_obsolete_cleanup),
        ("vendor sync git-state warnings", check_vendor_sync_git_state),
        ("test-lock lifecycle", check_test_lock),
        ("preflight CLI", check_preflight),
        ("SDD invariants", check_sdd_invariants),
        ("effort lanes", check_efforts),
        ("parallel progress", check_parallel),
        ("orphan progress validation", check_orphan_progress),
        ("protected paths", check_protected_paths),
        ("feature_list merge driver", check_feature_list_merge_driver),
        ("deterministic git CLI", check_git_cli),
        ("git pr parent guard", check_git_pr_parent_guard),
        ("git sync-main CLI", check_git_sync_main),
        ("worktree CLI", check_worktree_cli),
        ("doctor hygiene warnings", check_doctor_hygiene),
        ("external feature sources", check_feature_sources),
    )

    with tempfile.TemporaryDirectory(prefix="harness-selftest-") as tmp:
        base = Path(tmp)
        for label, check in checks:
            print(f"selftest: {label}")
            check(base)

    print(
        "selftest: OK (schema + runner selection + t3-code/antigravity/opencode/"
        "generic/combined installs + optional project docs + docs exclusion + "
        "sync + vendor sync "
        "git-state warnings + recovery + strict gate + test-lock lifecycle + "
        "preflight CLI + SDD invariants + effort lanes + parallel progress + "
        "orphan progress + protected paths + "
        "feature_list merge driver + deterministic git CLI + git pr parent guard + "
        "git sync-main CLI + worktree CLI + doctor hygiene warnings + "
        "external feature sources)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
