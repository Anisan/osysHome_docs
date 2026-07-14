# MCP — Docs

Плагин индексирует markdown-документацию проекта и плагинов. Доступ только для чтения через коллекцию `documents`.

## Plugin notes

- Источники: `core` (корневой `docs/`), каждый активный плагин (`plugins/<Name>/docs/`), root README/GetStarted.
- **entity_id** = `{source_id}/{path}`, например `core/README.md`, `Scheduler/docs/mcp.ru.md`.
- **Поиск:** `list_entities` с `query`.
- **Обзор категории:** `list_entities` с `source_id` (без `query`).
- **Чтение страницы:** `get_entity` с `entity_id`.
- Контент возвращается как plain text (markdown очищен), усечение до 12000 символов.
- `locale` (`en` / `ru`) влияет на выбор языковых вариантов.
- Индекс строится асинхронно; статус — в `capabilities` → `index_status`.

## Collections

| ID | binding_mode | writable | Описание |
|----|--------------|----------|----------|
| `documents` | `none` | no | Страницы документации (read-only) |

### Фильтры list_entities

| Параметр | Описание |
|----------|----------|
| `query` | Полнотекстовый поиск (Whoosh + fallback) |
| `source_id` | Фильтр по источнику / обзор категории |
| `locale` | Подсказка языка: `en` или `ru` |
| `limit` | 1–100, по умолчанию 10 |

Требуется `query` **или** `source_id`.

## Примеры

### Поиск по документации

```json
{
  "plugin": "Docs",
  "action": "list_entities",
  "args": {
    "collection": "documents",
    "query": "cron task",
    "locale": "ru",
    "limit": 5
  }
}
```

### Обзор документации плагина

```json
{
  "plugin": "Docs",
  "action": "list_entities",
  "args": {
    "collection": "documents",
    "source_id": "Scheduler",
    "locale": "ru",
    "limit": 20
  }
}
```

### Чтение одной страницы

```json
{
  "plugin": "Docs",
  "action": "get_entity",
  "args": {
    "collection": "documents",
    "entity_id": "Scheduler/docs/mcp.ru.md"
  }
}
```

### Статус индекса

```json
{
  "plugin": "Docs",
  "action": "capabilities",
  "args": {}
}
```

Ответ содержит `index_status`: `{ "index_ready": true, "index_built_at": "..." }`.

## Права доступа MCP

Требуется:
- `allow_read_plugins` в настройках MCPServer
- `Docs` в whitelist `plugins_allowed`
