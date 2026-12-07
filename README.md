# FOSS Radar Lab · 开源好物雷达实验室

> **不注册、不付费、不装 SDK——把一次实测或一条交互记录变成站点上的公开结论。**
>
> EN: FOSS Radar Lab is the open measurement lab behind [fossradar.com](https://fossradar.com). No account, no payment, no SDK: one measurement or one interaction record becomes a public, citable result.

站点上的每个 token 数字都来自这里：探针在干净环境里静态读取源码与清单，量出 MCP server 的启动工具清单开销，插桩成 `benchmark_runs`，再由构建期派生页面、JSON、徽章和 MCP 返回。**同一个数字只有一个来源，改它就改全部。**

当前入库规模（读数见 [`/api/v1/manifest.json`](https://fossradar.com/api/v1/manifest.json) 的 `counts`，不要抄本文）：

| 项目 | 含义 |
| --- | --- |
| `tools` / `hands_on_tools` | 收录工具总数 / 已完成实测的工具数 |
| `interactions` | 工具两两之间的兼容/冲突记录 |
| `presets` | 可直接复用的推荐组合 |
| `benchmark_runs` | 探针运行条数，每条带版本与日期 |

---

## 仓库地图

| 路径 | 是什么 |
| --- | --- |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | 贡献手册：网页向导、三条 issue 路径、只读探针的边界、证据等级、审查标准 |
| [`BOUNTY_BOARD.md`](./BOUNTY_BOARD.md) | 悬赏看板：P1/P2/P3 任务、认领方式、验收口径 |
| [`.github/ISSUE_TEMPLATE/`](./.github/ISSUE_TEMPLATE/) | issue 表单：新工具推荐、两两冲突反馈、真机实测提交、勘误报错 |
| [`.github/workflows/auto-probe-issue.yml`](./.github/workflows/auto-probe-issue.yml) | auto-probe：带 `auto-probe` 标签或 `[Project]`/`[Hands-On]` 前缀的 issue 会自动浅克隆目标仓库并跑探针，把结果贴回 issue |
| [`benchmarks/toolchain-probe/`](./benchmarks/toolchain-probe/) | 启动清单探针：方法、环境、复现命令、25 条运行的来源与限制 |
| [`benchmarks/agent-skills-token-audit/`](./benchmarks/agent-skills-token-audit/) | 技能包 token 与列表审计：7 个官方仓库、379 条技能主清单（含包装副本共 1,160 条记录） |
| [`benchmarks/windows-signature-check/`](./benchmarks/windows-signature-check/) | Windows 可执行文件签名核查：脚本 + 结果 CSV/JSON |
| [`docs/API_AND_MCP_INTEGRATION.md`](./docs/API_AND_MCP_INTEGRATION.md) | 集成指南：JSON API、边缘检索/预算端点、MCP Server、徽章、引用规则 |
| [`mcp-server/`](./mcp-server/) | `fossradar-mcp` v0.4.0：零依赖只读 stdio MCP Server |

所有结果文件都带日期与固定版本，脚本与结果并排放——**结论和复现手段在同一目录**。

## 参与：三步，十分钟

1. **选入口**：打开 [`/contribute/`](https://fossradar.com/contribute/)（英文 [`/en/contribute/`](https://fossradar.com/en/contribute/)），或直接开 issue。
2. **填证据**：提交交互记录、报告错误、推荐工具，或认领悬赏任务。每条都需要可核对的来源：仓库 40 位提交 SHA、官方文档链接、或本地复现命令。
3. **等审查**：维护者核对证据等级后入库，构建期自动派生页面/JSON/徽章——不需要你改生成产物。

不想开 issue 也可以直接用数据：`curl` 一下 [`/api/kb.json`](https://fossradar.com/api/kb.json)，或把 `fossradar-mcp` 接到本地 Agent。发现数字与你的实测不符，那就是最好的 issue。

## 给工具作者

```markdown
[![FOSS Radar](https://fossradar.com/badges/<tool_id>.svg)](https://fossradar.com/en/workbench/<tool_id>.html)
```

徽章是构建期生成的静态 SVG，右侧显示实测启动开销与证据等级。把它指向工作台详情页，读者点开即可看到测量版本、日期与复现命令。想换掉徽章上的数字，就提交一条可复现的测量——不是改图片。

## 接口速查

| 用途 | 地址 |
| --- | --- |
| 端点目录（含 CORS、计数、MCP 配置） | [`/api/v1/manifest.json`](https://fossradar.com/api/v1/manifest.json) |
| 字段权威 | [`/api/openapi.json`](https://fossradar.com/api/openapi.json) |
| 全量知识库 | [`/api/kb.json`](https://fossradar.com/api/kb.json) |
| 单工具详情 | [`/api/v1/tools/{tool_id}.json`](https://fossradar.com/api/v1/tools/impeccable.json) |
| 场景检索 / 预算体检 | `/api/v1/search` · `/api/v1/check`（边缘端点，规则见集成指南） |
| AI 检索入口 | [`/llms.txt`](https://fossradar.com/llms.txt) · [`/llms-full.txt`](https://fossradar.com/llms-full.txt) |
| 单工具 Markdown 档案 | `/workbench/{tool_id}.md` · `/en/workbench/{tool_id}.md` |

## 验证原则

1. **实测 > 文档 > 传闻**。`hands_on`（探针在干净环境量过）与 `official_docs`（依据官方文档）在数据里是两个值，在文章与徽章里也必须是两个值，不允许混用或升级表述。
2. **只读**。探针读 Git 跟踪的源码与清单，不启动被审程序、不装它的依赖、不发 MCP 请求、不改 Agent 配置——所以它可以放心跑在 CI 里，也敢公开方法。
3. **可复现**。环境（OS、Python、tokenizer、`cl100k_base`）、固定提交、脚本、结果文件四件套齐全；tokenizer 不可用时探针会把该段标注为 `heuristic round(chars / 4)` 回退，不冒充精确值。
4. **未测不是零**。`metrics.startup_tokens: null` 表示该指标没量过（`hands_on` 只代表探针覆盖过），任何预算结论都必须显式排除它，而不是按 0 计入。
5. **单一事实源**。页面、JSON、徽章、MCP 返回都由 `data/` 派生；要改结论就改数据源并重新构建。

## 授权

`fossradar-mcp` 与构建脚本以 **MIT** 授权（见 [`mcp-server/pyproject.toml`](./mcp-server/pyproject.toml)）。工具条目里的 `license` 字段记录的是**被收录项目自身**的授权，不是本站的授权。引用站点数据时保留 canonical URL、`measured_version` 与 `measured_at` 即可自由使用。

## 联系

- 数据错误、收录建议、悬赏认领：开 issue（模板见 [`.github/ISSUE_TEMPLATE/`](./.github/ISSUE_TEMPLATE/)）
- 集成问题：先读 [`docs/API_AND_MCP_INTEGRATION.md`](./docs/API_AND_MCP_INTEGRATION.md)，里面写了回退策略与字段权威
- 本站为独立运营的纯静态站点，无账号与交易，与名称相近的其他站点无隶属关系