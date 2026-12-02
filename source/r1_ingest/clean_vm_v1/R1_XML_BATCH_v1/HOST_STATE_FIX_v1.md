# Host state replacement correction v1

## Observed failure

The user ran PREPARE_REMAINING.ps1 on Windows PowerShell. The script printed R1_HOST_BATCH_STARTED=22_SITES, then stopped at File.Replace($r1Temporary,$Path,$null) with an invalid-path ArgumentException. The first site's R1_HOST_SITE/R1_HOST_EXTRACTING messages had not printed. The failure is in progress JSON publication before first-site extraction.

PowerShell's null-to-string conversion is the likely cause given the call and exception. This was not independently reproduced in a Windows runtime during preparation. Microsoft documents NullString as the way to supply a real null to a .NET string parameter. This correction supplies a concrete valid backup path instead.

## Exact changes

1. Keep original PREPARE_REMAINING.ps1 unchanged (SHA-256 ee9b9fd6589fe8cc77f228bb6d742dee2d443a3e03848438fe55d3db3de14b85).
2. Add sibling PREPARE_REMAINING_HOSTFIX1.ps1 in the existing C:\BigData\R1_Work\R1_XML_BATCH_v1 folder.
3. Call File.Replace($r1Temporary,$Path,($Path+'.previous')). The current target and its one previous version are on the same filesystem. Existing backup replacement is supported by File.Replace.
4. After acquiring the same exclusive host preparation lock, create a tiny unique probe JSON, replace it twice, and require current iteration3 plus previous iteration2. This tests initial creation, replacement and replacement with an existing backup on the actual Windows host. It executes before archive reads/extraction.
5. Print R1_HOST_STATE_REPLACE_TEST=PASS only when those parsed values match. Retain the small probe and its previous version as evidence.
6. Record host_preparer_revision=R1_HOST_STATE_FIX_v1 and the running script's actual SHA-256 in host state, final host result and newly published INPUT_MANIFEST.json files. Existing valid input manifests remain unchanged when reused.

The original guest code/fingerprint, selected scope, archives, XML extraction commands, capacity limits, schema, TSV projector, Spark writer, resume records and HDFS outputs do not change. The added host metadata is accepted by the original VM input contract. Keeping the original host script intact also preserves the frozen batch source identity if the VM is already waiting for inputs.

## Apply and run

Download R1_HOST_STATE_FIX_v1.zip to C:\BigData\R1_Work. Verify the ZIP SHA-256 from the delivery message and expand it into C:\BigData\R1_Work. This archive adds only the new host script and this note; it contains no replacement of original release files.

Use the existing Process-scope RemoteSigned policy, unblock the new verified script, then run:

```powershell
& 'C:\BigData\R1_Work\R1_XML_BATCH_v1\PREPARE_REMAINING_HOSTFIX1.ps1'
```

Expected startup progresses through:

```text
R1_HOST_STATE_REPLACE_TEST=PASS
R1_HOST_PREPARER_REVISION=R1_HOST_STATE_FIX_v1
R1_HOST_BATCH_STARTED=22_SITES
R1_HOST_SITE=physics.stackexchange.com
R1_HOST_EXTRACTING=...
```

Keep PowerShell open while it prepares inputs. For subsequent retries, run the new HOSTFIX1 script directly; do not repeat the old PREPARE_REMAINING.ps1. Existing XML is verified/reused. No input or failed-stage deletion is needed for this correction.

Start or resume the same guest queue:

```bash
bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/START_REMAINING.sh
```

If it is already alive, the launcher reports its state without starting a second queue. If the host failure caused the queue to stop, the unchanged launcher resumes it. Status remains:

```bash
bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/STATUS_REMAINING.sh
```

For future full clean reproduction, use this corrected host script with -All24 and the original START_FULL24.sh. Record this hotfix alongside the original release manual.

## Validation scope

Prepared source checks confirm the explicit backup argument, startup probe ordering under the lock, revision/hash metadata and unchanged original release bytes. Independent source review found no blocking integration issue. The original guest input validator accepts the new metadata in synthetic receipt fixtures. Windows execution is not available in the preparation workspace; actual replacement success is determined by R1_HOST_STATE_REPLACE_TEST=PASS on the user's host, not claimed in advance.

New host script SHA-256: 2073f622fe15bf37f8860089794e93fe6bc9cad2fbaf8e597b8eb15617a3ed3b.

## Primary references

- File.Replace, including replacement of an existing backup: https://learn.microsoft.com/en-us/dotnet/api/system.io.file.replace?view=netframework-4.8.1
- NullString, for a null argument to a .NET string parameter: https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.language.nullstring?view=powershellsdk-7.6.0
