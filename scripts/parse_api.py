#!/usr/bin/env python3
"""
OpenAPI 3.x filter/parser — outputs clean human-readable summaries for LLM consumption.

Usage examples:
  python3 parse_api.py                                      # auto-detect api.json in cwd
  python3 parse_api.py -f api-1.json -t Authentication
  python3 parse_api.py -t "Account,Authentication"
  python3 parse_api.py -t Authentication -s "reset password" --include-schemas
  python3 parse_api.py -p "/auth/password"
  python3 parse_api.py -m POST -t Authentication
  python3 parse_api.py --operation-id "passwordReset"
  python3 parse_api.py --list-tags
  python3 parse_api.py --list-operations
  python3 parse_api.py --diff old.json new.json
"""

import json
import sys
import argparse
from pathlib import Path


# ── Auto-detect spec file ──────────────────────────────────────────────────────

CANDIDATE_FILENAMES = ["api.json", "api-1.json", "openapi.json", "openapi.yaml", "swagger.json"]

def find_spec_file(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
        if p.exists():
            return p
        # try relative to script dir
        p2 = Path(__file__).parent.parent / explicit
        if p2.exists():
            return p2
        print(f"ERROR: File not found: {explicit}", file=sys.stderr)
        sys.exit(1)
    for name in CANDIDATE_FILENAMES:
        p = Path(name)
        if p.exists():
            return p
    print(
        f"ERROR: No spec file found. Tried: {', '.join(CANDIDATE_FILENAMES)}\n"
        "Drop api.json in the current directory or pass -f <path>.",
        file=sys.stderr,
    )
    sys.exit(1)


def load_api(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


# ── Schema resolution ──────────────────────────────────────────────────────────

def resolve_ref(ref: str, components: dict) -> dict:
    if not ref.startswith("#/"):
        return {"$ref": ref}
    parts = ref.lstrip("#/").split("/")
    node = components
    for part in parts[1:]:
        if not isinstance(node, dict):
            return {}
        node = node.get(part, {})
    return node


def inline_refs(schema: dict, components: dict, visited: set | None = None, depth: int = 0, max_depth: int = 999) -> dict:
    if visited is None:
        visited = set()
    if not isinstance(schema, dict):
        return schema
    if depth >= max_depth:
        return {"description": "…(truncated)"}

    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in visited:
            return {"$ref": ref, "description": "(circular)"}
        visited = visited | {ref}
        resolved = resolve_ref(ref, components)
        return inline_refs(resolved, components, visited, depth, max_depth)

    return {k: _inline_value(v, components, visited, depth + 1, max_depth) for k, v in schema.items()}


def _inline_value(value, components, visited, depth, max_depth):
    if isinstance(value, dict):
        return inline_refs(value, components, visited, depth, max_depth)
    if isinstance(value, list):
        return [_inline_value(i, components, visited, depth, max_depth) for i in value]
    return value


def collect_ref_names(obj, found: set | None = None) -> set:
    if found is None:
        found = set()
    if isinstance(obj, dict):
        if "$ref" in obj:
            ref = obj["$ref"]
            if ref.startswith("#/components/schemas/"):
                found.add(ref.split("/")[-1])
        for v in obj.values():
            collect_ref_names(v, found)
    elif isinstance(obj, list):
        for item in obj:
            collect_ref_names(item, found)
    return found


# ── Common param detection ─────────────────────────────────────────────────────

def find_common_param_names(api: dict, threshold: float = 0.8) -> set[str]:
    """Return param names that appear in >= threshold fraction of operations."""
    from collections import Counter
    param_counts: Counter = Counter()
    total_ops = 0
    for path_item in api.get("paths", {}).values():
        for method, op in path_item.items():
            if not isinstance(op, dict) or method.lower() in ("parameters", "servers", "summary", "description"):
                continue
            total_ops += 1
            for p in op.get("parameters", []):
                if isinstance(p, dict) and "name" in p:
                    param_counts[p["name"]] += 1
    if total_ops == 0:
        return set()
    return {name for name, count in param_counts.items() if count / total_ops >= threshold}


# ── Auth detection ─────────────────────────────────────────────────────────────

def is_authenticated(operation: dict, global_security: list | None) -> bool | None:
    """
    Returns True (needs auth), False (public), None (unknown).
    Operation-level security: [] means explicitly public.
    """
    op_security = operation.get("security")
    if op_security is not None:
        return len(op_security) > 0
    if global_security is not None:
        return len(global_security) > 0
    return None


# ── Formatting helpers ─────────────────────────────────────────────────────────

def fmt_schema(schema: dict, components: dict, indent: int = 0, max_depth: int = 999) -> str:
    inlined = inline_refs(schema, components, max_depth=max_depth)
    return _fmt_node(inlined, indent)


def _fmt_node(node, indent: int) -> str:
    pad = "  " * indent
    if not isinstance(node, dict):
        return str(node)

    if node.get("description") == "…(truncated)":
        return "…"

    typ = node.get("type")
    desc = node.get("description", "")
    enum = node.get("enum")
    const = node.get("const")
    fmt = node.get("format", "")
    ref_hint = node.get("$ref", "")

    if ref_hint:
        return f"{ref_hint} (circular)"

    suffix_parts = []
    if fmt:
        suffix_parts.append(fmt)
    if desc:
        suffix_parts.append(desc)
    if const is not None:
        suffix_parts.append(f'const="{const}"')
    if enum:
        suffix_parts.append(f"enum={enum}")
    suffix = " — " + " | ".join(suffix_parts) if suffix_parts else ""

    if typ == "object" or "properties" in node:
        props = node.get("properties", {})
        required = set(node.get("required", []))
        lines = [f"object{suffix}"]
        for name, prop in props.items():
            req_marker = "*" if name in required else "?"
            lines.append(f"{pad}  {req_marker} {name}: {_fmt_node(prop, indent + 1)}")
        add_props = node.get("additionalProperties")
        if add_props and add_props is not True:
            lines.append(f"{pad}  [key]: {_fmt_node(add_props, indent + 1)}")
        return "\n".join(lines)

    if typ == "array" or "items" in node:
        items = node.get("items", {})
        return f"array of {_fmt_node(items, indent)}{suffix}"

    if isinstance(typ, list):
        nullable = "null" in typ
        base = [t for t in typ if t != "null"]
        base_str = "|".join(base)
        return f"{'?' if nullable else ''}{base_str}{suffix}"

    if "oneOf" in node:
        variants = " | ".join(_fmt_node(s, indent) for s in node["oneOf"])
        return f"oneOf({variants}){suffix}"
    if "anyOf" in node:
        variants = " | ".join(_fmt_node(s, indent) for s in node["anyOf"])
        return f"anyOf({variants}){suffix}"
    if "allOf" in node:
        return f"allOf[{len(node['allOf'])} schemas]{suffix}"

    return f"{typ or 'any'}{suffix}"


def fmt_params(params: list, components: dict, skip_names: set | None = None) -> str:
    if not params:
        return ""
    skip_names = skip_names or set()
    lines = ["Parameters:"]
    skipped = []
    for p in params:
        if "$ref" in p:
            p = resolve_ref(p["$ref"], components)
        name = p.get("name", "?")
        if name in skip_names:
            skipped.append(name)
            continue
        location = p.get("in", "?")
        required = "*" if p.get("required") else "?"
        schema = p.get("schema", {})
        desc = p.get("description", "")
        example = p.get("example", "")
        typ = schema.get("type", "any")
        parts = [typ]
        if desc:
            parts.append(desc)
        if example != "":
            parts.append(f'e.g. "{example}"')
        lines.append(f"  [{location}] {required}{name}: {' — '.join(parts)}")
    if skipped:
        lines.append(f"  (common params hidden: {', '.join(skipped)} — use --show-common-params to show)")
    if len(lines) == 1:
        return ""
    return "\n".join(lines)


def fmt_request_body(rb: dict, components: dict, max_depth: int = 999) -> str:
    if not rb:
        return ""
    required = rb.get("required", False)
    content = rb.get("content", {})
    lines = [f"Request body ({'required' if required else 'optional'}):"]
    for media_type, media in content.items():
        schema = media.get("schema", {})
        lines.append(f"  [{media_type}]")
        lines.append("  " + fmt_schema(schema, components, indent=1, max_depth=max_depth).replace("\n", "\n  "))
    return "\n".join(lines)


def fmt_responses(responses: dict, components: dict, max_depth: int = 999) -> str:
    if not responses:
        return ""
    lines = ["Responses:"]
    for status, resp in responses.items():
        if "$ref" in resp:
            resp = resolve_ref(resp["$ref"], components)
        desc = resp.get("description", "")
        content = resp.get("content", {})
        lines.append(f"  {status}: {desc}")
        for media_type, media in content.items():
            schema = media.get("schema", {})
            rendered = fmt_schema(schema, components, indent=2, max_depth=max_depth)
            lines.append(f"    [{media_type}] {rendered}")
    return "\n".join(lines)


# ── Core filter ────────────────────────────────────────────────────────────────

def filter_operations(api: dict, args) -> list[dict]:
    components = api.get("components", {})
    paths = api.get("paths", {})

    tag_filters = set()
    if getattr(args, "tags", None):
        for t in args.tags:
            for tag in t.split(","):
                tag_filters.add(tag.strip().lower())

    method_filters = set()
    if getattr(args, "method", None):
        for m in args.method:
            method_filters.add(m.strip().upper())

    results = []

    for path, path_item in paths.items():
        if getattr(args, "path", None) and args.path.lower() not in path.lower():
            continue

        for method, operation in path_item.items():
            if method.lower() in ("parameters", "servers", "summary", "description"):
                continue
            if not isinstance(operation, dict):
                continue

            op_tags = [t.lower() for t in operation.get("tags", [])]
            op_id = operation.get("operationId", "")
            summary = operation.get("summary", "")
            description = operation.get("description", "")

            if method_filters and method.upper() not in method_filters:
                continue
            if tag_filters and not any(tf in op_tags for tf in tag_filters):
                continue
            if getattr(args, "operation_id", None) and args.operation_id.lower() not in op_id.lower():
                continue
            if getattr(args, "search", None):
                haystack = f"{path} {summary} {description} {op_id}".lower()
                if args.search.lower() not in haystack:
                    continue

            results.append({
                "path": path,
                "method": method.upper(),
                "operation": operation,
                "tags": operation.get("tags", []),
            })

    return results


# ── Diff engine ────────────────────────────────────────────────────────────────

def diff_apis(old: dict, new: dict) -> str:
    def op_map(api):
        ops = {}
        for path, item in api.get("paths", {}).items():
            for method, op in item.items():
                if not isinstance(op, dict) or method.lower() in ("parameters", "servers", "summary", "description"):
                    continue
                ops[(method.upper(), path)] = op
        return ops

    old_ops = op_map(old)
    new_ops = op_map(new)

    old_keys = set(old_ops)
    new_keys = set(new_ops)

    added = new_keys - old_keys
    removed = old_keys - new_keys
    common = old_keys & new_keys

    old_schemas = old.get("components", {}).get("schemas", {})
    new_schemas = new.get("components", {}).get("schemas", {})

    lines = []
    old_info = old.get("info", {})
    new_info = new.get("info", {})
    lines.append(f"# API Diff")
    lines.append(f"  Old: {old_info.get('title','?')} v{old_info.get('version','?')}")
    lines.append(f"  New: {new_info.get('title','?')} v{new_info.get('version','?')}")
    lines.append("")

    if added:
        lines.append(f"{'─' * 60}")
        lines.append(f"## ✚ Added ({len(added)} endpoint(s))")
        lines.append("")
        for method, path in sorted(added):
            op = new_ops[(method, path)]
            summary = op.get("summary", "")
            op_id = op.get("operationId", "")
            tags = ",".join(op.get("tags", []))
            lines.append(f"  + {method} {path}")
            if summary:
                lines.append(f"    {summary}")
            if op_id:
                lines.append(f"    operationId: {op_id}")
            if tags:
                lines.append(f"    tags: {tags}")
            lines.append("")

    if removed:
        lines.append(f"{'─' * 60}")
        lines.append(f"## ✖ Removed ({len(removed)} endpoint(s))")
        lines.append("")
        for method, path in sorted(removed):
            op = old_ops[(method, path)]
            summary = op.get("summary", "")
            lines.append(f"  - {method} {path}  {summary}")
        lines.append("")

    # Changed endpoints
    changed = []
    for key in sorted(common):
        diffs = diff_operation(old_ops[key], new_ops[key], old_schemas, new_schemas)
        if diffs:
            changed.append((key, diffs))

    if changed:
        lines.append(f"{'─' * 60}")
        lines.append(f"## ~ Changed ({len(changed)} endpoint(s))")
        lines.append("")
        for (method, path), diffs in changed:
            old_summary = old_ops[(method, path)].get("summary", "")
            lines.append(f"  ~ {method} {path}  {old_summary}")
            for d in diffs:
                lines.append(f"    {d}")
            lines.append("")

    # Schema-only changes (schemas used by unchanged endpoints)
    schema_changes = diff_schemas(old_schemas, new_schemas)
    touched_by_ops = set()
    for key in (added | removed | {k for k, _ in changed}):
        if key in new_ops:
            touched_by_ops |= collect_ref_names(new_ops[key])
        if key in old_ops:
            touched_by_ops |= collect_ref_names(old_ops[key])
    standalone_schema_changes = {k: v for k, v in schema_changes.items() if k not in touched_by_ops}

    if standalone_schema_changes:
        lines.append(f"{'─' * 60}")
        lines.append(f"## ~ Schema-only changes ({len(standalone_schema_changes)} schema(s))")
        lines.append("")
        for name, diffs in standalone_schema_changes.items():
            lines.append(f"  ~ {name}")
            for d in diffs:
                lines.append(f"    {d}")
            lines.append("")

    if not added and not removed and not changed and not standalone_schema_changes:
        lines.append("No differences found.")

    total = len(added) + len(removed) + len(changed)
    lines.append(f"{'─' * 60}")
    lines.append(f"Summary: +{len(added)} added  -{len(removed)} removed  ~{len(changed)} changed  ({total} total endpoint changes)")

    return "\n".join(lines)


def diff_operation(old_op: dict, new_op: dict, old_schemas: dict, new_schemas: dict) -> list[str]:
    diffs = []

    for field in ("summary", "description", "operationId", "deprecated"):
        ov, nv = old_op.get(field), new_op.get(field)
        if ov != nv:
            diffs.append(f"  {field}: {repr(ov)} → {repr(nv)}")

    # request body schema changes — always compare resolved schemas, not raw $ref strings
    old_rb = old_op.get("requestBody", {})
    new_rb = new_op.get("requestBody", {})
    old_req = old_rb.get("required") if old_rb else None
    new_req = new_rb.get("required") if new_rb else None
    if old_req != new_req:
        diffs.append(f"  requestBody.required: {old_req} → {new_req}")
    old_schema = _extract_body_schema(old_rb, old_schemas)
    new_schema = _extract_body_schema(new_rb, new_schemas)
    if old_schema != new_schema:
        field_diffs = diff_schema_fields(old_schema, new_schema, "requestBody")
        diffs.extend(field_diffs)

    # response changes
    old_resps = old_op.get("responses", {})
    new_resps = new_op.get("responses", {})
    for status in sorted(set(old_resps) | set(new_resps)):
        if status not in old_resps:
            diffs.append(f"  response {status}: added")
        elif status not in new_resps:
            diffs.append(f"  response {status}: removed")
        elif old_resps[status] != new_resps[status]:
            diffs.append(f"  response {status}: changed")

    # parameter changes
    old_params = {p.get("name"): p for p in old_op.get("parameters", []) if isinstance(p, dict) and "name" in p}
    new_params = {p.get("name"): p for p in new_op.get("parameters", []) if isinstance(p, dict) and "name" in p}
    for name in sorted(set(old_params) | set(new_params)):
        if name not in old_params:
            diffs.append(f"  param added: {name}")
        elif name not in new_params:
            diffs.append(f"  param removed: {name}")
        elif old_params[name] != new_params[name]:
            diffs.append(f"  param changed: {name}")

    return diffs


def _extract_body_schema(rb: dict, schemas: dict) -> dict:
    if not rb:
        return {}
    for media in rb.get("content", {}).values():
        schema = media.get("schema", {})
        if "$ref" in schema:
            name = schema["$ref"].split("/")[-1]
            return schemas.get(name, {})
        return schema
    return {}


def diff_schema_fields(old_schema: dict, new_schema: dict, prefix: str) -> list[str]:
    diffs = []
    old_props = old_schema.get("properties", {})
    new_props = new_schema.get("properties", {})
    old_req = set(old_schema.get("required", []))
    new_req = set(new_schema.get("required", []))

    for field in sorted(set(old_props) | set(new_props)):
        if field not in old_props:
            req = " (required)" if field in new_req else ""
            diffs.append(f"  {prefix}.{field}: added{req}")
        elif field not in new_props:
            diffs.append(f"  {prefix}.{field}: removed")
        else:
            if old_props[field] != new_props[field]:
                diffs.append(f"  {prefix}.{field}: changed")
            elif (field in old_req) != (field in new_req):
                req_change = "now required" if field in new_req else "now optional"
                diffs.append(f"  {prefix}.{field}: {req_change}")

    return diffs


def diff_schemas(old_schemas: dict, new_schemas: dict) -> dict[str, list[str]]:
    result = {}
    all_names = set(old_schemas) | set(new_schemas)
    for name in sorted(all_names):
        if name not in old_schemas:
            result[name] = ["added"]
        elif name not in new_schemas:
            result[name] = ["removed"]
        elif old_schemas[name] != new_schemas[name]:
            diffs = diff_schema_fields(old_schemas[name], new_schemas[name], name)
            if diffs:
                result[name] = diffs
    return result


# ── Output formatters ──────────────────────────────────────────────────────────

def render_text(matches: list, api: dict, args) -> str:
    components = api.get("components", {})
    info = api.get("info", {})
    servers = api.get("servers", [])
    base_url = servers[0].get("url", "") if servers else ""
    include_schemas = getattr(args, "include_schemas", False)
    no_tag_desc = getattr(args, "no_tag_desc", False)
    max_depth = getattr(args, "schema_depth", 999) or 999
    global_security = api.get("security")

    common_params: set[str] = set()
    if not getattr(args, "show_common_params", False):
        common_params = find_common_param_names(api)

    sections = []
    sections.append(f"# {info.get('title', 'API')}  v{info.get('version', '?')}")
    sections.append(f"Base URL: {base_url}")
    sections.append(f"Matched {len(matches)} endpoint(s)\n")

    by_tag: dict[str, list] = {}
    for m in matches:
        tag = m["tags"][0] if m["tags"] else "Untagged"
        by_tag.setdefault(tag, []).append(m)

    all_schema_names: set[str] = set()
    tag_desc_map = {t["name"]: t.get("description", "") for t in api.get("tags", [])}

    for tag, ops in by_tag.items():
        sections.append(f"{'═' * 60}")
        sections.append(f"## {tag}")
        if not no_tag_desc:
            tag_desc = tag_desc_map.get(tag, "")
            if tag_desc:
                sections.append("")
                sections.append(tag_desc)
        sections.append("")

        for m in ops:
            op = m["operation"]
            path = m["path"]
            method = m["method"]
            summary = op.get("summary", "")
            description = op.get("description", "")
            op_id = op.get("operationId", "")
            deprecated = op.get("deprecated", False)

            authed = is_authenticated(op, global_security)
            auth_badge = " 🔒" if authed else (" 🌐 public" if authed is False else "")

            header = f"### {method} {path}{auth_badge}"
            if deprecated:
                header += "  [DEPRECATED]"
            sections.append(header)
            if summary:
                sections.append(f"**{summary}**")
            if op_id:
                sections.append(f"operationId: `{op_id}`")
            if description:
                sections.append(f"\n{description}")

            params = op.get("parameters", [])
            if params:
                rendered = fmt_params(params, components, skip_names=common_params)
                if rendered:
                    sections.append("")
                    sections.append(rendered)

            rb = op.get("requestBody")
            if rb:
                sections.append("")
                sections.append(fmt_request_body(rb, components, max_depth=max_depth))

            responses = op.get("responses", {})
            if responses:
                sections.append("")
                sections.append(fmt_responses(responses, components, max_depth=max_depth))

            if include_schemas:
                all_schema_names |= collect_ref_names(op)

            sections.append("")

    if include_schemas and all_schema_names:
        sections.append(f"{'═' * 60}")
        sections.append("## Referenced Schemas")
        sections.append("")
        all_schemas = components.get("schemas", {})
        for name in sorted(all_schema_names):
            schema = all_schemas.get(name)
            if schema:
                sections.append(f"### {name}")
                sections.append(fmt_schema(schema, components, max_depth=max_depth))
                sections.append("")

    return "\n".join(sections)


def render_json(matches: list, api: dict) -> str:
    components = api.get("components", {})
    all_schemas = components.get("schemas", {})

    filtered_paths: dict = {}
    all_schema_names: set[str] = set()

    for m in matches:
        path = m["path"]
        method = m["method"].lower()
        filtered_paths.setdefault(path, {})[method] = m["operation"]
        all_schema_names |= collect_ref_names(m["operation"])

    def collect_transitive(names):
        seen = set(names)
        queue = list(names)
        while queue:
            n = queue.pop()
            schema = all_schemas.get(n, {})
            refs = collect_ref_names(schema)
            for r in refs:
                if r not in seen:
                    seen.add(r)
                    queue.append(r)
        return seen

    all_schema_names = collect_transitive(all_schema_names)
    filtered_components = {
        "schemas": {k: v for k, v in all_schemas.items() if k in all_schema_names},
    }
    if "responses" in components:
        filtered_components["responses"] = components["responses"]

    out = {
        "openapi": api.get("openapi"),
        "info": api.get("info"),
        "servers": api.get("servers"),
        "tags": [t for t in api.get("tags", []) if t["name"] in {tag for m in matches for tag in m["tags"]}],
        "paths": filtered_paths,
        "components": filtered_components,
    }
    return json.dumps(out, indent=2)


def render_compact(matches: list, show_op_id: bool = False) -> str:
    if show_op_id:
        lines = [f"{'METHOD':<8} {'PATH':<50} {'TAGS':<25} {'OPERATION-ID':<30} SUMMARY"]
        lines.append("-" * 140)
        for m in matches:
            op = m["operation"]
            tags = ",".join(m["tags"])
            summary = op.get("summary", "")[:40]
            op_id = op.get("operationId", "")[:28]
            lines.append(f"{m['method']:<8} {m['path']:<50} {tags:<25} {op_id:<30} {summary}")
    else:
        lines = [f"{'METHOD':<8} {'PATH':<55} {'TAGS':<30} SUMMARY"]
        lines.append("-" * 120)
        for m in matches:
            op = m["operation"]
            tags = ",".join(m["tags"])
            summary = op.get("summary", "")[:50]
            lines.append(f"{m['method']:<8} {m['path']:<55} {tags:<30} {summary}")
    return "\n".join(lines)


# ── CLI ────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Filter and display OpenAPI 3.x endpoints for LLM consumption.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("-f", "--file", default=None,
                        help="Path to OpenAPI JSON file. Auto-detected if omitted (api.json, api-1.json, openapi.json).")
    parser.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"),
                        help="Diff two spec files: --diff old.json new.json")
    parser.add_argument("-t", "--tags", action="append",
                        help="Filter by tag(s). Comma-separated or repeat flag. Case-insensitive.")
    parser.add_argument("-m", "--method", action="append",
                        help="Filter by HTTP method (GET, POST, …). Repeatable.")
    parser.add_argument("-p", "--path", help="Filter by path substring.")
    parser.add_argument("-s", "--search",
                        help="Keyword search in path, summary, description, operationId.")
    parser.add_argument("-o", "--operation-id",
                        help="Filter by operationId substring.")
    parser.add_argument("--include-schemas", action="store_true",
                        help="Append referenced schema definitions at the end.")
    parser.add_argument("--schema-depth", type=int, default=None, metavar="N",
                        help="Max schema nesting depth (default: unlimited).")
    parser.add_argument("--no-tag-desc", action="store_true",
                        help="Suppress tag descriptions (useful when you know the flow).")
    parser.add_argument("--show-common-params", action="store_true",
                        help="Show params that appear on nearly every endpoint (hidden by default).")
    parser.add_argument("--format", choices=["text", "json", "compact"], default="text",
                        help="Output format (default: text).")
    parser.add_argument("--list-tags", action="store_true",
                        help="List all available tags with endpoint counts and exit.")
    parser.add_argument("--list-operations", action="store_true",
                        help="List all operations in compact form and exit.")
    parser.add_argument("--show-operation-ids", action="store_true",
                        help="Include operationId column in --list-operations output.")

    args = parser.parse_args()

    # ── Diff mode ──
    if args.diff:
        old_path = find_spec_file(args.diff[0])
        new_path = find_spec_file(args.diff[1])
        old_api = load_api(old_path)
        new_api = load_api(new_path)
        print(diff_apis(old_api, new_api))
        return

    spec_path = find_spec_file(args.file)
    api = load_api(spec_path)

    # ── list-tags ──
    if args.list_tags:
        all_tags_in_paths: dict[str, int] = {}
        for path_item in api.get("paths", {}).values():
            for method, op in path_item.items():
                if not isinstance(op, dict):
                    continue
                for tag in op.get("tags", []):
                    all_tags_in_paths[tag] = all_tags_in_paths.get(tag, 0) + 1

        tags = api.get("tags", [])
        print(f"Available tags ({len(tags)}):")
        for t in tags:
            name = t["name"]
            count = all_tags_in_paths.get(name, 0)
            desc_first_line = t.get("description", "").split("\n")[0][:70]
            suffix = f"  — {desc_first_line}" if desc_first_line else ""
            print(f"  • {name} ({count} endpoint{'s' if count != 1 else ''}){suffix}")
        return

    # ── list-operations ──
    if args.list_operations:
        class NoFilter:
            tags = None; method = None; path = None; search = None; operation_id = None
        matches = filter_operations(api, NoFilter())
        print(render_compact(matches, show_op_id=args.show_operation_ids))
        return

    matches = filter_operations(api, args)

    if not matches:
        print("No endpoints matched the given filters.", file=sys.stderr)
        sys.exit(1)

    if args.format == "json":
        print(render_json(matches, api))
    elif args.format == "compact":
        print(render_compact(matches, show_op_id=args.show_operation_ids))
    else:
        print(render_text(matches, api, args))


if __name__ == "__main__":
    main()
