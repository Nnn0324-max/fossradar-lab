# Agent Skills token and listing audit

> 中文概要：固定检出七个官方源码仓库，逐份计算技能元数据、正文、描述长度分布与跨仓精确重名。脚本只读取技能文本。

`results_2026-12-07.json` and `results_2026-12-07.csv` summarize the fixed revisions below. The primary inventory has 379 skills. The all-tracked inventory adds packaging copies, translations, templates, and repository-maintenance skills for 1,160 total records.

## Reproduce

Use Git, Python 3.10 or newer, PyYAML 6.0.3, and tiktoken 0.12.0. The benchmark ran with Python 3.12.10. Fetching the checkouts, packages, and tokenizer vocabulary initially needs network access. The scan reads local files without importing or running code from the audited repositories.

| Checkout directory | Upstream | Commit |
|---|---|---|
| `superpowers` | [obra/superpowers](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7) | `22f0b463e7a5e579904dd6211a520321035526f7` |
| `ecc` | [affaan-m/ECC](https://github.com/affaan-m/ECC/tree/4adeee6732a12d1540f49a4d50a38ce8c97f9a53) | `4adeee6732a12d1540f49a4d50a38ce8c97f9a53` |
| `ui-ux-pro-max` | [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/a38d04c3d5c298c851dbe5e6ee1965ee3de42cb5) | `a38d04c3d5c298c851dbe5e6ee1965ee3de42cb5` |
| `waza` | [tw93/Waza](https://github.com/tw93/Waza/tree/cf99ad7c39079bfe3f333f2e21a9b66de2b6400b) | `cf99ad7c39079bfe3f333f2e21a9b66de2b6400b` |
| `anthropic-skills` | [anthropics/skills](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0) | `c82f95bc9d46711013adb11f692bcd915f559ce0` |
| `cc-safety-net` | [kenryu42/cc-safety-net](https://github.com/kenryu42/cc-safety-net/tree/267e8d083eccd0512da3652c6b632bb20b33d2fd) | `267e8d083eccd0512da3652c6b632bb20b33d2fd` |
| `dcg` | [Dicklesworthstone/destructive_command_guard](https://github.com/Dicklesworthstone/destructive_command_guard/tree/bbeecbba5064f4e5936cd8746584b07272c338d3) | `bbeecbba5064f4e5936cd8746584b07272c338d3` |

From this benchmark directory, run the following PowerShell commands. Checkouts, dependencies, tokenizer cache, and output files go into a fresh temporary directory.

```powershell
$lab = (Get-Location).Path
$scratch = Join-Path $env:TEMP ("fossradar-bench-skills-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $scratch | Out-Null
Push-Location -LiteralPath $scratch
$repositories = [ordered]@{
    'superpowers' = @('obra/superpowers', '22f0b463e7a5e579904dd6211a520321035526f7')
    'ecc' = @('affaan-m/ECC', '4adeee6732a12d1540f49a4d50a38ce8c97f9a53')
    'ui-ux-pro-max' = @('nextlevelbuilder/ui-ux-pro-max-skill', 'a38d04c3d5c298c851dbe5e6ee1965ee3de42cb5')
    'waza' = @('tw93/Waza', 'cf99ad7c39079bfe3f333f2e21a9b66de2b6400b')
    'anthropic-skills' = @('anthropics/skills', 'c82f95bc9d46711013adb11f692bcd915f559ce0')
    'cc-safety-net' = @('kenryu42/cc-safety-net', '267e8d083eccd0512da3652c6b632bb20b33d2fd')
    'dcg' = @('Dicklesworthstone/destructive_command_guard', 'bbeecbba5064f4e5936cd8746584b07272c338d3')
}
foreach ($entry in $repositories.GetEnumerator()) {
    $directory = $entry.Key
    $repository, $revision = $entry.Value
    git init --quiet $directory
    if ($LASTEXITCODE) { throw "Cannot initialize $directory" }
    git -C $directory fetch --quiet --depth 1 "https://github.com/$repository.git" $revision
    if ($LASTEXITCODE) { throw "Cannot fetch $revision" }
    git -C $directory -c core.autocrlf=false checkout --quiet --detach FETCH_HEAD
    if ($LASTEXITCODE) { throw "Cannot check out $revision" }
}
python -B -m pip --disable-pip-version-check --no-cache-dir install --target audit-deps PyYAML==6.0.3 tiktoken==0.12.0
if ($LASTEXITCODE) { throw "Cannot install the audit dependencies" }
$env:PYTHONPATH = Join-Path $scratch audit-deps
$env:TIKTOKEN_CACHE_DIR = Join-Path $scratch token-cache
python -B -X utf8 (Join-Path $lab audit_skills.py) . --json-out actual.json --csv-out actual.csv
if ($LASTEXITCODE) { throw "Audit failed" }
Get-FileHash -Algorithm SHA256 actual.json, actual.csv
Pop-Location
```

Compare the resulting JSON and CSV with the committed results. Both formats use UTF-8 and LF. The JSON additionally shows longest entries, both cross-repository collision maps, and the individual Anthropic `frontend-design` measurement.

## Counting method

- Read Git-tracked `SKILL.md` files. For the primary inventory, select one-level folders under `skills/`, the UI UX Pro Max Claude bundle under `.claude/skills/`, or the root `SKILL.md` for dcg. The `all_tracked` inventory includes every tracked skill file at the same commits. The script checks each clone's revision and tracked-file state.
- Decode UTF-8 and normalize line endings to LF. Split at the first two YAML delimiters and omit the blank space immediately following the closing delimiter. Parse discovery fields with PyYAML. Measure metadata as `name + "\n" + description`. For the listing estimate, join nonempty `description` and `when_to_use` with one space before adding the name.
- For each segment, count UTF-8 bytes, Unicode characters, lines from `splitlines()`, and `o200k_base` tokens from `encode_ordinary()`. Sum the per-segment counts. Report description-only and combined-length distributions and compare literal skill names across repositories.
- Compare combined descriptions to Claude Code's default 1,536-character ceiling. The near-cap band begins at 1,229 characters, the first whole character at or above 80% of the ceiling. At the pinned revisions every skill is below that band.

## Listing pressure

Claude Code documents a separate total character budget that scales with model context at 1%. When the listing overflows, it retains the names and drops descriptions beginning with the least-invoked skills. A user can also set `skillOverrides` entries to `name-only`, adjust `skillListingBudgetFraction`, or set an explicit `SLASH_COMMAND_TOOL_CHAR_BUDGET`. [Claude Code listing budget](https://code.claude.com/docs/en/skills#skill-descriptions-are-cut-short)

At an illustrative explicit cap of 8,000 characters, the primary base metadata is 15.5 times the cap, and ECC alone is 13.4 times the cap. With the optional `when_to_use` fields, the full primary measure is 125,539 characters. These are source-text payload estimates before the host adds listing structure. The report uses a separate token encoding for comparison and does not predict Claude Code's exact retained entries.
