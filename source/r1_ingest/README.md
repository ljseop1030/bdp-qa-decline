# R1 — clean-VM ingestion and full-24 reproduction

This directory provides the R1 source, reproduction instructions, and retained evidence for the course's original **Cloudera CDH 5.4.3 VM**. The selected scope contains **24 Stack Exchange sites × Posts, Users, and Votes = 72 units**.

The completed clean-VM artifact contains **24,897,500 rows in 959 Parquet files**. It was produced by the Crafts and Unix runs followed by the remaining 22-site batch. The new full-24 entry point removes those prior-run dependencies. Its source checks are recorded; a new end-to-end run through this combined entry point is still `NOT_RUN`. See [validation status](docs/VALIDATION_STATUS.md).

## Start here

| Task | Read or use |
| --- | --- |
| Reproduce all 24 sites on a fresh course VM | [English reproduction manual](docs/REPRODUCTION_MANUAL_EN.md) or [Korean quick start](docs/QUICKSTART_KO.md) |
| Obtain the exact source archives | [Acquisition directory](../../data_acquisition/selected24/README.md) |
| Understand the projected data and R2 handoff | [Output contract](docs/OUTPUT_CONTRACT.md) |
| Inspect measured results and their limits | [Evidence](evidence/20261130/README.md) and [validation status](docs/VALIDATION_STATUS.md) |
| Upload this prepared package from Windows | [Clone-to-upload guide](docs/GITHUB_UPLOAD_KO.md) |
| Decide which existing local files to upload | [File placement map](docs/FILE_PLACEMENT_KO.md) |
| Check a checkout against its recorded bytes | `tools/VERIFY_GIT_PACKAGE.ps1` and `GIT_FILE_MANIFEST.json` |

## Runnable package and readable source

Use the exact **`R1_FULL24_REPRO_v1.zip` Release asset** for execution. Extract it under `C:\BigData\R1_Work` and follow the manual. Its SHA-256 is:

```text
9237ce9f42115e011aa5a8e006705ce21ac22a6d897638ebae3a3736e9ba4216
```

The planned publication location is [r1-clean-vm-selected24-20261202](https://github.com/ljseop1030/bdp-qa-decline/releases/tag/r1-clean-vm-selected24-20261202). The upload guide creates this release after the source PR is merged. Until it is published, use the identically named asset supplied with the upload kit.

The source below is retained for review:

- `clean_vm_v1/R1_XML_BATCH_v1/`: the original 31 files and the 2 proven host-fix files, with exact bytes preserved.
- `clean_vm_v1/R1_FULL24_REPRO_v1/`: the full-24 wrapper source and documents, excluding only its embedded `payload/R1_XML_BATCH_v1.zip` binary.

The runnable Release ZIP includes that required embedded payload. GitHub's automatic **Source code (zip)** archive and an arbitrary Git checkout are not the runtime installation package. The original wrapper's preserved checksum inventory describes the complete runnable release, including its embedded ZIP. Use `GIT_FILE_MANIFEST.json` to verify this Git snapshot instead.

Old `PREPARE_REMAINING.ps1` and the original remaining-22 documentation are retained as part of the original source fingerprint. The current host entry is `PREPARE_FULL24.ps1`, which selects all 24 sites and calls `PREPARE_REMAINING_HOSTFIX1.ps1`.

## Execution boundary

Windows obtains archives and extracts unchanged XML. XML interpretation, TSV projection, Spark conversion, HDFS operations, verification, and export run inside the course VM. The observed VM used 1 vCPU, 6 GiB configured memory, preinstalled Python 2.7.8, and Spark 1.3.0. No additional VM packages are part of this workflow.

The finished `selected24_batch_v1` run can be preserved while uploading these files. Uploading does not require another parse. A fresh reproduction uses the separate `full24_fresh_v1` run directory.

## Artifacts

| Release asset | Purpose | Bytes |
| --- | --- | ---: |
| `R1_FULL24_REPRO_v1.zip` | Runnable full-24 source package | 254,460 |
| `delivery.tar.gz` | Exact completed clean-VM data and granular receipts | 107,600,237 |
| `R1_FINAL_MATERIALS_20261130.zip` | R1 presentation, report, figures, reproduction package, and evidence | 2,029,217 |
| `RELEASE_SHA256SUMS.txt` | Checksums of the three assets above | — |

Raw `.7z`, extracted XML/TSV, Parquet, runtime logs/state, and VM image files stay outside Git. Small provenance records are committed under `evidence/20261130/`.

The earlier [2026-11-28 R2 handoff release](https://github.com/ljseop1030/bdp-qa-decline/releases/tag/r1-data-selected24-20261128) has its own acceptance history. This new clean-VM archive explicitly records `r2_registration=NOT_RUN`; its evidence does not replace or extend that earlier R2 acceptance.

## Exact-byte checks

The scoped `.gitattributes` preserves frozen source/evidence bytes, including the original CRLF site lists, while authored documentation remains LF. Run from Windows PowerShell:

```powershell
& .\source\r1_ingest\tools\VERIFY_GIT_PACKAGE.ps1 -RepoPath (Get-Location).Path -CheckIndex
```

`R1_GIT_PACKAGE=PASS` verifies the checked-in package against its snapshot manifest and checks that staged/tracked bytes match the working files. It does not run the VM data pipeline. If you intentionally change this package later, review the changes and regenerate its manifest as a new source revision; do not silently reformat the frozen source.
