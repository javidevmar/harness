#!/usr/bin/env python3
"""Offline self-test for the portable SDD harness.

Covers:
- vendor install: all project/shared files, validator green, generated init.sh;
- link install: .harness symlink, shared symlinks, init.sh, sync, doctor;
- SDD gate: an sdd feature without a spec is rejected and accepted with one;
- strict mode: a project with no checks cannot pass --strict.
- epic workflow: installed policy, role/template parity and optional initiative.
- test-generator: fifth-agent install, missing-file validation, sync and ownership.
- github-handler: sixth-agent install, low-reasoning model, OK/KO contract and
  the global git/gh mutation guard.
- gh-stack: shared skill install/restore and initiative-stack instructions.
"""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "bin" / "harness"
VALIDATE = ROOT / "bin" / "validate.py"


def run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True)


def must_run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd=cwd)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise AssertionError(
            f"command failed ({result.returncode}): {' '.join(map(str, args))}"
        )
    return result


def must_fail(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    result = run(args, cwd=cwd)
    if result.returncode == 0:
        print(result.stdout)
        raise AssertionError(f"command should have failed: {' '.join(map(str, args))}")
    return result


def assert_file(target: Path, relative: str) -> None:
    path = target / relative
    assert path.is_file(), f"missing file: {relative}"


def add_feature(target: Path, feature: dict) -> None:
    path = target / "feature_list.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["features"].append(feature)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_spec(target: Path, feature_id: int, name: str) -> None:
    spec = target / "specs" / f"{feature_id:03d}_{name}"
    spec.mkdir(parents=True)
    (spec / "requirements.md").write_text(
        "# Requirements\n\n## R1\n\nThe system MUST work.\n",
        encoding="utf-8",
    )
    (spec / "design.md").write_text(
        "# Design\n\nOne file, one change.\n",
        encoding="utf-8",
    )
    (spec / "tasks.md").write_text(
        "# Tasks\n\n- [x] T1 — Do it. Covers: R1.\n",
        encoding="utf-8",
    )


def set_checks(target: Path, checks: list[dict] | None = None) -> None:
    path = target / "harness.config.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["checks"] = checks if checks is not None else [
        {
            "name": "smoke",
            "command": "python3 -c \"print('ok')\"",
            "required": True,
        }
    ]
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def set_status(target: Path, feature_id: int, status: str) -> None:
    path = target / "feature_list.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for feature in data["features"]:
        if feature.get("id") == feature_id:
            feature["status"] = status
            break
    else:
        raise AssertionError(f"feature {feature_id} not found")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def validate(target: Path) -> subprocess.CompletedProcess[str]:
    return run([sys.executable, str(VALIDATE), str(target)])


