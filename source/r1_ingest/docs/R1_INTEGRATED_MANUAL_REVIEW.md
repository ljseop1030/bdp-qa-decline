# R1 review of the integrated deployment manual

## 1. Scope and conclusion

This review covers R1 data acquisition, XML parsing, Parquet export, and the handoff boundary. It uses printed PDF page numbers. R2, R3, and R4 implementations and results were not audited, and the original PDF was not edited.

The main R1 commands, selected sites, output schemas, and recorded totals agree with the R1 reproduction package. The manual is a useful condensed outline, but it needs several corrections before a new teammate can follow it reliably: a real package download location, an explicit Windows/VMware scope, precise result paths and checks, and a distinction between the completed historical run and the new full24 entry point.

Comparison sources:

- **Team manual:** `TalkFile_Deployment manual.pdf`, pages 1-6 and the R1 rows on pages 10-11.
- **R1 manual:** `REPRODUCTION_MANUAL_EN.md`, sections 1-12; `QUICKSTART_KO.md`.
- **Frozen source:** `source/r1_ingest/clean_vm_v1/R1_FULL24_REPRO_v1/` and its sibling `R1_XML_BATCH_v1/`.
- **Validation record:** `R1_FULL24_REPRO_v1/VALIDATION.md`.
- **Actual code reviewed:** full24 entry scripts, `preflight.py`, host `PREPARE_REMAINING_HOSTFIX1.ps1`, batch planning/status/export logic, and `export_r2.py` archive layout.

**GitHub publication status at this review:** The R1 addition is prepared and checked locally. The attempted GitHub MCP write returned `403: Resource not accessible by integration`; no remote commit or branch update was made. The supplied code ZIP can be used without waiting for publication.

## 2. Items that agree

| Topic | PDF location | Finding |
| --- | --- | --- |
| Execution boundary | Pages 2, 5 | Host extracts unchanged XML; parsing, projection, Spark, HDFS, and export run in the VM. |
| Guest software | Pages 2-3 | Python 2.7.8 is preinstalled; Spark 1.3 and CDH 5.4.3 match the R1 baseline. No guest package installation is prescribed for R1. |
| Dataset | Page 4 | The 2024-04-02 dump and 12 A / 12 B site list agree with the selected24 manifest. |
| Release identity | Page 4 | The stated original ZIP SHA-256, `9237ce9f42115e011aa5a8e006705ce21ac22a6d897638ebae3a3736e9ba4216`, matches the R1 release record. |
| Installation and run commands | Pages 5-6 | `INSTALL_SOURCE.ps1`, `CHECK_FULL24.sh`, `PREPARE_FULL24.ps1`, `START_FULL24.sh`, and `STATUS_FULL24.sh` are the correct entry points. |
| Full24 scope | Page 6 | The host wrapper uses `-All24`; the guest wrapper uses `--mode all24`. Crafts/Unix pilot run directories are not prerequisites. |
| Output contract | Page 6 | Posts/Users/Votes columns, site/year partitions, and UTC epoch seconds agree. |
| Historical counts | Pages 6, 11 | 24 sites, 72 units, 24,897,500 rows, and 959 Parquet parts agree with the completed R1 evidence. The three table totals also agree. |

These agreements establish documentary and source consistency. They do not establish that the new consolidated entry point has been executed in a fresh VM.

## 3. Corrections, in practical priority order

