# Changelog

## 1.1.0

- `--diff OLD NEW` — diff two OpenAPI spec files (added/removed/changed endpoints + schema field diffs)
- `--no-tag-desc` — suppress tag descriptions
- Auto-detect spec file (`api.json`, `api-1.json`, `openapi.json`) — `-f` no longer required
- `--no-common-params` behavior — params appearing on 80%+ of endpoints hidden by default; use `--show-common-params` to show
- `--schema-depth N` — truncate deeply nested schemas
- Auth indicator per endpoint header (🔒 / public) based on security field
- `--list-tags` now shows endpoint count per tag
- `--list-operations --show-operation-ids` adds operationId column

## 1.0.0

- Initial release
- Filter by tag, method, path, search, operationId
- `--include-schemas` for schema appendix
- `--list-tags`, `--list-operations`
- `text`, `compact`, `json` output formats
- `$ref` inlining, component response resolution, circular reference detection
