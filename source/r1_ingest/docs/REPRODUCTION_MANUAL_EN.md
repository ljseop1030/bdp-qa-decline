# R1 full-24 reproduction manual

**Package location (updated 3 December 2026):** Download the [runnable ZIP](../packages/R1_FULL24_REPRO_v1.zip) and [checksum](../packages/R1_FULL24_REPRO_v1.zip.sha256) from this R1 directory. No GitHub Release is required. For a shorter execution guide, use [the teammate quick start](TEAMMATE_QUICKSTART_KO.md). Input metadata is in [data acquisition](../data_acquisition/selected24/README.md); validation details are in [the frozen validation record](../clean_vm_v1/R1_FULL24_REPRO_v1/VALIDATION.md).

## 1. Purpose and evidence status

Reproduce the selected 24 Stack Exchange sites, with Posts, Users, and Votes for each site, on the original Cloudera CDH 5.4.3 course VM. The successful data contract contains 72 site/table units, 24,897,500 rows, and 959 annual Parquet files.

The observed execution completed on 30 November 2026: Crafts and Unix were first validated separately, then the remaining 22 sites and final export completed in one batch. This manual consolidates that process into a full-24 entry point using the unchanged scale engine and the Windows host-state correction. **The newly consolidated entry point and a fresh end-to-end run following this exact manual have not yet been executed on the user's Windows/VM environment.** Local source checks and their limits are documented in `VALIDATION.md`.

For a VM that already completed `selected24_batch_v1`, preserve that result. A new full-24 run is not needed merely to produce the presentation. Use the lightweight check in §5 if validating the new entry scripts, and the current-result demonstration in §11.

## 2. Assignment boundary and execution responsibilities

The course notice permits VM configuration changes and host download/transfer. The user separately confirmed that host extraction to unchanged XML is allowed. This package uses that limited host step.

| Location | Work performed |
| --- | --- |
| Windows host | Download or stage the exact `.7z` archives; verify archive bytes; extract unchanged `Posts.xml`, `Users.xml`, and `Votes.xml`; record transfer hashes |
| Course VM, Python 2.7 | Stream XML, validate document completion and source identity, select typed numeric fields, write annual numeric TSV files, track execution state |
| Course VM, Spark 1.3 and HDFS | Validate projected rows, write/read Snappy Parquet, verify exact projected row equivalence, publish completed units, export actual data and receipts |
| R2 downstream VM stage | Register/refresh the delivered data and verify Hive/Impala queries using the established R2 workflow |

No guest program or package is installed. In particular, do not install p7zip, Python 3, pyarrow, a newer Spark, or new VMware Tools. `/usr/bin/python` remains unchanged. This source package does not run a web server or an external model; later team web serving remains in the VM.

## 3. Prepare the original VM and Windows directories

### 3.1 Original course image

1. Obtain the original **Cloudera Training CAPSpark CDH 5.4.3a VMware image** from the course distribution. Its original download URL and official image checksum were not supplied; record the actual course source and its checksum if provided. A copied, previously modified VMDK is not a clean baseline.
2. Extract it into a new Windows directory, for example `C:\BigData\R1_Clean_VM`. Preserve the earlier working VM separately. Open the included `cloudera-training-capspark-student-rev_cdh5.4.3a.vmx`; its enclosing folder may be nested inside the archive.
3. While the VM is off, set memory to **6144 MiB**. The observed successful run used **one vCPU** and the stock virtual disk. Keep that baseline if comparing measurements. Adding a disk or CPU is allowed by the notice but was not needed for this observed R1 run.
4. Boot the VM and sign in using the existing `training` account. Use the course-provided credentials; this manual does not introduce a new account or change passwords.

The observed baseline was CentOS 6.6, `/usr/bin/python` 2.6.6, preinstalled `/usr/local/bin/python2.7` 2.7.8, Spark 1.3.0 with CDH 5.4.3, Hadoop client 2.6.0 with CDH 5.4.3, and Java 1.7.0_67. The stock root filesystem was approximately 18 GiB, with about 8.1 GiB available at initial inspection. These are observations from that VM, not guarantees about another machine.

### 3.2 Fixed Windows paths

