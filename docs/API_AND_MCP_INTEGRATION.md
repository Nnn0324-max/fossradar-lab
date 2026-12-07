# API 与 MCP 集成指南 / API & MCP Integration Guide

面向把 FOSS Radar 接进 Agent、IDE、内部知识库或 CI 的工程师。三条路径，按需要选：

| 你需要 | 用哪条路径 | 是否需要密钥 |
| --- | --- | --- |
| 拉全量知识库、单工具详情、排行榜原始数据 | 静态 JSON API（`/api/*`、`/api/v1/*`） | 不需要 |
| 按场景/角色/宿主在线检索，或对一组工具做预算体检 | 边缘端点 `/api/v1/search`、`/api/v1/check` | 不需要 |
| 让 Claude Code / Codex / Cursor 直接调用知识库工具 | `fossradar-mcp`（stdio） | 不需要 |

> EN: Three integration surfaces: static JSON API, edge search/check endpoints, and the local `fossradar-mcp` stdio server. All read-only, no auth, no API key.

全站 JSON、Markdown 与 HTML 都由 `data/` 单一事实源在构建期派生；仓库星数、最新版本与归档状态由 CI 每日同步。因此**同一个工具在页面、JSON、MCP、徽章里指向同一份测量记录**，不会出现两套数字。

---

## 1. 静态 JSON API

### 1.1 端点目录（唯一权威：manifest）

```bash
curl -s https://fossradar.com/api/v1/manifest.json | python -m json.tool | head -40
```

`manifest.json` 自带 `endpoints` 字段，是所有 URL 的权威来源。实测形状（字段值随构建变化，键名稳定）：

```json
{
  "schema_version": "1.0",
  "api_version": "v1",
  "generated_at": "2026-12-08",
  "site": { "name": "开源好物雷达", "name_en": "OpenSource Radar", "base_url": "https://fossradar.com" },
  "cors": { "allow_origin": "*", "methods": ["GET", "HEAD"] },
  "auth": "none (public read-only static JSON API)",
  "endpoints": {
    "manifest": "https://fossradar.com/api/v1/manifest.json",
    "openapi": "https://fossradar.com/api/openapi.json",
    "kb_bundle": "https://fossradar.com/api/kb.json",
    "tool_detail_template": "https://fossradar.com/api/v1/tools/{tool_id}.json",
    "site_index": "https://fossradar.com/api/index.json",
    "catalog": "https://fossradar.com/api/catalog.json",
    "replaces": "https://fossradar.com/api/replaces.json",
    "changelog": "https://fossradar.com/api/changelog.json",
    "llms_txt": "https://fossradar.com/llms.txt",
    "llms_full_txt": "https://fossradar.com/llms-full.txt",
    "badge_svg_template": "https://fossradar.com/badges/{tool_id}.svg"
  },
  "mcp_server": { "package": "fossradar-mcp", "transport": "stdio", "source_url": "https://github.com/Nnn0324-max/fossradar-lab/tree/main/mcp-server" },
  "counts": { "tools": 34, "hands_on_tools": 33, "interactions": 54, "presets": 11, "benchmark_runs": 25 }
}
```

`counts` 是当前构建的真实计数，脚本里直接读它，不要写死数字。

### 1.2 端点表

