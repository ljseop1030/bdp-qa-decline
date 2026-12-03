# Validation status and evidence boundaries

## Completed real-data work

The user completed a clean-course-VM R1 execution and supplied its actual `delivery.tar.gz`. The execution consisted of Crafts and Unix runs followed by a remaining-22 batch. The combined export contains **24 sites, 72 units, 24,897,500 rows and 959 Parquet files**. The archive is 107,600,237 bytes with SHA-256 `ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c`.

The [coverage record](../evidence/20261130/archive/COVERAGE.json) identifies the source runs. The [export receipt](../evidence/20261130/archive/EXPORT_RECEIPT.json) records PASS for its stated scope. The [read-only audit](../evidence/20261130/audit/audit_result.json) subsequently checked the supplied archive and consistency of saved VM evidence without loading analytical Parquet rows outside the VM.

| Evidence | Established scope |
| --- | --- |
| Actual exported archive | 1,324 regular files; the 1,323 listed file hashes matched. The checksum manifest does not list itself. |
| Saved VM writer receipts | Exact projected TSV-to-Parquet row comparisons, schema/codec/footer checks, whole-unit ID uniqueness and available reference comparisons. |
| Export-time checks | Current HDFS layout, metadata, footers, block checksums and local exported file SHA-256 values. No fresh XML or TSV content read at export. |
| Raw month-count evidence | 4,536 positive unit/month cells across 72 raw table units and 63 months from 2019-01 through 2024-03. These are coverage counts, not downstream decline metrics. |
| User-pasted final batch output | 2,619.38 seconds for the remaining-22 invocation, including waiting, site work and export. Crafts and Unix time is excluded. |

The last item is stored as [BATCH_TIMING_FROM_USER_OUTPUT.json](../evidence/20261130/BATCH_TIMING_FROM_USER_OUTPUT.json), with its transcription provenance retained. The original `BATCH_RESULT.json` was not inside the uploaded data archive and has not been fabricated for this Git package.

## New full24 entry package

The package now supplies one entry path for all 24 sites without depending on an already completed Crafts or Unix pilot. It preserves the working engine and provides host installation checks, full24 entry wrappers, a guest preflight, a source inventory and reproducibility instructions.

The inherited source tests and preparation-time checks are documented in the frozen [full24 validation record](../clean_vm_v1/R1_FULL24_REPRO_v1/VALIDATION.md). They include 23 batch fixture tests and 24 exporter fixture tests, source-identity checks, full24 queue planning and shell syntax checks. The source-only preflight result is distinct from a guest preflight or a production data-run result.

The following have **not** been newly demonstrated by the prepared full24 entry package:

- Native Windows execution of its new installer and full24 entry scripts.
- Actual course-VM execution of the new guest preflight.
- A complete all24-from-scratch run following the consolidated manual.
- A deliberate VM power-off/kill and recovery experiment with that entry point.
- Fresh R2 registration or R3/R4 analysis of the new data archive.

Publishing the source and the existing completed result does not require repeating parsing immediately. A focused preflight checks the new entry package on the target machine; a full clean-start rehearsal is a separate demonstration if the final submission requires it.

## Downstream status

The new archive explicitly records `r2_registration: NOT_RUN`. The [November 28 R2 result](../../r2_storage/tests/RESULTS_2026-11-28_selected24.md) applies to an earlier handoff. Keep those two artifact histories separate even where their aggregate row counts agree.

## Claims suitable for the presentation or manual

- **Measured:** the completed clean-VM export covers 24 selected sites and 72 units with the recorded totals above.
- **Measured, narrower timing scope:** the remaining-22 invocation took 43 minutes 39.38 seconds, including waiting and export; it reused the two prior completed runs.
- **Prepared and source-checked:** one full24 entry package with no prior-pilot dependency.
- **Unverified in the target environment:** a fresh full24 execution through the new consolidated entry scripts.
- **Not established by the R1 artifact:** new-archive R2 acceptance, system-wide peak memory, a complete-run no-swap claim, or a causal explanation of community decline.

XML-to-Parquet byte reduction combines column projection with storage encoding and compression. It must not be labeled a pure compression benchmark. Likewise, sums of saved projection/writer/site durations are not interchangeable with one measured end-to-end wall time.

## Distribution verification on 3 December 2026

The exact runnable code ZIP and checksum are included in the prepared R1 tree at `source/r1_ingest/packages/`. The readable wrapper also includes the original embedded source ZIP. Package redistribution did not change the parser engine, host preparer, or full24 entrypoint bytes. Local checks verified the 18-member runnable ZIP, all 17 release checksums, 31 original files plus 2 host-fix files, and 7 shell scripts. The source-only preflight ran on Python 3.12.16/Linux and passed 23 batch and 24 exporter fixture tests. These are source/package checks; native Windows, course-VM, Spark/HDFS data execution, and the new full24 end-to-end rehearsal were not run here.
