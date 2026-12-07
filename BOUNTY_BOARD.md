# Community Verification Bounty Board / 社区验证悬赏榜

> 发布目标：仓库根目录 `BOUNTY_BOARD.md`（GitHub: `Nnn0324-max/fossradar-lab`）
> Publish target: repository root `BOUNTY_BOARD.md` on `Nnn0324-max/fossradar-lab`.
>
> 配套文档 / Companion doc: [`CONTRIBUTING.md`](./CONTRIBUTING.md)（证据分级、Token 口径、署名与徽章 / evidence tiers, token basis, credit and badges）

这里没有现金悬赏。**悬赏的是"署名 + 徽章 + 被引用"**：你补上的一条可复现证据，会永久留在知识库里，被所有使用 FOSS Radar API / MCP / `llms.txt` 的 Agent 读到。
There is no cash here. **The bounty is credit, a badge, and citation**: the reproducible evidence you add stays in the knowledge base permanently and is read by every agent consuming the FOSS Radar API, MCP server, and `llms.txt`.

---

## 0. 怎么领任务 / How to claim

1. 从下面三张表里挑一个 **Status = `Open`** 的条目（同一时间一个条目只归一个人，先到先得）。
   Pick one **`Open`** row below; one row belongs to one claimant at a time, first come first served.
2. 开对应的 Issue 模板，标题写 `[Claim] <item>`，正文附上你的环境（OS / 宿主版本 / Tokenizer）。
   Open the matching issue template with the title `[Claim] <item>` and state your environment (OS, host version, tokenizer).
3. 维护者在 Issue 里把状态改成 `Claimed` 并 @ 你；**14 天**没有进展会释放回 `Open`。
   A maintainer flips the row to `Claimed` and @-mentions you; no progress within **14 days** releases it back to `Open`.
4. 按 [`CONTRIBUTING.md` §2](./CONTRIBUTING.md) 的规则提交证据；合并后状态变 `Verified`，你进入 `contributors.json`。
   Submit evidence per [`CONTRIBUTING.md` §2](./CONTRIBUTING.md); after merge the row becomes `Verified` and you land in `contributors.json`.

**判定标准 / Acceptance bar**：命令可复现 + commit 固定到 40 位 SHA + 数字与口径一致。三条缺一不可。
Reproducible command + commit pinned to a 40-character SHA + numbers consistent with the stated basis. All three, or it is not verified.

---

## 优先 1 · 最后一个待实测的 CLI 工具 / Priority 1 — The Last Unmeasured CLI Tool

> 其余未测量项多为托管服务或需要 API Key 的远程 MCP，无法静态统计真实 schema；`dsh-go` 是当前**最后一个可以在本地完成 CLI / 配置审计**的条目。
> Most other unmeasured entries are hosted services or API-key remote MCP servers whose real schemas cannot be counted statically; `dsh-go` is the **last entry that can still be fully audited locally as a CLI / config surface**.

