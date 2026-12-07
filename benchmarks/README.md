# Reproducible Benchmarks Directory

This directory stores standalone, read-only or sandboxed verification scripts alongside their raw machine-readable outputs (JSON/CSV) referenced by [fossradar.com](https://fossradar.com/).

## Planned & Active Benchmark Suites

1. **`agent-skills-token-audit/`** — Fixed-commit `tiktoken` (`o200k_base`) metadata/body token measurement, Anthropic 1,536-character description truncation scan, 1% skill listing budget squeeze analysis, and cross-repo skill name & PreToolUse/SessionStart hook collision audit.
2. **`windows-signature-check/`** — Read-only Windows `Get-AuthenticodeSignature` + GitHub Release SHA-256 integrity checks for open-source cleaners and AI coding desktop apps (MangoDisk, CC Switch, BleachBit, Krokiet).
3. **`toolchain-probe/`** — Reusable read-only Python probe (`probe_toolchain.py`) for static MCP tool-schema token footprints, skill metadata, and CLI router configs across pinned commits (`upstash/context7`, `modelcontextprotocol/servers` `filesystem`/`memory`/`sequentialthinking`, `musistudio/claude-code-router`). Raw data: [results_2026-12-07.json](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/toolchain-probe/results_2026-12-07.json) · [results_2026-12-07.csv](https://raw.githubusercontent.com/Nnn0324-max/fossradar-lab/main/benchmarks/toolchain-probe/results_2026-12-07.csv).
