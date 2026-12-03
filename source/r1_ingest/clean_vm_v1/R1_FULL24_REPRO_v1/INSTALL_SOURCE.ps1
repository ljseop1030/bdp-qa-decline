# Windows PowerShell 5.1. Installs only host-side source files; no VM software.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$r1ExpectedRoot = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1'
$r1Work = 'C:\BigData\R1_Work'
$r1Base = Join-Path $r1Work 'R1_XML_BATCH_v1'
if ($PSScriptRoot -ine $r1ExpectedRoot) { throw "Extract this release to $r1ExpectedRoot first." }
$r1Pins = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'PINNED_PAYLOAD.json') -Raw | ConvertFrom-Json
if ($r1Pins.format -cne 'r1-full24-payload-pins-v1') { throw 'Unexpected source manifest.' }
$r1Archive = Join-Path $PSScriptRoot 'payload\R1_XML_BATCH_v1.zip'
if ((Get-FileHash -LiteralPath $r1Archive -Algorithm SHA256).Hash -ine $r1Pins.base_archive_sha256) {
    throw 'Original source ZIP checksum mismatch.'
}

function Confirm-R1File {
    param([string]$Root, $Entry)
    if ($Entry.path -match '(^[/\\]|(^|[/\\])\.\.([/\\]|$))') { throw 'Unsafe manifest path.' }
    $r1File = Join-Path $Root ($Entry.path -replace '/', '\')
    $r1Info = Get-Item -LiteralPath $r1File
    if ($r1Info.PSIsContainer -or ($r1Info.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
        $r1Info.Length -ne [long]$Entry.bytes -or
        (Get-FileHash -LiteralPath $r1File -Algorithm SHA256).Hash -ine $Entry.sha256) {
        throw "Existing source differs; no overwrite performed: $r1File"
    }
}

if (-not (Test-Path -LiteralPath $r1Base)) {
    $r1Stage = Join-Path $r1Work ('.R1_FULL24_INSTALL_' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $r1Stage | Out-Null
    Expand-Archive -LiteralPath $r1Archive -DestinationPath $r1Stage
    $r1StagedBase = Join-Path $r1Stage 'R1_XML_BATCH_v1'
    foreach ($r1Entry in $r1Pins.base_files) { Confirm-R1File -Root $r1StagedBase -Entry $r1Entry }
    if (Test-Path -LiteralPath $r1Base) { throw 'Destination appeared during installation; keep both directories for review.' }
    [IO.Directory]::Move($r1StagedBase, $r1Base)
    Remove-Item -LiteralPath $r1Stage
}
$r1BaseInfo = Get-Item -LiteralPath $r1Base
if (-not $r1BaseInfo.PSIsContainer -or ($r1BaseInfo.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw 'Source destination must be a regular directory.'
}
foreach ($r1Entry in $r1Pins.base_files) { Confirm-R1File -Root $r1Base -Entry $r1Entry }
foreach ($r1Entry in $r1Pins.hostfix_files) {
    $r1Payload = Join-Path $PSScriptRoot 'payload'
    Confirm-R1File -Root $r1Payload -Entry $r1Entry
    $r1Target = Join-Path $r1Base $r1Entry.path
    if (-not (Test-Path -LiteralPath $r1Target)) {
        Copy-Item -LiteralPath (Join-Path $r1Payload $r1Entry.path) -Destination $r1Target
    }
    Confirm-R1File -Root $r1Base -Entry $r1Entry
}
Unblock-File -LiteralPath (Join-Path $r1Base 'PREPARE_REMAINING_HOSTFIX1.ps1')
New-Item -ItemType Directory -Force -Path (Join-Path $r1Work 'xml') | Out-Null
Write-Host 'R1_FULL24_SOURCE_INSTALL=PASS'
Write-Host "R1_FULL24_SOURCE_DIRECTORY=$r1Base"
Write-Host 'R1_FULL24_DATA_RUN=NOT_STARTED_BY_INSTALLER'