| Purpose | Exact path |
| --- | --- |
| Selected raw archives | `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis` |
| Shared work directory | `C:\BigData\R1_Work` |
| New reproduction entry folder | `C:\BigData\R1_Work\R1_FULL24_REPRO_v1` |
| Original source payload, installed by the entry package | `C:\BigData\R1_Work\R1_XML_BATCH_v1` |
| Host-prepared XML | `C:\BigData\R1_Work\xml\<site>` |

The fixed payload path is required by the previously executed Windows host script. Do not edit its constants or pinned code files to relocate the release during an existing run.

### 3.3 Shared folder

Create `C:\BigData\R1_Work`. In VMware, choose **VM → Settings → Options → Shared Folders**, enable sharing, and add this host directory with the exact share name **`R1_Work`**. The VM path must be `/mnt/hgfs/R1_Work`; Linux path case matters.

Read-only guest access is sufficient while parsing, because the VM writes intermediate/output data to its own filesystem and HDFS. Guest-to-host copying in §9 requires temporarily allowing guest writes to this share. The observed course image already had working `vmhgfs`; no VMware Tools installation was performed. If the share is not visible, check the existing share configuration and mount state instead of installing packages. Broadcom documents these attributes and the default Linux share location [D1].

## 4. Stage the data and source release

### 4.1 Exact dataset

Use the 24 original `.7z` files listed in `DATA_ACQUISITION.md`. Existing matching local files are the primary path for this project. The selection is A12/B12; English `stackoverflow.com` is excluded, while `pt.stackoverflow.com` is included. Each site uses Posts, Users, and Votes. The public status dump date remains `2024-04-02`.

The selected archives total **4,272,838,827 bytes** according to the pinned source manifest. The observed extracted XML total was **8,536,621,364 bytes**. All extracted XML is retained. As a planning allowance, about **30 GiB of free host space after staging the raw archives** leaves room to retain this XML while satisfying the extractor's per-site 20 GiB start threshold. This is a conservative operational budget, not a measured peak-space requirement. Current checks determine whether a run can proceed.

The source manifest records exact archive size and SHA-256. Its historical `path`, device, and mtime fields do not instruct the new host to use the old mount. The new preparer maps each selected hostname to the fixed Windows directory and verifies size/hash.

Windows uses its existing `%SystemRoot%\System32\tar.exe`. Microsoft documents `.7z` extraction support [D2]. No host 7-Zip installation is required by this package. If the available Windows `tar.exe` cannot list the selected archive, the preparation stops; do not install an extractor inside the VM.

### 4.2 Verify and extract the new source package

Save `R1_FULL24_REPRO_v1.zip` and `R1_FULL24_REPRO_v1.zip.sha256` in `C:\BigData\R1_Work`. Use the checksum delivered with the release, not a newly calculated value presented as an independent expected value.

Run this block in Windows PowerShell. It verifies the release ZIP, refuses to overwrite an existing reproduction entry folder, unblocks the verified script files, and invokes `INSTALL_SOURCE.ps1`.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $r1Zip = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1.zip'
    $r1Checksum = 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1.zip.sha256'
    $r1Expected = ((Get-Content -LiteralPath $r1Checksum -Raw).Trim() -split '\s+')[0]
    if ($r1Expected -notmatch '^[0-9a-fA-F]{64}$') { throw 'Invalid release checksum file.' }
    if ((Get-FileHash -LiteralPath $r1Zip -Algorithm SHA256).Hash -ine $r1Expected) {
        throw 'R1_RELEASE_HASH_MISMATCH'
    }
    if (Test-Path -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1') {
        throw 'Reproduction release folder already exists; do not overwrite it.'
    }
    Unblock-File -LiteralPath $r1Zip
    Expand-Archive -LiteralPath $r1Zip -DestinationPath 'C:\BigData\R1_Work'
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
    Get-ChildItem -LiteralPath 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1' -Filter '*.ps1' -Recurse |
        Unblock-File
    & 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\INSTALL_SOURCE.ps1'
}
```

The installer:

1. Verifies the embedded original source ZIP.
2. Installs `R1_XML_BATCH_v1` only if absent, through a new temporary staging directory.
3. If that directory already exists, verifies all 31 original source files without replacing them.
4. Adds or verifies the two host-state correction files; a different existing file causes a stop.
5. Creates the empty `xml` directory if needed.

Expected output is `R1_FULL24_SOURCE_INSTALL=PASS`. No XML preparation or guest data job starts in this step. The installer does not change the system PowerShell execution policy. The documented `RemoteSigned` change applies only to the current PowerShell process; do not override enforced organizational policies [D3].

## 5. Check the course VM without starting ingestion

Run as `training`:

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/CHECK_FULL24.sh
```