def assert_epic_workflow(target: Path) -> None:
    """Check shipped instructions offline, not GitHub behavior or Git execution."""
    rules = {
        ".agents/specs.md": (
            "same `initiative`", "ascending feature `id`", "no parallel",
            "review and user gates", "PR to merge", "git fetch <remote>",
            "development", "main", "master", "remote default", "ambiguous",
            "git merge --ff-only <remote>/<base>", "dirty", "divergent",
            "never reset", "auto-stash", "actual PR state", "squash", "rebase",
            "preserve local reviewed commits", "published work",
            "previous unmerged feature branch", "retarget", "gh pr create --base",
            "no aggregate epic PR", "explicit", "merge permission",
            "gh stack init feature/<name>", "gh stack add feature/<name>",
            "gh stack submit --auto", "gh stack view --json",
        ),
        ".opencode/agents/leader.md": (
            "initiative", "ascending feature `id`", "no parallel",
            "review and user gates", "PR to merge", "branch preparation",
            "actual PR state", "retarget", "explicit",
            "gh stack init", "gh stack add", "gh stack submit --auto",
            "gh stack view --json",
        ),
        ".opencode/agents/github-handler.md": (
            "Non-interactive only", "gh stack view --json", "gh stack init",
            "gh stack add", "gh stack submit --auto", "strictly linear",
            "explicit user authorization", "stacked PRs are not enabled",
        ),
        ".opencode/agents/spec-author.md": (
            "initiative", "ascending feature `id`", "no parallel", "predecessor",
        ),
        ".opencode/agents/implementer.md": (
            "feature/<name>", "branch preparation", "actual PR state", "stop",
        ),
        ".opencode/agents/reviewer.md": (
            "branch preparation", "actual PR state", "retarget", "not yet authorized",
        ),
        "CHECKPOINTS.md": (
            "initiative", "ascending feature `id`", "actual PR state", "gh stack",
        ),
        "AGENTS.md": (
            "initiative", ".agents/specs.md#epics-and-stacked-prs", "gh stack",
        ),
        ".agents/conventions.md": (
            "feature/<name>", "development", ".agents/specs.md#epics-and-stacked-prs",
        ),
        ".agents/style.md": (
            "previous unmerged feature branch", "epic", "ordered", "verification",
            "no aggregate epic PR", ".agents/specs.md#epics-and-stacked-prs",
        ),
    }
    for relative, phrases in rules.items():
        for root in (ROOT, target):
            text = " ".join((root / relative).read_text(encoding="utf-8").lower().split())
            for phrase in phrases:
                assert phrase.lower() in text, f"{relative}: missing epic rule: {phrase}"
    for relative in (".agents/specs.md", "CHECKPOINTS.md") + tuple(
        f".opencode/agents/{role}.md"
        for role in ("leader", "spec-author", "implementer", "reviewer")
    ):
        assert (target / relative).read_text() == (ROOT / relative).read_text(), relative
    assert json.loads((target / "harness.config.json").read_text())["sdd"]["default"] is True
    schema = json.loads((target / ".harness/schema/feature_list.schema.json").read_text())
    feature = schema["properties"]["features"]["items"]
    assert feature["properties"]["initiative"] == {"type": "string"}
    assert "initiative" not in feature["required"], "epics must remain optional"


def assert_test_generator_install(target: Path, mode: str) -> None:
    """Exercise the installed validator and repair only a target file/link."""
    relative = ".opencode/agents/test-generator.md"
    assert_file(target, relative)
    agent = target / relative
    source = (ROOT / relative).read_bytes()
    assert agent.read_bytes() == source, "test-generator must be a shared asset"
    assert agent.is_symlink() == (mode == "link"), "wrong test-generator install mode"
    assert re.search(r"^mode:\s*subagent\s*$", agent.read_text(), re.MULTILINE)
    assert {path.stem for path in agent.parent.glob("*.md")} == {
        "leader", "spec-author", "test-generator", "implementer", "reviewer",
        "github-handler",
    }, "target must ship all six agents"
    command = [sys.executable, str(target / ".harness/bin/validate.py"), str(target)]
    must_run(command)
    agent.unlink()  # Never unlink via .harness or resolve the target symlink first.
    missing = must_fail(command)
    assert f"missing required file: {relative}" in missing.stdout, missing.stdout
    diagnostics, separator, summary = missing.stdout.partition("\nSummary\n")
    assert diagnostics.count("[FAIL]") == 1, missing.stdout
    assert separator and "harness not ready (1 failure(s)," in summary, missing.stdout
    assert (ROOT / relative).read_bytes() == source, "source agent was modified"
    must_run([sys.executable, str(HARNESS), "sync", str(target)])
    assert agent.read_bytes() == source, "sync must restore the sixth agent"
    assert agent.is_symlink() == (mode == "link"), "sync changed install mode"
    must_run(command)
    must_run([sys.executable, str(HARNESS), "doctor", str(target)])
    assert json.loads((target / "harness.config.json").read_text())["sdd"]["default"] is True


