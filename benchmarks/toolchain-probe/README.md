# Toolchain Probe

在 Windows 11 上静态测量 18 个 MCP 目标与 3 个 CLI。BETA2 新增六个源码审计，保留 BETA1 的五个原始结果；BETA4 补齐四个 TypeScript/JavaScript MCP 服务器；BETA5 补上 DeepSeek Harness CLI、Tavily MCP 与 Time MCP；BETA6 增加 Notion MCP、Supabase MCP 与 Stripe MCP 代理；BETA7 增加 4 个 AI UI 与审美目标（impeccable 技能包、shadcn MCP、Framelink Figma MCP、21st.dev Magic MCP 代理），累计 25 条运行。

The probe reads Git-tracked source and manifests. It never starts an audited program, installs its dependencies, sends an MCP request, or opens agent settings. The measurements describe source listings. Live MCP payloads depend on the SDK, client and server configuration.

## Reproduce all 25 runs

Use Git and Python 3.10 or later. The published run used Windows 11 Pro x64 build 26300, PowerShell 7.6.9, Python 3.12.10, and tiktoken 0.12.0 with `cl100k_base`. Network access is needed to fetch the pinned sources and tokenizer vocabulary. Check that every output reports `tiktoken cl100k_base`. If the tokenizer is unavailable, the probe labels its per-segment fallback `heuristic round(chars / 4)`.

Run from the directory containing `probe_toolchain.py`. All downloads and generated reports go into a fresh temporary directory. Inspect the reports at the end of the `try` block before cleanup. The Playwright wrapper and implementation pins are separate. The wrapper's lockfile matches the published `playwright-core` version and integrity, and the npm metadata identifies its source commit. [Wrapper lockfile](https://github.com/microsoft/playwright-mcp/blob/1c3292069e5e04b6f206734eaa64464c6fc10cea/package-lock.json) · [Npm metadata](https://registry.npmjs.org/playwright-core/1.66.0-alpha-2026-11-18)

