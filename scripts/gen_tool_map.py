#!/usr/bin/env python3
"""Generate tool_map.html: a D3 visualization of the MCP tools and their CRUD operations.

Reads the live tool registry, so re-run after adding or changing tools:

    python scripts/gen_tool_map.py
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["VPC_MCP_ALLOW_WRITE"] = "1"

import tools  # noqa: E402,F401  (registers all tools)
from tools import registry  # noqa: E402

# verb prefix -> CRUD operation. attach/detach create/remove an association.
VERB_OP = {
    "create": "create", "attach": "create",
    "list": "list",
    "get": "get", "find": "get", "show": "get",
    "analyze": "analyze",
    "update": "update", "expand": "update", "start": "update", "stop": "update", "reboot": "update",
    "delete": "delete", "detach": "delete",
}

# Tools whose resource cannot be derived from the name alone.
RESOURCE_OVERRIDE = {
    "get_vpc_resources_summary": "vpc",
    "show_regional_vpc_graph": "vpc",
    "analyze_unused_resources": "vpc",
    "analyze_ssh_security_groups": "security_group",
    "analyze_security_groups_by_protocol": "security_group",
    "analyze_flow_log_collectors": "flow_log_collector",
    "analyze_storage_usage": "volume",
    "analyze_snapshot_usage": "snapshot",
    "analyze_orphaned_snapshots": "snapshot",
    "analyze_backup_policies": "backup_policy",
    "analyze_backup_coverage": "backup_policy",
    "get_backup_policy_summary": "backup_policy",
    "get_vpn_server_client_configuration": "vpn_server",
    "get_share_source": "share",
    "create_volume_from_snapshot": "volume",
    "update_volume_performance": "volume",
    "expand_volume": "volume",
    "find_routing_table_by_name": "routing_table",
    "attach_tags": "tag",
    "detach_tags": "tag",
}

DOMAIN_OVERRIDE = {"tag": "core"}


def singular(word: str) -> str:
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("ses") or word.endswith("ches"):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def resource_of(name: str, verb: str) -> str:
    if name in RESOURCE_OVERRIDE:
        return RESOURCE_OVERRIDE[name]
    rest = name[len(verb) + 1:]
    parts = rest.split("_")
    parts[-1] = singular(parts[-1])
    return "_".join(parts)


def first_sentence(text: str) -> str:
    text = " ".join((text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def build() -> dict:
    rows = []
    for name, (tool, handler) in registry._TOOLS.items():
        verb = name.split("_")[0]
        rows.append({
            "name": name,
            "module": handler.__module__.split(".")[-1],
            "verb": verb,
            "op": VERB_OP[verb],
            "resource": resource_of(name, verb),
            "write": registry.is_write_tool(tool),
            "destructive": bool(tool.annotations.destructive_hint),
            "desc": first_sentence(tool.description),
        })
    # A resource lives in the domain (module) of its first read tool.
    domain = {}
    for r in rows:
        if not r["module"].startswith("write_") and r["resource"] not in domain:
            domain[r["resource"]] = r["module"]
    for r in rows:
        r["domain"] = DOMAIN_OVERRIDE.get(r["resource"]) or domain.get(r["resource"], r["module"])
    return {"tools": rows}


def main() -> None:
    template = (ROOT / "scripts" / "tool_map.template.html").read_text()
    html = template.replace("__DATA__", json.dumps(build()))
    out = ROOT / "tool_map.html"
    out.write_text(html)
    print(f"wrote {out} ({len(build()['tools'])} tools)")


if __name__ == "__main__":
    main()