def assert_test_generator_workflow(target: Path) -> None:
    """Small instruction checks, not a claim of shell sandbox enforcement."""
    rules = {
        ".agents/specs.md": (
            "THIS IS THE TESTS -> progress/tests_<name>.md", "N/A", "tests.md",
            "deletes its per-feature progress",
        ),
        ".opencode/agents/leader.md": (
            "THIS IS THE TESTS", "progress/tests_<name>.md", "progress/*_<name>.md",
        ),
        ".opencode/agents/test-generator.md": (
            "THIS IS THE TESTS -> progress/tests_<name>.md", "R<n>", "acceptance", "RED",
            "tests.md",
        ),
        ".opencode/agents/implementer.md": (
            "progress/tests_<name>.md", "test-generator", "RED", "GREEN", "stop", "tests.md",
        ),
        ".opencode/agents/reviewer.md": ("test-generator", "unchanged", "RED", "GREEN", "tests.md"),
        "AGENTS.md": ("test-generator", "THIS IS THE TESTS", "per-feature progress artifacts"),
        "CHECKPOINTS.md": ("six agents", "test-generator", "RED", "tests.md"),
        ".agents/conventions.md": ("test-generator",),
        ".opencode/commands/next-feature.md": ("test-generator",),
        ".opencode/commands/close-session.md": ("progress/{spec,tests,impl,review}_<name>.md",),
    }
    for relative, phrases in rules.items():
        for root in (ROOT, target):
            text = " ".join((root / relative).read_text().lower().split())
            for phrase in phrases:
                assert phrase.lower() in text, f"{relative}: missing test rule: {phrase}"
    for relative, phrase in {
        "templates/project-AGENTS.md": "delete the feature's per-feature progress artifacts",
        "templates/agents/conventions.md": "progress/{spec,tests,impl,review}_<name>.md",
        "README.md": "deleted when the feature reaches `done`",
    }.items():
        text = " ".join((ROOT / relative).read_text().lower().split())
        assert phrase in text, f"{relative}: missing progress cleanup rule: {phrase}"
    process = (target / ".agents/specs.md").read_text().replace("`", "")
    flow = r"\s*(?:→|->)\s*".join(
        ("leader", "test-generator", "leader", "implementer", "reviewer")
    )
    assert re.search(flow, process), "missing canonical five-agent handoff flow"
    readme = " ".join((ROOT / "README.md").read_text().lower().split())
    for phrase in ("six agents", "test-generator", "frontmatter", "project-owned", "manual"):
        assert phrase in readme, f"README.md: missing migration/tailoring rule: {phrase}"

    # Existing frontmatter uses ordered action/resource/effect rules; no YAML dependency.
    for role in ("test-generator", "implementer"):
        text = (target / f".opencode/agents/{role}.md").read_text()
        frontmatter = text.split("---", 2)[1]
        edits = re.findall(
            r'- action: edit\s+resource: "([^"]+)"\s+effect: (allow|deny)', frontmatter
        )
        paths = (
            "tests/test_demo.py", "tests/fixtures/demo.json", "src/demo.test.ts",
            "fixtures/demo.json", "__snapshots__/demo.snap", "bin/selftest.py",
            "progress/tests_demo.md",
        )
        if role == "test-generator":
            paths += ("src/production.py",)
        for path in paths:
            matches = [effect for pattern, effect in edits if fnmatch.fnmatchcase(path, pattern)]
            expected = (
                "allow" if role == "test-generator" and path != "src/production.py" else "deny"
            )
            assert matches and matches[-1] == expected, f"{role}: edit {path} must be {expected}"


def assert_test_generator_blockers(target: Path) -> None:
    """Amendment: generator stops with REQUIREMENTS_MISSING or GATE_OPEN markers."""
    rules = {
        ".opencode/agents/test-generator.md": (
            "REQUIREMENTS_MISSING -> progress/tests_<name>.md",
            "GATE_OPEN -> progress/tests_<name>.md",
            "never invent", "bypass", "which gate",
        ),
        ".opencode/agents/leader.md": (
            "REQUIREMENTS_MISSING -> progress/tests_<name>.md",
            "GATE_OPEN -> progress/tests_<name>.md",
            "clarification path", "gates to close", "partial",
        ),
        ".agents/specs.md": (
            "REQUIREMENTS_MISSING -> progress/tests_<name>.md",
            "GATE_OPEN -> progress/tests_<name>.md",
            "clarification path", "gates to close",
        ),
        "AGENTS.md": ("requirements_missing", "gate_open"),
    }
    for relative, phrases in rules.items():
        for root in (ROOT, target):
            text = " ".join((root / relative).read_text().lower().split())
            for phrase in phrases:
                assert phrase.lower() in text, f"{relative}: missing stop rule: {phrase}"
    for relative in ("templates/project-AGENTS.md", "README.md"):
        text = " ".join((ROOT / relative).read_text().lower().split())
        for phrase in ("requirements_missing", "gate_open"):
            assert phrase in text, f"{relative}: missing stop-rule parity: {phrase}"


