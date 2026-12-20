"""Deterministic git merge driver for `feature_list.json`.

Registered by `harness init` / `harness sync` through `.gitattributes` and the
repository-local git config:

    feature_list.json merge=harness-feature-list
    merge.harness-feature-list.driver = harness merge-driver feature-list %O %A %B

Features are merged by `id` (output sorted ascending by `id`):
- additions/removals on one side are kept/removed when the other side is
  unchanged relative to the base;
- single-side modifications win;
- both-sides modifications merge field by field, applying lifecycle precedence
  to `status` (`done` > `in_progress` > `spec_ready` > `blocked` > `pending`);
- any other same-field divergent change fails closed (non-zero exit) without
  touching `<ours>`, so git surfaces a real conflict.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

MERGE_DRIVER_NAME = "harness-feature-list"
GITATTRIBUTES_RULE = f"feature_list.json merge={MERGE_DRIVER_NAME}"
GIT_CONFIG_NAME_KEY = f"merge.{MERGE_DRIVER_NAME}.name"
GIT_CONFIG_DRIVER_KEY = f"merge.{MERGE_DRIVER_NAME}.driver"
GIT_CONFIG_NAME_VALUE = "Harness feature_list.json merge driver"
GIT_CONFIG_DRIVER_VALUE = "harness merge-driver feature-list %O %A %B"

STATUS_PRECEDENCE = {
    "pending": 0,
    "blocked": 1,
    "spec_ready": 2,
    "in_progress": 3,
    "done": 4,
}

_MISSING = object()


class MergeError(ValueError):
    """Invalid input or a true semantic conflict (fail closed)."""


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MergeError(f"cannot read {path}: {exc}") from exc


def _split_document(document: Any) -> tuple[bool, Any, list[Any]]:
    """Return (is_wrapped, template, features) for a feature_list document."""
    if isinstance(document, list):
        return False, None, document
    if isinstance(document, dict) and isinstance(document.get("features"), list):
        return True, document, document["features"]
    raise MergeError(
        "expected a JSON array of feature objects or an object with a "
        "'features' array"
    )


def _index_features(features: list[Any]) -> dict[Any, dict[str, Any]]:
    index: dict[Any, dict[str, Any]] = {}
    for entry in features:
        if not isinstance(entry, dict):
            raise MergeError("each feature entry must be a JSON object")
        if "id" not in entry:
            raise MergeError("feature entry is missing 'id'")
        key = entry["id"]
        if isinstance(key, bool) or not isinstance(key, (int, str)):
            raise MergeError(f"feature id must be an integer or string: {key!r}")
        if key in index:
            raise MergeError(f"duplicate feature id: {key!r}")
        index[key] = entry
    return index


def _merge_status(key: Any, ours: Any, theirs: Any) -> str:
    if not isinstance(ours, str) or not isinstance(theirs, str):
        raise MergeError(f"cannot merge status for feature {key!r}")
    if ours not in STATUS_PRECEDENCE or theirs not in STATUS_PRECEDENCE:
        raise MergeError(
            f"conflicting unknown status for feature {key!r}: "
            f"{ours!r} vs {theirs!r}"
        )
    if STATUS_PRECEDENCE[ours] >= STATUS_PRECEDENCE[theirs]:
        return ours
    return theirs


def _merge_fields(
    key: Any,
    base: dict[str, Any],
    ours: dict[str, Any],
    theirs: dict[str, Any],
) -> dict[str, Any]:
    ordered_fields = list(base)
    for side in (ours, theirs):
        for field in side:
            if field not in ordered_fields:
                ordered_fields.append(field)

    merged: dict[str, Any] = {}
    for field in ordered_fields:
        base_value = base.get(field, _MISSING)
        ours_value = ours.get(field, _MISSING)
        theirs_value = theirs.get(field, _MISSING)

        if ours_value == theirs_value:
            value = ours_value
        elif ours_value == base_value:
            value = theirs_value
        elif theirs_value == base_value:
            value = ours_value
        elif field == "status":
            value = _merge_status(key, ours_value, theirs_value)
        else:
            raise MergeError(
                f"conflicting values for feature {key!r} field {field!r}"
            )

        if value is not _MISSING:
            merged[field] = value
    return merged


def _merge_entry(
    key: Any,
    base: dict[str, Any] | None,
    ours: dict[str, Any] | None,
    theirs: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if base is None:
        if ours is None:
            return theirs
        if theirs is None:
            return ours
        if ours == theirs:
            return ours
        return _merge_fields(key, {}, ours, theirs)

    if ours is None and theirs is None:
        return None
    if ours is None:
        if theirs == base:
            return None
        raise MergeError(
            f"feature {key!r} was deleted on one side and modified on the other"
        )
    if theirs is None:
        if ours == base:
            return None
        raise MergeError(
            f"feature {key!r} was deleted on one side and modified on the other"
        )
    if ours == base:
        return theirs
    if theirs == base:
        return ours
    if ours == theirs:
        return ours
    return _merge_fields(key, base, ours, theirs)


def merge_feature_lists(base_doc: Any, ours_doc: Any, theirs_doc: Any) -> Any:
    """Merge three parsed feature_list documents; raise MergeError on conflict."""
    ours_wrapped, ours_container, ours_features = _split_document(ours_doc)
    _base_wrapped, _base_container, base_features = _split_document(base_doc)
    _theirs_wrapped, _theirs_container, theirs_features = _split_document(
        theirs_doc
    )

    base_index = _index_features(base_features)
    ours_index = _index_features(ours_features)
    theirs_index = _index_features(theirs_features)

    keys = set(base_index) | set(ours_index) | set(theirs_index)
    key_types = {type(key) for key in keys}
    if len(key_types) > 1:
        raise MergeError("feature ids must all be integers or all strings")

    merged_features: list[dict[str, Any]] = []
    for key in sorted(keys):
        merged = _merge_entry(
            key,
            base_index.get(key),
            ours_index.get(key),
            theirs_index.get(key),
        )
        if merged is not None:
            merged_features.append(merged)

    if ours_wrapped:
        document = dict(ours_container)
        document["features"] = merged_features
        return document
    return merged_features


def merge_feature_list_files(
    base_path: Path, ours_path: Path, theirs_path: Path
) -> None:
    """Merge the three files and write the result to `ours_path` when clean."""
    merged = merge_feature_lists(
        _load_json(base_path),
        _load_json(ours_path),
        _load_json(theirs_path),
    )
    text = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
    ours_path.write_text(text, encoding="utf-8")


def cmd_feature_list(args: argparse.Namespace) -> int:
    try:
        merge_feature_list_files(
            Path(args.base), Path(args.ours), Path(args.theirs)
        )
    except MergeError as exc:
        print(f"KO: merge-driver feature-list: {exc}", file=sys.stderr)
        return 1
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    """Register `harness merge-driver ...` on the main CLI parser."""
    driver = subparsers.add_parser(
        "merge-driver", help="deterministic git merge drivers"
    )
    sub = driver.add_subparsers(dest="merge_driver_command", required=True)
    feature_list = sub.add_parser(
        "feature-list", help="merge feature_list.json by feature id"
    )
    feature_list.add_argument("base", help="base version (%O)")
    feature_list.add_argument("ours", help="current branch version (%A)")
    feature_list.add_argument("theirs", help="other branch version (%B)")
    feature_list.set_defaults(func=cmd_feature_list)