| # | 条目 / Item | 仓库 / Repo | 要测什么 / What to measure | 现状 / Current state | 状态 / Status |
| --- | --- | --- | --- | --- | --- |
| 1.1 | **`dsh-go` CLI / 配置审计** | [`ccch1mneyyy/dsh-Go`](https://github.com/ccch1mneyyy/dsh-Go) | 安装/启动时注入上下文的 CLI 帮助文本、默认配置项、系统提示或命令清单的静态 Token 开销；列出会改写的配置文件与 Hook 事件 | `official_docs`，无 `startup_tokens` | `Open` |

**怎么做 / How**: 固定一个 40 位 SHA 浅克隆 → 静态统计 `--help`、默认配置与注入型 prompt 的字符/Token（`tiktoken cl100k_base`）→ 在真实宿主里跑一次冷启动，确认没有额外注入 → 把命令、输出、版本号写进 `submit-hands-on` Issue。
Pin a 40-char SHA, shallow-clone, statically count `--help`, default config, and injected prompts (`tiktoken cl100k_base`), then run one cold start on a real host to confirm no extra injection, and file the commands, output, and versions via `submit-hands-on`.

---

## 优先 2 · 跨系统复验（macOS & Linux）/ Priority 2 — Cross-OS Verification

> 下列 5 个工具目前都是 **Windows 11 单机实测**。我们需要 macOS 与 Linux 的独立复验：静态计数应当一致，差异通常来自 Hook 路径、换行符与宿主默认配置。
> These five tools are currently **measured on a single Windows 11 machine**. We need independent macOS and Linux confirmation: static counts should match, with differences usually coming from hook paths, line endings, and host defaults.

| # | 工具 / Tool | 仓库 / Repo | Windows 基线（BETA7）/ Windows baseline | 需要确认 / Confirm on macOS & Linux | 状态 / Status |
| --- | --- | --- | --- | --- | --- |
| 2.1 | `impeccable` | [`pbakaus/impeccable`](https://github.com/pbakaus/impeccable) | **49 tok**（199 chars，1 项技能）/ 49 tok (199 chars, 1 skill) | 技能描述字符数与 Token 是否一致；`/impeccable` 斜杠命令是否同样按需加载 | `Open` |
| 2.2 | `shadcn-mcp` | [`shadcn-ui/ui`](https://github.com/shadcn-ui/ui) | **32,435 tok**（133,412 chars，7 个工具 schema）/ 32,435 tok (133,412 chars, 7 tool schemas) | 7 个工具 schema 是否随平台变化；`components.json` 发现路径是否不同 | `Open` |
| 2.3 | `playwright-mcp` | [`microsoft/playwright-mcp`](https://github.com/microsoft/playwright-mcp) | **7,138 tok** | 工具清单与 `--caps` 默认值是否一致；浏览器安装步骤是否影响启动 schema | `Open` |
| 2.4 | `chrome-devtools-mcp` | [`ChromeDevTools/chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp) | **10,050 tok** | Chrome 通道发现是否改变工具集；schema 是否随版本漂移 | `Open` |
| 2.5 | `cc-safety-net` | [`kenryu42/cc-safety-net`](https://github.com/kenryu42/cc-safety-net) | **36 tok**（1 条 PreToolUse 守卫）/ 36 tok (1 PreToolUse guard) | Hook 命令的路径与 shell 写法（Bash vs PowerShell）是否改变注入体积 | `Open` |

**复验产出 / Deliverable**: 同一 commit、同一 Tokenizer 下的一张对照表（Windows / macOS / Linux 三列），以及差异原因说明；若静态计数不同，给出 `file:line` 级别的证据。
A three-column comparison (Windows / macOS / Linux) at the same commit and tokenizer, plus the reason for any difference, with `file:line` evidence when counts diverge.

---

## 优先 3 · 社区提名候选 / Priority 3 — Requested Community Candidates

> 这 5 个是社区点名要看的项目，**尚未收录或仅作候选**。先提名（`submit-project`），再实测（`submit-hands-on`）——两步可以同一个人做。
> These five are community-requested projects, **not yet covered or candidate-only**. Nominate first (`submit-project`), then measure (`submit-hands-on`) — the same person can do both.

| # | 候选 / Candidate | 仓库 / Repo | 关注点 / Why it matters | 状态 / Status |
| --- | --- | --- | --- | --- |
| 3.1 | `agent-skills` | [`vercel-labs/agent-skills`](https://github.com/vercel-labs/agent-skills) | 技能包类：技能数量、描述长度、是否逼近 1,536 字符单条上限 | `Open` |
| 3.2 | `mcp-server-chart` | [`antvis/mcp-server-chart`](https://github.com/antvis/mcp-server-chart) | 图表生成 MCP：工具 schema 数量与静态开销，是否依赖远程渲染服务 | `Open` |
| 3.3 | `mcp_excalidraw` | [`yctimlin/mcp_excalidraw`](https://github.com/yctimlin/mcp_excalidraw) | 画布类 MCP：工具集规模、是否常驻大 schema | `Open` |
| 3.4 | `next-devtools-mcp` | [`vercel/next-devtools-mcp`](https://github.com/vercel/next-devtools-mcp) | 框架专用 MCP：与 Next.js 项目绑定的工具数量、启动注入 | `Open` |
| 3.5 | `mcp`（BrowserMCP） | [`BrowserMCP/mcp`](https://github.com/BrowserMCP/mcp) | 浏览器自动化：与 `playwright-mcp` / `chrome-devtools-mcp` 的职责重叠与冲突规则 | `Open` |

**额外加分 / Bonus**: 3.1–3.5 中任意两个与现有工具的组合规则（例如 `BrowserMCP/mcp` vs `playwright-mcp`）如果写成 `caution` 或 `compatible` 并附证据，会同时计入 `interaction` 类贡献。
A pairwise rule between any of 3.1–3.5 and an existing tool (e.g. `BrowserMCP/mcp` vs `playwright-mcp`) with evidence counts as an `interaction` contribution too.

---

## 一键开 Issue / One-click issue links

| 用途 / Purpose | 模板 / Template | 链接 / Link |
| --- | --- | --- |
| 提名新工具或候选 / Nominate a tool or candidate | `submit-project.yml` | <https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-project.yml> |
| 报告组合冲突或共存 / Report a pairwise interaction | `submit-interaction.yml` | <https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-interaction.yml> |
| 提交上手实测 / Submit a hands-on measurement | `submit-hands-on.yml` | <https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-hands-on.yml> |

也可以用网页向导一次填完（自动生成预填 Issue）：<https://fossradar.com/contribute/> · <https://fossradar.com/en/contribute/>
Or use the wizard, which pre-fills the issue for you: <https://fossradar.com/contribute/> · <https://fossradar.com/en/contribute/>

---

## 状态说明 / Status legend

| 状态 / Status | 含义 / Meaning |
| --- | --- |
| `Open` | 无人认领，欢迎直接开 Issue / unclaimed, open to anyone |
| `Claimed` | 已被认领，14 天无进展自动释放 / claimed; auto-released after 14 days without progress |
| `In review` | 证据已提交，维护者复核中 / evidence submitted, under review |
| `Verified` | 已合并进知识库，贡献者已记入 `contributors.json` / merged, contributor recorded |
| `Blocked` | 依赖上游发布或公开 schema，暂不可测 / blocked on an upstream release or public schema |

---

## 认领模板 / Claim template

```text
[Claim] 2.2 shadcn-mcp — macOS cross-OS re-verification

Environment:
- OS: macOS 15.2 (arm64)
- Host: Claude Code 2.x / Node 22.x
- Tokenizer: tiktoken cl100k_base
- Commit: <40-char SHA>

Plan:
1. Shallow-clone at the pinned SHA.
2. Run python benchmarks/toolchain-probe/probe_toolchain.py --repo-dir <clone-dir> --mode mcp --tool-id shadcn-mcp.
3. Compare the 7 tool schemas and total startup tokens with the Windows baseline (32,435).
4. Post the table + the diff, if any, with file:line evidence.
```

---

**当前榜单规模 / Board size**: 1（P1）+ 5（P2）+ 5（P3）= **11 个开放条目**，全部 `Open`。
1 (P1) + 5 (P2) + 5 (P3) = **11 open items**, all `Open`.