def assert_project_docs(target: Path, mode: str) -> None:
    """Inherited harness docs are read-only; project notes use `-project` siblings."""
    for base in ("CHECKPOINTS.md", ".agents/specs.md"):
        path = Path(base)
        sibling = path.with_name(f"{path.stem}-project.md")
        assert_file(target, str(sibling))
        assert not (target / sibling).is_symlink(), f"{sibling} must be project-owned"
        assert not (ROOT / sibling).exists(), f"{sibling} must not leak into the source"
    sibling = target / ".agents/specs-project.md"
    with sibling.open("a", encoding="utf-8") as handle:
        handle.write("\nProject addition.\n")
    must_run([sys.executable, str(HARNESS), "sync", str(target)])
    assert "Project addition." in sibling.read_text(encoding="utf-8"), (
        "sync must never overwrite a -project sibling"
    )
    if mode != "vendor":
        return
    checkpoints = target / "CHECKPOINTS.md"
    with checkpoints.open("a", encoding="utf-8") as handle:
        handle.write("\nLocal edit.\n")
    modified = must_fail([sys.executable, str(VALIDATE), str(target)])
    assert "inherited harness file was modified: CHECKPOINTS.md" in modified.stdout, (
        "the validator must reject local edits to inherited docs"
    )
    must_run([sys.executable, str(HARNESS), "sync", str(target)])
    assert checkpoints.read_bytes() == (ROOT / "CHECKPOINTS.md").read_bytes(), (
        "sync must restore the inherited doc"
    )
    must_run([sys.executable, str(VALIDATE), str(target)])


def assert_doc_policy() -> None:
    """Docs, layout and names are verified by review/init.sh, never by tests."""
    rules = {
        ".agents/specs.md": ("never tested", "directory structure and file names", "-project"),
        "CHECKPOINTS.md": ("never test", "-project"),
        "AGENTS.md": ("never test", "-project"),
        ".agents/conventions.md": ("-project",),
        ".agents/architecture.md": ("-project",),
        "README.md": ("-project",),
    }
    for relative, phrases in rules.items():
        text = " ".join((ROOT / relative).read_text(encoding="utf-8").lower().split())
        for phrase in phrases:
            assert phrase.lower() in text, f"{relative}: missing project-doc rule: {phrase}"
    for relative, phrases in {
        "templates/project-AGENTS.md": ("never test", "-project"),
        "templates/agents/conventions.md": ("-project",),
    }.items():
        text = " ".join((ROOT / relative).read_text(encoding="utf-8").lower().split())
        for phrase in phrases:
            assert phrase.lower() in text, f"{relative}: missing project-doc rule: {phrase}"


