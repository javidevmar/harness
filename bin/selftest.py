#!/usr/bin/env python3
"""Offline behavioral self-test for the portable SDD harness (v2.0).

Every scenario runs inside a TemporaryDirectory. The test makes no network or
GitHub API calls and mutates no repository outside its scratch directories.

Coverage is behavioral only: schema parsing, mandatory runner selection, every
runner adapter in vendor/link modes, sync ownership and recovery, the strict
gate, the test-lock lifecycle, validator invariants, effort lanes, parallel
progress, protected paths and the approval-gated deterministic git CLI.
Documentation, layout and file names are verified by review, not by this test.

Usage:
    python3 bin/selftest.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "bin" / "harness"
VALIDATE = ROOT / "bin" / "validate.py"
PYTHON = sys.executable

sys.path.insert(0, str(ROOT / "bin"))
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
    "- **Enabler:** no.\n"
)


# --------------------------------------------------------------------------
# Process and filesystem helpers
# --------------------------------------------------------------------------


def run(args: list[Any], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(item) for item in args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
    )


def output(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


def expect(result: subprocess.CompletedProcess[str], needle: str) -> None:
    haystack = output(result)
    assert needle in haystack, f"expected {needle!r}; output was:\n{haystack}"


def must_run(
    args: list[Any], cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd)
    assert result.returncode == 0, (
        f"command failed ({result.returncode}): {' '.join(map(str, args))}\n"
        f"{output(result)}"
    )
    return result


def must_fail(
    args: list[Any], cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd)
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


def sync(target: Path) -> None:
    must_run([PYTHON, HARNESS, "sync", target])


def validate(target: Path, *flags: str) -> list[Any]:
    return [PYTHON, VALIDATE, target, *flags]


def installed_validate(target: Path, *flags: str) -> list[Any]:
    return [PYTHON, target / ".harness/bin/validate.py", target, *flags]


def init_sh(target: Path, *flags: str) -> list[Any]:
    return ["bash", target / "init.sh", *flags]


def git(target: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return must_run(["git", *args], cwd=target)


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

    for relative in ("bin/harness", "bin/validate.py", "VENDOR"):
        assert_file(target, f".harness/{relative}")
    for source in sorted((ROOT / "bin/harness_lib").glob("*.py")):
        installed = target / ".harness/bin/harness_lib" / source.name
        assert installed.is_file(), f"missing vendored module: {source.name}"
        assert installed.read_bytes() == source.read_bytes()
    for source in sorted((ROOT / "schema").glob("*.json")):
        installed = target / ".harness/schema" / source.name
        assert installed.is_file(), f"missing vendored schema: {source.name}"
        assert installed.read_bytes() == source.read_bytes()
    marker = read_json(target / ".harness/VENDOR")
    assert marker["mode"] == "vendor"
    assert marker["runners"] == ["t3-code"]
    assert ".harness/bin/validate.py" in marker["shared"]

    must_run(installed_validate(target))
    must_run(init_sh(target, "--strict"))

    # A vendored CLI clearly reports that sync must run from the harness source.
    vendored_sync = must_fail(
        [PYTHON, target / ".harness/bin/harness", "sync", target]
    )
    expect(vendored_sync, "harness source repository")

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
    harness = [PYTHON, target / ".harness/bin/harness"]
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
            "--target",
            target,
        ]
    )
    must_run(verify)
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
# 8. Deterministic git CLI (offline bare remote + clone)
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
        ("combined runner install", check_combined),
        ("test-lock lifecycle", check_test_lock),
        ("SDD invariants", check_sdd_invariants),
        ("effort lanes", check_efforts),
        ("parallel progress", check_parallel),
        ("protected paths", check_protected_paths),
        ("deterministic git CLI", check_git_cli),
    )

    with tempfile.TemporaryDirectory(prefix="harness-selftest-") as tmp:
        base = Path(tmp)
        for label, check in checks:
            print(f"selftest: {label}")
            check(base)

    print(
        "selftest: OK (schema + runner selection + t3-code/antigravity/opencode/"
        "generic/combined installs + sync + recovery + strict gate + test-lock "
        "lifecycle + SDD invariants + effort lanes + parallel progress + "
        "protected paths + deterministic git CLI)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
