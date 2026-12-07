# FossRadar Lab (`fossradar-lab`)

Public reproducible benchmark scripts, raw verification outputs, and community contribution hub for **[OpenSource Radar / 开源好物雷达 (fossradar.com)](https://fossradar.com/)**.

> **Transparency Note**: The main static site deployment repository stays private to protect CI automation secrets, while all reproducible benchmark scripts, raw verification datasets, and public errata/submissions live openly here.

---

## What Lives Here / 本仓库内容

| Directory / Entry | Purpose |
|---|---|
| `benchmarks/agent-skills-token-audit/` | Reproducible Python scripts & raw JSON/CSV data ([raw JSON](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/agent-skills-token-audit/results_2026-12-07.json)) for the [7-Repo Agent Skills Token, 1,536-Char Truncation & Hooks Audit](https://fossradar.com/comparisons/2026-12-06-agent-skills-token-hook-audit) |
| `benchmarks/windows-signature-check/` | Read-only PowerShell verification scripts & raw Authenticode/SHA-256 outputs ([raw JSON](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/windows-signature-check/results_2026-12-07.json)) for Windows desktop/CLI tools reviewed on [fossradar.com](https://fossradar.com/comparisons/2026-12-06-cleaner-alternatives) |
| `benchmarks/toolchain-probe/` | Reusable read-only Python probe & pinned-commit MCP/CLI schema audits (`context7-mcp`, `mcp-filesystem`, `mcp-memory`, `mcp-sequential-thinking`, `claude-code-router`) ([raw JSON](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/toolchain-probe/results_2026-12-07.json) · [raw CSV](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/toolchain-probe/results_2026-12-07.csv)) |
| `mcp-server/` | Zero-dependency Python stdio MCP Server (`fossradar-mcp` v0.3.0) exposing 6 read-only decision tools (`search_toolchain`, `check_stack_conflicts`, `recommend_stack`, `compare_token_leaderboard`, `get_tool_dossier`, `list_replaces`) |
| [GitHub Issues](https://github.com/Nnn0324-max/fossradar-lab/issues/new/choose) | Zero-friction public intake for project suggestions, factual errata, and community macOS/Linux/Windows hands-on test reports |

---

## How to Participate / 参与共建

You do not need an account on `fossradar.com` (it is a purely static site with no logins or tracking). Use GitHub Issues here directly:

1. **Submit an Open-Source Project / 提交开源项目推荐** → [Open Project Submission Form](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-project.yml)
2. **Report an Error or Outdated Version / 报告文章勘误或版本过期** → [Open Errata Form](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=report-error.yml)
3. **Contribute a Hands-On Check (macOS / Linux / Windows) / 贡献真机实测结果** → [Open Hands-On Report Form](https://github.com/Nnn0324-max/fossradar-lab/issues/new?template=submit-hands-on.yml)

---

## Verification Principles / 实测与诚实原则

- **Strict Evidence Separation**: Every guide on [fossradar.com](https://fossradar.com/) separates genuine local execution (`hands_on`) from documentation-only compilation (`official_docs`) and unverified items (`unverified`).
- **Non-Destructive & Isolated**: Benchmark scripts run read-only or inside isolated temporary directories and never modify real user configs or disks.
- **Editorial Independence**: Sponsored or affiliate links (if present) are always explicitly disclosed and never influence technical verdicts or benchmark conclusions. See [fossradar.com/disclaimer](https://fossradar.com/disclaimer) and [fossradar.com/about](https://fossradar.com/about).

## License

Benchmark scripts and documentation in this repository are released under the [MIT License](LICENSE). Third-party open-source projects referenced in benchmarks remain subject to their respective upstream licenses.