Expected result:

```text
R1_FULL24_PREFLIGHT=PASS
R1_FULL24_DATA_RUN=NOT_RUN
R1_FULL24_PREFLIGHT_RECEIPT=/home/training/r1_full24_preflight_.../PREFLIGHT_RESULT.json
```

This checks 33 pinned original/hotfix files, the engine/batch identity, a full-24 plan with zero prior-run dependencies, the stock Python/OS/packages, available disk/memory, and one live HDFS DataNode without missing/corrupt blocks. It runs the inherited 23 batch and 24 exporter tests against isolated fixtures. It does not start Spark, parse the real dataset, launch the queue, or modify existing run directories or HDFS data. It writes a new diagnostic directory and temporary test fixtures.

HDFS inspection uses the stock command `timeout -s KILL 20 hdfs dfsadmin -report`, already exercised in the course image. This old `timeout` does not support the newer `-k` option. Baseline under-replicated blocks in pre-existing course data do not by themselves mean this R1 output is corrupt. This package writes its own isolated HDFS files with replication 1; do not format HDFS to remove baseline warnings.

If preflight fails, read the printed error and receipt/logs. Correct the specific environment or source issue before starting a new full24 run. A source-only PASS from the preparation workspace is not a guest-environment PASS.

## 6. Run all 24 sites

### 6.1 Keep the host and VM awake

Connect AC power and keep Windows and VMware running. Automatic Windows sleep, hibernation, host restart, VM suspension, and VM power-off interrupt work. A display turning off does not itself suspend the data process.

If changing AC sleep settings, first record their real current values:

```powershell
$r1PowerLog = Join-Path 'C:\BigData\R1_Work' ('power_before_full24_' + [guid]::NewGuid().ToString('N') + '.txt')
powercfg /query SCHEME_CURRENT SUB_SLEEP | Out-File -LiteralPath $r1PowerLog -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Could not record current power settings.' }
powercfg /change standby-timeout-ac 0
if ($LASTEXITCODE -ne 0) { throw 'Could not change AC sleep.' }
powercfg /change hibernate-timeout-ac 0
if ($LASTEXITCODE -ne 0) { throw 'Could not change AC hibernation.' }
```

These host settings persist beyond the shell. Restore the recorded prior values after the run; do not invent them. Microsoft's `powercfg` documentation defines the query/change operations [D4]. This source package does not change them automatically.

### 6.2 Windows: start unchanged XML preparation

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
& 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\PREPARE_FULL24.ps1'
```

Expected startup includes:

```text
R1_FULL24_SOURCE_INSTALL=PASS
R1_FULL24_HOST_TARGET=24_SITES
R1_HOST_STATE_REPLACE_TEST=PASS
R1_HOST_BATCH_STARTED=24_SITES
R1_HOST_SCOPE=all24
R1_HOST_KEEP_THIS_POWERSHELL_OPEN=YES
```

Keep this PowerShell window open. The entry script always invokes the corrected host preparer with `-All24`; no prior Crafts/Unix XML is assumed. Already prepared matching input may be verified and reused. A new `.extracting_<id>` directory is published as `<site>` only after all three exact XML members and their hashes are recorded. Failed stages remain available for diagnosis.

### 6.3 VM: start the full24 queue

Start after Windows has printed its preparation startup; it is not necessary to wait for all XML extraction to finish.

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/START_FULL24.sh
```

The queue uses:

```text
/home/training/r1_clean_runs/full24_fresh_v1
```

The previous `selected24_batch_v1`, `crafts_pilot_v2`, and `unix_scale_v1` are not prerequisites and are not modified. Do not run the previous queue and this new queue simultaneously on the demonstrated one-vCPU VM.

The start command validates an existing run identity or creates a new one, copies source files into a new run directory, runs guest self-tests, and starts a detached supervisor. Closing that VM terminal after startup does not stop the detached supervisor. Powering off or suspending the VM does. No reboot auto-start service is installed.

