---
name: openapi-inspector:api
description: >
  Filter and inspect API endpoints from an OpenAPI 3.x spec (api.json / api-1.json)
  without loading the full JSON into context. Use when the user references a specific
  API group, endpoint, says something changed in the API spec, or wants to diff
  two API versions. Examples: "look at the reset password API", "what changed in
  Account group", "show me all POST endpoints", "diff old and new API".
version: 1.1.0
---

# openapi-inspector:api

Parse and filter OpenAPI 3.x spec files. Never read raw JSON — always use the script.

## Script

```
~/.claude/skills/openapi-inspector/scripts/parse_api.py
```

The API spec (`api.json`, `api-1.json`, `openapi.json`) is **auto-detected from cwd**. No `-f` needed for standard filenames.

## Invocation

```bash
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py [options]
```

## All flags

| Flag | Short | Purpose |
|------|-------|---------|
| `--file PATH` | `-f` | Path to OpenAPI JSON (auto-detected if omitted) |
| `--diff OLD NEW` | | Diff two spec files — show added/removed/changed endpoints |
| `--tags TAG[,TAG]` | `-t` | Filter by tag(s). Comma-separated or repeat. Case-insensitive. |
| `--method METHOD` | `-m` | HTTP method: GET POST PATCH PUT DELETE. Repeatable. |
| `--path SUBSTR` | `-p` | Substring match on URL path. |
| `--search TEXT` | `-s` | Keyword search in path + summary + description + operationId. |
| `--operation-id SUBSTR` | `-o` | Substring match on operationId. |
| `--include-schemas` | | Append all referenced schema definitions. |
| `--schema-depth N` | | Truncate schema nesting beyond N levels (default: unlimited). |
| `--no-tag-desc` | | Suppress tag descriptions (useful when you know the flow). |
| `--show-common-params` | | Show params that appear on almost every endpoint (hidden by default). |
| `--format` | | `text` (default) · `compact` · `json` |
| `--list-tags` | | List all tags with endpoint counts and exit. |
| `--list-operations` | | List all endpoints in compact form and exit. |
| `--show-operation-ids` | | Add operationId column to `--list-operations`. |

## Decision guide

| User intent | Command |
|-------------|---------|
| "What groups/tags exist?" | `--list-tags` |
| "Quick overview of all endpoints" | `--list-operations` |
| "Show operationIds" | `--list-operations --show-operation-ids` |
| "Reset password API changed" | `-t Authentication -s "reset password" --include-schemas` |
| "What changed between versions?" | `--diff old.json new.json` |
| "Show me Account group" | `-t Account --include-schemas` |
| "Account + Auth combined" | `-t "Account,Authentication"` |
| "All POST endpoints" | `-m POST` |
| "What does /auth/password do?" | `-p "/auth/password" --include-schemas` |
| "Listings with schemas, skip flow diagrams" | `-t Listings --include-schemas --no-tag-desc` |
| "Schema output too deep" | `--schema-depth 3` |
| Need filtered JSON | `--format json` |

## Workflow

1. **Find spec** — auto-detects `api.json` / `api-1.json` / `openapi.json` in cwd. If missing, ask user to drop one in.
2. **Discover tags if needed**: `--list-tags`
3. **Apply filters** to get only relevant endpoints
4. **Add `--include-schemas`** when field shapes matter
5. **For version changes**: `--diff old.json new.json`

## Examples

```bash
# Auto-detect, list tags with counts
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py --list-tags

# Something changed in reset password — skip the flow diagrams
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py \
  -t Authentication -s "reset password" --include-schemas --no-tag-desc

# Diff two API versions
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py \
  --diff api-v1.json api-v2.json

# All POST endpoints with operationIds
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py \
  -m POST --format compact --show-operation-ids

# Full Listings group, schemas, depth-limited to avoid walls of text
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py \
  -t Listings --include-schemas --schema-depth 3

# Filtered JSON for programmatic use
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py \
  -t "Provider Requests" --format json
```

## Diff output format

```
## ✚ Added (N)    — new endpoints in NEW file
## ✖ Removed (N)  — endpoints removed from OLD file
## ~ Changed (N)  — summary/description/param/body/response/schema-field changes
## ~ Schema-only  — schema field changes not tied to a changed endpoint

Summary: +N added  -N removed  ~N changed
```

## Notes

- Tags case-insensitive: `-t account` = `-t Account`
- Multi-tag: `-t "Account,Authentication"` or `-t Account -t Authentication`
- `text` format best for reading; `compact` for quick scan; `json` for piping
- `--include-schemas` expands all `$ref` schemas — component responses auto-resolved inline
- Common params (e.g. `Accept-Language` on every endpoint) hidden by default; use `--show-common-params`
