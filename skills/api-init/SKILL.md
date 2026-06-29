---
name: openapi-inspector:api-init
description: >
  Initialize openapi-inspector for a project by appending usage instructions to CLAUDE.md.
  Use when the user sets up a new project that has an API spec, or when they run /api-init.
  Idempotent — safe to run multiple times.
version: 1.0.0
---

# openapi-inspector:api-init

Add openapi-inspector instructions to the project's CLAUDE.md so future sessions know the API spec is available.

## Steps

1. Run the init script:
```bash
python3 ~/.claude/skills/openapi-inspector/scripts/api_init.py
```

2. Tell the user:
   - The block has been added to `CLAUDE.md`
   - Drop `api.json` (their OpenAPI export) in the project root
   - Future Claude sessions will automatically know to use the skill

## If CLAUDE.md doesn't exist

The script creates it. No action needed.

## If block already exists

The script prints "already present" and exits. Tell the user it's already configured.

## Custom path

If the project's CLAUDE.md is not in cwd:
```bash
python3 ~/.claude/skills/openapi-inspector/scripts/api_init.py --path /path/to/CLAUDE.md
```