def assert_github_handler(target: Path, mode: str) -> None:
    """Check the sixth agent, its low-reasoning model and the git/gh guard."""
    relative = ".opencode/agents/github-handler.md"
    assert_file(target, relative)
    agent = target / relative
    source = (ROOT / relative).read_bytes()
    assert agent.read_bytes() == source, "github-handler must be a shared asset"
    assert agent.is_symlink() == (mode == "link"), "wrong github-handler install mode"
    text = agent.read_text(encoding="utf-8")
    assert re.search(r"^mode:\s*subagent\s*$", text, re.MULTILINE)
    assert "model: opencode-go/deepseek-v4.1-flash#low" in text
    for phrase in (
        "only agent", "leader", "OK", "KO: <one-line reason>",
        "gh stack", "Non-interactive only", "gh stack view --json", "gh stack init",
        "gh stack add", "gh stack submit --auto", "strictly linear",
        "explicit user authorization",
    ):
        assert phrase in text, f"github-handler: missing {phrase}"
    for relative in (
        ".opencode/agents/github-handler.md",
        ".opencode/agents/leader.md",
        ".agents/specs.md",
        "AGENTS.md",
    ):
        for root in (ROOT, target):
            normalized = " ".join(
                (root / relative).read_text(encoding="utf-8").lower().split()
            )
            assert "prior explicit user permission" in normalized, (
                f"{relative}: missing launch-permission rule"
            )
    assert {path.stem for path in agent.parent.glob("*.md")} == {
        "leader", "spec-author", "test-generator", "implementer", "reviewer",
        "github-handler",
    }, "target must ship all six agents"

    frontmatter = text.split("---", 2)[1]
    for command in ("git", "gh"):
        assert re.search(
            rf'- action: shell\s+resource: "{command} \*"\s+effect: allow',
            frontmatter,
        ), f"github-handler must be allowed to run {command}"
    for command in (
        "gh stack push*", "gh stack submit*", "gh stack sync*",
        "gh stack rebase*", "gh stack link*",
    ):
        assert re.search(
            rf'- action: shell\s+resource: "{re.escape(command)}"\s+effect: ask',
            frontmatter,
        ), f"github-handler must ask before {command}"
    for command in ("gh stack merge*", "gh stack modify*"):
        assert re.search(
            rf'- action: shell\s+resource: "{re.escape(command)}"\s+effect: deny',
            frontmatter,
        ), f"github-handler must deny {command}"

    wanted = {
        ("shell", "git *", "deny"),
        ("shell", "gh *", "deny"),
        ("shell", "git status *", "allow"),
        ("shell", "gh pr view *", "allow"),
        ("shell", "gh extension list*", "allow"),
        ("shell", "gh stack view --json*", "allow"),
    }
    for root in (ROOT, target):
        rules = json.loads((root / "opencode.json").read_text(encoding="utf-8"))[
            "permissions"
        ]
        actual = {(rule["action"], rule["resource"], rule["effect"]) for rule in rules}
        assert wanted <= actual, f"{root}/opencode.json: missing git/gh guard rules"


def assert_gh_stack_skill(target: Path, mode: str) -> None:
    """The official gh-stack skill is a shared asset that sync restores."""
    source_root = ROOT / ".agents/skills/gh-stack"
    skill = target / ".agents/skills/gh-stack/SKILL.md"
    assert_file(target, ".agents/skills/gh-stack/SKILL.md")
    assert skill.read_bytes() == (source_root / "SKILL.md").read_bytes(), (
        "gh-stack skill must be a shared asset"
    )
    assert skill.is_symlink() == (mode == "link"), "wrong gh-stack skill install mode"
    assert "name: gh-stack" in skill.read_text(encoding="utf-8")
    license_file = skill.parent / "LICENSE"
    assert_file(target, ".agents/skills/gh-stack/LICENSE")
    assert license_file.read_bytes() == (source_root / "LICENSE").read_bytes()
    assert license_file.is_symlink() == (mode == "link"), (
        "wrong gh-stack license install mode"
    )
    for reference in ("commands.md", "stack-design.md", "troubleshooting.md"):
        installed = skill.parent / "references" / reference
        assert installed.is_file(), f"missing gh-stack reference: {reference}"
        assert installed.read_bytes() == (
            source_root / "references" / reference
        ).read_bytes(), f"gh-stack reference changed: {reference}"
    command = [sys.executable, str(target / ".harness/bin/validate.py"), str(target)]
    must_run(command)
    skill.unlink()  # Never unlink via .harness or resolve the target symlink first.
    missing = must_fail(command)
    assert "missing required file: .agents/skills/gh-stack/SKILL.md" in missing.stdout
    must_run([sys.executable, str(HARNESS), "sync", str(target)])
    assert skill.read_bytes() == (source_root / "SKILL.md").read_bytes(), (
        "sync must restore the gh-stack skill"
    )
    assert skill.is_symlink() == (mode == "link"), "sync changed the skill install mode"
    must_run(command)