| Priority | PDF location | Issue and consequence | Required correction |
| --- | --- | --- | --- |
| **Blocking: package access** | Pages 4-5, section 4 | The reader is told to obtain the run ZIP from a GitHub Release, but no release URL/tag is given. At inspection, repository `main` commit `4824ecc4644a4f5398455c6b11384e8b2831d124` had no `source/r1_ingest` directory. Downloading repository source therefore did not provide this R1 parser. The repository Releases listing was also checked: it had only `r1-data-selected24-20261128` with a data handoff ZIP, not `R1_FULL24_REPRO_v1.zip`. | Use the separately supplied runnable ZIP and `.sha256` now. The matching source and package are prepared for `source/r1_ingest/packages/`; that repository path becomes available only after the prepared R1 commit is pushed. The attempted MCP write was rejected with GitHub HTTP 403, so this review does not claim that `main` was updated. Replace the unpublished Release instruction with the direct supplied files or a verified repository link after publication. |
| **Blocking on another hypervisor** | Page 3 versus pages 5-6 | Setup allows VirtualBox/UTM, while R1 requires the exact VMware path `/mnt/hgfs/R1_Work`. `preflight.py` enforces that path. A reader following the other hypervisor path cannot assume these R1 instructions will work. | State: “The R1 instructions below target a Windows host and the course VMware image. Other hypervisors need a separately validated transfer/mount procedure.” Do not install new guest sharing tools to force compatibility. |
| **Required for result handoff** | Page 6, end of section 5 | The text names `delivery.tar.gz` without its actual directory, receipt path, or member-verification working directory. It also lists `/project/parquet` globally, although R1 publishes isolated run outputs and exports a bundle. | Add the exact full24 run directory, `BATCH_RESULT.json`, archive hash check, and `delivery/SHA256SUMS.txt` check in section 4 below. Explain that R1 does not itself populate `/project/parquet` or register Hive/Impala. |
| **Material evidence overstatement** | Page 1 opening; page 11 introductory sentence | “Each step was verified” is too broad for the new full24 R1 entry. The successful R1 run was Crafts + Unix + remaining22; `VALIDATION.md` explicitly says the consolidated Windows/VM workflow has not been freshly run end to end. | Qualify the R1 claim with the exact completed scope. Keep historical results; mark the fresh full24 rehearsal as not yet demonstrated. |
| **Material timing ambiguity** | Page 6 expected time; page 11 parsing row | “About 50 minutes in total” can be read as measured fresh full24 wall-clock time. Available R1 evidence instead records the remaining 22 invocation at 2,619.38 s, and the sum of all 24 site attempts at about 49m11s. The latter is not an end-to-end elapsed-time measurement. | Say “Historical remaining 22 invocation: 43m39s, including its waiting/work/export and excluding the two pilots. A fresh full24 wall-clock duration has not been measured.” If retaining about 50 minutes, label it a sum of recorded site work, not guaranteed total duration. |
| **Operational prerequisite** | Pages 3-5 | “About 30 GiB free” lacks the original manual's “after staging raw archives” qualification. A separate100 GB HDFS disk does not automatically increase free space for R1's home-directory intermediates. The parser also depends on the existing Windows `tar.exe`, which is not named. | State about 30 GiB host free after staging the 4.27 GB archives; the code requires 20 GiB before each extraction. Require at least 4 GiB free on the VM filesystem containing `$HOME`. State that `%SystemRoot%\System32\tar.exe` must list/extract the pinned archives. |
| **Verification completeness** | Page 6 check block | COMPLETE/24/72 are appropriate status fields, but they omit `BATCH_RESULT.json` result/row totals, the archive identity, and final package verification. A preflight PASS is not a data-run PASS. | Keep the status block, then require `BATCH_RESULT.json` result=PASS, 24/72 scope, expected counts, and final artifact checks. Add the expected `R1_FULL24_PREFLIGHT=PASS` and `R1_FULL24_DATA_RUN=NOT_RUN` before launch. |
| **Recovery and copy/paste clarity** | Pages 5-6, 10 | PDF line wrapping splits command tokens and paths, including `-split`, `-Force`, and Windows paths. The restart explanation omits `WAITING_HOST_XML`, stopped-state inspection, and the fact that COMPLETE status is saved-state reporting. | Point readers to the downloadable Markdown/scripts for copying commands. Add the short recovery notes in section 4. Do not imply that rerunning a COMPLETE entry starts a fresh benchmark or rereads every HDFS row. |

### Additional R1 wording refinements

- **Page 3 resource table:** A 100 GB disk was not necessary for the measured R1 run, which used the stock disk. It may be part of the integrated team's later setup; label it as that additional configuration, not part of the original image or a measured R1 requirement.
- **Page 11 “Parquet matches source 72/72”:** More precisely, the writer compared Parquet with the complete projected numeric TSV rows for all 72 units. XML text fields such as body/title were intentionally excluded. The final export checked current HDFS layout, metadata and checksums, and retained the earlier exact-row receipts; it did not independently reread all XML again.
- **Page 11 general soft-lockup advice:** For R1, do not infer progress solely from “the job continues.” Check `STATUS_FULL24.sh`, the named logs, and updated progress first. This review does not diagnose the kernel or change the other stages' troubleshooting.

