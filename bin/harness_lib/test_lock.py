"""Immutable test-handoff locks for SDD features.

The test-generator records a SHA-256 lock of every test file it owns before the
implementer starts. The validator (and the leader) can then prove that the
implementation did not edit tests to make them pass.

Lock file: `<progress_dir>/tests_<feature>.lock.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

LOCK_VERSION = 1
FEATURE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
SPEC_DIR_RE = re.compile(r"^\d{3}_[a-z0-9][a-z0-9_-]*$")


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_config(target: Path) -> dict[str, Any]:
    path = target / "harness.config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _progress_dir(target: Path, progress_dir: Path | None) -> Path:
    if progress_dir is not None:
        progress = Path(progress_dir)
        return progress if progress.is_absolute() else target / progress
    config = _read_config(target)
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    return target / paths.get("progress", "progress")


def _validate_feature_name(feature_name: str) -> None:
    if not isinstance(feature_name, str) or not FEATURE_NAME_RE.match(feature_name):
        raise ValueError(
            f"invalid feature name {feature_name!r}: must match "
            "^[a-z0-9][a-z0-9_-]*$"
        )


def lock_path(
    target: Path, feature_name: str, progress_dir: Path | None = None
) -> Path:
    """Return the lock path for a feature."""
    _validate_feature_name(feature_name)
    progress = _progress_dir(Path(target).resolve(), progress_dir)
    return Path(progress) / f"tests_{feature_name}.lock.json"


def _normalize(target: Path, value: str | Path) -> str:
    """Normalize a path to a POSIX path relative to the target root."""
    root = target.resolve()
    raw = Path(value)
    candidate = raw if raw.is_absolute() else root / raw
    try:
        relative = candidate.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError(f"path escapes target: {value}") from exc
    return relative.as_posix()


def _spec_tests(target: Path, feature_name: str) -> list[str]:
    """Find `specs/<NNN>_<feature>/tests.md` for the feature, if it exists."""
    config = _read_config(target)
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    specs_dir = target / paths.get("specs", "specs")
    if not specs_dir.is_dir():
        return []
    found: list[str] = []
    for child in sorted(specs_dir.iterdir()):
        if not child.is_dir() or not SPEC_DIR_RE.match(child.name):
            continue
        if child.name.split("_", 1)[1] != feature_name:
            continue
        candidate = child / "tests.md"
        if candidate.is_file():
            found.append(candidate.relative_to(target).as_posix())
    return found


def create_lock(
    target: Path,
    feature_name: str,
    files: list[str],
    deleted: list[str] | None = None,
    reason: str | None = None,
) -> Path:
    """Hash every test file and write the immutable handoff lock.

    Initial creation is unrestricted; recreating an existing lock requires a
    non-empty `reason` recording why test-generator re-sealed the manifest.
    """
    _validate_feature_name(feature_name)
    root = Path(target).resolve()
    path = lock_path(root, feature_name)

    revision = 1
    recreations: list[dict[str, Any]] = []
    if path.exists():
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                f"lock already exists at {path.relative_to(root).as_posix()} "
                "and only test-generator may recreate it: pass "
                '--reason "<why>" to `harness test-lock create`. '
                "`create` overwrites the manifest automatically (there are no "
                "--overwrite or --handoff flags; "
                f"progress/tests_{feature_name}.md and "
                "specs/<NNN>_<feature>/tests.md are hashed automatically)."
            )
        clean_reason = reason.strip()
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(
                f"existing lock file is unreadable: {exc}"
            ) from None
        if not isinstance(existing, dict):
            existing = {}
        prior_revision = existing.get("revision", 1)
        if (
            not isinstance(prior_revision, int)
            or isinstance(prior_revision, bool)
            or prior_revision < 1
        ):
            prior_revision = 1
        prior_recreations = existing.get("recreations", [])
        if isinstance(prior_recreations, list):
            recreations = list(prior_recreations)
        revision = prior_revision + 1
        recreations.append({"revision": revision, "reason": clean_reason})

    persisted = [_normalize(root, item) for item in files]
    removed = sorted({_normalize(root, item) for item in (deleted or [])})

    handoff = _progress_dir(root, None) / f"tests_{feature_name}.md"
    handoff_relative = handoff.resolve().relative_to(root).as_posix()
    handoff_sha = sha256_file(handoff) if handoff.is_file() else None

    all_files = set(persisted)
    all_files.update(_spec_tests(root, feature_name))

    hashes: dict[str, str] = {}
    for relative in sorted(all_files):
        test_path = root / relative
        if not test_path.is_file():
            raise ValueError(f"test file does not exist: {relative}")
        hashes[relative] = sha256_file(test_path)

    document = {
        "version": LOCK_VERSION,
        "feature": feature_name,
        "revision": revision,
        "recreations": recreations,
        "handoff_path": handoff_relative if handoff.is_file() else None,
        "handoff_sha256": handoff_sha,
        "files": hashes,
        "deleted": removed,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def verify_lock(target: Path, feature_name: str) -> list[str]:
    """Return human-readable lock discrepancies; an empty list means valid."""
    root = Path(target).resolve()
    try:
        path = lock_path(root, feature_name)
    except ValueError as exc:
        return [str(exc)]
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
