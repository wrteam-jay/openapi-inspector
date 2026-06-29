# openapi-inspector

A [Claude Code](https://claude.ai/code) plugin that lets you filter, inspect, and diff OpenAPI 3.x specs **without loading the full JSON into context**.

Drop `api.json` in your project root. Claude reads only the endpoints you ask about.

## Install

```bash
/install gh:wrteam-jay/openapi-inspector
```

Or manually copy the folder to `~/.claude/skills/openapi-inspector/`.

## Setup

1. Export your API spec from your tool (Postman, Swagger, etc.) as OpenAPI 3.x JSON
2. Drop it in your project root as `api.json` (or `api-1.json` / `openapi.json`)
3. Run `/api-init` once to add a reminder to your project's `CLAUDE.md`

That's it. Claude will auto-detect the file and use the skill when you mention API endpoints.

## Usage

Just talk naturally:

```
"Show me the reset password API"
"What endpoints are in the Listings group?"
"What changed between these two API versions?"
"Show all POST endpoints with their operationIds"
"What does /auth/password path do?"
```

Or invoke directly with `/api`.

## Script flags

The underlying script can be called directly too:

```
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py [options]

Filtering:
  -f, --file PATH           OpenAPI JSON (auto-detected: api.json / api-1.json / openapi.json)
  -t, --tags TAG[,TAG]      Filter by tag(s). Case-insensitive. Comma-separated or repeat.
  -m, --method METHOD       HTTP method (GET, POST, …). Repeatable.
  -p, --path SUBSTR         Substring match on URL path.
  -s, --search TEXT         Keyword search across path/summary/description/operationId.
  -o, --operation-id SUBSTR Substring match on operationId.

Output:
  --include-schemas         Append referenced schema definitions (fully resolved).
  --schema-depth N          Truncate schema nesting beyond N levels.
  --no-tag-desc             Suppress tag descriptions.
  --show-common-params      Show params that appear on almost every endpoint.
  --format text|json|compact Output format (default: text).

Discovery:
  --list-tags               List all tags with endpoint counts.
  --list-operations         List all endpoints in compact form.
  --show-operation-ids      Add operationId column to --list-operations output.

Diff:
  --diff OLD NEW            Diff two spec files — shows added/removed/changed endpoints
                            and schema field-level changes.
```

## What it handles

- OpenAPI 3.0.x and 3.1.x JSON
- `$ref` resolution — schemas and component responses inlined automatically
- `anyOf` / `oneOf` / `allOf`
- Nullable types (`["string", "null"]`)
- Enum, const, format annotations
- Shared component responses (`#/components/responses/*`)
- Circular reference detection
- Auth indicators per endpoint (based on `security` field)
- Common param suppression (e.g. `Accept-Language` on every endpoint)

## Project init

Run once per project to add usage instructions to your `CLAUDE.md`:

```bash
python3 ~/.claude/skills/openapi-inspector/scripts/api_init.py
```

Idempotent — safe to run multiple times.

## Requirements

- Python 3.10+ (uses `str | None` union syntax)
- No external dependencies

## License

MIT