## 7. Monitor and interpret progress

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/STATUS_FULL24.sh
```

| State or phase | Meaning |
| --- | --- |
| `R1_FULL24_STATE=NOT_STARTED` | This fresh full24 run has not been created |
| `WAITING_HOST_XML` | Waiting for a complete input manifest and XML files for the next site |
| `PROCESSING_SITE` | Python projection, Spark write, or verification is active for a site |
| `EXPORTING_AND_CHECKING_R2_DATA` | All 72 units are complete; current HDFS data is being checked and exported |
| `COMPLETE` | Coverage and final export succeeded |
| `STOPPED_REVIEW_REQUIRED` | Failure retained; inspect the printed error/log before retrying |

The site order is descending pinned archive byte size, then hostname. Each site processes Votes, Posts, and Users. `R1_BATCH_COMPLETED_UNITS` counts fully completed sites multiplied by three; `R1_BATCH_ACTIVE_COMPLETED_UNITS` describes partial progress inside the active site separately. The last site name in COMPLETE is not the entire batch scope.

After completion, `R1_BATCH_PROCESS_ALIVE=NO` is expected. Status inspection reads saved state and current locks; it does not reread every HDFS row on each call.

### Guard limits

| Check | Configured threshold |
| --- | --- |
| Host free space before a new site extraction | 20 GiB |
| Host free-space reserve during extraction | 8 GiB |
| Selected XML growth limit per site | 12 GiB |
| Host extraction time per site | 1,800 seconds |
| VM free space before a fresh batch | 4 GiB |
| VM free space before Spark work | 2 GiB |
| VM free-space floor during work | 1 GiB, with additional phase-specific checks |
| Host-input wait | 8 hours per site |
| Spark table invocation | 7,200 seconds |
| Final export | 7,200 seconds |

These are stop thresholds, not predictions or guarantees of completion time.

## 8. Verification and restart behavior

### 8.1 What is checked

The guest projector verifies complete XML EOF and input identity, projects only the agreed columns, and records per-year and per-month summaries. Spark uses `local[1]` and a 1 GiB driver heap. It verifies whole-unit ID uniqueness, expected counts/ranges and selected quality summaries, writes typed Snappy Parquet, rereads it, and compares the complete projected rows with the TSV input before publishing a completed unit.

The public schema remains:

| Table | Physical columns |
| --- | --- |
| Posts | `id BIGINT`, `post_type_id INT`, `creation_date BIGINT`, `parent_id BIGINT NULLABLE`, `month INT` |
| Users | `id BIGINT`, `creation_date BIGINT`, `month INT` |
| Votes | `id BIGINT`, `vote_type_id INT`, `creation_date BIGINT`, `month INT` |

Partitions are `site`, then `year`. `creation_date` is UTC epoch seconds. The raw projection retains source history; downstream analysis cutoffs are applied later by R3/R4. Public status compatibility is `v0.4-rc1`; the new XML producer and writer provenance are recorded separately.

The final exporter verifies the current HDFS file layout, schema/codec/footer metadata, block checksums, and copied local SHA-256 values. It verifies all archive members. Exact TSV-to-Parquet comparisons are represented by the earlier writer receipts; export does not claim another full XML/TSV read.

The new writer does not freshly compute same-site answer-parent referential integrity. If a report claims that check, obtain a focused check on the new Parquet data or state this boundary. This is not a reason to repeat XML parsing.

### 8.2 Resume the same run

After an interruption, verify the host/VM are awake, storage is available, and HDFS is ready. Address the printed failure. Re-run the same host command if input preparation was interrupted, then the same VM start command:

```powershell
& 'C:\BigData\R1_Work\R1_FULL24_REPRO_v1\PREPARE_FULL24.ps1'
```

```bash
bash /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/START_FULL24.sh
```

Completed sites are checked before being skipped. Live workers are observed rather than duplicated. An orphan Spark writer's lock must clear before another writer starts. Valid completed XML projection can be reused; an incomplete projection is rebuilt for its table. An existing committed HDFS unit can be reverified. Resume is at completed site/table work boundaries, not arbitrary XML byte offsets or a guaranteed per-month/year checkpoint.

The scripts do not hide an input or code identity mismatch, force new source into an old run, retry forever, or automatically delete diagnostic stages. If the full24 directory already says COMPLETE, re-running start reports the saved completion and does not measure a new benchmark. Use a genuinely fresh VM for a separate from-scratch demonstration.

## 9. Preserve and transfer the completed result

Inspect:

```bash
cat "$HOME/r1_clean_runs/full24_fresh_v1/BATCH_RESULT.json"
```

Require `result=PASS`, 24 sites, 72 units, 24,897,500 rows, 959 Parquet parts, and a final archive path/hash. A source ZIP or preflight PASS is not a completed data run.

To copy a new full24 result through the existing share, permit guest writes by unchecking the share's Read-only property. Run in the VM:

```bash
(
    set -eu
    r1_run="$HOME/r1_clean_runs/full24_fresh_v1"
    r1_out=$(mktemp -d /mnt/hgfs/R1_Work/R1_FULL24_RESULT_XXXXXX)
    r1_expected=$(/usr/local/bin/python2.7 -c 'import json,sys; print(json.load(open(sys.argv[1]))["delivery_archive_sha256"])' "$r1_run/BATCH_RESULT.json")
    cp "$r1_run/delivery.tar.gz" "$r1_out/delivery.tar.gz"
    printf '%s  %s\n' "$r1_expected" "$r1_out/delivery.tar.gz" | sha256sum -c -
    for r1_file in BATCH_RESULT.json COVERAGE72.json BATCH_RUN.json BATCH_STATE.json BATCH_SELF_TEST_PASS.json batch.log; do
        cp "$r1_run/$r1_file" "$r1_out/$r1_file"
    done
    tar -czf "$r1_out/R1_BATCH_CODE_LOGS.tar.gz" -C "$r1_run" code logs
    printf 'R1_RESULT_COPY=PASS\nR1_RESULT_DIRECTORY=%s\n' "$r1_out"
)
```

This creates a new Windows folder `C:\BigData\R1_Work\R1_FULL24_RESULT_<suffix>`. Compare its archive with the `delivery_archive_sha256` value in its copied `BATCH_RESULT.json` using PowerShell `Get-FileHash -Algorithm SHA256` [D5]. Keep the original VM run directory and the host preparation result/state. The small `R1_BATCH_CODE_LOGS.tar.gz` contains batch-level code and logs; per-site supervisor/Spark logs remain in the original VM site run directories. Record host copies of `HOST_BATCH_RESULT.json`, `HOST_BATCH_STATE.json`, and the host script revision with the submission.

A fresh archive is not required to have the same SHA-256 as the November 30 completed archive: run identities, receipt timestamps, and archive metadata differ. Exact archive identity is checked against that run's receipt.

The receiver extracts the archive and runs the following **inside its `delivery` directory**:

```bash
sha256sum -c SHA256SUMS.txt
```

The archive contains actual data under `parquet/{posts,users,votes}/site=.../year=...`, seven-field statuses under `parquet/_status`, per-unit receipts/provenance, run summaries, coverage, and expected references. R2 registration is a separate step. The R1 exporter does not replace `/project`, register Hive tables, run Impala REFRESH, or start the team's web service.

## 10. Troubleshooting

| Observation | Next action |
| --- | --- |
| `/mnt/hgfs/R1_Work` is missing | Check the exact share name, enabled setting, and existing vmhgfs mount; do not install new guest software |
| Script execution is blocked | Check the verified release checksum, unblock only the supplied scripts, and use permitted Process-scope policy; do not override organization policy |
| Source identity or size differs | Keep both the recorded manifest and observed file; obtain the exact pinned archive, not another dump date |
| Original host `File.Replace` failure | Use the new `PREPARE_FULL24.ps1` entry, which invokes HOSTFIX1 and tests the real replacement branch; do not invoke legacy `PREPARE_REMAINING.ps1` directly |
| No host progress for a while | Archive hashing/listing is synchronous; inspect the host console and its state, not just heartbeat age |
| `WAITING_HOST_XML` | Confirm the Windows preparer is still active and the site's final manifest exists; `.extracting_*` is incomplete input |
| `STOPPED_REVIEW_REQUIRED` | Read `R1_BATCH_ERROR` and the named log; preserve failed stages, fix the cause, then use the same start commands |
| Preflight HDFS readiness fails | Inspect its `hdfs_report.log` and existing course service status; do not format the NameNode or delete data |
| Transfer gives a read-only error | Enable guest writes for the existing share for the transfer; the completed parsing result is not invalidated |
| Source install finds changed files | Stop and identify the mismatch. Do not overwrite a working run's source to make its fingerprint pass |

The observed host-state failure occurred at `.NET File.Replace` with a null backup argument. HOSTFIX1 supplies a concrete `.previous` backup path and tests initial creation plus two replacements. PowerShell null conversion is a proposed mechanism, not an independently reproduced root-cause measurement. The retained original and hotfix source documents preserve the observed failure and exact change [D6].

## 11. Demonstration and submission sequence

For the **existing completed VM**, show:

1. Stock Python/Spark/OS versions and the configured memory/CPU.
2. Host source archive and XML paths, explaining the allowed unchanged extraction boundary.
3. `STATUS_REMAINING.sh`, the current `selected24_batch_v1/BATCH_RESULT.json`, and `sha256sum` of its actual data archive.
4. One site's provenance/receipt and the 24-site/72-unit coverage.
5. R2's separate registration/query receipt and the later VM-hosted web service, when the team has integrated them.

For a **fresh full24 demonstration**, use the new commands in §§4–9 and retain the new receipts. Record the full host/guest start and finish boundaries if claiming a from-scratch elapsed time. The existing 2,619.38-second measurement belongs to the remaining-22 invocation and excludes earlier Crafts/Unix execution.

A deliberate VM kill/restart on the new full24 entry has not been demonstrated. Describe the recovery mechanism and existing isolated tests accurately; do not label a normal successful run as a fault-injection experiment. If such an experiment is required for a specific presentation claim, use a separate small fixture or isolated run rather than disrupting the completed data.

## 12. Change inventory and restoration

| Change | Location | Record/restoration |
| --- | --- | --- |
| Fresh original VM image | Windows VMware files | Record original course source and actual VMX path; preserve earlier image separately |
| 6144 MiB memory; observed 1 vCPU | VMware settings | Record configuration; restore earlier settings only if needed |
| `R1_Work` shared folder | VMware settings | Record host path, share name, enabled and Read-only settings |
| AC sleep/hibernate timeouts, if changed | Windows power plan | Save actual prior settings; restore those values after unattended work |
| Process RemoteSigned and verified file unblocking | Windows PowerShell/files | Process policy ends when that PowerShell session ends; no global policy change |
| Original source plus HOSTFIX1 | Windows work directory | Original 31 files remain byte-identical; two sibling correction files are pinned |
| Reproduction wrappers and preflight records | Windows share and new guest diagnostic folder | Separate from existing data/run directories |
| XML, TSV, isolated HDFS outputs, export | Documented host/guest paths | Retain until evidence and downstream handoff are preserved; no automatic cleanup |
| Guest package installation / Python replacement | None | No installation performed by this release |
| Network, CA bundle, extra disk | None performed by this release | Record separately if a reproducer changes one |

## 13. Primary documentation and local evidence

- [D1] Broadcom, Workstation Pro 17, shared-folder properties and Linux guest paths: https://techdocs2-prod.adobecqms.net/content/dam/broadcom/techdocs/us/en/pdf/vmware/desktop-hypervisors/workstation/vmware-workstation-pro-17-0.pdf
- [D2] Microsoft, tar on Windows: https://learn.microsoft.com/en-us/windows/tar/
- [D3] Microsoft, PowerShell execution policies: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1
- [D4] Microsoft, powercfg command options: https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options
- [D5] Microsoft, Get-FileHash for Windows PowerShell 5.1: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/get-filehash?view=powershell-5.1
- [D6] Microsoft, File.Replace: https://learn.microsoft.com/en-us/dotnet/api/system.io.file.replace?view=netframework-4.8.1
- Hadoop 2.6 FileSystem API used by the exporter: https://hadoop.apache.org/docs/r2.6.0/api/org/apache/hadoop/fs/FileSystem.html
- Local evidence: original release source ZIP, HOSTFIX1 source, user-supplied fresh-VM environment outputs, completed 24-site archive and receipts, and this package's `VALIDATION.md`. Online documentation explains interfaces; it does not establish that a new execution occurred.