| 端点 | 方法 | 内容 | 说明 |
| --- | --- | --- | --- |
| `/api/v1/manifest.json` | GET | 端点目录、CORS 策略、MCP 配置、计数 | 客户端启动时先读它 |
| `/api/openapi.json` | GET | OpenAPI 3.1.0，覆盖全部公开只读 JSON 端点 | 机器可读的字段权威；BETA9 起含 `search`/`check` |
| `/api/kb.json` | GET | 全量知识库：`tools` / `interactions` / `presets` / `benchmark_runs` / `contributors` | 体积最大，建议缓存 |
| `/api/v1/tools/{tool_id}.json` | GET | 单工具详情 + 关联交互 / 预设 / 链接 | `tool_id` 见 manifest 的 `tool_ids` 或 `/api/index.json` |
| `/api/v1/search` | GET | 场景化检索（`q`、`role`、`host`、`scenario`、`max_tokens`） | **边缘端点**，见 §2 |
| `/api/v1/check` | GET | 栈预算体检（`stack`、`host`、`ctx`） | **边缘端点**，见 §2 |
| `/api/index.json` | GET | 站点路由索引（页面、GEO URL） | 轻量，先读它再决定拉什么 |
| `/api/catalog.json` | GET | 全站条目目录 | 站点地图级用途 |
| `/api/replaces.json` | GET | 商业方案 → 开源替代映射 | 选型查询 |
| `/api/changelog.json` | GET | 最近更新与新鲜度事件 | 增量同步 |
| `/badges/{tool_id}.svg` | GET | 工具徽章（`<title>` 含实测 token 与证据等级） | 见 §5 |
| `/llms.txt` / `/llms-full.txt` | GET | AI 检索入口 / 全量技术档案 Markdown | 见 §3 |

CORS 为 `Access-Control-Allow-Origin: *`，允许 `GET` 与 `HEAD`；无鉴权、无速率密钥。契约里**只有 `GET`/`HEAD`**：写操作不存在，也不会出现。对 `/api/*` 下未定义的路径与非 `GET`/`HEAD` 请求，Worker 统一返回 JSON 404（见 `worker.js`），不是 405。

### 1.3 三种语言的最小调用

curl：

```bash
# 全量知识库 → 只看工具数量与第一个工具名
curl -s https://fossradar.com/api/kb.json \
  | python -c "import json,sys; kb=json.load(sys.stdin); print(len(kb['tools']), kb['tools'][0]['name'])"

# 单工具详情
curl -s https://fossradar.com/api/v1/tools/impeccable.json | python -m json.tool | head -30
```

JavaScript（浏览器或 Node 18+，无依赖）：

```js
const base = "https://fossradar.com";
const manifest = await (await fetch(`${base}/api/v1/manifest.json`)).json();
const { tools, hands_on_tools } = manifest.counts;
console.log(`${hands_on_tools}/${tools} 个工具已有实测记录`);

const kb = await (await fetch(manifest.endpoints.kb_bundle)).json();
const guardrails = kb.tools.filter((t) => t.role === "guardrail");
console.log(guardrails.map((t) => `${t.id} (${t.hosts.join("/")})`).join("\n"));
```

Python（仅标准库）：

```python
import json, urllib.request

BASE = "https://fossradar.com"

def get(path: str):
    with urllib.request.urlopen(f"{BASE}{path}", timeout=15) as resp:
        return json.load(resp)

kb = get("/api/kb.json")
role = "mcp_server"
rows = [t for t in kb["tools"] if t.get("role") == role]
rows.sort(key=lambda t: (t["metrics"] or {}).get("startup_tokens") or 10**9)
for tool in rows[:5]:
    tokens = (tool["metrics"] or {}).get("startup_tokens")
    print(f"{tool['id']:<24} {tokens if tokens is not None else 'unmeasured':>10} tok  {tool['evidence_tier']}")
```

工具对象里与集成相关的字段：`id`、`role`、`hosts`、`os`、`metrics.startup_tokens`、`evidence_tier`、`measured_version`、`measured_at`、`summary_zh`/`summary_en`、`key_caveat_zh`/`key_caveat_en`、`benchmark_runs`。`metrics.startup_tokens` 为 `null` 表示**该指标未测**，不是 0——排序时按未测处理，别当成零成本。`metrics` 对象本身始终存在（键固定为 `startup_tokens`/`startup_chars`/`body_tokens`/`skill_or_tool_count`/`max_item_chars`/`startup_hook_tokens`），所以判空要落到具体键上。另外 `evidence_tier: hands_on` 只说明探针覆盖过该工具，不保证每个指标都有值：当前 `magic-mcp`、`cc-switch`、`stripe-mcp` 的 `startup_tokens` 仍为 `null`。

