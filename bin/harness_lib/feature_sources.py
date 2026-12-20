"""Pluggable external feature sources for the harness CLI.

Subcommands:
    pull    read the configured external source into feature_list.json
    push    write local feature statuses back to the configured source
            (requires --approved or --dry-run)
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

STATUSES = ("pending", "spec_ready", "in_progress", "done", "blocked")
VALID_TYPES = ("repo", "obsidian-kanban", "notion", "jira")
VALID_EFFORTS = ("quick", "standard", "complex")
DEFAULT_NOTION_API_BASE = "https://api.notion.com/v1"
DEFAULT_NOTION_VERSION = "2022-06-28"

DEFAULT_STATUS_MAP = {
    "backlog": "pending",
    "todo": "pending",
    "to do": "pending",
    "not started": "pending",
    "inbox": "pending",
    "new": "pending",
    "pending": "pending",
    "spec ready": "spec_ready",
    "spec_ready": "spec_ready",
    "ready": "spec_ready",
    "ready for dev": "spec_ready",
    "in progress": "in_progress",
    "in_progress": "in_progress",
    "in-progress": "in_progress",
    "doing": "in_progress",
    "started": "in_progress",
    "wip": "in_progress",
    "done": "done",
    "complete": "done",
    "completed": "done",
    "finished": "done",
    "closed": "done",
    "resolved": "done",
    "blocked": "blocked",
    "on hold": "blocked",
    "waiting": "blocked",
    "stuck": "blocked",
    "impeded": "blocked",
}

PROVIDER_DEFAULT_EXTERNAL = {
    "obsidian-kanban": {
        "pending": "Todo",
        "spec_ready": "Spec Ready",
        "in_progress": "In Progress",
        "done": "Done",
        "blocked": "Blocked",
    },
    "notion": {
        "pending": "Not started",
        "spec_ready": "Ready",
        "in_progress": "In progress",
        "done": "Done",
        "blocked": "Blocked",
    },
    "jira": {
        "pending": "To Do",
        "spec_ready": "Ready",
        "in_progress": "In Progress",
        "done": "Done",
        "blocked": "Blocked",
    },
}

Result = tuple[bool, dict[str, Any]]
KANBAN_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
KANBAN_CARD_RE = re.compile(
    r"^(?P<indent>[ \t]*)[-*]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+?)\s*$"
)
TAG_RE = re.compile(r"(?:^|\s)#([A-Za-z0-9_/-]+)")


class SourceError(Exception):
    """Configuration or provider failure reported as KO."""


def _ok(**payload: Any) -> Result:
    return True, payload


def _ko(reason: str, **extra: Any) -> Result:
    return False, {"reason": reason, **extra}


def _slugify(text: Any) -> str:
    raw = unicodedata.normalize("NFKD", str(text or ""))
    ascii_text = raw.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")
    slug = re.sub(r"_+", "_", slug)
    return (slug[:64].rstrip("_") or "feature")


def _read_config(target: Path) -> dict[str, Any]:
    path = target / "harness.config.json"
    if not path.is_file():
        raise SourceError(f"missing harness.config.json in {target}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise SourceError(f"cannot read harness.config.json: {exc}") from exc
    if not isinstance(data, dict):
        raise SourceError("harness.config.json must be a JSON object")
    return data


def _normalize_source(config: dict[str, Any]) -> dict[str, Any]:
    raw = config.get("feature_source")
    if raw is None:
        return {"type": "repo"}
    if not isinstance(raw, dict):
        raise SourceError("harness.config.json: feature_source must be an object")
    source = dict(raw)
    source_type = source.get("type", "repo")
    if not isinstance(source_type, str) or source_type not in VALID_TYPES:
        raise SourceError(
            "feature_source.type must be one of: " + ", ".join(VALID_TYPES)
        )
    source["type"] = source_type
    return source


def _field_map(source: dict[str, Any]) -> dict[str, str]:
    raw = source.get("field_map")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise SourceError("feature_source.field_map must be an object")
    return {
        key: value
        for key, value in raw.items()
        if isinstance(key, str) and isinstance(value, str) and value.strip()
    }


def _status_mapping(source: dict[str, Any]) -> dict[str, str]:
    mapping = dict(DEFAULT_STATUS_MAP)
    configured = source.get("status_map")
    if configured is None:
        return mapping
    if not isinstance(configured, dict):
        raise SourceError("feature_source.status_map must be an object")
    for key, value in configured.items():
        if (
            isinstance(key, str)
            and key.strip()
            and isinstance(value, str)
            and value in STATUSES
        ):
            mapping[key.strip().lower()] = value
    return mapping


def _map_status(raw: Any, source: dict[str, Any]) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    key = raw.strip().lower()
    mapping = _status_mapping(source)
    if key in mapping:
        return mapping[key]
    normalized = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
    return normalized if normalized in STATUSES else None


def _external_status(status: Any, source: dict[str, Any], provider: str) -> str:
    target = status if isinstance(status, str) and status in STATUSES else "pending"
    configured = source.get("status_map")
    if isinstance(configured, dict):
        for key, value in configured.items():
            if isinstance(key, str) and key.strip() and value == target:
                return key.strip()
    defaults = PROVIDER_DEFAULT_EXTERNAL.get(provider, {})
    return defaults.get(target, target.replace("_", " ").title())


def _feature_list_path(target: Path, config: dict[str, Any]) -> Path:
    paths = config.get("paths") if isinstance(config.get("paths"), dict) else {}
    relative = paths.get("feature_list", "feature_list.json")
    if not isinstance(relative, str) or not relative.strip():
        relative = "feature_list.json"
    path = Path(relative)
    return path if path.is_absolute() else target / path


def _read_queue(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise SourceError(f"cannot read {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise SourceError(f"{path.name} must be a JSON object")
    return data


def _write_queue(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _request_json(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: Any = None,
) -> tuple[bool, Any]:
    data = (
        json.dumps(payload).encode("utf-8") if payload is not None else None
    )
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8")
        except OSError:
            pass
        detail = detail.strip()[:300] or str(exc.reason)
        return False, f"HTTP {exc.code}: {detail}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, f"request failed: {exc}"
    if not body.strip():
        return True, {}
    try:
        return True, json.loads(body)
    except json.JSONDecodeError as exc:
        return False, f"invalid JSON response: {exc}"


def _require_env(source: dict[str, Any], key: str, default: str) -> str:
    env_name = source.get(key) or default
    if not isinstance(env_name, str) or not env_name.strip():
        raise SourceError(f"feature_source.{key} must be a non-empty string")
    value = os.environ.get(env_name.strip(), "")
    if not value:
        raise SourceError(f"missing environment variable {env_name.strip()}")
    return value


# --------------------------------------------------------------------------
# Obsidian Kanban
# --------------------------------------------------------------------------


def _parse_card_text(text: str) -> tuple[str, list[str]]:
    tags = TAG_RE.findall(text)
    title = TAG_RE.sub("", text).strip()
    if title.startswith("[[") and title.endswith("]]"):
        inner = title[2:-2]
        title = inner.split("|", 1)[-1].strip() or inner.strip()
    return (title or text.strip(), tags)


def _parse_kanban(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    preamble: list[str] = []
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        heading = KANBAN_HEADING_RE.match(line)
        if heading:
            current = {
                "title": heading.group(1).strip(),
                "heading": line.rstrip(),
                "lines": [],
            }
            sections.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current["lines"].append(line)
    return preamble, sections


def _render_kanban(preamble: list[str], sections: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    pre = "\n".join(preamble).strip("\n")
    if pre:
        blocks.append(pre)
    for section in sections:
        block = section["heading"].rstrip()
        body = "\n".join(section["lines"]).strip("\n")
        if body:
            block += "\n\n" + body
        blocks.append(block)
    return "\n\n".join(blocks) + "\n"


def _kanban_path(target: Path, source: dict[str, Any]) -> Path:
    raw = source.get("path")
    if not isinstance(raw, str) or not raw.strip():
        raise SourceError("feature_source.path is required for obsidian-kanban")
    path = Path(raw.strip()).expanduser()
    if not path.is_absolute():
        path = target / path
    if not path.is_file():
        raise SourceError(f"Obsidian Kanban file not found: {path}")
    return path


def _pull_obsidian_kanban(
    target: Path, source: dict[str, Any]
) -> list[dict[str, Any]]:
    path = _kanban_path(target, source)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SourceError(f"cannot read Kanban file {path}: {exc}") from exc
    _preamble, sections = _parse_kanban(text)
    items: list[dict[str, Any]] = []
    used_names: dict[str, int] = {}
    for section in sections:
        lines = section["lines"]
        index = 0
        while index < len(lines):
            line = lines[index]
            card = KANBAN_CARD_RE.match(line)
            if not card:
                index += 1
                continue
            title, tags = _parse_card_text(card.group("text"))
            status = _map_status(section["title"], source)
            if status is None:
                status = "done" if card.group("mark").lower() == "x" else "pending"
            description_lines: list[str] = []
            lookahead = index + 1
            while lookahead < len(lines):
                follow = lines[lookahead]
                if (
                    follow.strip()
                    and follow[:1] in (" ", "\t")
                    and not KANBAN_CARD_RE.match(follow)
                ):
                    description_lines.append(follow.strip())
                    lookahead += 1
                    continue
                break
            index = lookahead
            base = _slugify(title)
            count = used_names.get(base, 0) + 1
            used_names[base] = count
            name = base if count == 1 else f"{base}_{count}"
            item: dict[str, Any] = {
                "name": name,
                "title": title,
                "status": status,
                "external_id": name,
            }
            if description_lines:
                item["description"] = "\n".join(description_lines)
            if tags:
                item["tags"] = tags
            items.append(item)
    return items


def _find_kanban_card(
    sections: list[dict[str, Any]], feature: dict[str, Any]
) -> tuple[int, int, list[str]] | None:
    external_id = feature.get("external_id")
    name = feature.get("name")
    title_slug = _slugify(feature.get("title"))
    identifiers = {
        value
        for value in (external_id, name, title_slug)
        if isinstance(value, str) and value
    }
    normalized_identifiers = {_slugify(value) for value in identifiers}
    for section_index, section in enumerate(sections):
        for line_index, line in enumerate(section["lines"]):
            card = KANBAN_CARD_RE.match(line)
            if not card:
                continue
            title, tags = _parse_card_text(card.group("text"))
            candidates = {
                _slugify(title),
                _slugify(card.group("text").strip()),
            }
            if candidates & normalized_identifiers:
                return section_index, line_index, tags
    return None


def _push_obsidian_kanban(
    target: Path,
    source: dict[str, Any],
    features: list[dict[str, Any]],
    dry_run: bool,
) -> dict[str, Any]:
    path = _kanban_path(target, source)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SourceError(f"cannot read Kanban file {path}: {exc}") from exc
    preamble, sections = _parse_kanban(text)
    pushed: list[str] = []

    def section_for(status: str) -> dict[str, Any]:
        for section in sections:
            if _map_status(section["title"], source) == status:
                return section
        heading = _external_status(status, source, "obsidian-kanban")
        created = {
            "title": heading,
            "heading": f"## {heading}",
            "lines": [],
        }
        sections.append(created)
        return created

    for feature in features:
        status = feature.get("status")
        if status not in STATUSES:
            status = "pending"
        title = feature.get("title")
        if not isinstance(title, str) or not title.strip():
            title = str(feature.get("name") or "Untitled").replace("_", " ")
        target_section = section_for(status)
        found = _find_kanban_card(sections, feature)
        tags: list[str] = []
        if found:
            section_index, line_index, tags = found
            del sections[section_index]["lines"][line_index]
        mark = "x" if status == "done" else " "
        tag_suffix = "".join(f" #{tag}" for tag in tags)
        card_line = f"- [{mark}] {title.strip()}{tag_suffix}"
        while target_section["lines"] and not target_section["lines"][-1].strip():
            target_section["lines"].pop()
        target_section["lines"].append(card_line)
        pushed.append(str(feature.get("name") or title))

    if not dry_run:
        try:
            path.write_text(_render_kanban(preamble, sections), encoding="utf-8")
        except OSError as exc:
            raise SourceError(f"cannot write Kanban file {path}: {exc}") from exc
    return {"path": str(path), "pushed": pushed}


# --------------------------------------------------------------------------
# Notion
# --------------------------------------------------------------------------


def _notion_headers(source: dict[str, Any], *, token_required: bool) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Notion-Version": DEFAULT_NOTION_VERSION,
    }
    token_env = source.get("token_env") or "NOTION_API_KEY"
    if not isinstance(token_env, str) or not token_env.strip():
        raise SourceError("feature_source.token_env must be a non-empty string")
    token = os.environ.get(token_env.strip(), "")
    if not token and token_required:
        raise SourceError(f"missing environment variable {token_env.strip()}")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    else:
        headers["Authorization"] = "Bearer "
    return headers


def _notion_property(props: dict[str, Any], role: str, field_map: dict[str, str]) -> Any:
    name = field_map.get(role)
    if name and name in props:
        return props[name]
    preferred = {
        "title": ("Name",),
        "status": ("Status",),
        "description": ("Description", "Notes"),
        "effort": ("Effort",),
        "initiative": ("Initiative",),
        "sdd": ("SDD",),
    }.get(role, ())
    for candidate in preferred:
        if candidate in props:
            return props[candidate]
    expected_types = {
        "title": ("title",),
        "status": ("status", "select"),
        "description": ("rich_text",),
    }.get(role, ())
    if not expected_types:
        return None
    for prop in props.values():
        if isinstance(prop, dict) and prop.get("type") in expected_types:
            return prop
    return None


def _notion_text(prop: Any) -> str | None:
    if not isinstance(prop, dict):
        return None
    for key in ("title", "rich_text"):
        items = prop.get(key)
        if isinstance(items, list):
            parts = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                text = item.get("plain_text")
                if not isinstance(text, str):
                    nested = item.get("text")
                    if isinstance(nested, dict):
                        text = nested.get("content")
                if isinstance(text, str):
                    parts.append(text)
            return "".join(parts)
    for key in ("url", "email", "phone_number"):
        value = prop.get(key)
        if isinstance(value, str):
            return value
    return None


def _notion_status_name(prop: Any) -> str | None:
    if not isinstance(prop, dict):
        return None
    for key in ("status", "select"):
        nested = prop.get(key)
        if isinstance(nested, dict) and isinstance(nested.get("name"), str):
            return nested["name"]
    if isinstance(prop.get("multi_select"), list):
        names = [
            item.get("name")
            for item in prop["multi_select"]
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]
        if names:
            return names[0]
    return _notion_text(prop)


def _notion_bool(prop: Any) -> bool | None:
    if not isinstance(prop, dict):
        return None
    if isinstance(prop.get("checkbox"), bool):
        return prop["checkbox"]
    text = _notion_text(prop) or _notion_status_name(prop)
    if isinstance(text, str):
        lowered = text.strip().lower()
        if lowered in {"true", "yes", "1", "y", "[x]"}:
            return True
        if lowered in {"false", "no", "0", "n", ""}:
            return False
    return None


def _pull_notion(source: dict[str, Any]) -> list[dict[str, Any]]:
    database_id = source.get("database_id")
    if not isinstance(database_id, str) or not database_id.strip():
        raise SourceError("feature_source.database_id is required for notion")
    api_base = str(source.get("api_base") or DEFAULT_NOTION_API_BASE).rstrip("/")
    headers = _notion_headers(source, token_required=True)
    field_map = _field_map(source)
    url = f"{api_base}/databases/{database_id.strip()}/query"
    pages: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        body: dict[str, Any] = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        ok, data = _request_json("POST", url, headers, body)
        if not ok:
            raise SourceError(f"Notion query failed: {data}")
        if not isinstance(data, dict):
            raise SourceError("Notion query returned an unexpected payload")
        results = data.get("results")
        if isinstance(results, list):
            pages.extend(item for item in results if isinstance(item, dict))
        if data.get("has_more") is True and isinstance(data.get("next_cursor"), str):
            cursor = data["next_cursor"]
            continue
        break

    items: list[dict[str, Any]] = []
    used_names: dict[str, int] = {}
    for page in pages:
        props = page.get("properties")
        if not isinstance(props, dict):
            props = {}
        title = _notion_text(_notion_property(props, "title", field_map))
        if not title or not title.strip():
            title = "Untitled"
        raw_status = _notion_status_name(_notion_property(props, "status", field_map))
        status = _map_status(raw_status, source) or "pending"
        base = _slugify(title)
        count = used_names.get(base, 0) + 1
        used_names[base] = count
        name = base if count == 1 else f"{base}_{count}"
        page_id = page.get("id")
        item: dict[str, Any] = {
            "name": name,
            "title": title.strip(),
            "status": status,
            "external_id": page_id if isinstance(page_id, str) else name,
        }
        if isinstance(page.get("url"), str) and page["url"].strip():
            item["external_url"] = page["url"].strip()
        description = _notion_text(_notion_property(props, "description", field_map))
        if description and description.strip():
            item["description"] = description.strip()
        effort_prop = _notion_property(props, "effort", field_map)
        effort = _notion_text(effort_prop) or _notion_status_name(effort_prop)
        if isinstance(effort, str) and effort.strip().lower() in VALID_EFFORTS:
            item["effort"] = effort.strip().lower()
        initiative = _notion_text(
            _notion_property(props, "initiative", field_map)
        ) or _notion_status_name(_notion_property(props, "initiative", field_map))
        if isinstance(initiative, str) and initiative.strip():
            item["initiative"] = initiative.strip()
        sdd = _notion_bool(_notion_property(props, "sdd", field_map))
        if sdd is not None:
            item["sdd"] = sdd
        items.append(item)
    return items


def _push_notion(
    source: dict[str, Any],
    features: list[dict[str, Any]],
    dry_run: bool,
) -> dict[str, Any]:
    api_base = str(source.get("api_base") or DEFAULT_NOTION_API_BASE).rstrip("/")
    headers = _notion_headers(source, token_required=not dry_run)
    field_map = _field_map(source)
    status_field = field_map.get("status") or "Status"
    pushed: list[str] = []
    for feature in features:
        page_id = feature.get("external_id")
        if not isinstance(page_id, str) or not page_id.strip():
            raise SourceError(
                f"feature '{feature.get('name')}' has no external_id for notion"
            )
        status = feature.get("status")
        external_status = _external_status(status, source, "notion")
        if not dry_run:
            payload = {
                "properties": {
                    status_field: {"status": {"name": external_status}}
                }
            }
            ok, data = _request_json(
                "PATCH",
                f"{api_base}/pages/{page_id.strip()}",
                headers,
                payload,
            )
            if not ok:
                raise SourceError(f"Notion update failed for {page_id}: {data}")
        pushed.append(str(feature.get("name") or page_id))
    return {"pushed": pushed}


# --------------------------------------------------------------------------
# Jira
# --------------------------------------------------------------------------


def _jira_headers(source: dict[str, Any], *, require_auth: bool) -> dict[str, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    email_env = source.get("email_env") or "JIRA_EMAIL"
    token_env = source.get("token_env") or "JIRA_API_TOKEN"
    for key, env_name in (("email_env", email_env), ("token_env", token_env)):
        if not isinstance(env_name, str) or not env_name.strip():
            raise SourceError(f"feature_source.{key} must be a non-empty string")
    email = os.environ.get(str(email_env).strip(), "")
    token = os.environ.get(str(token_env).strip(), "")
    if require_auth:
        if not email:
            raise SourceError(f"missing environment variable {str(email_env).strip()}")
        if not token:
            raise SourceError(f"missing environment variable {str(token_env).strip()}")
    if email and token:
        encoded = base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {encoded}"
    return headers


def _jira_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = [_jira_text(item) for item in value]
        return "\n".join(part for part in parts if part)
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return value["text"]
        if isinstance(value.get("content"), list):
            parts = [_jira_text(item) for item in value["content"]]
            return "\n".join(part for part in parts if part)
        if isinstance(value.get("value"), str):
            return value["value"]
    return ""


def _jira_name(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("name", "value"):
            if isinstance(value.get(key), str):
                return value[key]
        text = _jira_text(value)
        if text:
            return text
    return ""


def _jira_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1", "y", "[x]"}:
            return True
        if lowered in {"false", "no", "0", "n", ""}:
            return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    return None


def _pull_jira(source: dict[str, Any]) -> list[dict[str, Any]]:
    base_url = source.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        raise SourceError("feature_source.base_url is required for jira")
    base = base_url.strip().rstrip("/")
    headers = _jira_headers(source, require_auth=True)
    field_map = _field_map(source)
    jql = source.get("jql")
    if not isinstance(jql, str) or not jql.strip():
        project_key = source.get("project_key")
        if not isinstance(project_key, str) or not project_key.strip():
            raise SourceError(
                "feature_source requires project_key or jql for jira"
            )
        jql = f'project = "{project_key.strip()}" ORDER BY created ASC'
    field_names = ["summary", "description", "status", "labels"]
    for value in field_map.values():
        if value not in field_names:
            field_names.append(value)
    query = urllib.parse.urlencode(
        {"jql": jql, "fields": ",".join(field_names), "maxResults": 100}
    )
    url = f"{base}/rest/api/3/search/jql?{query}"
    ok, data = _request_json("GET", url, headers)
    if not ok:
        raise SourceError(f"Jira search failed: {data}")
    if not isinstance(data, dict):
        raise SourceError("Jira search returned an unexpected payload")
    issues = data.get("issues")
    if not isinstance(issues, list):
        raise SourceError("Jira search response is missing 'issues'")

    title_field = field_map.get("title") or "summary"
    status_field = field_map.get("status") or "status"
    description_field = field_map.get("description") or "description"
    effort_field = field_map.get("effort")
    initiative_field = field_map.get("initiative")
    sdd_field = field_map.get("sdd")
    items: list[dict[str, Any]] = []
    used_names: dict[str, int] = {}
    for issue in issues:
        if not isinstance(issue, dict):
            continue
        fields = issue.get("fields")
        if not isinstance(fields, dict):
            fields = {}
        key = issue.get("key")
        title = _jira_name(fields.get(title_field)) or _jira_text(
            fields.get(title_field)
        )
        if not title or not title.strip():
            title = str(key or "Untitled")
        status = _map_status(
            _jira_name(fields.get(status_field)), source
        ) or "pending"
        base_name = _slugify(title)
        count = used_names.get(base_name, 0) + 1
        used_names[base_name] = count
        name = base_name if count == 1 else f"{base_name}_{count}"
        item: dict[str, Any] = {
            "name": name,
            "title": title.strip(),
            "status": status,
            "external_id": key if isinstance(key, str) and key.strip() else name,
        }
        if isinstance(key, str) and key.strip():
            item["external_url"] = f"{base}/browse/{key.strip()}"
        description = _jira_text(fields.get(description_field))
        if description and description.strip():
            item["description"] = description.strip()
        if effort_field and effort_field in fields:
            effort = _jira_name(fields.get(effort_field))
            if effort.strip().lower() in VALID_EFFORTS:
                item["effort"] = effort.strip().lower()
        if initiative_field and initiative_field in fields:
            initiative = _jira_name(fields.get(initiative_field))
            if initiative.strip():
                item["initiative"] = initiative.strip()
        if sdd_field and sdd_field in fields:
            sdd = _jira_bool(fields.get(sdd_field))
            if sdd is not None:
                item["sdd"] = sdd
        items.append(item)
    return items


def _push_jira(
    source: dict[str, Any],
    features: list[dict[str, Any]],
    dry_run: bool,
) -> dict[str, Any]:
    base_url = source.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        raise SourceError("feature_source.base_url is required for jira")
    base = base_url.strip().rstrip("/")
    headers = _jira_headers(source, require_auth=not dry_run)
    pushed: list[str] = []
    for feature in features:
        key = feature.get("external_id")
        if not isinstance(key, str) or not key.strip():
            raise SourceError(
                f"feature '{feature.get('name')}' has no external_id for jira"
            )
        key = key.strip()
        status = feature.get("status")
        external_status = _external_status(status, source, "jira")
        encoded_key = urllib.parse.quote(key, safe="")
        transitions_url = f"{base}/rest/api/3/issue/{encoded_key}/transitions"
        if not dry_run:
            ok, data = _request_json("GET", transitions_url, headers)
            if not ok:
                raise SourceError(f"Jira transitions lookup failed for {key}: {data}")
            transitions = data.get("transitions") if isinstance(data, dict) else None
            chosen: dict[str, Any] | None = None
            if isinstance(transitions, list):
                for transition in transitions:
                    if not isinstance(transition, dict):
                        continue
                    to = transition.get("to")
                    to_name = to.get("name") if isinstance(to, dict) else None
                    mapped = _map_status(to_name, source) if to_name else None
                    name = transition.get("name")
                    if (
                        (isinstance(status, str) and mapped == status)
                        or (
                            isinstance(to_name, str)
                            and to_name.strip().lower()
                            == external_status.lower()
                        )
                        or (
                            isinstance(name, str)
                            and name.strip().lower() == external_status.lower()
                        )
                    ):
                        chosen = transition
                        break
            if chosen is None:
                raise SourceError(
                    f"no Jira transition for {key} to {external_status}"
                )
            payload = {"transition": {"id": str(chosen.get("id"))}}
            ok, data = _request_json("POST", transitions_url, headers, payload)
            if not ok:
                raise SourceError(f"Jira transition failed for {key}: {data}")
        pushed.append(str(feature.get("name") or key))
    return {"pushed": pushed}


# --------------------------------------------------------------------------
# Pull / push orchestration
# --------------------------------------------------------------------------


def _pull_external(target: Path, source: dict[str, Any]) -> list[dict[str, Any]]:
    source_type = source["type"]
    if source_type == "obsidian-kanban":
        return _pull_obsidian_kanban(target, source)
    if source_type == "notion":
        return _pull_notion(source)
    if source_type == "jira":
        return _pull_jira(source)
    raise SourceError(f"unsupported feature_source.type: {source_type}")


def _merge_features(
    existing_features: Any, external_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    existing = [
        item for item in existing_features if isinstance(item, dict)
    ] if isinstance(existing_features, list) else []
    next_id = 1
    for item in existing:
        value = item.get("id")
        if isinstance(value, int) and not isinstance(value, bool) and value >= next_id:
            next_id = value + 1
    matched: set[int] = set()
    used_names: set[str] = set()
    merged_features: list[dict[str, Any]] = []

    for item in external_items:
        external_id = item.get("external_id")
        name = item.get("name")
        found: tuple[int, dict[str, Any]] | None = None
        if external_id:
            for index, candidate in enumerate(existing):
                if index in matched:
                    continue
                if candidate.get("external_id") == external_id:
                    found = (index, candidate)
                    break
        if found is None and name:
            for index, candidate in enumerate(existing):
                if index in matched:
                    continue
                if candidate.get("name") == name:
                    found = (index, candidate)
                    break

        if found is not None:
            index, local = found
            matched.add(index)
            merged = dict(local)
            merged["title"] = item.get("title") or local.get("title") or name
            if item.get("status") in STATUSES:
                merged["status"] = item["status"]
            if not isinstance(merged.get("name"), str) or not merged["name"]:
                merged["name"] = item["name"]
            if external_id:
                merged["external_id"] = external_id
            if item.get("external_url"):
                merged["external_url"] = item["external_url"]
            if item.get("description"):
                merged["description"] = item["description"]
            for key in ("effort", "initiative", "sdd", "tags"):
                if key in item and key not in local:
                    merged[key] = item[key]
            if merged["name"] in used_names:
                base_name = merged["name"]
                counter = 2
                while f"{base_name}_{counter}" in used_names:
                    counter += 1
                merged["name"] = f"{base_name}_{counter}"
            used_names.add(merged["name"])
            merged_features.append(merged)
            continue

        base_name = name if isinstance(name, str) and name else _slugify(
            item.get("title")
        )
        unique_name = base_name
        counter = 2
        while unique_name in used_names:
            unique_name = f"{base_name}_{counter}"
            counter += 1
        used_names.add(unique_name)
        merged = {
            "id": next_id,
            "name": unique_name,
            "title": item.get("title") or unique_name.replace("_", " ").title(),
            "status": item.get("status") if item.get("status") in STATUSES else "pending",
        }
        next_id += 1
        if external_id:
            merged["external_id"] = external_id
        for key in (
            "external_url",
            "description",
            "effort",
            "initiative",
            "sdd",
            "tags",
        ):
            if item.get(key) is not None:
                merged[key] = item[key]
        merged_features.append(merged)
    return merged_features


def features_pull(
    target: Path, *, dry_run: bool = False
) -> Result:
    """Pull external features into feature_list.json (repo type is a no-op)."""
    target_path = Path(target).expanduser().resolve()
    try:
        config = _read_config(target_path)
        source = _normalize_source(config)
    except SourceError as exc:
        return _ko(str(exc))
    if source["type"] == "repo":
        return _ok(type="repo", changed=False, dry_run=dry_run, count=0, features=[])

    queue_path = _feature_list_path(target_path, config)
    try:
        existing_doc = _read_queue(queue_path)
        external_items = _pull_external(target_path, source)
        merged = _merge_features(existing_doc.get("features"), external_items)
    except SourceError as exc:
        return _ko(str(exc))

    payload = {
        "type": source["type"],
        "dry_run": dry_run,
        "changed": True,
        "path": str(queue_path),
        "count": len(merged),
        "features": [item["name"] for item in merged],
    }
    if dry_run:
        return _ok(**payload)
    document = dict(existing_doc)
    if not isinstance(document.get("project"), str) or not document["project"].strip():
        project = config.get("project")
        document["project"] = (
            project if isinstance(project, str) and project.strip() else target_path.name
        )
    document["features"] = merged
    try:
        _write_queue(queue_path, document)
    except OSError as exc:
        return _ko(f"cannot write {queue_path}: {exc}")
    return _ok(**payload)


def features_push(
    target: Path,
    *,
    feature: str | None = None,
    dry_run: bool = False,
    approved: bool = False,
) -> Result:
    """Push local feature statuses to the configured external source."""
    if not approved and not dry_run:
        return _ko(
            "explicit user approval (--approved) or --dry-run is required"
        )
    target_path = Path(target).expanduser().resolve()
    try:
        config = _read_config(target_path)
        source = _normalize_source(config)
    except SourceError as exc:
        return _ko(str(exc))
    if source["type"] == "repo":
        return _ok(type="repo", dry_run=dry_run, changed=False, pushed=[])

    queue_path = _feature_list_path(target_path, config)
    try:
        document = _read_queue(queue_path)
    except SourceError as exc:
        return _ko(str(exc))
    features = document.get("features")
    if not isinstance(features, list):
        return _ko(f"{queue_path.name}: 'features' must be an array")
    selected = [item for item in features if isinstance(item, dict)]
    if feature is not None:
        selected = [
            item
            for item in selected
            if item.get("name") == feature or item.get("external_id") == feature
        ]
        if not selected:
            return _ko(f"feature not found: {feature}")

    source_type = source["type"]
    try:
        if source_type == "obsidian-kanban":
            detail = _push_obsidian_kanban(target_path, source, selected, dry_run)
        elif source_type == "notion":
            detail = _push_notion(source, selected, dry_run)
        elif source_type == "jira":
            detail = _push_jira(source, selected, dry_run)
        else:
            raise SourceError(f"unsupported feature_source.type: {source_type}")
    except SourceError as exc:
        return _ko(str(exc))
    return _ok(
        type=source_type,
        dry_run=dry_run,
        changed=bool(selected),
        **detail,
    )


def _emit(ok: bool, payload: dict[str, Any], json_mode: bool) -> int:
    if json_mode:
        if ok:
            print(json.dumps({"status": "OK", **payload}, indent=2))
        else:
            print(
                json.dumps(
                    {"status": "KO", "reason": payload.get("reason", "")},
                    indent=2,
                )
            )
    elif ok:
        print("OK")
        if payload.get("type") == "repo":
            print("feature_source: repo (no external sync needed)")
        elif "count" in payload:
            action = "would pull" if payload.get("dry_run") else "pulled"
            print(f"{action}: {payload['count']} feature(s) from {payload['type']}")
            if payload.get("features"):
                print("features: " + ", ".join(payload["features"]))
        else:
            action = "would push" if payload.get("dry_run") else "pushed"
            print(f"{action}: {len(payload.get('pushed', []))} feature(s) to {payload['type']}")
            if payload.get("pushed"):
                print("features: " + ", ".join(payload["pushed"]))
    else:
        print(f"KO: {payload.get('reason', 'unknown error')}")
    return 0 if ok else 1


def _cmd_pull(args: argparse.Namespace) -> int:
    ok, payload = features_pull(Path(args.target), dry_run=args.dry_run)
    return _emit(ok, payload, args.json)


def _cmd_push(args: argparse.Namespace) -> int:
    ok, payload = features_push(
        Path(args.target),
        feature=args.feature,
        dry_run=args.dry_run,
        approved=args.approved,
    )
    return _emit(ok, payload, args.json)


def register(subparsers: argparse._SubParsersAction) -> None:
    """Register `harness features ...` on the main CLI parser."""
    features = subparsers.add_parser(
        "features", help="sync feature queue with an external source"
    )
    sub = features.add_subparsers(dest="features_command", required=True)

    pull = sub.add_parser(
        "pull", help="pull external features into feature_list.json"
    )
    pull.add_argument("--target", default=".")
    pull.add_argument("--dry-run", action="store_true")
    pull.add_argument("--json", action="store_true")
    pull.set_defaults(func=_cmd_pull)

    push = sub.add_parser(
        "push", help="push local feature statuses to the external source"
    )
    push.add_argument("--target", default=".")
    push.add_argument("--feature")
    push.add_argument("--dry-run", action="store_true")
    push.add_argument("--approved", action="store_true")
    push.add_argument("--json", action="store_true")
    push.set_defaults(func=_cmd_push)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="features", description="Sync feature queue with external sources"
    )
    sub = parser.add_subparsers(dest="features_command", required=True)

    pull = sub.add_parser("pull")
    pull.add_argument("--target", default=".")
    pull.add_argument("--dry-run", action="store_true")
    pull.add_argument("--json", action="store_true")
    pull.set_defaults(func=_cmd_pull)

    push = sub.add_parser("push")
    push.add_argument("--target", default=".")
    push.add_argument("--feature")
    push.add_argument("--dry-run", action="store_true")
    push.add_argument("--approved", action="store_true")
    push.add_argument("--json", action="store_true")
    push.set_defaults(func=_cmd_push)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
