#!/usr/bin/env python3
"""Offline self-test for the portable SDD harness.

Covers:
- vendor install: all project/shared files, validator green, generated init.sh;
- link install: .harness symlink, shared symlinks, init.sh, sync, doctor;
- SDD gate: an sdd feature without a spec is rejected and accepted with one;
- strict mode: a project with no checks cannot pass --strict.
"""

from __future__ import annotations

import json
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
            "harness.config.json",
            "feature_list.json",
            "init.sh",
            ".agents/specs.md",
            ".agents/architecture.md",
            ".agents/data-model.md",
            ".agents/data-sources.md",
            ".opencode/agents/leader.md",
            ".opencode/agents/spec-author.md",
            ".opencode/agents/implementer.md",
            ".opencode/agents/reviewer.md",
            ".opencode/commands/next-feature.md",
            ".opencode/commands/close-session.md",
            "progress/current.md",
            "progress/history.md",
            "specs/_template/requirements.md",
            ".harness/bin/validate.py",
            ".harness/schema/feature_list.schema.json",
        ):
            assert_file(vendor, relative)
        agents_text = (vendor / "AGENTS.md").read_text(encoding="utf-8")
        assert "demo" in agents_text, "AGENTS.md was not rendered with the project name"
        set_checks(vendor)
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

        # 3. A done sdd feature needs the impl map and the review verdict.
        set_status(vendor, 1, "done")
        missing_artifacts = must_fail([sys.executable, str(VALIDATE), str(vendor)])
        assert "missing impl_demo_feature.md" in missing_artifacts.stdout, (
            "expected the validator to require progress/impl_<name>.md"
        )
        (vendor / "progress/impl_demo_feature.md").write_text(
            "# Implementation\n\n- R1 -> smoke test.\n", encoding="utf-8"
        )
        (vendor / "progress/review_demo_feature.md").write_text(
            "# Review\n\n**Verdict:** APPROVED\n", encoding="utf-8"
        )
        must_run([sys.executable, str(VALIDATE), str(vendor)])
        (vendor / "progress/review_demo_feature.md").write_text(
            "# Review\n\n**Verdict:** CHANGES_REQUESTED\n", encoding="utf-8"
        )
        must_fail([sys.executable, str(VALIDATE), str(vendor)])
        (vendor / "progress/review_demo_feature.md").write_text(
            "# Review\n\n**Verdict:** APPROVED\n", encoding="utf-8"
        )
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
        set_checks(linked)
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

    print("selftest: OK (vendor + link + SDD gate + strict mode)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
