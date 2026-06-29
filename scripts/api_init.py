#!/usr/bin/env python3
"""
api-init — Append openapi-inspector instructions to CLAUDE.md in the current project.
Idempotent: won't add the block twice.

Usage:
  python3 api_init.py              # writes to ./CLAUDE.md (creates if missing)
  python3 api_init.py --path /some/project/CLAUDE.md
"""

import sys
import argparse
from pathlib import Path

MARKER = "<!-- openapi-inspector -->"

BLOCK = f"""\
{MARKER}
## OpenAPI Inspector

This project has an OpenAPI spec. Drop the latest export as `api.json` in the project root.

Use the `openapi-inspector:api` skill to query it — never read the raw JSON.

Quick commands (run from project root):
```bash
# What API groups exist?
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py --list-tags

# All endpoints overview
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py --list-operations

# Inspect a specific group
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py -t <TagName> --include-schemas

# Something changed — diff two versions
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py --diff api-old.json api.json

# Keyword search
python3 ~/.claude/skills/openapi-inspector/scripts/parse_api.py -s "reset password" --include-schemas
```

When the user mentions an API, endpoint, or group name — invoke `openapi-inspector:api` skill first.
<!-- /openapi-inspector -->
"""


def main():
    parser = argparse.ArgumentParser(description="Add openapi-inspector instructions to CLAUDE.md")
    parser.add_argument("--path", default="CLAUDE.md", help="Path to CLAUDE.md (default: ./CLAUDE.md)")
    args = parser.parse_args()

    claude_md = Path(args.path)

    existing = claude_md.read_text() if claude_md.exists() else ""

    if MARKER in existing:
        print(f"openapi-inspector block already present in {claude_md}. Nothing to do.")
        return

    separator = "\n\n" if existing and not existing.endswith("\n\n") else ("\n" if existing else "")
    updated = existing + separator + BLOCK

    claude_md.write_text(updated)
    print(f"✓ Added openapi-inspector instructions to {claude_md}")
    print(f"  Drop your api.json in {claude_md.parent} and you're ready.")


if __name__ == "__main__":
    main()
