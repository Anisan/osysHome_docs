"""MCP integration helpers for Docs plugin."""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional, Tuple

from app.core.lib.mcp_contract import build_plugin_mcp_descriptors, revision_from_dict

from plugins.Docs import indexer as docs_indexer

PLUGIN_NAME = "Docs"
DOCUMENTS = "documents"

DEFAULT_MAX_CHARS = 12000
MAX_CONTENT_CHARS = 50000
SNIPPET_MAX_LEN = 400
LIST_LIMIT_DEFAULT = 10
LIST_LIMIT_MAX = 100

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_FORMAT_RE = re.compile(r"[#>*_`]")

_PLUGIN_NOTES = [
    "Documentation sources: core (project docs/), each active plugin (plugins/<Name>/docs/), root README/GetStarted.",
    "entity_id format: {source_id}/{path}, e.g. core/README.md or Scheduler/docs/mcp.ru.md",
    "Search: osys_plugin_list_entities with collection=documents and query set.",
    "Browse category: list_entities with source_id (no query).",
    "Read page: osys_plugin_get_entity with entity_id={source_id}/{path}.",
    "Content is returned as plain text (markdown stripped); truncated at 12000 characters.",
    "locale hint (en/ru) affects language variant selection for search and browse.",
    "Index builds asynchronously on startup; call capabilities for index_status when unsure.",
]


def _plugin_instance():
    try:
        from app.core.main.PluginsHelper import plugins

        return plugins.get(PLUGIN_NAME, {}).get("instance")
    except Exception:
        return None


def _strip_markdown(text: str) -> str:
    plain = _MD_LINK_RE.sub(r"\1", text)
    plain = _MD_FORMAT_RE.sub("", plain)
    return "\n".join(line.rstrip() for line in plain.splitlines()).strip()


def _coerce_locale(locale: Optional[str]) -> str:
    value = str(locale or "en").strip().lower()
    if not value:
        return "en"
    return value[:2]


def _built_at_iso(plugin) -> Optional[str]:
    built_at = getattr(plugin, "_index_built_at", None)
    if isinstance(built_at, datetime):
        return built_at.isoformat(sep=" ", timespec="seconds")
    return None


def _index_meta(plugin) -> dict:
    index_ready = bool(plugin._ensure_index_started())
    return {
        "index_ready": index_ready,
        "index_built_at": _built_at_iso(plugin),
    }


def _entity_id(source_id: str, path: str) -> str:
    return f"{source_id}/{path.replace(chr(92), '/')}"


def _parse_entity_id(entity_id) -> Tuple[str, str]:
    text = str(entity_id or "").strip().replace("\\", "/")
    if "/" not in text:
        raise ValueError(f"Invalid entity_id (expected source_id/path): {entity_id}")
    source_id, path = text.split("/", 1)
    source_id = source_id.strip()
    path = path.strip()
    if not source_id or not path:
        raise ValueError(f"Invalid entity_id (expected source_id/path): {entity_id}")
    return source_id, path


def _require_plugin():
    plugin = _plugin_instance()
    if plugin is None:
        raise ValueError("Docs plugin is not loaded")
    return plugin


def _require_index(plugin) -> dict:
    meta = _index_meta(plugin)
    if not meta["index_ready"]:
        raise ValueError("Docs index is rebuilding, try again shortly.")
    return meta


def _list_item_from_search(item: dict, meta: dict) -> dict:
    source_id = item.get("source_id") or ""
    path = item.get("path") or ""
    return {
        "id": _entity_id(source_id, path),
        "source_id": source_id,
        "path": path,
        "title": item.get("title", ""),
        "lang": item.get("lang") or "default",
        "url": item.get("url", ""),
        "snippet": _strip_markdown(str(item.get("snippet") or ""))[:SNIPPET_MAX_LEN],
        **meta,
    }


def _list_item_from_category(item: dict, source_id: str, meta: dict) -> dict:
    path = item.get("path") or ""
    return {
        "id": _entity_id(source_id, path),
        "source_id": source_id,
        "path": path,
        "title": item.get("title", ""),
        "lang": item.get("lang") or "default",
        "url": item.get("home_url") or item.get("url") or "",
        "snippet": _strip_markdown(str(item.get("excerpt") or ""))[:SNIPPET_MAX_LEN],
        **meta,
    }


def mcp_capabilities() -> dict:
    caps = {
        "mcp_version": 1,
        "entities": True,
        "config_schema": False,
        "notes": list(_PLUGIN_NOTES),
        "collections": [
            {
                "id": DOCUMENTS,
                "title": "Documentation pages",
                "binding_mode": "none",
                "writable": False,
                "has_code": False,
                "list_filters": ["query", "source_id", "locale", "limit"],
                "default_sort": "title asc",
                "description": (
                    "Indexed markdown documentation (read-only). "
                    "Use query for full-text search or source_id to browse a category."
                ),
            },
        ],
        "operations": [],
        "operation_schemas": {},
    }
    plugin = _plugin_instance()
    if plugin is not None:
        caps["index_status"] = _index_meta(plugin)
    return caps