```powershell
$probe = (Resolve-Path -LiteralPath '.\probe_toolchain.py').Path
$auditTempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path
$scratch = Join-Path $auditTempRoot ('fossradar-bench-beta2-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch -ErrorAction Stop | Out-Null
$previous = @{}
foreach ($key in @('TMP', 'TEMP', 'PYTHONPATH', 'TIKTOKEN_CACHE_DIR')) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
Push-Location -LiteralPath $scratch
try {
    $env:TMP = $scratch
    $env:TEMP = $scratch
    $env:PYTHONPATH = Join-Path $scratch 'audit-deps'
    $env:TIKTOKEN_CACHE_DIR = Join-Path $scratch 'token-cache'

    $repositories = @(
        @('context7', 'upstash/context7', '1a77754d9e40ecf82849bd55bd5917dc2116cf1c'),
        @('servers', 'modelcontextprotocol/servers', 'e849e7cd19678b358ec1cd0465a74e122b6443c1'),
        @('claude-code-router', 'musistudio/claude-code-router', '6b6ca0cbc47398fb95d55cf01cc5734d45da1130'),
        @('playwright', 'microsoft/playwright-mcp', '1c3292069e5e04b6f206734eaa64464c6fc10cea'),
        @('playwright-core', 'microsoft/playwright', '8124fc39233c4c349b9dbebd4abc4103738eae81'),
        @('github', 'github/github-mcp-server', '0f01201313c2858dd127010aa04262747054463c'),
        @('serena', 'oraios/serena', 'ea2578fd3a9e4c6e4ecd6ecabca5b303a5621950'),
        @('repomix', 'yamadashy/repomix', '597d8773d6e8dd21203df1da02b9f17b957a4dd9')
    )
    foreach ($entry in $repositories) {
        $directory, $repository, $commit = $entry
        git init --quiet $directory
        if ($LASTEXITCODE) { throw "Cannot initialize $directory" }
        git -C $directory fetch --quiet --depth 1 "https://github.com/$repository.git" $commit
        if ($LASTEXITCODE) { throw "Cannot fetch $commit" }
        git -C $directory config core.longpaths true
        if ($LASTEXITCODE) { throw "Cannot enable long paths for $directory" }
        git -C $directory -c core.autocrlf=false -c core.hooksPath=NUL checkout --quiet --detach FETCH_HEAD
        if ($LASTEXITCODE -or (git -C $directory rev-parse HEAD) -cne $commit) {
            throw "Cannot check out $commit"
        }
    }

    python -B -m pip --disable-pip-version-check --no-cache-dir install --target audit-deps tiktoken==0.12.0
    if ($LASTEXITCODE) { throw 'Cannot install tokenizer into the temporary directory' }

    $targets = @(
        @('context7-mcp', 'context7', 'mcp', 'packages/mcp'),
        @('mcp-filesystem', 'servers', 'mcp', 'src/filesystem'),
        @('mcp-memory', 'servers', 'mcp', 'src/memory'),
        @('mcp-sequential-thinking', 'servers', 'mcp', 'src/sequentialthinking'),
        @('claude-code-router', 'claude-code-router', 'cli', 'packages/cli'),
        @('playwright-mcp', 'playwright-core', 'mcp', 'packages/playwright-core/src/tools/backend'),
        @('github-mcp-server', 'github', 'mcp', 'pkg/github'),
        @('serena-mcp', 'serena', 'mcp', 'src/serena/tools'),
        @('mcp-fetch', 'servers', 'mcp', 'src/fetch'),
        @('mcp-git', 'servers', 'mcp', 'src/git'),
        @('repomix', 'repomix', 'mcp', 'src/mcp')
    )
    foreach ($target in $targets) {
        $id, $checkout, $mode, $subpath = $target
        python -B -X utf8 $probe --repo-dir $checkout --mode $mode --subpath $subpath --tool-id $id --json-out "$id.json" --csv-out "$id.csv"
        if ($LASTEXITCODE) { throw "Probe failed for $id" }
        $report = Get-Content -Raw -LiteralPath "$id.json" | ConvertFrom-Json
        if ($report.tokenizer -ne 'tiktoken cl100k_base') { throw "Tokenizer unavailable for $id" }
        $report.metrics
    }
} finally {
    Pop-Location
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
    $resolved = (Resolve-Path -LiteralPath $scratch).Path
    if ((Split-Path -Parent $resolved) -eq $auditTempRoot -and
        (Split-Path -Leaf $resolved) -match '^fossradar-bench-beta2-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force -ErrorAction Stop
    }
}
```

The probe writes per-target reports. The aggregated [BETA2 JSON](results_beta2_2026-12-07.json) and [BETA2 CSV](results_beta2_2026-12-07.csv) combine the five preserved BETA1 runs and six new runs with manual source checks. The original [BETA1 JSON](results_2026-12-07.json) and [BETA1 CSV](results_2026-12-07.csv) remain available. For Playwright, the per-target manifest and pin are those of the implementation checkout. The aggregate records the wrapper package version and pin alongside the implementation pin and manifest.

### BETA4: four TypeScript/JavaScript MCP servers

The BETA4 runs clone each repository at its default branch head, record the 40-character commit, and measure the whole checkout because tool declarations live outside the published entry point. [BETA4 JSON](results_beta4_2026-12-07.json) and [BETA4 CSV](results_beta4_2026-12-07.csv) cover all 15 runs.

