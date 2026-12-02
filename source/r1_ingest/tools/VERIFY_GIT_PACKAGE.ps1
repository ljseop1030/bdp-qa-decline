# Requires Windows PowerShell 5.1 or PowerShell 7 and Git for index checks.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RepoPath,
    [switch]$CheckIndex,
    [switch]$FilesOnly
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

if ($CheckIndex -and $FilesOnly) { throw 'Choose CheckIndex or FilesOnly, not both.' }
$r1Root = (Get-Item -LiteralPath $RepoPath).FullName.TrimEnd([char[]]'\/')
$r1ManifestRelative = 'source/r1_ingest/GIT_FILE_MANIFEST.json'
$r1ManifestPath = Join-Path $r1Root $r1ManifestRelative
$r1Manifest = Get-Content -LiteralPath $r1ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($r1Manifest.format -ne 'r1-github-file-manifest-v1') { throw 'Unknown manifest format.' }
$r1Expected = @{}
$r1Expected[$r1ManifestRelative] = $true
$r1Count = 0

foreach ($r1Entry in $r1Manifest.files) {
    $r1Relative = [string]$r1Entry.path
    if ($r1Relative -notmatch '^(source/r1_ingest/|data_acquisition/selected24/)' -or
        $r1Relative -match '[\\:\x00]' -or $r1Relative -match '//|(^|/)\.\.?(/|$)') {
        throw "Invalid manifest path: $r1Relative"
    }
    if ($r1Expected.ContainsKey($r1Relative)) { throw "Duplicate manifest path: $r1Relative" }
    $r1Expected[$r1Relative] = $true
    $r1File = Join-Path $r1Root $r1Relative
    if (-not (Test-Path -LiteralPath $r1File -PathType Leaf)) { throw "Missing file: $r1Relative" }
    if ((Get-Item -LiteralPath $r1File).Length -ne [long]$r1Entry.bytes) { throw "Size mismatch: $r1Relative" }
    if ((Get-FileHash -LiteralPath $r1File -Algorithm SHA256).Hash -ine $r1Entry.sha256) {
        throw "SHA256 mismatch: $r1Relative"
    }
    $r1Count++
}

foreach ($r1Subtree in @('source/r1_ingest', 'data_acquisition/selected24')) {
    foreach ($r1Item in (Get-ChildItem -LiteralPath (Join-Path $r1Root $r1Subtree) -Force -Recurse)) {
        if (($r1Item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Links are not expected in this package: $($r1Item.FullName)"
        }
        if (-not $r1Item.PSIsContainer) {
            $r1Relative = $r1Item.FullName.Substring($r1Root.Length + 1).Replace('\', '/')
            if (-not $r1Expected.ContainsKey($r1Relative)) { throw "Unexpected R1 file: $r1Relative" }
        }
    }
}
Write-Output ('R1_GIT_FILES_SHA256=PASS files=' + $r1Count)

if (-not $FilesOnly) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git is not available.' }
    $r1GitRoot = & git -C $r1Root rev-parse --show-toplevel
    if ($LASTEXITCODE -ne 0) { throw 'RepoPath is not a Git working tree.' }
    if (([IO.Path]::GetFullPath([string]$r1GitRoot)).TrimEnd([char[]]'\/') -ine $r1Root) {
        throw 'RepoPath must be the repository root.'
    }
}

if ($CheckIndex) {
    # Compare object IDs rather than redirecting binary Git output through PS5.1.
    foreach ($r1Relative in ($r1Expected.Keys | Sort-Object)) {
        $r1WorkingBlob = & git -C $r1Root hash-object --no-filters -- $r1Relative
        if ($LASTEXITCODE -ne 0) { throw "Could not hash Git working file: $r1Relative" }
        $r1IndexBlob = & git -C $r1Root rev-parse --verify (':' + $r1Relative)
        if ($LASTEXITCODE -ne 0) { throw "File is not staged/tracked: $r1Relative" }
        if ([string]$r1WorkingBlob -cne [string]$r1IndexBlob) {
            throw "Git altered staged bytes or the index is stale: $r1Relative"
        }
    }
    $r1Staged = @(& git -C $r1Root diff --cached --name-only --diff-filter=ACDMRTUXB)
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged paths.' }
    foreach ($r1Changed in $r1Staged) {
        if (-not $r1Expected.ContainsKey([string]$r1Changed)) {
            throw "Unrelated or unexpected file is staged: $r1Changed"
        }
    }
    Write-Output ('R1_GIT_INDEX_BYTES=PASS files=' + $r1Expected.Count)
    Write-Output 'R1_GIT_STAGED_SCOPE=PASS'
}
Write-Output 'R1_GIT_PACKAGE=PASS'