---

## 2. 边缘端点：`/api/v1/search` 与 `/api/v1/check`

这两个端点由 `worker.js` 在 Cloudflare 边缘提供，数据同样是 `/api/kb.json`，因此与静态端点同源同版本。**它们不存在于静态导出里**：本地 `public/` 目录、`file://` 预览、或 `python -m http.server` 下访问会得到 404，这是预期行为，不是配置错误。

> EN: The two edge endpoints are served by the Worker (not present in the static export). Field-level truth lives in `/api/openapi.json` after the BETA9 release; if your `openapi.json` has no `/api/v1/search`, you are on a pre-BETA9 deployment.

`/api/v1/search` 参数：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `q` | string | 关键词，大小写不敏感的子串匹配；具体参与匹配的字段以 `worker.js` 实现为准，本文不预设 |
| `role` | string | `agent_harness` · `config_manager` · `guardrail` · `mcp_server` · `router` · `skill_pack` |
| `host` | string | `claude-code` · `codex` · `cursor` · `gemini-cli` · `antigravity` · `opencode` · `standalone` |
| `scenario` | string | `ui_aesthetics` · `browser_qa` · `safety` · `ultra_light`（规则见下） |
| `max_tokens` | int | 只保留实测 `startup_tokens ≤` 该值的工具；未测工具被排除 |

场景规则是**跨端共享的同一份语义**（`worker.js`、站点工作台、`fossradar-mcp` 三处一致）：

| scenario | 命中条件 |
| --- | --- |
| `safety` | `role == "guardrail"` |
| `browser_qa` | `id ∈ {playwright-mcp, chrome-devtools-mcp, firecrawl-mcp, mcp-fetch}` |
| `ultra_light` | 实测 `startup_tokens ≤ 1000` |
| `ui_aesthetics` | `id ∈ {impeccable, ui-ux-pro-max, shadcn-mcp, figma-context-mcp, magic-mcp, anthropic-skills}`，或名称/摘要在 `ui|ux|design|figma|shadcn|impeccable|frontend|aesthetics|chart`、`审美|设计|界面|图表` 上命中 |

```bash
# UI/审美场景里最省的实测工具
curl -s "https://fossradar.com/api/v1/search?scenario=ui_aesthetics&max_tokens=2000" \
  | python -m json.tool | head -30
```

`/api/v1/check` 参数：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `stack` | string | 逗号分隔的 `tool_id`，如 `waza,cc-safety-net` |
| `host` | string | 目标宿主，影响共享 hook / 配置文件判断 |
| `ctx` | int | 上下文窗口大小，默认 200000 |

```bash
curl -s "https://fossradar.com/api/v1/check?stack=waza,cc-safety-net&host=claude-code&ctx=200000" \
  | python -m json.tool
```

`check` 做的是**预算核算**：把栈内工具的实测启动 `startup_tokens` 相加，给出占 `ctx` 的比例与预算状态；未测工具单独标注而不是按 0 计入。字段名以合并后的 `/api/openapi.json` 为准——本指南只承诺语义，不预设键名，这样端点演进时文档不会说谎。

两者都是 `GET`，都带 `OPTIONS` 预检与 `Access-Control-Allow-Origin: *`，浏览器端可直接 `fetch`：

