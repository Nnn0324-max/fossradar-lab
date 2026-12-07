# Toolchain Probe

本报告固定三个源码提交，静态测量四套 MCP 工具定义和 Claude Code Router 的 CLI 配置。原始 JSON 给出逐工具计数和来源链接，CSV 汇总五次实测。

The probe reads Git-tracked source and manifests. It does not install or start the tools, start a network service, send MCP requests, or read real agent settings. The JSON and CSV results are source measurements, not live JSON-RPC `tools/list` payloads.

## Reproduce the five runs

Use Git and Python 3.10 or later. The published measurements used Python 3.12.10 and tiktoken 0.12.0 with `cl100k_base`. Fetching the checkouts and the tokenizer vocabulary first requires network access. If the tokenizer is unavailable, the script records `heuristic round(chars / 4)` and uses that deterministic per-segment fallback.

| Checkout | Repository | Pinned Git commit |
|---|---|---|
| `context7` | `upstash/context7` | `1a77754d9e40ecf82849bd55bd5917dc2116cf1c` |
| `servers` | `modelcontextprotocol/servers` | `e849e7cd19678b358ec1cd0465a74e122b6443c1` |
| `claude-code-router` | `musistudio/claude-code-router` | `6b6ca0cbc47398fb95d55cf01cc5734d45da1130` |

Run this in PowerShell from the directory containing `probe_toolchain.py`. It writes checkouts, dependencies, caches, and reports under one new temporary directory.

```powershell
$probe = Join-Path (Get-Location).Path 'probe_toolchain.py'
$scratch = Join-Path $env:TEMP ('fossradar-bench-beta1-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null
Push-Location -LiteralPath $scratch
$env:TMP = $scratch
$env:TEMP = $scratch
$env:PYTHONPATH = Join-Path $scratch 'audit-deps'
$env:TIKTOKEN_CACHE_DIR = Join-Path $scratch 'token-cache'

$repositories = @(
    @('context7', 'upstash/context7', '1a77754d9e40ecf82849bd55bd5917dc2116cf1c'),
    @('servers', 'modelcontextprotocol/servers', 'e849e7cd19678b358ec1cd0465a74e122b6443c1'),
    @('claude-code-router', 'musistudio/claude-code-router', '6b6ca0cbc47398fb95d55cf01cc5734d45da1130')
)
foreach ($entry in $repositories) {
    $directory, $repository, $commit = $entry
    git init --quiet $directory
    if ($LASTEXITCODE) { throw "Cannot initialize $directory" }
    git -C $directory fetch --quiet --depth 1 "https://github.com/$repository.git" $commit
    if ($LASTEXITCODE) { throw "Cannot fetch $commit" }
    git -C $directory -c core.autocrlf=false checkout --quiet --detach FETCH_HEAD
    if ($LASTEXITCODE) { throw "Cannot check out $commit" }
}

python -B -m pip --disable-pip-version-check --no-cache-dir install --target audit-deps tiktoken==0.12.0
if ($LASTEXITCODE) { throw 'Cannot install tokenizer into the temporary directory' }
$targets = @(
    @('context7-mcp', 'context7', 'mcp', 'packages/mcp'),
    @('mcp-filesystem', 'servers', 'mcp', 'src/filesystem'),
    @('mcp-memory', 'servers', 'mcp', 'src/memory'),
    @('mcp-sequential-thinking', 'servers', 'mcp', 'src/sequentialthinking'),
    @('claude-code-router', 'claude-code-router', 'cli', 'packages/cli')
)
foreach ($target in $targets) {
    $id, $checkout, $mode, $subpath = $target
    python -B -X utf8 $probe --repo-dir $checkout --mode $mode --subpath $subpath --tool-id $id --json-out "$id.json" --csv-out "$id.csv"
    if ($LASTEXITCODE) { throw "Probe failed for $id" }
}
Pop-Location
```

Compare the per-target reports to the matching rows in `results_2026-12-07.json` and `results_2026-12-07.csv`. The published aggregate also includes manually cross-checked source facts and pin-specific links. `--subpath` selects a package within a monorepo. `--tool-id` is an optional report tag. Use `--mode skill` on a tracked skill inventory to measure its frontmatter, bodies, and declared hooks. When output paths are omitted, the probe prints JSON to stdout.

## Measurement rules

- **MCP.** Count static tools registered through `server.registerTool`, `server.tool`, inline tool arrays in a `ListToolsRequestSchema` module, or Python MCP tool decorators. Resolve literal names and unambiguous constants. Dynamic registrations can require source review. Tighten `--subpath` when a checkout contains multiple servers. Test, example, documentation, and generated distribution directories are outside the scan.
- **MCP input definitions.** Join TypeScript or JavaScript schema lexemes with a single space, excluding comments. Include unambiguous referenced local Zod declarations once per input definition. A Python decorator uses the statically parsed function signature. The listing total sums the characters and tokens of `name + "\n" + description + "\n" + input_definition` for each tool. Literal descriptions are joined and dynamic template fragments are counted as written. The longest item metric is the maximum input-definition character count. Output schemas, handler implementations, protocol wrappers, and runtime feature resolution are outside this measurement.
- **Skills.** Count `name + "\n" + description` and the Markdown body separately. The parser supports scalar frontmatter and common literal or folded descriptions. Compare each description to 1,536 characters. `hooks.json` and inline Claude plugin hook graphs supply event names. Hook payload tokens remain unmeasured.
- **CLI.** Read the nearest `package.json` or `pyproject.toml` and count direct runtime dependencies. In a monorepo, inspect tracked source across packages for config paths, default-port declarations, and manifest references. The aggregated report distinguishes verified listeners from other port references. Config paths describe what the code would use, and the audit modified none of them.
- **Networks.** Hostname references are source hints. The Context7 API dependency and the optional HTTP listener defaults were checked directly in the pinned source. The probe did not contact any of the audited services or use credentials.

## Results

| Target | Version | Declared tools | Listing chars / cl100k_base tokens | Input-definition chars / tokens | Longest input definition |
|---|---:|---:|---:|---:|---:|
| Context7 MCP | 4.9.6 | 8 | 16,952 / 4,327 | 8,813 / 2,503 | 2,198 |
| MCP Filesystem | 2.4.2 | 16 | 11,483 / 2,651 | 5,723 / 1,515 | 916 |
| MCP Memory | 2.2.3 | 9 | 7,036 / 1,624 | 4,471 / 1,119 | 951 |
| MCP Sequential Thinking | 2.2.1 | 1 | 2,435 / 606 | 1,406 / 404 | 1,406 |
| Claude Code Router | 3.1.6 | — | — | — | — |

Context7’s eight declarations include six experimental tools. Anonymous stdio without experimental features has two base tools, measured at 5,184 characters and 1,167 tokens on the same source basis. MCP Filesystem’s read-only mode retains ten of its 16 registrations. Claude Code Router declares five direct CLI runtime dependencies, with default gateway and management listeners on 3456 and 3458. Its current Windows configuration uses `%APPDATA%/claude-code-router/config.sqlite`.

The probe script is MIT-licensed. The projects under audit carry their own licenses, recorded separately in the results.
