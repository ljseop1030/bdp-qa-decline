# Windows PowerShell 5.1. Host preparation is limited to unchanged archive members.
# XML interpretation, transformation, Spark and HDFS remain inside the course VM.
# Stop thresholds are capacity/time guards, not output-size or runtime estimates.
param([switch]$All24)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$r1KitRevision = 'R1_XML_BATCH_v1'
$r1HostPreparerRevision = 'R1_HOST_STATE_FIX_v1'
$r1HostPreparerSha = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
$r1KitDirectory = 'C:\BigData\R1_Work\R1_XML_BATCH_v1'
$r1ArchiveDirectory = 'C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis'
$r1XmlParent = 'C:\BigData\R1_Work\xml'
$r1StatePath = Join-Path $r1KitDirectory 'HOST_BATCH_STATE.json'
$r1ResultPath = Join-Path $r1KitDirectory 'HOST_BATCH_RESULT.json'
$r1LockPath = Join-Path $r1KitDirectory 'HOST_PREPARE.lock'
$r1Tar = Join-Path $env:SystemRoot 'System32\tar.exe'
$r1Names = [ordered]@{ posts = 'Posts.xml'; users = 'Users.xml'; votes = 'Votes.xml' }
$r1ExcludedSites = @('crafts.stackexchange.com', 'unix.stackexchange.com')
$r1Scope = 'remaining22'
$r1ExpectedCount = 22
if ($All24) {
    $r1ExcludedSites = @()
    $r1Scope = 'all24'
    $r1ExpectedCount = 24
}
$r1PlanNames = @()
$r1ExpectedSourceHash = 'd34877175e98acb6016dbf48d9bb35e40e699d6acdc4a2b4c46354f01a9493aa'
$r1ExpectedSelectionHash = '01b2deda003de7b4e4fa61f46349c73a1335b770cd1f47aac4a731f081297f24'
[long]$r1MinimumStartFree = 20GB
[long]$r1FreeReserve = 8GB
[long]$r1MaximumXmlBytes = 12GB
$r1ExtractionLimitSeconds = 1800
$r1Utf8 = New-Object System.Text.UTF8Encoding($false)
$r1BatchTimer = [Diagnostics.Stopwatch]::StartNew()
$r1PreparationId = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '_' + [guid]::NewGuid().ToString('N')
$r1Completed = @()
$r1Receipts = @()
$r1CurrentSite = $null
$r1CurrentPhase = 'PRECHECK'
$r1ActiveStage = $null
$r1Drive = $null
$r1BatchLock = $null

