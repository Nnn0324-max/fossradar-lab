#Requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [string[]]$LiteralPath,

    [ValidateSet('Json', 'Csv')]
    [string]$Format = 'Json'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Get-CertificateDateUtc {
    param([Nullable[datetime]]$Date)
    if ($null -ne $Date) {
        $Date.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ', [Globalization.CultureInfo]::InvariantCulture)
    }
}

$rows = @(foreach ($path in $LiteralPath) {
    $file = Get-Item -LiteralPath $path
    if ($file -isnot [IO.FileInfo]) {
        throw "Expected a file: $path"
    }

    $digest = Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256
    $row = [ordered]@{
        file                        = $file.Name
        bytes                       = $file.Length
        sha256                      = $digest.Hash.ToLowerInvariant()
        status                      = 'NotApplicable'
        signature_type              = $null
        status_message              = $null
        signer_subject              = $null
        signer_issuer               = $null
        signer_thumbprint           = $null
        signer_not_before_utc       = $null
        signer_not_after_utc        = $null
        timestamp_certificate      = $null
        timestamp_subject           = $null
        timestamp_issuer            = $null
        timestamp_not_after_utc     = $null
    }

    if ($file.Extension -in '.exe', '.msi', '.dll') {
        $signature = Get-AuthenticodeSignature -LiteralPath $file.FullName
        $row.status = $signature.Status.ToString()
        $row.signature_type = $signature.SignatureType.ToString()
        $row.status_message = $signature.StatusMessage.Replace($file.FullName, $file.Name)
        $row.timestamp_certificate = $null -ne $signature.TimeStamperCertificate
        if ($signer = $signature.SignerCertificate) {
            $row.signer_subject = $signer.Subject
            $row.signer_issuer = $signer.Issuer
            $row.signer_thumbprint = $signer.Thumbprint
            $row.signer_not_before_utc = Get-CertificateDateUtc $signer.NotBefore
            $row.signer_not_after_utc = Get-CertificateDateUtc $signer.NotAfter
        }
        if ($timestamp = $signature.TimeStamperCertificate) {
            $row.timestamp_subject = $timestamp.Subject
            $row.timestamp_issuer = $timestamp.Issuer
            $row.timestamp_not_after_utc = Get-CertificateDateUtc $timestamp.NotAfter
        }
    }
    [pscustomobject]$row
})

if ($Format -eq 'Csv') {
    $rows | ConvertTo-Csv -NoTypeInformation
} else {
    ConvertTo-Json -InputObject $rows -Depth 3
}
