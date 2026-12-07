# Windows Authenticode and SHA-256 benchmark

The 2026-12-07 run inspected official files for MangoDisk v2.1.2, CC Switch v4.0.49, Krokiet 12.0.2, and BleachBit 6.0.6 on Windows 11 Pro 26H2 build 26300 x64 with PowerShell 7.6.9.

`check_signatures.ps1` reads explicitly named files with `Get-FileHash -LiteralPath -Algorithm SHA256` and checks EXE, MSI, and DLL signatures with `Get-AuthenticodeSignature -LiteralPath`. It emits JSON or CSV to stdout. The script does not launch any payload, install anything, or change settings. ZIPs receive a hash and an Authenticode status of `NotApplicable`. Individual extracted programs have their own signature status.

## Reproduce

Use PowerShell 7.2 or later on Windows. From this benchmark directory, run the following. Each download URL and expected digest comes from the committed JSON results. BleachBit downloads use the publisher's download host and the checked-in digest values match both the GitHub Release API and the publisher's checksum list. The ZIP step extracts only the named members to a fresh temporary folder.

```powershell
$ErrorActionPreference = 'Stop'
$lab = (Get-Location).Path
$report = Get-Content -LiteralPath (Join-Path $lab 'results_2026-12-07.json') -Raw |
    ConvertFrom-Json
$scratch = Join-Path $env:TEMP ("fossradar-bench-signatures-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $scratch | Out-Null
$paths = @()

foreach ($row in ($report.results | Where-Object { -not $_.archive_member })) {
    $path = Join-Path $scratch $row.download_file
    Invoke-WebRequest -Uri $row.download_url -OutFile $path
    $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    if ($actual -ne $row.release_sha256) {
        throw "Release digest mismatch for $($row.download_file)"
    }
    $paths += $path
}

foreach ($row in ($report.results | Where-Object archive_member)) {
    $source = Join-Path $scratch $row.download_file
    $archive = [IO.Compression.ZipFile]::OpenRead($source)
    try {
        $member = $archive.GetEntry($row.archive_member)
        if ($null -eq $member -or $member.Name -ne $row.file) {
            throw "Missing expected ZIP member $($row.archive_member)"
        }
        $folder = Join-Path $scratch ($row.download_file + '.members')
        New-Item -ItemType Directory -Force -Path $folder | Out-Null
        $path = Join-Path $folder $member.Name
        [IO.Compression.ZipFileExtensions]::ExtractToFile($member, $path)
        $paths += $path
    } finally {
        $archive.Dispose()
    }
}

& (Join-Path $lab 'check_signatures.ps1') -LiteralPath $paths |
    Set-Content -LiteralPath (Join-Path $scratch 'actual.json') -Encoding utf8NoBOM
& (Join-Path $lab 'check_signatures.ps1') -LiteralPath $paths -Format Csv |
    Set-Content -LiteralPath (Join-Path $scratch 'actual.csv') -Encoding utf8NoBOM
```

Compare the measured rows by file name to the committed results. The committed JSON and CSV add product, version, download provenance, and expected release hashes. A ZIP member has a measured SHA-256 and inherits the download link from its archive. Published release hashes apply to the original downloads. [BleachBit publisher checksums](https://download.bleachbit.org/bleachbit-6.0.6-sha256sum.txt)

## Results

| Product | Windows assets tested | Result |
|---|---|---|
| MangoDisk v2.1.2 | Installer, portable EXE and CLI | All three `Valid`, signer Apowersoft Ltd |
| CC Switch v4.0.49 | x64 MSI and EXE within the x64 Portable ZIP | Both `NotSigned` |
| Krokiet 12.0.2 | Four standalone EXEs and `krokiet.exe` inside the all-backends ZIP | All five `NotSigned` |
| BleachBit 6.0.6 | Standard and English-only installers, plus `bleachbit.exe` and `bleachbit_console.exe` inside the portable ZIP | All four `Valid`, signer Andrew Ziem, with timestamp certificates |

Certificate dates are UTC. The timestamp fields report the timestamp certificate and its expiry. They do not report the instant at which a binary was signed. The Authenticode result records the trust verdict Windows returned during this inspection. This benchmark covers file provenance and Windows signature status. SmartScreen dialogs and installer behavior are outside its measured scope.
