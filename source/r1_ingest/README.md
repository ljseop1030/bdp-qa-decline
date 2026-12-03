# R1 — parser, runnable package, and reproduction

Reproduce **24 selected Stack Exchange sites × Posts, Users, and Votes = 72 units** on the original **Cloudera CDH 5.4.3 course VMware image**. Windows extracts unchanged XML; all parsing, TSV projection, Spark/HDFS processing, validation, and export run in the VM. No additional VM packages are required.

## Download and run

The complete runnable code is checked into this directory. A GitHub Release is not required.

| Item | Use |
| --- | --- |
| [R1_FULL24_REPRO_v1.zip](packages/R1_FULL24_REPRO_v1.zip) | Download using GitHub's **Download raw file** button; save to `C:\BigData\R1_Work` |
| [ZIP checksum](packages/R1_FULL24_REPRO_v1.zip.sha256) | Save beside the ZIP; verify before extraction |
| [Teammate quick start (Korean)](docs/TEAMMATE_QUICKSTART_KO.md) | Short installation, start, status, and result-transfer commands |
| [Full reproduction manual (English)](docs/REPRODUCTION_MANUAL_EN.md) | Original VM setup, data staging, checks, execution, failure handling, and evidence |
| [Exact input archives](data_acquisition/selected24/README.md) | The 24 archive filenames, sizes, hashes, and acquisition instructions |

Code ZIP: **254,460 bytes**. SHA-256:

```text
9237ce9f42115e011aa5a8e006705ce21ac22a6d897638ebae3a3736e9ba4216
```

The ZIP includes its pinned parser payload, host extraction fix, full-24 entry scripts, validation tools, input manifests, and manuals. **Raw `.7z`/XML data and the VM image are separate prerequisites.** The required archive directory is `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis`. Share `C:\BigData\R1_Work` from VMware with the exact name `R1_Work`, visible in the VM at `/mnt/hgfs/R1_Work`.

After the quick start's one-time Windows installation, run `CHECK_FULL24.sh` in the VM, `PREPARE_FULL24.ps1` on Windows, and `START_FULL24.sh` in the VM. `STATUS_FULL24.sh` reports progress. The new run directory is `/home/training/r1_clean_runs/full24_fresh_v1`; it does not require the earlier Crafts or Unix pilot runs.

## What has been verified

The completed clean-VM artifact contains **24,897,500 rows in 959 Parquet files**. That observed run used the Crafts and Unix pilots followed by the remaining 22-site batch. The full-24 entry package uses the same engine and corrected host preparer, but **a new end-to-end Windows + VM execution through this combined entry point is still `NOT_RUN`**. Source/package tests are not a substitute for that execution. See [validation status](docs/VALIDATION_STATUS.md).

The observed environment used 1 vCPU, 6 GiB configured RAM, preinstalled Python 2.7.8, and Spark 1.3.0. The remaining-22 batch took 2,619.38 seconds including input waiting and export; that is not a measurement of a fresh all-24 wall-clock run.

## Directory map

| Path | Contents |
| --- | --- |
| `packages/` | Exact runnable ZIP and its checksum |
| `clean_vm_v1/R1_FULL24_REPRO_v1/` | Byte-preserved full-24 wrapper, including its embedded `payload/R1_XML_BATCH_v1.zip` |
| `clean_vm_v1/R1_XML_BATCH_v1/` | Original engine/controller and the two host-fix files for code review |
| `data_acquisition/selected24/` | Input list, grouping, archive metadata, and acquisition instructions |
| `docs/` | Reproduction instructions, output contract, validation limits, and R1-only manual review |
| `evidence/20261130/` | Retained receipts and compact audit results for the completed clean-VM artifact |

Use the packaged ZIP at the fixed shared-folder location for execution. Running scripts from an arbitrary checkout location does not satisfy their fixed host-path contract. The retained `PREPARE_REMAINING.ps1` is historical; the supported Windows entry is `PREPARE_FULL24.ps1`, which selects all 24 sites and invokes the corrected preparer.

## Results and R2 handoff

A successful new run writes `full24_fresh_v1/delivery.tar.gz`, `BATCH_RESULT.json`, and coverage/evidence files. Confirm `COMPLETE`, 24 sites, 72 units, and `result=PASS`, then copy the archive and result receipt to the host as described in the quick start. A new run's archive hash must match **its own** `BATCH_RESULT.json`; timestamps and run IDs mean it need not match the earlier artifact.

Read the [output contract](docs/OUTPUT_CONTRACT.md) for schemas and directory layout. R1 completion does not register Hive/Impala tables. The Nov 30 clean-VM export records `r2_registration=NOT_RUN`. The [Nov 28 R2 handoff release](https://github.com/ljseop1030/bdp-qa-decline/releases/tag/r1-data-selected24-20261128) is a different artifact with its own acceptance history.

Raw archives, XML, TSV, Parquet, runtime state, large data deliveries, and VM disks remain outside Git. The only ZIPs committed here are the small code package and its embedded source payload.

## Verify the Git checkout

From the repository root in Windows PowerShell:

```powershell
& .\source\r1_ingest\tools\VERIFY_GIT_PACKAGE.ps1 -RepoPath (Get-Location).Path -CheckIndex
```

`R1_GIT_PACKAGE=PASS` checks the recorded source/doc/package bytes and Git index. It does not run the data pipeline. The scoped `.gitattributes` keeps the original code and manifests byte-identical, including pinned line endings. Regenerate `GIT_FILE_MANIFEST.json` after intentional changes; do not reformat the frozen engine in place.
