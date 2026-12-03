# R1 evidence for the completed clean-VM run

This folder records the completed **24-site, 72-unit** R1 result exported on **2026-11-30 UTC**. The original execution comprised the Crafts pilot, the Unix scale run, and the remaining-22 batch. The new full24 entry package was assembled later; these records must not be presented as a real-data run of those new entry scripts.

## What is committed here

| Path | Source and purpose |
| --- | --- |
| `archive/COVERAGE.json` | Exact member `delivery/COVERAGE.json` from the actual data archive. Records 24 site runs, their origins, paths, source identities, and saved totals. |
| `archive/EXPORT_RECEIPT.json` | Exact member `delivery/EXPORT_RECEIPT.json`. Records export-time checks of HDFS layout, metadata, Parquet footers and block checksums, plus local file SHA-256 values. |
| `archive/DELIVERY_SHA256SUMS.txt` | Exact bytes of `delivery/SHA256SUMS.txt`, renamed to clarify its scope. It describes the **complete extracted data delivery**, including files absent from this Git folder. |
| `audit/audit_result.json` | Existing read-only audit of archive integrity and consistency among saved VM records. It did not reload analytical Parquet rows. |
| `audit/integrity_result.json` | Existing archive byte-integrity results: 1,324 regular files, 1,323 checked manifest entries, no mismatches. The manifest itself is deliberately excluded from its own list. |
| `audit/per_site_summary.json` | Saved records grouped by site, preserving the distinction between the two previous runs and the remaining-22 invocation. |
| `audit/per_table_summary.json` | Saved totals for Posts, Users and Votes. |
| `audit/per_unit_summary.json` | Saved evidence for the 72 site/table units. |
| `audit/monthly_coverage_evidence.json` | Raw-table month-count evidence. These are not the final downstream engagement or decline metrics. |
| `audit/archive_file_inventory.json` | Inventory of the complete data archive, including hashes and byte counts. |
| `BATCH_TIMING_FROM_USER_OUTPUT.json` | Explicitly labeled transcription of VM output pasted by the user. It is **not** a directly acquired `BATCH_RESULT.json` file. |
| `EVIDENCE_SOURCES.json` | Provenance, byte counts and SHA-256 values for the 11 copied records. |

The copied records retain their original bytes, including historical absolute paths. Those paths document where an earlier check happened; they are not portable installation instructions. Use the [reproduction documentation](../../clean_vm_v1/R1_FULL24_REPRO_v1/REPRODUCTION_MANUAL_EN.md) for a new run.

## Complete data artifact

| Property | Verified value |
| --- | --- |
| File | `delivery.tar.gz` |
| Bytes | 107,600,237 |
| SHA-256 | `ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c` |
| Sites / units | 24 / 72 |
| Recorded rows | 24,897,500 |
| Parquet files / bytes | 959 / 169,338,255 |
| New-archive R2 registration | `NOT_RUN` |

The data archive is a separate retained artifact and is not included in this Git source package. No publication of this clean-VM data archive as a GitHub Release asset is claimed here. It also retains 144 projection/writer receipts, 72 unit-provenance records, 72 site-run records, and 72 R2-compatible status records. These detailed records remain available in the artifact without copying all of them into Git. The complete archive's receipt paths are `delivery/evidence/receipts/`, `delivery/evidence/provenance/`, `delivery/evidence/runs/`, and `delivery/parquet/_status/`.

`DELIVERY_SHA256SUMS.txt` has paths relative to the **complete extracted `delivery/` directory**. Do not run it against this small Git evidence folder. When verifying an extracted data delivery inside the VM, use its original `SHA256SUMS.txt` from that complete directory.

## Evidence limits

- The export receipt combines export-time HDFS metadata/footer/checksum checks with previously recorded exact TSV-to-Parquet row verification. It states that export did not reread XML or TSV contents.
- The later audit checked archive bytes and saved JSON evidence. It did not independently repeat XML parsing or Parquet row comparison outside the VM.
- `2,619.38` seconds describes the remaining-22 invocation, including its waiting and export. The earlier Crafts and Unix runs are excluded. It is not a measured all24-from-scratch wall time.
- The sum of saved per-site durations is a different quantity from one end-to-end wall-clock measurement. Phase durations may come from different attempts and must not be subtracted to infer overhead.
- The earlier November 28 R2 acceptance applies to its earlier handoff. It does not change the new export receipt's `r2_registration: NOT_RUN`.
- The full24 wrapper package has source/fixture checks, but its fresh all24 execution on the user's VM is not established by these files.

See [validation status](../../docs/VALIDATION_STATUS.md) for the distinction between completed work and checks still requiring the target environment.