```powershell
$probe = (Resolve-Path -LiteralPath '.\probe_toolchain.py').Path
$scratch = Join-Path (Resolve-Path -LiteralPath $env:TEMP).Path ('fossradar-bench-beta4-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch -ErrorAction Stop | Out-Null
Push-Location -LiteralPath $scratch
try {
    python -B -m pip --disable-pip-version-check --no-cache-dir install --target audit-deps tiktoken==0.12.0
    $env:PYTHONPATH = Join-Path $scratch 'audit-deps'
    $env:TIKTOKEN_CACHE_DIR = Join-Path $scratch 'token-cache'
    $targets = @(
        @('chrome-devtools-mcp', 'https://github.com/ChromeDevTools/chrome-devtools-mcp.git', 'e202373c83df72fb10c512f3db0e989e6c117268'),
        @('firecrawl-mcp', 'https://github.com/firecrawl/firecrawl-mcp-server.git', '76386ab64a7f3100b513eab31a2957d5e4022c36'),
        @('exa-mcp', 'https://github.com/exa-labs/exa-mcp-server.git', '54b04a646d08d8b4d9ec7a480ff5333621ff9958'),
        @('dbhub-mcp', 'https://github.com/bytebase/dbhub.git', 'a05f1db788cbfca48ec18199af497819079d6277')
    )
    foreach ($target in $targets) {
        $id, $repository, $commit = $target
        git clone --quiet --depth 1 $repository $id
        if ($LASTEXITCODE) { throw "Cannot clone $id" }
        if ((git -C $id rev-parse HEAD) -cne $commit) { throw "Unexpected head for $id" }
        python -B -X utf8 $probe --repo-dir $id --mode mcp --tool-id $id --json-out "$id.json"
        if ($LASTEXITCODE) { throw "Probe failed for $id" }
    }
} finally {
    Pop-Location
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
```

Two measurement caveats apply. Chrome DevTools MCP and Exa register some tools behind runtime flags, so their declared counts include entries a given session may not expose. DBHub composes descriptions per data source at runtime, so its listing counts names and input schemas only and is a lower bound.

### BETA5: DeepSeek Harness CLI, Tavily MCP, Time MCP

The same clone-and-probe flow covers the BETA5 targets. DeepSeek Harness runs in `cli` mode, Tavily in `mcp` mode over the whole checkout, and Time uses `--subpath src/time` inside the servers checkout. All three pinned commits are recorded in the table below. [BETA5 JSON](results_beta5_2026-12-07.json) and [BETA5 CSV](results_beta5_2026-12-07.csv) cover all 18 runs.

- `deepseek-harness` → `da0d9842537f4ce472691d53ad9467eaa5a0b0a8` (`--mode cli`)
- `tavily-mcp` → `a65282ee41f1101f8a2b1a3d7548e151326c7106` (`--mode mcp`)
- `mcp-time` → `e849e7cd19678b358ec1cd0465a74e122b6443c1` (`--mode mcp --subpath src/time`)

### BETA6: Notion MCP, Supabase MCP, Stripe MCP

[BETA6 JSON](results_beta6_2026-12-07.json) and [BETA6 CSV](results_beta6_2026-12-07.csv) cover all 21 runs.

- `notion-mcp` → `cf16e5c20bfbfb98ecec1227f210ef0ae3abebe5` (`--mode mcp`; tools derive from the tracked OpenAPI document)
- `supabase-mcp` → `627ee4968208b9ee8c4f3b23292b09e2c463d036` (`--mode mcp --subpath packages/mcp-server-supabase`)
- `stripe-mcp` → `a3196df9925589ec7dd96c90692d13ea1c453cae` (`--mode cli --subpath tools/modelcontextprotocol`, tag `ai-packages-final`)

Stripe is deliberately different. The repository's main branch no longer contains a local MCP implementation, and the proxy it keeps declares no tools. This run therefore audits the tagged final source in `cli` mode and reports null token metrics instead of inventing a listing.

### BETA7: impeccable, shadcn MCP, Figma MCP, Magic MCP

[BETA7 JSON](results_beta7_2026-12-07.json) and [BETA7 CSV](results_beta7_2026-12-07.csv) cover all 25 runs. Shallow-clone each repository into a fresh `fossradar-bench-beta7-*` temporary directory, then:

- `impeccable` → `d94baf8aebc4a470f0e81cddcb0795d7bf4b76a8` (`--mode skill --subpath .claude/skills`, the single canonical skill root)
- `shadcn-mcp` → `e4734c7c1a09272e5fad0713cee2b35979eedad4` (`--mode mcp --subpath packages/shadcn/src/mcp`)
- `figma-context-mcp` → `c083d65c7e002923e7cb98f4e3bdafb105e90f6d` (`--mode mcp`)
- `magic-mcp` → `6b5299e8a83ceffa73d4fc4e148905bb3eeeeb55` (`--mode cli --subpath src`)