def mcp_entity_schema(collection: str) -> dict:
    if collection != DOCUMENTS:
        raise ValueError(f"Unsupported collection: {collection}")
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "id": {"type": "string", "description": "Entity id: {source_id}/{path}"},
            "source_id": {"type": "string"},
            "path": {"type": "string"},
            "title": {"type": "string"},
            "lang": {"type": "string"},
            "url": {"type": "string"},
            "snippet": {"type": "string", "description": "Present in list results"},
            "content": {"type": "string", "description": "Plain text body (get_entity only)"},
            "truncated": {"type": "boolean", "description": "True when content was truncated"},
            "index_ready": {"type": "boolean"},
            "index_built_at": {"type": "string"},
        },
        "required": ["id", "source_id", "path", "title"],
    }


def mcp_list_entities(
    collection: str,
    query: str = None,
    limit: int = 100,
    source_id: str = None,
    locale: str = None,
) -> List[dict]:
    if collection != DOCUMENTS:
        raise ValueError(f"Unsupported collection: {collection}")

    plugin = _require_plugin()
    query_text = str(query or "").strip()
    source = str(source_id or "").strip()
    if not query_text and not source:
        raise ValueError("query or source_id is required")

    meta = _require_index(plugin)
    locale_value = _coerce_locale(locale)
    item_limit = max(1, min(int(limit or LIST_LIMIT_DEFAULT), LIST_LIMIT_MAX))

    items: List[dict] = []
    if query_text:
        results = docs_indexer.search_docs(plugin, query_text, locale_value)
        for item in results:
            sid = item.get("source_id") or ""
            if source and sid != source:
                continue
            items.append(_list_item_from_search(item, meta))
            if len(items) >= item_limit:
                break
        return items

    for item in docs_indexer.get_documents_for_category(plugin, source, locale_value):
        items.append(_list_item_from_category(item, source, meta))
        if len(items) >= item_limit:
            break
    return items


def mcp_get_entity(collection: str, entity_id) -> dict:
    if collection != DOCUMENTS:
        raise ValueError(f"Unsupported collection: {collection}")

    plugin = _require_plugin()
    source_id, path = _parse_entity_id(entity_id)
    meta = _require_index(plugin)

    entry = plugin._get_doc_entry(source_id, path)  # pylint: disable=protected-access
    if not entry:
        raise ValueError(f"Document not found: {source_id}/{path}")

    file_path = entry.get("file_path")
    if not file_path:
        raise ValueError(f"Document has no file path: {source_id}/{path}")

    with open(file_path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    plain = _strip_markdown(text)
    truncated = len(plain) > DEFAULT_MAX_CHARS
    content = plain[: min(DEFAULT_MAX_CHARS, MAX_CONTENT_CHARS)]

    return {
        "id": _entity_id(source_id, entry.get("path", path)),
        "source_id": source_id,
        "path": entry.get("path", path),
        "title": entry.get("title") or "",
        "lang": entry.get("lang") or "default",
        "url": "",
        "content": content,
        "truncated": truncated,
        **meta,
    }


def mcp_upsert_entity(collection: str, payload: dict, entity_id=None) -> dict:
    raise ValueError(f"Collection '{collection}' is read-only")


def mcp_delete_entity(collection: str, entity_id) -> bool:
    raise ValueError(f"Collection '{collection}' is read-only")


def mcp_validate_entity_code(collection: str, code: str) -> dict:
    raise ValueError(f"Collection '{collection}' does not support code validation")


def mcp_run_entity_dry(collection: str, code: str, context: dict = None) -> dict:
    raise ValueError(f"Collection '{collection}' does not support dry-run code")


def mcp_invoke(operation: str, params: dict = None) -> dict:
    raise ValueError("Docs plugin does not support invoke operations")


def mcp_entity_revision(collection: str, entity_id) -> str:
    plugin = _require_plugin()
    source_id, path = _parse_entity_id(entity_id)
    return revision_from_dict(
        {
            "source_id": source_id,
            "path": path,
            "index_built_at": _built_at_iso(plugin),
        }
    )


def mcp_validate_entity(collection: str, payload: dict, entity_id=None) -> dict:
    raise ValueError(f"Collection '{collection}' is read-only")


def mcp_descriptors() -> Tuple[list, list, list]:
    return build_plugin_mcp_descriptors(PLUGIN_NAME, mcp_capabilities())