function Write-R1AtomicJson {
    param([string]$Path, $Value)
    $r1Temporary = $Path + '.tmp_' + [guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($r1Temporary, ($Value | ConvertTo-Json -Depth 12), $r1Utf8)
    # A same-volume rename/replace makes every visible state a complete JSON file.
    # Explicit nonempty backup path avoids PowerShell null-to-string conversion.
    # The .previous file holds one prior version on the same volume.
    # Brief read handles from the VM may delay Windows replacement; retry for 2 s.
    for ($r1Attempt = 0; $r1Attempt -lt 10; $r1Attempt++) {
        try {
            if ([IO.File]::Exists($Path)) { [IO.File]::Replace($r1Temporary, $Path, ($Path + '.previous')) }
            else { [IO.File]::Move($r1Temporary, $Path) }
            return
        }
        catch {
            if ($r1Attempt -eq 9) { throw }
            Start-Sleep -Milliseconds 200
        }
    }
}

function Update-R1HostState {
    param([string]$State = 'RUNNING', [string]$ErrorText = $null, $Progress = $null)
    $r1Free = $null
    if ($null -ne $r1Drive) { $r1Free = $r1Drive.AvailableFreeSpace }
    $r1Value = [ordered]@{
        format = 'r1-host-batch-state-v1'
        batch_revision = $r1KitRevision
        host_preparer_revision = $r1HostPreparerRevision
        host_preparer_sha256 = $r1HostPreparerSha
        preparation_id = $r1PreparationId
        state = $State
        phase = $r1CurrentPhase
        site = $r1CurrentSite
        completed_sites = @($r1Completed)
        completed_count = @($r1Completed).Count
        scope = $r1Scope
        expected_sites = @($r1PlanNames)
        expected_count = $r1ExpectedCount
        updated_at = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        elapsed_seconds = [math]::Round($r1BatchTimer.Elapsed.TotalSeconds, 3)
        free_bytes = $r1Free
        active_stage = $r1ActiveStage
        error = $ErrorText
        progress = $Progress
    }
    Write-R1AtomicJson -Path $r1StatePath -Value $r1Value
}

function Get-R1SelectedXmlBytes {
    param([string]$Directory)
    [long]$r1Total = 0
    foreach ($r1Member in $r1Names.Values) {
        $r1Candidate = Join-Path $Directory $r1Member
        if (Test-Path -LiteralPath $r1Candidate) {
            $r1Current = Get-Item -LiteralPath $r1Candidate
            if ($r1Current.PSIsContainer -or
                ($r1Current.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Unexpected extraction target: $r1Candidate"
            }
            $r1Total += $r1Current.Length
        }
    }
    return $r1Total
}

function Confirm-R1Archive {
    param([string]$Archive, [long]$ExpectedBytes, [string]$ExpectedHash)
    $r1ArchiveItem = Get-Item -LiteralPath $Archive
    if ($r1ArchiveItem.PSIsContainer -or
        ($r1ArchiveItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
        $r1ArchiveItem.Length -ne $ExpectedBytes -or
        (Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash -ine $ExpectedHash) {
        throw "Source archive identity differs from the fixed 2024-04-02 snapshot: $Archive"
    }
}

function Confirm-R1ExistingInput {
    param([string]$Directory, [string]$Site, [long]$ExpectedBytes, [string]$ExpectedHash)
    $r1DirectoryItem = Get-Item -LiteralPath $Directory
    if (-not $r1DirectoryItem.PSIsContainer -or
        ($r1DirectoryItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Existing input directory is not a regular directory: $Directory"
    }
    $r1Existing = Get-Content -LiteralPath (Join-Path $Directory 'INPUT_MANIFEST.json') -Raw | ConvertFrom-Json
    if ($r1Existing.format -ne 'r1-host-xml-input-v1' -or $r1Existing.site -ne $Site -or
        $r1Existing.dump_date -ne '2024-04-02' -or $r1Existing.archive_sha256 -ne $ExpectedHash -or
        $r1Existing.archive_bytes -ne $ExpectedBytes) {
        throw "Existing input manifest differs; refusing overwrite: $Site"
    }
    if (@($r1Existing.tables.PSObject.Properties).Count -ne 3) {
        throw "Existing manifest must contain exactly three tables: $Site"
    }
    foreach ($r1Table in $r1Names.Keys) {
        $r1Item = $r1Existing.tables.$r1Table
        $r1Path = Join-Path $Directory $r1Names[$r1Table]
        $r1File = Get-Item -LiteralPath $r1Path
        if ($r1Item.file -cne $r1Names[$r1Table] -or $r1File.PSIsContainer -or
            ($r1File.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or
            $r1File.Length -le 0 -or $r1File.Length -ne $r1Item.bytes -or
            (Get-FileHash -LiteralPath $r1Path -Algorithm SHA256).Hash -ine $r1Item.sha256) {
            throw "Existing XML identity differs: $Site $r1Table"
        }
    }
    return $r1Existing
}

function Prepare-R1Site {
    param([string]$Site, [long]$ExpectedBytes, [string]$ExpectedHash, [string]$ToolVersion)
    $r1SiteTimer = [Diagnostics.Stopwatch]::StartNew()
    $r1Archive = Join-Path $r1ArchiveDirectory ($Site + '.7z')
    $r1Final = Join-Path $r1XmlParent $Site
    $script:r1CurrentSite = $Site
    $script:r1ActiveStage = $null
    $script:r1CurrentPhase = 'VERIFY_SOURCE_ARCHIVE'
    Update-R1HostState
    Write-Host "R1_HOST_SITE=$Site"
    Confirm-R1Archive -Archive $r1Archive -ExpectedBytes $ExpectedBytes -ExpectedHash $ExpectedHash

    if (Test-Path -LiteralPath $r1Final) {
        $script:r1CurrentPhase = 'VERIFY_EXISTING_XML'
        Update-R1HostState
        $r1Existing = Confirm-R1ExistingInput -Directory $r1Final -Site $Site -ExpectedBytes $ExpectedBytes -ExpectedHash $ExpectedHash
        Write-Host "R1_HOST_XML_EXTRACTION=VERIFIED_REUSE site=$Site"
        return [ordered]@{
            site = $Site
            directory = $r1Final
            outcome = 'VERIFIED_REUSE'
            manifest_sha256 = (Get-FileHash -LiteralPath (Join-Path $r1Final 'INPUT_MANIFEST.json') -Algorithm SHA256).Hash.ToLowerInvariant()
            observed_xml_bytes = (Get-R1SelectedXmlBytes -Directory $r1Final)
            invocation_seconds = [math]::Round($r1SiteTimer.Elapsed.TotalSeconds, 3)
            verified_at_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        }
    }

    [long]$r1FreeBefore = $r1Drive.AvailableFreeSpace
    Write-Host "R1_HOST_FREE_BYTES=$r1FreeBefore"
    if ($r1FreeBefore -lt $r1MinimumStartFree) {
        throw 'New extraction requires at least 20 GiB free; this is a safety budget, not an XML size estimate.'
    }
    $script:r1CurrentPhase = 'LIST_ARCHIVE_MEMBERS'
    Update-R1HostState
    $r1Members = @(& $r1Tar -tf $r1Archive)
    if ($LASTEXITCODE -ne 0) { throw "Archive listing failed: $Site" }
    foreach ($r1Name in $r1Names.Values) {
        if (@($r1Members | Where-Object { $_ -ceq $r1Name }).Count -ne 1) {
            throw "Expected exactly one unchanged member: $Site $r1Name"
        }
    }

    $r1Stage = Join-Path $r1XmlParent ($Site + '.extracting_' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $r1Stage | Out-Null
    $script:r1ActiveStage = $r1Stage
    $script:r1CurrentPhase = 'EXTRACTING_UNCHANGED_XML'
    Update-R1HostState
    Write-Host "R1_HOST_EXTRACTING=$r1Archive"
    Write-Host "R1_HOST_EXTRACTION_STAGE=$r1Stage"

    # Source/site/stage paths are fixed or constrained below and contain no quotes.
    # This runs tar.exe directly, not through cmd.exe or a shell expression.
    $r1StartInfo = New-Object System.Diagnostics.ProcessStartInfo
    $r1StartInfo.FileName = $r1Tar
    $r1StartInfo.Arguments = '-xf "' + $r1Archive + '" -C "' + $r1Stage + '" Posts.xml Users.xml Votes.xml'
    $r1StartInfo.UseShellExecute = $false
    $r1StartInfo.CreateNoWindow = $true
    $r1StartInfo.RedirectStandardOutput = $true
    $r1StartInfo.RedirectStandardError = $true
    $r1Process = New-Object System.Diagnostics.Process
    $r1Process.StartInfo = $r1StartInfo
    $r1Started = $false
    $r1StdoutTask = $null
    $r1StderrTask = $null
    $r1Failure = $null
    $r1ExitCode = $null
    $r1ExtractStartedUtc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
    $r1ExtractionTimer = [Diagnostics.Stopwatch]::StartNew()
    $r1LastProgress = -15.0

    try {
        $r1Started = $r1Process.Start()
        if (-not $r1Started) { throw 'Could not start the owned tar.exe process.' }
        $r1StdoutTask = $r1Process.StandardOutput.ReadToEndAsync()
        $r1StderrTask = $r1Process.StandardError.ReadToEndAsync()
        while (-not $r1Process.WaitForExit(1000)) {
            $r1Elapsed = $r1ExtractionTimer.Elapsed.TotalSeconds
            [long]$r1CurrentFree = $r1Drive.AvailableFreeSpace
            [long]$r1CurrentXmlBytes = Get-R1SelectedXmlBytes -Directory $r1Stage
            if ($r1CurrentFree -lt $r1FreeReserve) { throw 'Extraction stopped: host free-space reserve fell below 8 GiB.' }
            if ($r1CurrentXmlBytes -gt $r1MaximumXmlBytes) { throw 'Extraction stopped: selected XML exceeded the explicit 12 GiB extraction budget.' }
            if ($r1Elapsed -ge $r1ExtractionLimitSeconds) { throw 'Extraction stopped at the 1800-second limit; this incomplete attempt does not prove a bad archive.' }
            if ($r1Elapsed - $r1LastProgress -ge 15.0) {
                $r1Progress = [ordered]@{ elapsed_seconds = [math]::Round($r1Elapsed, 3); xml_bytes = $r1CurrentXmlBytes; free_bytes = $r1CurrentFree }
                Update-R1HostState -Progress $r1Progress
                Write-Host ('R1_HOST_EXTRACT_PROGRESS site={0} elapsed_seconds={1} xml_bytes={2} free_bytes={3}' -f $Site, ([math]::Round($r1Elapsed, 1)), $r1CurrentXmlBytes, $r1CurrentFree)
                $r1LastProgress = $r1Elapsed
            }
        }
        $r1Process.WaitForExit()
        $r1Process.Refresh()
        $r1ExitCode = $r1Process.ExitCode
        if ($r1ExitCode -ne 0) { throw "tar.exe exited with $r1ExitCode; see EXTRACT_STDERR.log in the retained stage." }
        if ($r1Drive.AvailableFreeSpace -lt $r1FreeReserve) { throw 'Host free-space reserve is below 8 GiB after extraction.' }
        if ((Get-R1SelectedXmlBytes -Directory $r1Stage) -gt $r1MaximumXmlBytes) { throw 'Selected XML exceeded the explicit 12 GiB extraction budget.' }
    }
    catch { $r1Failure = $_ }
    finally {
        # Only this owned Process is stopped; unrelated tar.exe processes are untouched.
        if ($r1Started -and -not $r1Process.HasExited) {
            try {
                $r1Process.Kill()
                if (-not $r1Process.WaitForExit(10000)) { throw 'Owned tar process did not exit after termination.' }
            }
            catch {
                if ($null -eq $r1Failure) { $r1Failure = $_ }
                else { Write-Warning ('Could not confirm owned tar termination: ' + $_.Exception.Message) }
            }
        }
        $r1ExtractionTimer.Stop()
        if ($r1Started -and $r1Process.HasExited) {
            $r1Process.Refresh()
            $r1ExitCode = $r1Process.ExitCode
            if ($null -ne $r1StdoutTask) { [IO.File]::WriteAllText((Join-Path $r1Stage 'EXTRACT_STDOUT.log'), $r1StdoutTask.Result, $r1Utf8) }
            if ($null -ne $r1StderrTask) { [IO.File]::WriteAllText((Join-Path $r1Stage 'EXTRACT_STDERR.log'), $r1StderrTask.Result, $r1Utf8) }
        }
        $r1Process.Dispose()
    }
    $r1ExtractSeconds = [math]::Round($r1ExtractionTimer.Elapsed.TotalSeconds, 3)
    Write-Host "R1_HOST_EXTRACTION_SECONDS=$r1ExtractSeconds"
    Write-Host "R1_HOST_TAR_EXIT=$r1ExitCode"
    if ($null -ne $r1Failure) { throw $r1Failure }

    $script:r1CurrentPhase = 'VERIFY_EXTRACTED_BYTES'
    Update-R1HostState
    Confirm-R1Archive -Archive $r1Archive -ExpectedBytes $ExpectedBytes -ExpectedHash $ExpectedHash
    $r1Tables = [ordered]@{}
    [long]$r1TotalXmlBytes = 0
    foreach ($r1Table in $r1Names.Keys) {
        $r1Name = $r1Names[$r1Table]
        $r1Path = Join-Path $r1Stage $r1Name
        $r1File = Get-Item -LiteralPath $r1Path
        if ($r1File.PSIsContainer -or $r1File.Length -le 0 -or
            ($r1File.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Invalid extracted regular file: $Site $r1Name"
        }
        $r1Tables[$r1Table] = [ordered]@{
            file = $r1Name
            bytes = $r1File.Length
            sha256 = (Get-FileHash -LiteralPath $r1Path -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        $r1TotalXmlBytes += $r1File.Length
        Update-R1HostState
    }
    [long]$r1FreeAfter = $r1Drive.AvailableFreeSpace
    if ($r1FreeAfter -lt $r1FreeReserve) { throw 'Host free-space reserve fell below 8 GiB before input publication.' }
    $r1Receipt = [ordered]@{
        format = 'r1-host-xml-input-v1'
        site = $Site
        dump_date = '2024-04-02'
        archive_file = $r1Archive
        archive_bytes = $ExpectedBytes
        archive_sha256 = $ExpectedHash
        host_preparer_revision = $r1HostPreparerRevision
        host_preparer_sha256 = $r1HostPreparerSha
        extraction_tool = $ToolVersion
        extraction_started_at_utc = $r1ExtractStartedUtc
        extracted_at_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        extraction_elapsed_seconds = $r1ExtractSeconds
        preparation_to_receipt_seconds = [math]::Round($r1SiteTimer.Elapsed.TotalSeconds, 3)
        extraction_exit_code = $r1ExitCode
        observed_xml_bytes = $r1TotalXmlBytes
        capacity_policy = [ordered]@{
            description = 'OPERATIONAL_STOP_THRESHOLDS_NOT_SIZE_ESTIMATES'
            minimum_start_free_bytes = $r1MinimumStartFree
            minimum_remaining_free_bytes = $r1FreeReserve
            maximum_selected_xml_bytes = $r1MaximumXmlBytes
            observed_free_before_bytes = $r1FreeBefore
            observed_free_after_bytes = $r1FreeAfter
        }
        policy = 'UNCHANGED_ARCHIVE_MEMBERS_ONLY_NO_XML_INTERPRETATION'
        batch_preparation_id = $r1PreparationId
        tables = $r1Tables
    }
    [IO.File]::WriteAllText((Join-Path $r1Stage 'INPUT_MANIFEST.json'), ($r1Receipt | ConvertTo-Json -Depth 8), $r1Utf8)
    [IO.Directory]::Move($r1Stage, $r1Final)
    $script:r1ActiveStage = $null
    Write-Host "R1_HOST_XML_EXTRACTION=PASS site=$Site"
    Write-Host "R1_HOST_XML_DIRECTORY=$r1Final"
    return [ordered]@{
        site = $Site
        directory = $r1Final
        outcome = 'EXTRACTED'
        manifest_sha256 = (Get-FileHash -LiteralPath (Join-Path $r1Final 'INPUT_MANIFEST.json') -Algorithm SHA256).Hash.ToLowerInvariant()
        observed_xml_bytes = $r1TotalXmlBytes
        extraction_seconds = $r1ExtractSeconds
        invocation_seconds = [math]::Round($r1SiteTimer.Elapsed.TotalSeconds, 3)
        verified_at_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
    }
}

if (-not (Test-Path -LiteralPath $r1KitDirectory -PathType Container)) { throw "Unzip the complete kit first: $r1KitDirectory" }
try {
    $r1BatchLock = [IO.File]::Open($r1LockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
}
catch { throw ('Could not acquire the exclusive host preparation lock. An existing preparation may still be running; otherwise inspect file access. ' + $_.Exception.Message) }

try {
    # Exercise the actual Windows replacement branch before touching archive input.
    # Keep these tiny probe files as evidence; the same-path backup is overwritten.
    $r1BaseScript = Join-Path $r1KitDirectory 'PREPARE_REMAINING.ps1'
    if ((Get-FileHash -LiteralPath $r1BaseScript -Algorithm SHA256).Hash -ine 'ee9b9fd6589fe8cc77f228bb6d742dee2d443a3e03848438fe55d3db3de14b85') {
        throw 'Original batch script identity changed. Keep the original release intact.'
    }
    $r1Probe = Join-Path $r1KitDirectory ('HOST_STATE_REPLACE_TEST_' + [guid]::NewGuid().ToString('N') + '.json')
    Write-R1AtomicJson -Path $r1Probe -Value ([ordered]@{ iteration = 1; test = 'HOST_STATE_ONLY' })
    Write-R1AtomicJson -Path $r1Probe -Value ([ordered]@{ iteration = 2; test = 'HOST_STATE_ONLY' })
    Write-R1AtomicJson -Path $r1Probe -Value ([ordered]@{ iteration = 3; test = 'HOST_STATE_ONLY' })
    $r1ProbeCurrent = Get-Content -LiteralPath $r1Probe -Raw | ConvertFrom-Json
    $r1ProbePrevious = Get-Content -LiteralPath ($r1Probe + '.previous') -Raw | ConvertFrom-Json
    if ($r1ProbeCurrent.iteration -ne 3 -or $r1ProbePrevious.iteration -ne 2 -or
        $r1ProbeCurrent.test -cne 'HOST_STATE_ONLY' -or $r1ProbePrevious.test -cne 'HOST_STATE_ONLY') {
        throw 'Host state replacement self-test did not preserve current and previous JSON values.'
    }
    Write-Host 'R1_HOST_STATE_REPLACE_TEST=PASS'
    Write-Host "R1_HOST_PREPARER_REVISION=$r1HostPreparerRevision"
    Write-Host "R1_HOST_PREPARER_SHA256=$r1HostPreparerSha"
    Update-R1HostState
    if ($PSScriptRoot -ine $r1KitDirectory) { throw "Run the script from its fixed kit directory: $r1KitDirectory" }
    if (-not (Test-Path -LiteralPath $r1Tar -PathType Leaf)) { throw 'Windows built-in tar.exe was not found.' }
    $r1SourcePath = Join-Path $r1KitDirectory 'source_manifest.original.json'
    $r1SelectionPath = Join-Path $r1KitDirectory 'selected_sites.json'
    if ((Get-FileHash -LiteralPath $r1SourcePath -Algorithm SHA256).Hash -ine $r1ExpectedSourceHash -or
        (Get-FileHash -LiteralPath $r1SelectionPath -Algorithm SHA256).Hash -ine $r1ExpectedSelectionHash) {
        throw 'Pinned source manifest or selected-sites bytes differ; stop without extracting.'
    }
    $r1Sources = (Get-Content -LiteralPath $r1SourcePath -Raw | ConvertFrom-Json).sources
    $r1Selection = (Get-Content -LiteralPath $r1SelectionPath -Raw | ConvertFrom-Json).sites
    $r1SelectedNames = @($r1Selection.PSObject.Properties | ForEach-Object { $_.Name })
    if ($r1SelectedNames.Count -ne 24) { throw 'Expected exactly 24 selected sites.' }
    $r1Plan = @($r1SelectedNames | Where-Object { $r1ExcludedSites -cnotcontains $_ } | ForEach-Object {
        $r1PlanSite = $_
        if ($r1PlanSite -cnotmatch '^[a-z0-9]+(?:\.[a-z0-9]+)+$') { throw 'Unsafe source hostname.' }
        $r1Source = $r1Sources.$r1PlanSite
        if ($r1Source.sha256 -cnotmatch '^[0-9a-f]{64}$' -or [long]$r1Source.bytes -le 0) { throw 'Invalid pinned archive identity.' }
        [PSCustomObject]@{ site = $r1PlanSite; bytes = [long]$r1Source.bytes; sha256 = [string]$r1Source.sha256 }
    } | Sort-Object -Property @{ Expression = { $_.bytes }; Descending = $true }, @{ Expression = { $_.site }; Descending = $false })
    if ($r1Plan.Count -ne $r1ExpectedCount) { throw "Expected exactly $r1ExpectedCount planned sites." }
    $r1PlanNames = @($r1Plan | ForEach-Object { $_.site })
    # Fail early if any required archive is absent. Content hashes are checked per site.
    foreach ($r1PlanEntry in $r1Plan) {
        $r1RequiredArchive = Join-Path $r1ArchiveDirectory ($r1PlanEntry.site + '.7z')
        if (-not (Test-Path -LiteralPath $r1RequiredArchive -PathType Leaf) -or
            (Get-Item -LiteralPath $r1RequiredArchive).Length -ne $r1PlanEntry.bytes) {
            throw "Missing or wrong-sized selected source archive: $r1RequiredArchive"
        }
    }
    $r1ToolVersion = @(& $r1Tar --version)
    if ($LASTEXITCODE -ne 0) { throw 'Could not run Windows tar.exe.' }
    $r1DriveRoot = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($r1XmlParent))
    $r1Drive = New-Object System.IO.DriveInfo -ArgumentList $r1DriveRoot
    if (-not $r1Drive.IsReady) { throw "Input storage drive is not ready: $r1DriveRoot" }
    New-Item -ItemType Directory -Force -Path $r1XmlParent | Out-Null
    Write-Host "R1_HOST_BATCH_STARTED=$($r1ExpectedCount)_SITES"
    Write-Host "R1_HOST_SCOPE=$r1Scope"
    Write-Host "R1_HOST_BATCH_STATE=$r1StatePath"
    Write-Host 'R1_HOST_KEEP_THIS_POWERSHELL_OPEN=YES'
    foreach ($r1PlanEntry in $r1Plan) {
        $r1ReceiptSummary = Prepare-R1Site -Site $r1PlanEntry.site -ExpectedBytes $r1PlanEntry.bytes -ExpectedHash $r1PlanEntry.sha256 -ToolVersion ($r1ToolVersion -join ' ')
        $r1Receipts += $r1ReceiptSummary
        $r1Completed += $r1PlanEntry.site
        $r1CurrentPhase = 'SITE_READY'
        Update-R1HostState
        Write-Host ('R1_HOST_READY_SITES={0}/{1}' -f $r1Completed.Count, $r1ExpectedCount)
    }
    $r1CurrentPhase = 'COMPLETE'
    $r1CurrentSite = $null
    $r1Result = [ordered]@{
        format = 'r1-host-batch-result-v1'
        batch_revision = $r1KitRevision
        host_preparer_revision = $r1HostPreparerRevision
        host_preparer_sha256 = $r1HostPreparerSha
        preparation_id = $r1PreparationId
        state = 'COMPLETE'
        scope = $r1Scope
        sites = @($r1Completed)
        source_manifest_sha256 = $r1ExpectedSourceHash
        selection_sha256 = $r1ExpectedSelectionHash
        elapsed_seconds = [math]::Round($r1BatchTimer.Elapsed.TotalSeconds, 3)
        free_bytes_after = $r1Drive.AvailableFreeSpace
        finished_at_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        receipts = @($r1Receipts)
    }
    Write-R1AtomicJson -Path $r1ResultPath -Value $r1Result
    Update-R1HostState -State 'COMPLETE'
    Write-Host 'R1_HOST_BATCH_RESULT=COMPLETE'
    Write-Host ('R1_HOST_READY_SITES={0}/{1}' -f $r1Completed.Count, $r1ExpectedCount)
    Write-Host "R1_HOST_RESULT_FILE=$r1ResultPath"
}
catch {
    $r1OriginalFailure = $_
    try { Update-R1HostState -State 'STOPPED_REVIEW_REQUIRED' -ErrorText $r1OriginalFailure.Exception.Message }
    catch { Write-Warning ('Could not update host state: ' + $_.Exception.Message) }
    Write-Host 'R1_HOST_BATCH_RESULT=STOPPED_REVIEW_REQUIRED'
    Write-Host "R1_HOST_ERROR=$($r1OriginalFailure.Exception.Message)"
    throw $r1OriginalFailure
}
finally {
    $r1BatchTimer.Stop()
    if ($null -ne $r1BatchLock) { $r1BatchLock.Dispose() }
}
