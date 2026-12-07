# FossRadar MCP Server

Zero-dependency (Python 3.10+ standard library only) read-only MCP server over
line-delimited JSON-RPC 2.0 on stdin/stdout. It serves the FOSS Radar AI-coding
toolchain knowledge base assembled from `kb.json` and optional `replaces.json`.

## Tools

| Tool | Input | Returns |
| --- | --- | --- |
| `search_toolchain` | `query?`, `host?`, `role?`, `os?`, `max_startup_tokens?`, `hands_on_only?`, `scenario?` | Compact matching tools, hands-on first, then lowest startup cost |
| `check_stack_conflicts` | `tool_ids` (1-8), `host?`, `context_tokens?` | Listing-budget math, shared hooks, pairwise interactions, overall status, and a pre-filled `workbench_url` |
| `recommend_stack` | `goal?`, `host?`, `max_startup_tokens?`, `context_tokens?` | Deterministic preset ranking (conflict, budget, goal keywords) plus a minimal hands-on fallback stack |
| `compare_token_leaderboard` | `role?`, `host?`, `order?`, `limit?`, `context_tokens?` | Rank measured tools by startup tokens and their share of the 1% listing budget |
| `get_tool_dossier` | `tool_id` | Full tool entry + interactions + presets + benchmark runs |
| `list_replaces` | `target?` | Commercial-to-open-source replacement mappings |


### Scenario presets (`v0.4.0`)

`search_toolchain` accepts an optional `scenario` filter matching the website
and Worker semantics exactly:

| Scenario | Keeps |
| --- | --- |
| `ui_aesthetics` | Design/UI tooling (impeccable, ui-ux-pro-max, shadcn-mcp, figma-context-mcp, magic-mcp, anthropic-skills) plus design-language matches |
| `browser_qa` | playwright-mcp, chrome-devtools-mcp, firecrawl-mcp, mcp-fetch |
| `safety` | Tools whose role is `guardrail` |
| `ultra_light` | Tools with measured `startup_tokens <= 1000` |

Example call:

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{
  "name":"search_toolchain","arguments":{"scenario":"ui_aesthetics","host":"claude-code"}}}
```

## Install

```bash
pip install -e ./mcp_server
fossradar-mcp --local-api-dir public/api
```

The `fossradar-mcp` console script and `python -m mcp_server.fossradar_mcp`
are equivalent. `check_stack_conflicts` returns a `workbench_url` such as
`https://fossradar.com/workbench/?stack=waza,cc-safety-net&host=claude-code&ctx=200000`;
the base comes from `site.base_url` in `kb.json` and falls back to
`https://fossradar.com`.

## Run

From the repository root:

```bash
# Offline: read public/api/kb.json and optional public/api/replaces.json
python -m mcp_server.fossradar_mcp --local-api-dir public/api

# Online: HTTPS API with 300s in-memory cache and 15s timeout
python -m mcp_server.fossradar_mcp
# --api-base defaults to https://fossradar.com/api
```

Only `https://` API bases are accepted, plus `http://127.0.0.1[:port]` and
`http://localhost[:port]` for local development. Userinfo, `file://`, private
or link-local IP literals are rejected. Use absolute paths if the client does
not start the server from the repository root.

## Claude Code

```bash
claude mcp add fossradar -- python -m mcp_server.fossradar_mcp --local-api-dir public/api
```

Or project `.mcp.json`:

```json
{
  "mcpServers": {
    "fossradar": {
      "command": "python",
      "args": ["-m", "mcp_server.fossradar_mcp", "--local-api-dir", "public/api"]
    }
  }
}
```

## Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "fossradar": {
      "command": "python",
      "args": ["-m", "mcp_server.fossradar_mcp", "--local-api-dir", "public/api"]
    }
  }
}
```

## Codex

`~/.codex/config.toml`:

```toml
[mcp_servers.fossradar]
command = "python"
args = ["-m", "mcp_server.fossradar_mcp", "--local-api-dir", "public/api"]
```

Run Codex from the repository root, or replace `public/api` with an absolute
path. `--help` lists the CLI flags; the server writes nothing but JSON-RPC
responses to stdout.