```js
const q = new URLSearchParams({ scenario: "browser_qa", host: "claude-code" });
const res = await fetch(`https://fossradar.com/api/v1/search?${q}`);
if (res.ok) {
  const data = await res.json();          // 结构见 /api/openapi.json
  console.log(data);
} else if (res.status === 404) {
  console.warn("边缘端点未部署或路由未启用，回退到 /api/kb.json 本地过滤");
}
```

**回退策略**：把 `404` 当成"该部署没有边缘路由"，改读 `/api/kb.json` 用上面的场景规则本地过滤。规则是公开的，本地实现不会与站点结果分叉。

---

## 3. GEO 与可引用 Markdown

AI 检索走这几条，比抓 HTML 省 token：

| URL | 用途 |
| --- | --- |
| `/llms.txt` | 双语入口索引：核心入口、文章与横评清单、知识库摘要表、推荐检索路径 |
| `/llms-full.txt` | 全量技术档案：每篇工具包含架构、前置条件、CLI/配置、取舍、安全、证据来源、FAQ |
| `/workbench/{tool_id}.md` | 单工具技术档案 Markdown（中文） |
| `/en/workbench/{tool_id}.md` | 英文镜像 |

`/llms.txt` 的知识库表格只列前 20 行：已测工具按 `startup_tokens` 升序在前，未测工具按名称排在后面。完整 34 条请读 `/api/kb.json`——表格是有意的摘要，不是全集。

`/workbench/*.md` 带 YAML front matter，字段固定，可直接解析：

```yaml
---
schema_version: "1.0"
tool_id: "impeccable"
name: "Impeccable"
lang: "zh-CN"
canonical_html: "https://fossradar.com/workbench/impeccable"
markdown_url: "https://fossradar.com/workbench/impeccable.md"
alternate_lang_markdown: "https://fossradar.com/en/workbench/impeccable.md"
workbench_url: "https://fossradar.com/workbench/?stack=impeccable"
role: "skill_pack"
repo_full_name: "pbakaus/impeccable"
repo_url: "https://github.com/pbakaus/impeccable"
---
```

`canonical_html` 与 `markdown_url` 是引用时应保留的一对——站点用它们做双向发现与去重。

---

## 4. MCP Server

`fossradar-mcp` 面向本地 Agent：纯标准库、零依赖、行分隔 JSON-RPC 2.0 over stdio、只读。

### 4.1 安装与两种数据源

```bash
pip install -e ./mcp_server    # 从仓库安装
# 或安装发布版本：pip install fossradar-mcp
```

```bash
# 离线：读本地构建产物（public/api/kb.json + 可选 replaces.json）
python -m mcp_server.fossradar_mcp --local-api-dir public/api

# 在线：走 HTTPS API，300s 内存缓存、15s 超时
python -m mcp_server.fossradar_mcp
```

`fossradar-mcp` 控制台脚本与 `python -m mcp_server.fossradar_mcp` 等价。离线模式需要先构建一次站点（`python -m src.sitegen`），产物在 `public/api/`。

### 4.2 六个工具

| 工具 | 参数 | 返回 |
| --- | --- | --- |
| `search_toolchain` | `query?` `host?` `role?` `os?` `max_startup_tokens?` `hands_on_only?` `scenario?` | 命中工具，实测优先，再按启动成本升序 |
| `check_stack_conflicts` | `tool_ids`（1–8） `host?` `context_tokens?` | 预算核算、共享 hook、成对交互、总体状态、预填 `workbench_url` |
| `recommend_stack` | `goal?` `host?` `max_startup_tokens?` `context_tokens?` | 预设排名（冲突 / 预算 / 目标关键词）+ 最小实测兜底栈 |
| `compare_token_leaderboard` | `role?` `host?` `order?` `limit?` `context_tokens?` | 按启动 token 排序，并给出占 1% 预算的比例 |
| `get_tool_dossier` | `tool_id` | 完整工具条目 + 交互 + 预设 + 基准运行 |
| `list_replaces` | `target?` | 商业方案 → 开源替代映射 |

`scenario` 参数自 `fossradar-mcp` **0.4.0** 起提供，取值与 §2 的场景表完全一致。若 `pip show fossradar-mcp` 显示 0.3.x，该参数不存在（调用会因未知属性被拒绝）——升级即可，不需要改别的配置。

### 4.3 客户端配置

Claude Desktop / Cursor / 任意 MCP 客户端（`mcpServers` 形状）：

```json
{
  "mcpServers": {
    "fossradar": {
      "command": "fossradar-mcp",
      "args": ["--local-api-dir", "/absolute/path/to/fossradar-lab/public/api"]
    }
  }
}
```

在线变体只去掉 `args`。Codex 等使用 TOML 的客户端：

```toml
[mcp_servers.fossradar]
command = "fossradar-mcp"
args = []
```

**纪律**：stdio 传输下 stdout 只能有 JSON-RPC 帧。调试日志一律走 stderr，否则客户端会解析失败——这不是本项目的约定，是 MCP 协议本身的要求。

### 4.4 一次真实会话

```bash
printf '%s\n' \
 '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' \
 '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}' \
 '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"check_stack_conflicts","arguments":{"tool_ids":["waza","cc-safety-net"],"host":"claude-code","context_tokens":200000}}}' \
 | python -m mcp_server.fossradar_mcp --local-api-dir public/api
```

`check_stack_conflicts` 会返回一个预填的 `workbench_url`（如 `https://fossradar.com/workbench/?stack=waza,cc-safety-net&host=claude-code&ctx=200000`），把结论直接变成可复核的页面链接。base 取自 `kb.json` 的 `site.base_url`，缺失时回落 `https://fossradar.com`。

---

## 5. 徽章

```markdown
[![FOSS Radar](https://fossradar.com/badges/impeccable.svg)](https://fossradar.com/en/workbench/impeccable.html)
```

SVG 是构建期生成的静态文件（`/badges/{tool_id}.svg`），左侧固定 `FOSS Radar`，右侧文字与配色由证据等级和实测值共同决定：

| 右侧文字 | 触发条件 | 配色 |
| --- | --- | --- |
| `49 tok · Hands-On` | `hands_on` 且有实测值（含千分位） | ≤1,000 绿 · ≤2,000 青 · ≤10,000 琥珀 · 更高为红 |
| `Audited · Hands-On` | `hands_on` 但 `startup_tokens` 为 `null` | 青 |
| `Docs Verified` | `official_docs` | 灰 |
| `Needs Verification` | 其他 | 灰 |

把徽章指向工作台详情页，读者点开就能看到测量版本、日期与复现命令——徽章不承载结论，只做入口。

---

## 6. 引用与归属

引用本站数据时保留三样东西，缺一样别人就无法复核：

1. **canonical URL**（页面或 JSON 的规范地址）
2. **`measured_version`**（测量时的版本/提交）
3. **`measured_at`**（测量日期）

证据等级的含义：`hands_on` 表示由本项目探针在干净环境中静态测量并入库；`official_docs` 表示依据官方文档，未做实测。两者在 JSON、页面、徽章、MCP 返回里用同一字段表达，不会因为渠道不同而升级。**不要把 `official_docs` 的数据当作实测结论转述。**

未测指标（`metrics.startup_tokens: null`）不参与任何 token 数学；预算类结论里它们会被显式排除而不是按 0 计入。

## 7. 边界

- 只读：没有写入、没有账号、没有支付；`GET`/`HEAD` 之外的方法一律 405/404。
- 星数、最新版本、归档状态由 CI 每日同步，可能滞后一天；测量数据以 `measured_at` 为准。
- 本站与 `fossradar.dev`、`fossradar.in` 等名称相近的站点无隶属或运营关联。
- 徽章与 JSON 都是构建产物：数据变更先落 `data/`，再重新构建，再部署——不存在"直接改产物"的路径。

> EN: Read-only by construction. Cite canonical URL + `measured_version` + `measured_at`; never restate `official_docs` rows as measurements; never count `metrics.startup_tokens: null` as zero; and never read `evidence_tier: hands_on` as a guarantee that every metric has a value.