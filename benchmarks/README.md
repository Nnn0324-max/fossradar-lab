# Reproducible Benchmarks Directory

This directory stores standalone, read-only or sandboxed verification scripts alongside their raw machine-readable outputs (JSON/CSV) referenced by [fossradar.com](https://fossradar.com/).

## Planned & Active Benchmark Suites

1. **`agent-skills-token-audit/`** — Fixed-commit `tiktoken` (`o200k_base`) metadata/body token measurement, Anthropic 1,536-character description truncation scan, 1% skill listing budget squeeze analysis, and cross-repo skill name & PreToolUse/SessionStart hook collision audit.
2. **`windows-signature-check/`** — Read-only Windows `Get-AuthenticodeSignature` + GitHub Release SHA-256 integrity checks for open-source cleaners and AI coding desktop apps (MangoDisk, CC Switch, BleachBit, Krokiet).
