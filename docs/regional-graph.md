# Regional VPC Graph

The `show_regional_vpc_graph` tool generates a self-contained interactive HTML visualisation, returned as an [MCP-UI](https://mcpui.dev) embedded resource.

## How it works

```
MCP Host (e.g. Claude Desktop)
   │
   │  1. Calls show_regional_vpc_graph
   ▼
IBM Cloud VPC MCP Server
   │  2. Fetches VPC list from every region concurrently via IBM VPC API
   │  3. Builds interactive SVG map HTML via vpc_ui.py
   │  4. Returns EmbeddedResource(mimeType="text/html", …)
   ▼
MCP Host renders the HTML inline
```

## Map features

| Feature | Detail |
|---------|--------|
| **Node colour** | Americas = blue · Europe = purple · Asia Pacific = green |
| **Node size** | Scales with VPC count (min 8 px, max 28 px radius) |
| **VPC count badge** | Shown inside each active region node |
| **Glow ring** | Appears on regions that have at least one VPC |
| **Side panel** | Click any region node to see region ID, geography, VPC count, and VPC names |
| **Legend** | Circle-size legend + geography colour key always visible |

## Supported regions

| Region ID | Location | Geography |
|-----------|----------|-----------|
| `us-south` | Dallas | Americas |
| `us-east` | Washington DC | Americas |
| `ca-tor` | Toronto | Americas |
| `ca-mon` | Montreal | Americas |
| `br-sao` | São Paulo | Americas |
| `eu-de` | Frankfurt | Europe |
| `eu-gb` | London | Europe |
| `eu-es` | Madrid | Europe |
| `eu-fr2` | Paris | Europe |
| `jp-tok` | Tokyo | Asia Pacific |
| `jp-osa` | Osaka | Asia Pacific |
| `au-syd` | Sydney | Asia Pacific |
| `in-che` | Chennai | Asia Pacific |

## MCP resource URI

For hosts that support the MCP Apps standard, the graph is also accessible as a named resource:

```
uri: ui://ibm-vpc/regional-graph
mimeType: text/html
```

Call `resources/read` with that URI to retrieve freshly-generated HTML without calling the tool directly.

## Key files

| File | Purpose |
|------|---------|
| `vpc_ui.py` | HTML generator, Mercator projection, `create_regional_graph_resource()` |
| `utils.py` | `VPCManager.get_regional_vpc_counts()` — fetches per-region VPC data |
| `vpc_mcp_server.py` | MCP server wiring: `list_tools`, `list_resources`, `read_resource`, and `call_tool` dispatch |
| `tools/` | Tool definitions and handlers grouped by domain; each tool is registered with `@register(Tool(...))` |