def main() -> int:
    sys.path.insert(0, str(ROOT / "bin"))
    from validate import referenced_requirements

    assert referenced_requirements("Covers: R1–R3") == {1, 2, 3}
    assert referenced_requirements("R1, R4-R5") == {1, 4, 5}

    for schema in sorted((ROOT / "schema").glob("*.json")):
        json.loads(schema.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="harness-selftest-") as tmp:
        base = Path(tmp)

        # 1. Vendor install is complete and valid.
        vendor = base / "vendor-demo"
        vendor.mkdir()
        must_run(
            [
                sys.executable,
                str(HARNESS),
                "init",
                str(vendor),
                "--name",
                "demo",
                "--description",
                "Demo project",
                "--mode",
                "vendor",
                "--with",
                "data-model,data-sources",
            ]
        )
        for relative in (
            "AGENTS.md",
            "CHECKPOINTS.md",
            "CHECKPOINTS-project.md",
            "harness.config.json",
            "feature_list.json",
            "init.sh",
            ".agents/specs.md",
            ".agents/specs-project.md",
            ".agents/architecture.md",
            ".agents/data-model.md",
            ".agents/data-sources.md",
            ".opencode/agents/leader.md",
            ".opencode/agents/spec-author.md",
            ".opencode/agents/implementer.md",
            ".opencode/agents/reviewer.md",
            ".opencode/agents/github-handler.md",
            ".opencode/commands/next-feature.md",
            ".opencode/commands/close-session.md",
            ".agents/skills/gh-stack/SKILL.md",
            ".agents/skills/gh-stack/LICENSE",
            ".agents/skills/gh-stack/references/commands.md",
            ".agents/skills/gh-stack/references/stack-design.md",
            ".agents/skills/gh-stack/references/troubleshooting.md",
            "progress/current.md",
            "progress/history.md",
            "specs/_template/requirements.md",
            ".harness/bin/validate.py",
            ".harness/schema/feature_list.schema.json",
        ):
            assert_file(vendor, relative)
        agents_text = (vendor / "AGENTS.md").read_text(encoding="utf-8")
        assert "demo" in agents_text, "AGENTS.md was not rendered with the project name"
        assert_epic_workflow(vendor)
        set_checks(vendor)
        assert_test_generator_install(vendor, "vendor")
        assert_test_generator_workflow(vendor)
        assert_test_generator_blockers(vendor)
        assert_github_handler(vendor, "vendor")
        assert_gh_stack_skill(vendor, "vendor")
        assert_project_docs(vendor, "vendor")
        assert_doc_policy()

        # A legacy copy install without VENDOR is still detected and upgraded.
        (vendor / ".harness/VENDOR").unlink()
        must_run([sys.executable, str(HARNESS), "sync", str(vendor)])
        assert (vendor / ".harness/VENDOR").is_file(), "sync must upgrade legacy installs"
        assert validate(vendor).returncode == 0, "vendor install should validate"

        # 2. The SDD gate rejects a missing spec and accepts a present spec.
        add_feature(
            vendor,
            {
                "id": 1,
                "name": "demo_feature",
                "title": "Demo feature",
                "description": "Proves the SDD gate.",
                "acceptance": ["the feature works"],
                "initiative": "demo_epic",
                "sdd": True,
                "status": "spec_ready",
            },
        )
        missing_spec = must_fail(
            [sys.executable, str(VALIDATE), str(vendor)],
        )
        assert "missing spec folder" in missing_spec.stdout, (
            "expected the validator to report a missing spec folder"
        )
        write_spec(vendor, 1, "demo_feature")
        must_run([sys.executable, str(VALIDATE), str(vendor)])

        # 3. A done sdd feature must not keep per-feature progress artifacts.
        set_status(vendor, 1, "done")
        must_run([sys.executable, str(VALIDATE), str(vendor)])
        for prefix in ("spec", "tests", "impl", "review"):
            (vendor / f"progress/{prefix}_demo_feature.md").write_text(
                "# Feature artifact\n", encoding="utf-8"
            )
        leftovers = must_fail([sys.executable, str(VALIDATE), str(vendor)])
        assert "still has per-feature progress artifacts" in leftovers.stdout, (
            "expected the validator to reject leftover progress artifacts on done"
        )
        for prefix in ("spec", "tests", "impl", "review"):
            (vendor / f"progress/{prefix}_demo_feature.md").unlink()
        must_run([sys.executable, str(VALIDATE), str(vendor)])

        # 3b. Layout/name violations fail the quick structural check.
        bad = vendor / "specs/9_bad"
        bad.mkdir()
        malformed = must_fail([sys.executable, str(VALIDATE), str(vendor)])
        assert "folder must be '<NNN>_<snake_case name>'" in malformed.stdout, (
            "the validator must reject malformed spec folder names"
        )
        bad.rmdir()
        must_run([sys.executable, str(VALIDATE), str(vendor)])

        # 4. The generated init.sh runs setup + validation + checks.
        must_run(["bash", str(vendor / "init.sh")], cwd=vendor)
        must_run([sys.executable, str(HARNESS), "doctor", str(vendor)])

        # A target with no checks fails the gate, with or without --strict.
        set_checks(vendor, [])
        must_fail(["bash", str(vendor / "init.sh")], cwd=vendor)
        must_fail(["bash", str(vendor / "init.sh"), "--strict"], cwd=vendor)

        # 5. Link install creates the harness symlink and shared symlinks.
        linked = base / "link-demo"
        linked.mkdir()
        must_run(
            [
                sys.executable,
                str(HARNESS),
                "init",
                str(linked),
                "--name",
                "link-demo",
                "--mode",
                "link",
            ]
        )
        assert (linked / ".harness").is_symlink(), ".harness should be a symlink"
        assert (linked / ".opencode/agents/leader.md").is_symlink(), (
            "shared agents should be symlinked"
        )
        assert (linked / ".agents/specs.md").is_symlink(), (
            "shared process docs should be symlinked"
        )
        assert_epic_workflow(linked)
        add_feature(linked, {
            "id": 1, "name": "epic_demo", "title": "Epic demo",
            "initiative": "demo_epic", "sdd": False, "status": "pending",
        })
        set_checks(linked)
        assert_test_generator_install(linked, "link")
        assert_test_generator_workflow(linked)
        assert_test_generator_blockers(linked)
        assert_github_handler(linked, "link")
        assert_gh_stack_skill(linked, "link")
        assert_project_docs(linked, "link")
        must_fail(
            [
                sys.executable,
                str(HARNESS),
                "init",
                str(linked),
                "--mode",
                "vendor",
            ]
        )
        assert (linked / ".harness").is_symlink(), (
            "a failed mode switch must not delete the link"
        )
        must_run(["bash", str(linked / "init.sh")], cwd=linked)
        must_run([sys.executable, str(HARNESS), "sync", str(linked)])
        must_run([sys.executable, str(HARNESS), "doctor", str(linked)])

        # Sync refreshes shared policy, never overwrites project-owned rules.
        for target in (vendor, linked):
            owned = ("AGENTS.md", ".agents/conventions.md", ".agents/style.md")
            for relative in owned:
                with (target / relative).open("a", encoding="utf-8") as handle:
                    handle.write("\nProject-owned marker.\n")
            before = {relative: (target / relative).read_text() for relative in owned}
            must_run([sys.executable, str(HARNESS), "sync", str(target)])
            assert_epic_workflow(target)
            for relative in owned:
                assert (target / relative).read_text() == before[relative], relative

        # 6. A cloned linked target may have stale shared symlinks; init fixes them.
        (linked / ".agents/specs.md").unlink()
        (linked / ".agents/specs.md").symlink_to("wrong.md")
        must_run([sys.executable, str(HARNESS), "init", str(linked)])
        assert (linked / ".agents/specs.md").resolve() == (
            ROOT / ".agents/specs.md"
        ).resolve(), "init should refresh stale shared symlinks"

        # 7. A cloned linked target has no .harness; init restores it.
        (linked / ".harness").unlink()
        must_run([sys.executable, str(HARNESS), "init", str(linked)])
        assert (linked / ".harness").is_symlink(), (
            "init should restore a missing .harness link"
        )
        must_run([sys.executable, str(HARNESS), "doctor", str(linked)])

    print(
        "selftest: OK (vendor + link + SDD gate + strict mode + epic workflow "
        "+ test-generator + github-handler + gh-stack skill + project docs)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