## 4. Ready-to-insert R1 corrections

### Add after the R1 environment prerequisites

> These R1 steps target a Windows host and the original CDH 5.4.3a VMware image. The observed R1 run used 1 vCPU, 6144 MiB RAM, and the stock disk. The supplied full24 entry requires the share name `R1_Work`, visible at `/mnt/hgfs/R1_Work`. Keep at least 4 GiB free on the guest filesystem containing `/home/training`. On Windows, plan about 30 GiB free after staging the original archives. The host uses its existing `tar.exe`; no extractor or new package is installed in the VM. The 100 GB disk in the integrated setup is a separate configuration change.

### Add before the launch commands

> Obtain the separately supplied verified R1 run ZIP and checksum from the documented download link. The package contains code and pinned manifests; it does not contain the raw 24 `.7z` archives. The archives must match the filenames, sizes, and SHA-256 values listed in `DATA_ACQUISITION.md` and the source manifest. Copy commands from the supplied Markdown quick start, because PDF line wrapping may split tokens.

After `CHECK_FULL24.sh`, require:

```text
R1_FULL24_PREFLIGHT=PASS
R1_FULL24_DATA_RUN=NOT_RUN
```

After starting host preparation, confirm:

```text
R1_HOST_BATCH_STARTED=24_SITES
R1_HOST_SCOPE=all24
```

### Add after the existing section 5 completion check

The fresh full24 result directory is:

```text
/home/training/r1_clean_runs/full24_fresh_v1
```

Run in the VM:

```bash
r1_run="$HOME/r1_clean_runs/full24_fresh_v1"
cat "$r1_run/BATCH_RESULT.json"
sha256sum "$r1_run/delivery.tar.gz"
(
    cd "$r1_run/delivery" || exit 1
    sha256sum -c SHA256SUMS.txt
)
```

Require `BATCH_RESULT.json` to report `result=PASS`, 24 sites, 72 units, 24,897,500 rows, 959 parts, and an archive path/hash. Compare the printed archive SHA-256 with **that run's** `delivery_archive_sha256`. A new archive need not have the historical archive hash, because run IDs/timestamps differ. Every listed package checksum must pass. The delivered archive contains `delivery/parquet/` and its status/receipt metadata.

> R1 exports `full24_fresh_v1/delivery.tar.gz`; it does not register tables or directly overwrite `/project/parquet`. Give the R2 owner this archive together with `BATCH_RESULT.json` and `COVERAGE72.json`. If copying through HGFS, allow guest writes for that transfer and verify the copied archive hash. The detailed R1 manual section 9 contains a non-overwriting copy block. The new clean archive's R2 acceptance is a separate verification step.

### Replace the R1 verification and timing claim

> Historical R1 evidence covers all 24 sites and 72 units on the original course VM: Crafts and Unix were completed first, followed by the remaining 22-site batch and final export. The consolidated full24 entry reuses the unchanged engine and was checked locally, but a new end-to-end run through that exact Windows/VM entry has not yet been demonstrated. The remaining 22 invocation took 2,619.38 seconds (43m39s), including its waiting, processing and export, and excluding the two earlier pilots. The fresh full24 wall-clock duration is not yet measured.

### Add a brief R1 recovery note

> `WAITING_HOST_XML` means the VM is waiting for complete host-prepared input; keep the host PowerShell window open. For `STOPPED_REVIEW_REQUIRED`, inspect the printed error/log and fix the cause before rerunning the same host preparation and VM start commands. Finished work may be verified and reused; incomplete XML projection restarts its table. Once COMPLETE, `PROCESS_ALIVE=NO` is normal. Rerunning an already COMPLETE entry reports its saved state and does not create a new timing measurement.

## 5. Review limits

No new Windows, VMware, Spark, or HDFS production run was performed for this document review. No R2/R3/R4 code or manual section was edited or evaluated. No figure is needed for this command-and-evidence comparison.