Impeccable ships mirrored skill copies for `.claude`, `.cursor`, `.codex`, `.gemini`, plugin folders and more. The repository tracks 27 `SKILL.md` files, 23 of them non-test mirrors of the one `impeccable` skill and 4 living in `tests/oracle` fixtures. The audit passes `--subpath .claude/skills` and therefore counts each unique skill exactly once (1 skill), never multiplying by the mirrored host folders.

Two minimal selector additions were made to `probe_toolchain.py` for BETA7, both backward compatible with the earlier runs: object-literal `const` initializers that contain a Zod chain (such as Figma's `const parameters = { fileKey: z.string()… }`) are now recorded so referenced schema declarations resolve; and tool objects declared as a plain `const <Name>Tool = { … }` with a `parametersSchema` field are recognized, which is how Framelink Figma MCP declares its two tools.

Magic is the second deliberate null-metrics run. Since 0.2.0 the package is a pure stdio-to-HTTP proxy to `https://21st.dev/api/mcp` with zero local tool declarations — the legacy Magic tool names remain callable only through the remote endpoint. Like Stripe in BETA6, it is audited in `cli` mode and recorded as `cli_config_audit` with null token metrics rather than inventing a listing.

## Measurement rules

- **Listing size.** For each tool, count the characters and tokens of `name + "\n" + description + "\n" + input_definition`, then sum the per-tool results. `max_item_chars` retains BETA1 semantics and records the longest input definition for MCP. It uses the longest description for skills. SDK serialization, protocol wrappers, output schemas, and handler bodies are outside the metric.
- **TypeScript and JavaScript.** Recognize `registerTool`, `tool`, inline `ListToolsRequestSchema` arrays and object declarations in `defineTool`, `definePageTool`, `defineTabTool` and `declareTool`. A tools array declared as `const tools: Tool[] = [...]` inside the list handler is read the same way. A factory may return its object directly, from a parenthesized arrow, or from an arrow block with a single `return`, and a trailing comma is tolerated. Count normalized schema lexemes and referenced unambiguous Zod declarations, including `inputSchema` property shorthand. A name resolves from a string literal, a uniquely defined `const`, a `parameter || "fallback"` default, or a `const` bound to that same fallback. Objects declared as typed `RegisteredTool`/`Tool` constants, passed to `addTool({...})`, or keyed by a string constant in a static table count as declarations. A table assigned to a `*ToolDefs` constant counts one tool per `<name>: { description, parameters }` entry. Registrations whose name is only a member expression such as `registerTool(tool.name, ...)` mirror a declaration counted elsewhere and are skipped. Since BETA7, object-literal `const` initializers containing a Zod chain resolve as referenced schema declarations, and tool objects declared as a plain `const <Name>Tool = { … }` carrying `inputSchema`, `parameters` or `parametersSchema` count as declarations (Framelink Figma MCP uses the latter form). Playwright's module export arrays and `browserTools` registry were checked directly. The audit excludes its 11 skill-only definitions and measures the input definitions before the runtime selector rewrite.
- **OpenAPI-derived servers.** When a scope declares no code-level tools and tracks an OpenAPI or Swagger JSON document, the probe reads that document instead: one row per operation, using `operationId`, summary and description, and a compact serialization of `parameters` and `requestBody`. This is the source the converter consumes, not the converted runtime schema.
- **Go.** Read static `mcp.NewTool` and `NewToolWithRawSchema` calls, their description and parameter options, and named `mcp.Tool` composites passed to toolset registration helpers. Recognize statically named factory calls through literal arguments, grouped string constants and the pinned comment visibility target composites. Prefer the fallback string in translation calls. Count input expressions and statically resolvable bindings and structs, including typed input parameters in supported factories. Helper calls, conditionals, post-construction schema mutations, and SDK inference can change the emitted schema. The pinned GitHub `AllTools` registry has 152 entries and 151 unique names because two toolsets share `get_label`. Deprecated selection aliases and hosted-only tools are outside the inventory.
- **Python.** Parse the AST without importing the project. Read literal `types.Tool` declarations within `list_tools` and `@server.tool` declarations. Resolve literal module constants and enum member values for names and descriptions. The pinned Fetch and Git servers use decorators, so their input definitions are normalized source signatures, with SDK-generated schemas outside the measurement. For Serena, follow subclasses of `Tool` within the scoped sources and count concrete classes declaring `apply`, including indirect bases. Use Serena's class-to-snake-case rule or a literal name override, the cleaned `apply` docstring and its signature excluding `self` or `cls`. Serena's runtime can extract or override descriptions, apply context and mode rules, and generate or rewrite schemas.
- **Skills and CLI.** BETA1 retains its frontmatter, body, hook-event and CLI source logic. Skill listings count `name + "\n" + description` and compare descriptions with the 1,536-character cap. CLI mode reports manifest, dependency, config and port declarations. The probe leaves unmeasured metrics null.
- **Network and ports.** Source references and declared ports describe configuration. The audit collected upstream sources, package metadata and tokenizer data. It used no audited service credentials, launched no browsers or servers, and opened no listeners.

## Results

| Target | Version | Declared tools | Listing chars / cl100k_base tokens | Input-definition chars / tokens | Longest input definition |
|---|---|---:|---:|---:|---:|
| Context7 MCP | 4.9.6 | 8 | 16,952 / 4,327 | 8,813 / 2,503 | 2,198 |
| MCP Filesystem | 2.4.2 | 16 | 11,483 / 2,651 | 5,723 / 1,515 | 916 |
| MCP Memory | 2.2.3 | 9 | 7,036 / 1,624 | 4,471 / 1,119 | 951 |
| MCP Sequential Thinking | 2.2.1 | 1 | 2,435 / 606 | 1,406 / 404 | 1,406 |
| Claude Code Router | 3.1.6 | — | — | — | — |
| Playwright MCP | 0.0.86 | 72 | 28,801 / 7,138 | 22,485 / 5,884 | 1,315 |
| GitHub MCP Server | vcs-0f01201313c2858dd127010aa04262747054463c | 151 | 175,726 / 45,135 | 150,888 / 40,164 | 6,730 |
| Serena MCP | 2.1.1.dev0 | 53 | 42,094 / 9,200 | 4,012 / 1,067 | 280 |
| MCP Fetch | 2026.12.5 | 1 | 1,131 / 252 | 817 / 190 | 817 |
| MCP Git | 2026.12.5 | 14 | 4,076 / 921 | 2,695 / 622 | 507 |
| Repomix | 1.19.0 | 8 | 12,717 / 2,938 | 9,495 / 2,301 | 2,980 |
| Chrome DevTools MCP | 1.15.0 | 58 | 41,316 / 10,050 | 30,032 / 7,739 | 2,676 |
| Firecrawl MCP | 3.42.0 | 34 | 61,348 / 15,877 | 37,206 / 10,672 | 4,664 |
| Exa MCP Server | 3.5.1 | 11 | 11,705 / 2,727 | 8,462 / 2,074 | 4,351 |
| DBHub MCP | 2.1.0 | 4 | 1,436 / 377 | 1,380 / 365 | 867 |
| DeepSeek Harness | 0.2.3-alpha.4 | — | — | — | — |
| Tavily MCP | 0.2.23 | 6 | 14,991 / 3,666 | 12,865 / 3,196 | 4,420 |
| Time MCP | 2026.12.5 | 3 | 1,500 / 386 | 1,295 / 340 | 577 |
| Notion MCP | 2.6.1 | 24 | 18,862 / 4,114 | 17,007 / 3,715 | 3,324 |
| Supabase MCP | 0.21.0 | 43 | 24,443 / 6,019 | 14,235 / 3,883 | 3,734 |
| Stripe MCP | 0.3.4 | — | — | — | — |
| Impeccable (skill pack) | 4.13.1 | 1 | 199 / 49 | 188 (description) | 188 |
| shadcn/ui MCP | 4.24.1 | 7 | 133,412 / 32,435 | 132,134 / 32,183 | 44,010 |
| Framelink Figma MCP | 0.13.2 | 2 | 3,753 / 1,019 | 3,619 / 992 | 2,635 |
| Magic MCP | 0.2.3 | — | — | — | — |

Context7's eight declarations include six experimental tools. The anonymous stdio base subset measures 5,184 characters and 1,167 tokens. MCP Filesystem read-only mode retains 10 of 16 registrations. Claude Code Router declares five direct CLI runtime dependencies and port defaults 3456 and 3458.

- **Playwright MCP** has 25 default core tools (15,059 source characters and 3,645 tokens). Other capabilities include six vision and one PDF tool. It defaults to stdio, without a port. `--port` enables HTTP `/mcp` and legacy `/sse`. The wrapper and implementation are Apache-2.0. [Browser registry](https://github.com/microsoft/playwright/blob/8124fc39233c4c349b9dbebd4abc4103738eae81/packages/playwright-core/src/tools/backend/tools.ts)
- **GitHub MCP Server** declares Go 1.27.4 and module `github.com/github/github-mcp-server/v2`. The pin has no release tag, so the reported version follows the upstream `vcs-<sha>` convention. Source metadata marks `context`, `copilot`, `issues`, `pull_requests`, `repos` and `users` as default. `--toolsets` selects groups, and `--read-only` also applies to explicitly selected tools. Calls depend on the GitHub API, with visibility and permissions affected by features, host and credential scopes. The server is MIT-licensed. [Toolset metadata and inventory](https://github.com/github/github-mcp-server/blob/0f01201313c2858dd127010aa04262747054463c/pkg/github/tools.go)
- **Serena MCP** declares 24 optional classes among 53. Read-only projects filter editing tools. Context, mode and language backend further shape availability. The default LSP backend uses local language-server processes. The configurable dashboard is enabled in stock settings and searches for a free port starting at 24282 on `127.0.0.1`. The application and combined package are GPL-3.0-or-later, and SolidLSP separately is MIT. [Registry](https://github.com/oraios/serena/blob/ea2578fd3a9e4c6e4ecd6ecabca5b303a5621950/src/serena/tools/tools_base.py) · [License terms](https://github.com/oraios/serena/blob/ea2578fd3a9e4c6e4ecd6ecabca5b303a5621950/LICENSE)
- **MCP Fetch** declares `fetch`. It needs network access and checks robots.txt by default for the original request and redirects. The CLI exposes `--ignore-robots-txt`. The package license is MIT. [Fetch registration](https://github.com/modelcontextprotocol/servers/blob/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/fetch/src/mcp_server_fetch/server.py)
- **MCP Git** declares `git_status`, `git_diff_unstaged`, `git_diff_staged`, `git_diff`, `git_commit`, `git_add`, `git_reset`, `git_log`, `git_create_branch`, `git_checkout`, `git_merge`, `git_show`, `git_branch` and `git_remote`. `--repository` constrains calls to the configured repository tree, and omitting it allows repositories accessible to the process. The package license is MIT. [Tracked listing snapshot](https://github.com/modelcontextprotocol/servers/blob/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/git/tests/snapshots/list_tools.json)
- **Repomix** registers six tools by default and five with `--sandbox`, with three shared. It supports local packing and optional remote GitHub packing. Local and remote packing enable Secretlint and exclude files flagged by the scan. Repomix is MIT-licensed. [Registration paths](https://github.com/yamadashy/repomix/blob/597d8773d6e8dd21203df1da02b9f17b957a4dd9/src/mcp/mcpServer.ts)
- **Chrome DevTools MCP** declares 58 tool factories across `src/tools`, 44 of them page tools. Category flags and parsed arguments filter the registry before registration, so a session exposes a subset. The longest input definition is `mock_network` at 2,676 characters. The server hands browser content to MCP clients, usage statistics default to on, and performance insights can send trace links to Google's CrUX API; `--no-usage-statistics` and `--no-performance-crux` disable them. Only Chrome and Chrome for Testing are supported, and the GitHub repository is a read-only mirror of Chromium's `for_agents` tree. The package is Apache-2.0. [Tool registry](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/e202373c83df72fb10c512f3db0e989e6c117268/src/tools/tools.ts)
- **Firecrawl MCP** declares 34 tools in its full profile, feedback tools included. Local keyless startup and the hosted keyless endpoint expose three tools; crawl, map, agent and research tools need an API key and credits. The Streamable HTTP local mode answers only loopback hosts and same-origin requests so a visited page cannot spend the server's key. The longest input definition is `firecrawl_agent` at 4,664 characters. The package is MIT-licensed. [Tool declarations and registry](https://github.com/firecrawl/firecrawl-mcp-server/blob/76386ab64a7f3100b513eab31a2957d5e4022c36/src/server.ts)
- **Exa MCP Server** has 11 static registration sites. `TOOL_REGISTRY` carries 12 identifiers with enabled flags, and the fetch helper serves both `web_fetch_exa` and `crawling_exa`, so a runtime list can reach 12 names. Anonymous calls to `https://mcp.exa.ai/mcp` are rate-limited; OAuth or an API key raises the limit and unlocks Exa Agent. The longest input definition is `agent_run` at 4,351 characters. The package is MIT-licensed. [Registration order and gates](https://github.com/exa-labs/exa-mcp-server/blob/54b04a646d08d8b4d9ec7a480ff5333621ff9958/src/mcp-handler.ts)
- **DBHub MCP** declares four built-in tools: `execute_sql`, `search_objects`, `explain_sql` and `health_check`. Only the first two register by default. Descriptions are composed per data source and configuration at runtime, so this listing counts names and input schemas only and is a lower bound. The longest input definition is `search_objects` at 867 characters. Read-only mode is a guardrail, not a permission boundary, so a least-privilege database account is still required. The package is MIT-licensed. [Built-in handler table](https://github.com/bytebase/dbhub/blob/a05f1db788cbfca48ec18199af497819079d6277/src/tools/index.ts)
- **DeepSeek Harness** is a CLI runtime, so every token metric stays null. The root manifest is `@deepseek-ai/dsh-root` 0.2.3-alpha.4 under MIT with zero direct dependencies, because the workspace keeps them in sub-packages. `engines` requires Node.js `^24.22.3 || >=26.13.1`. The default web port 3080 is declared in `packages/experimental/webworker-runtime/src/worker-host.ts`. Every `hooks.json` in the checkout belongs to an example plugin or a session snapshot, so a default install registers no hook, and the source declares no fixed config path. [Root manifest](https://github.com/deepseek-ai/deepseek-harness/blob/da0d9842537f4ce472691d53ad9467eaa5a0b0a8/package.json)
- **Tavily MCP** declares six tools — search, extract, crawl, map, research and feedback — at a 4,420-character longest input definition (`tavily_feedback`). Requests go to `api.tavily.com` and need `TAVILY_API_KEY`; without a key the server starts keyless, keeps only search and extract under rate limits, and answers the other tools with an explanatory notice. A second in-repo list is console-only output and is not counted. The package is MIT-licensed. [Tool array and handlers](https://github.com/tavily-ai/tavily-mcp/blob/a65282ee41f1101f8a2b1a3d7548e151326c7106/src/index.ts)
- **Time MCP** declares `get_current_time`, `convert_time` and `get_time_ago`, with a 577-character longest input definition for `get_time_ago`. Timezone data comes from local `tzdata`/`tzlocal`, so the server needs no network. The package is `mcp-server-time` 2026.12.5 under MIT, requiring `mcp>=2.3,<3` and Python 3.10 or later. [Python registration](https://github.com/modelcontextprotocol/servers/blob/e849e7cd19678b358ec1cd0465a74e122b6443c1/src/time/src/mcp_server_time/server.py)
- **Notion MCP** builds its tools from the tracked OpenAPI document `scripts/notion-openapi.json`, so this audit measures the spec instead of code. It counts 24 operations and reads name, summary/description, and a compact JSON of parameters and request body per operation: 18,862 characters / 4,114 tokens with a 3,324-character maximum. Runtime names join a group name with the operation name before truncation, and the converter derives the input schema, so a live `tools/list` can differ slightly from this spec-source figure. The package is MIT-licensed. [Tracked OpenAPI document](https://github.com/makenotion/notion-mcp-server/blob/cf16e5c20bfbfb98ecec1227f210ef0ae3abebe5/scripts/notion-openapi.json)
- **Supabase MCP** declares tools as static `<name>: { description, parameters }` records across several `*ToolDefs` tables and binds implementations later: 43 definitions at 24,443 characters / 6,019 tokens with a 3,734-character maximum input definition. Enabled features, project scope, read-only mode, and entries marked `hidden` or `viewOnly` filter the live list, so 43 is the declared ceiling. The package is Apache-2.0. [Tool definition tables](https://github.com/supabase-community/supabase-mcp/tree/627ee4968208b9ee8c4f3b23292b09e2c463d036/packages/mcp-server-supabase/src/tools)
- **Stripe MCP** has no local tool declarations to measure. The main branch keeps only remote configuration for `https://mcp.stripe.com` plus skills, and its tagged final source `tools/modelcontextprotocol` is a stdio-to-HTTP proxy (`@stripe/mcp` 0.3.4, MIT, two direct dependencies) that forwards every request to the hosted server. The six token metrics stay null and the run is recorded as `cli_config_audit`; the hooks found elsewhere in this repository belong to example plugins and skills. [Pinned proxy entry](https://github.com/stripe/agent-toolkit/blob/a3196df9925589ec7dd96c90692d13ea1c453cae/tools/modelcontextprotocol/src/index.ts)
- **Impeccable (skill pack)** is measured at the single canonical skill root `.claude/skills`, so the one unique skill counts once although the repository mirrors it into 23 non-test host/plugin folders (27 tracked `SKILL.md` files including 4 `tests/oracle` fixtures). The listing is 199 characters / 49 tokens, the body is 2,769 tokens, and the longest description is 188 characters, none over the 1,536 cap. The root manifest is the npm package `impeccable` 4.13.1 under Apache-2.0 with 0 direct dependencies. [Pinned skill](https://github.com/pbakaus/impeccable/blob/d94baf8aebc4a470f0e81cddcb0795d7bf4b76a8/.claude/skills/impeccable/SKILL.md)
- **shadcn/ui MCP** declares 7 registry tools in `packages/shadcn/src/mcp` at a 133,412-character / 32,435-token listing. The three registry-query tools (search, list, examples) carry input definitions near 44k characters because the methodology counts referenced shared Zod declarations, such as registry entry enumerations. The longest input definition is `get_item_examples_from_registries` at 44,010 characters. Registry data is fetched over the network with no API key. The package is `shadcn` 4.24.1 under MIT with 32 direct dependencies. [MCP entry](https://github.com/shadcn-ui/ui/blob/e4734c7c1a09272e5fad0713cee2b35979eedad4/packages/shadcn/src/mcp/index.ts)
- **Framelink Figma MCP** declares two tools, `get_figma_data` and `download_figma_images`, at a 3,753-character / 1,019-token listing with a 2,635-character maximum input definition (`download_figma_images`). Its description is composed at runtime by `getDescription()` around the image directory, so the static description text is not counted. Requests go to `api.figma.com` and need `FIGMA_API_KEY`. The package is `figma-developer-mcp` 0.13.2 under MIT with 16 direct dependencies. [Tool registration](https://github.com/GLips/Figma-Context-MCP/blob/c083d65c7e002923e7cb98f4e3bdafb105e90f6d/src/mcp/index.ts)
- **Magic MCP** has no local tool declarations to measure. Since 0.2.0 it is a pure stdio-to-HTTP proxy (`@21st-dev/magic` 0.2.3, ISC, 0 direct dependencies) forwarding to `https://21st.dev/api/mcp`; the legacy names (`21st_magic_component_builder`, `21st_magic_component_inspiration`, `21st_magic_component_refiner`, `logo_search`) stay callable only through the remote. The six token metrics stay null and the run is recorded as `cli_config_audit`, matching the Stripe precedent. The API key is parsed from argv/env and no config file, hook or listener is declared. [Pinned proxy entry](https://github.com/21st-dev/magic-mcp/blob/6b5299e8a83ceffa73d4fc4e148905bb3eeeeb55/src/index.ts)

The probe script is MIT-licensed.
