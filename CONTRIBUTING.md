# Contributing to FOSS Radar / 参与共建 FOSS Radar

> 发布目标：仓库根目录 `CONTRIBUTING.md`（GitHub: `Nnn0324-max/fossradar-lab`）
> Publish target: repository root `CONTRIBUTING.md` on `Nnn0324-max/fossradar-lab`.

FOSS Radar 是一个**以证据为准**的 AI 编码工具链知识库：每个工具都标注证据等级、启动 Token 开销、Hook 行为与两两冲突规则，站点在 [fossradar.com](https://fossradar.com)。
FOSS Radar is an **evidence-first** knowledge base for the AI coding toolchain: every tool carries an evidence tier, measured startup-token overhead, hook behavior, and pairwise interaction rules, published at [fossradar.com](https://fossradar.com).

我们不接受"感觉很快""大概几十 K"这类说法：**要么可复现，要么如实标注未实测**。
We do not accept "it feels light" or "roughly tens of K": **either it is reproducible, or it is honestly marked unmeasured**.

---

## 1. 两分钟零门槛贡献 / Two-Minute, Zero-Barrier Contributions

### 1.1 用网页向导提交（推荐）/ Use the web wizard (recommended)

打开 **<https://fossradar.com/contribute/>**（英文：**<https://fossradar.com/en/contribute/>**）。这是一个**零后端**的三标签向导，全部校验在你自己的浏览器里完成：

Open **<https://fossradar.com/contribute/>** (English: **<https://fossradar.com/en/contribute/>**). It is a **zero-backend** three-tab wizard; all validation runs in your own browser:

| 标签 / Tab | 用途 / Purpose | 产出 / Output |
| --- | --- | --- |
| **New Tool / 提交新工具** | 推荐一个尚未收录的开源工具 / recommend a tool we do not cover yet | 预填的 `submit-project` Issue / pre-filled `submit-project` issue |
| **Conflict Rule / 提交冲突规则** | 报告两款工具的真实冲突或干净共存 / report a real conflict or clean coexistence | 预填的 `submit-interaction` Issue / pre-filled `submit-interaction` issue |
| **Hands-On Probe / 提交实测** | 贴出可复现的启动 Token 实测结果 / submit a reproducible startup-token measurement | 预填的 `submit-hands-on` Issue / pre-filled `submit-hands-on` issue |

向导会实时校验必填字段、生成 **JSON 预览**，然后一键跳转到**已预填正文**的 GitHub Issue——你不需要会写 JSON，也不需要本地跑任何脚本。

The wizard validates required fields live, renders a **JSON preview**, and then opens a GitHub issue with the **body already filled in** — no JSON authoring and no local scripting required.

### 1.2 直接开 Issue / Open an issue directly

不想用向导？三个模板任选其一，按字段填写即可：

Prefer plain issues? Pick one of the three templates and fill in the fields:

- **提交新工具 / Submit a tool** → [`submit-project.yml`](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-project.yml)
- **提交工具组合实测 / Submit a pairwise interaction** → [`submit-interaction.yml`](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-interaction.yml)
- **提交上手实测 / Submit a hands-on probe** → [`submit-hands-on.yml`](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-hands-on.yml)

一个 Issue 只做一件事：**一个工具、一对组合、或一次实测**。这样机器人才能把结果准确回填到知识库。
One issue does one thing: **one tool, one pair, or one measurement** — that is what lets the bot write the result back into the knowledge base accurately.

### 1.3 Auto-Probe GitHub Action 是怎么工作的 / How the Auto-Probe action works

在 **Hands-On Probe** 模板里粘贴一个**公开的 GitHub 仓库地址**（可带 `#ref` 或分支/Tag），然后提交：

Paste a **public GitHub repository URL** (optionally with a `#ref`, branch, or tag) into the **Hands-On Probe** template and submit:

1. 工作流把仓库**浅克隆到只读沙箱**，不执行仓库里的任何代码，也不读取你的任何凭据。
   The workflow **shallow-clones the repository into a read-only sandbox**; it executes none of the repository's code and reads none of your credentials.
2. 机器人运行 `benchmarks/toolchain-probe/probe_toolchain.py`，静态扫描技能清单、MCP 工具 schema、Hook 配置与配置项，用 `tiktoken cl100k_base` 统计 Token（无 tiktoken 时回退为字符数 ÷ 4）。
   The bot runs `benchmarks/toolchain-probe/probe_toolchain.py`, statically scanning skill manifests, MCP tool schemas, hook configuration, and config entries, counting tokens with `tiktoken cl100k_base` (falling back to chars ÷ 4 when tiktoken is unavailable).
3. 机器人在 Issue 里**回帖**：可复现的命令、固定到 40 位 commit SHA 的链接、逐项启动开销表，以及可直接粘贴进 `data/kb/` 的 **JSON 草稿**。
   It **comments back** with the exact commands, links pinned to the 40-character commit SHA, a per-item startup-cost table, and a **JSON draft** ready to paste into `data/kb/`.
4. 维护者复核后合并；合并即计入你的贡献记录。
   A maintainer reviews and merges; the merge counts toward your contributor record.

限制与边界 / Limits and boundaries:

- 仅支持**公开仓库**；私有仓库、需要登录的包注册表、以及需要付费密钥的托管代理无法自动探测。
  **Public repositories only**; private repos, authenticated package registries, and paid-key hosted proxies cannot be auto-probed.
- 只测**静态源码开销**（清单、schema、Hook 声明），不测运行时内存、延迟或真实账单。
  Only **static source overhead** is measured (manifests, schemas, hook declarations) — not runtime memory, latency, or real billing.
- 探测结果写入 `benchmarks/toolchain-probe/results_*.json`，历史结果保留，便于对比漂移。
  Results land in `benchmarks/toolchain-probe/results_*.json`; historical files are kept so drift stays visible.

---

## 2. 证据分级诚实规则 / Evidence-Tier Honesty Rules

知识库里每一条工具记录都必须落在下面三档之一，且**档位与数字必须互相自洽**：

Every tool record must sit in exactly one of the three tiers below, and **the tier and the numbers must agree**:

| 档位 / Tier | 适用条件 / When it applies | 必须提供 / Required | 禁止 / Forbidden |
| --- | --- | --- | --- |
| **`hands_on`** | 我们（或你）在真实机器上跑过探针或 CLI 审计 / a probe or CLI audit was actually run on a real machine | 固定到 **40 位 commit SHA** 的源码链接；可复现的命令与输出；`measured_at` 日期；`metrics.startup_tokens` / a source link pinned to a **40-character commit SHA**, reproducible commands and output, a `measured_at` date, and `metrics.startup_tokens` | 估算值、四舍五入到"差不多"、把字符数直接当 Token / estimates, rounded "close enough" figures, or chars passed off as tokens |
| **`official_docs`** | 只根据官方 README / 源码 / 文档核对过事实，**没有本地执行** / facts verified from official README, source, or docs **without local execution** | 指向官方文件的链接；明确写"未实测" / a link to the official file and an explicit "not measured" note | 编造 Token 数、把厂商宣传口径当成实测 / invented token counts or marketing claims presented as measurements |
| **`unverified`** | 社区候选、目录占位、等待验证 / community candidate, catalog placeholder, awaiting verification | 来源链接与 `seed-*` 形式的确定性 ID / a source link and a deterministic `seed-*` ID | 进入排行榜、预设或冲突结论 / appearing in leaderboards, presets, or conflict conclusions |

### 2.1 `hands_on` 的三条硬规则 / Three hard rules for `hands_on`

1. **必须固定 commit**：链接里要出现完整的 40 位 SHA，例如 `.../blob/4adeee6732a12d1540f49a4d50a38ce8c97f9a53/hooks/hooks.json`。分支名（`main`）会漂移，不能作为实测依据。
   **Pin the commit**: the link must contain the full 40-character SHA, e.g. `.../blob/4adeee6732a12d1540f49a4d50a38ce8c97f9a53/hooks/hooks.json`. Branch names (`main`) drift and cannot back a measurement.
2. **必须可复现**：给出探针命令（或 CLI 审计命令）、宿主版本、操作系统与 Tokenizer。别人照着跑，误差应当在个位数百分比内。
   **Be reproducible**: provide the probe or CLI-audit command, host version, OS, and tokenizer. A third party rerunning it should land within a few percent.
3. **绝不编造数字**：尤其是**托管代理 / 远程 MCP / 需要 API Key 的服务**——这类工具无法静态统计真实 schema，必须标 `official_docs` 并写清"未实测"，或用官方公开的 schema 文件单独说明统计口径。
   **Never fabricate numbers**, especially for **hosted proxies, remote MCP servers, and API-key services**: their real schemas cannot be counted statically. Mark them `official_docs` with an explicit "not measured" note, or count an officially published schema file and state the counting basis.

### 2.2 口径统一 / Shared counting basis

- Tokenizer：`tiktoken cl100k_base`；不可用时 `chars ÷ 4`（`chars_per_token_estimate = 4.0`）。
  Tokenizer: `tiktoken cl100k_base`; fallback `chars ÷ 4` (`chars_per_token_estimate = 4.0`).
- `startup_tokens` 只统计**每次会话启动就进入上下文**的部分（技能名称+描述、工具 schema、Hook 注入），不含按需加载的正文。
  `startup_tokens` counts only what enters context **at every session start** (skill names + descriptions, tool schemas, hook injections), excluding lazily loaded bodies.
- 预算基线：Claude Code 默认 1% 清单预算 = `200,000 × 0.01 = 2,000` Token；单条描述上限 1,536 字符。
  Budget baseline: Claude Code's default 1% listing budget = `200,000 × 0.01 = 2,000` tokens; per-item description cap 1,536 characters.
- 同一工具换版本要**新增**一条 run，不要覆盖旧 run；`measured_at` 用 ISO 日期。
  A new version gets a **new** run rather than overwriting the old one; `measured_at` uses an ISO date.

### 2.3 提交前自检 / Self-check before you submit

```bash
python -m src.pipeline.kb_validator --kb-dir data/kb
python -m src.pipeline.kb_audit_report --kb-dir data/kb --comparisons-dir data/comparisons --format md
```

两条命令都要干净：`Validator errors: 0`，且 `Missing top-5 pairwise rules` 与 `Orphan comparison repos` 均为 `—`。
Both must be clean: `Validator errors: 0`, and both `Missing top-5 pairwise rules` and `Orphan comparison repos` show `—`.

---

## 3. 贡献者署名与开源作者徽章 / Contributor Credit & Author Badges

### 3.1 贡献者墙 / Contributors wall

每个被合并的贡献都会记入站点知识库的 `contributors.json`，并在站点贡献者墙展示。记录字段：

Every merged contribution is recorded in [`contributors.json`](https://github.com/Nnn0324-max/fossradar-lab/blob/main/data/kb/contributors.json) and shown on the contributors wall. Fields:

```json
{
  "github": "your-handle",
  "display_name": "Your Name",
  "profile_url": "https://github.com/your-handle",
  "contributions": ["benchmark", "interaction", "tool_submission"],
  "os_tested": ["windows", "macos"],
  "note_zh": "一句话说明你测了什么。",
  "note_en": "One line on what you measured."
}
```

贡献类型 / Contribution kinds：`benchmark`（实测 / measurement）、`interaction`（组合规则 / pairwise rule）、`tool_submission`（新工具 / new tool）、`docs`（文档 / documentation）、`translation`（中英互译 / bilingual polish）。

不需要写代码也能上榜：**一次可复现的实测、一条真实冲突规则，都算。**
You do not need to write code to be credited: **one reproducible measurement or one real conflict rule counts.**

### 3.2 给开源作者的实测徽章 / Live audit badge for maintainers

如果这个工具是你的项目，可以把实测徽章直接嵌进 README，数字随知识库更新而更新：

If the tool is yours, embed the live audit badge in your README; the number updates with the knowledge base:

```markdown
[![FOSS Radar](https://fossradar.com/badges/<tool_id>.svg)](https://fossradar.com/en/workbench/<tool_id>.html)
```

- `<tool_id>` 用知识库里的稳定 ID（例如 `impeccable`、`shadcn-mcp`）。
  Use the stable knowledge-base ID for `<tool_id>` (for example `impeccable`, `shadcn-mcp`).
- 徽章展示启动 Token 与证据档位；`official_docs` / `unverified` 的工具会明确标注未实测，不会伪装成实测数字。
  The badge shows startup tokens plus the evidence tier; `official_docs` / `unverified` tools are explicitly marked unmeasured and never dressed up as measurements.
- 发现数字过时？开一个 `submit-hands-on` Issue 并附上新版本的复现输出，我们会重测并更新徽章。
  Stale number? Open a `submit-hands-on` issue with reproducible output for the new version; we re-measure and refresh the badge.

---

## 4. 公开只读 API 与 MCP Server / Public Read-Only API & MCP Server

所有 API 都是**只读、免鉴权、允许跨域**（`Access-Control-Allow-Origin: *`，覆盖 `/api/*` 与 `/badges/*`），适合脚本、Agent、插件直接消费。
All APIs are **read-only, key-free, and CORS-open** (`Access-Control-Allow-Origin: *` for `/api/*` and `/badges/*`), ready for scripts, agents, and plugins.

| 端点 / Endpoint | 内容 / Contents |
| --- | --- |
| `/api/kb.json` | 完整知识库快照（工具、组合规则、预设、基准运行）/ full KB snapshot (tools, interactions, presets, benchmark runs) |
| `/api/index.json` | 轻量索引与统计 / lightweight index and stats |
| `/api/v1/manifest.json` | 稳定端点目录、schema 版本、CORS 策略、MCP 配置、署名条款 / stable endpoint directory, schema versions, CORS policy, MCP config, attribution terms |
| `/api/openapi.json` | OpenAPI 3.1.0 只读契约 / read-only OpenAPI 3.1.0 contract |
| `/api/v1/tools/<tool_id>.json` | 单工具自包含档案（指标、组合关系、基准运行、徽章地址）/ self-contained per-tool dossier (metrics, interactions, runs, badge URL) |
| `/badges/<tool_id>.svg` | shields.io 风格静态徽章 / shields.io-style static badge |
| `/llms.txt`、`/llms-full.txt` | 面向 LLM / AI 搜索的结构化摘要 / structured summaries for LLMs and AI search |

### 4.1 MCP Server（`fossradar-mcp`）/ MCP server

```bash
pip install -e ./mcp_server
fossradar-mcp --local-api-dir public/api   # 离线 / offline
fossradar-mcp                              # 在线 / online, HTTPS + 300s cache
```

提供的只读工具 / Read-only tools：`search_toolchain`、`check_stack_conflicts`、`recommend_stack`、`compare_token_leaderboard`、`get_tool_dossier`、`list_replaces`。
源码与协议细节见 [`mcp_server/README.md`](https://github.com/Nnn0324-max/fossradar-lab/blob/main/mcp_server/README.md)。

### 4.2 署名条款 / Attribution

转载、镜像或二次分发数据时，请保留来源与链接：`FOSS Radar (https://fossradar.com)`，并注明证据档位与 `measured_at` 日期；不要把 `official_docs` 的数据包装成"实测"。
When republishing, mirroring, or redistributing the data, keep the source and link (`FOSS Radar (https://fossradar.com)`) plus the evidence tier and `measured_at` date; do not repackage `official_docs` entries as measurements.

---

## 5. 评审标准 / Review Criteria

维护者按下面顺序看一个 PR / Issue：

Maintainers review a PR or issue in this order:

1. **诚实性**：档位、数字、链接是否自洽？有没有把未实测写成实测？
   **Honesty**: do tier, numbers, and links agree? Is anything unmeasured presented as measured?
2. **可复现性**：换一台机器、换一个日期，结果能不能复现？
   **Reproducibility**: would it reproduce on another machine and another day?
3. **口径一致**：Tokenizer、预算基线、`startup_tokens` 定义是否与 §2.2 一致？
   **Consistent basis**: do tokenizer, budget baseline, and the `startup_tokens` definition match §2.2?
4. **不越界**：一次 PR 只改自己该改的文件；不顺手重排无关 JSON、不改站点配置。
   **Scope**: one PR touches only its own files; no drive-by JSON reordering or site-config edits.
5. **双语**：面向用户的文案必须中英成对，意思一致（不是机翻凑数）。
   **Bilingual**: user-facing copy ships as a matched zh/en pair with the same meaning (not filler machine translation).

被拒绝不代表数据没用：多数情况只是**证据不够硬**，补上复现命令或改成 `official_docs` 就能合并。
A rejection does not mean the data is useless: usually the **evidence is not hard enough** — add the reproduction command or downgrade to `official_docs` and it merges.

---

## 6. 行为准则（很短）/ Code of Conduct (short)

- 只讨论**可验证的事实**，不攻击项目与个人。
  Discuss **verifiable facts** only; no attacks on projects or people.
- 发现别人的数字错了，给出复现步骤与你的环境，而不是一句"不对"。
  If a number is wrong, supply reproduction steps and your environment, not a bare "that's wrong".
- 商业关系、赞助、 affiliate 链接必须披露。
  Disclose commercial relationships, sponsorships, and affiliate links.

---

**一句话总结 / One-line summary**：贴一个仓库链接、跑一次探针、写清版本与命令，你就能把一个工具的启动开销变成全社区可复用的证据。
Paste a repo link, run one probe, state the version and the command — and you have turned one tool's startup cost into evidence the whole community can reuse.