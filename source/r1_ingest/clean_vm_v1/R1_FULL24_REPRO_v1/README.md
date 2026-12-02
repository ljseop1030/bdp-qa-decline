# R1 — Full 24-site reproduction release

This package provides one full-24 entry point for the original Cloudera CDH 5.4.3 course VM. It wraps the unchanged, previously executed XML engine and its Windows state-file correction. It does not require earlier Crafts or Unix outputs.

**For the already completed VM:** do not launch another full-24 queue merely to finish the presentation. Preserve the completed `selected24_batch_v1` result. Follow the current-VM section of `QUICKSTART_KO.md`; the optional short preflight checks this new submission wrapper without re-parsing data.

**For a new reproduction:** follow `REPRODUCTION_MANUAL_EN.md` in order. Windows prepares unchanged XML; the course VM performs XML interpretation, TSV generation, Spark/HDFS processing, verification, and export.

| File | Purpose |
| --- | --- |
| `QUICKSTART_KO.md` | Korean current-VM and fresh-reproduction steps |
| `REPRODUCTION_MANUAL_EN.md` | Complete environment, execution, verification, recovery, and change record |
| `DATA_ACQUISITION.md` | Exact 24 archive names, hashes, and source-availability limits |
| `INSTALL_SOURCE.ps1` | Install or verify the byte-identical payload on Windows; no data processing |
| `CHECK_FULL24.sh` | Short guest preflight; does not start a data run |
| `PREPARE_FULL24.ps1` | Prepare all 24 XML inputs on Windows |
| `START_FULL24.sh`, `STATUS_FULL24.sh` | Start/resume or inspect the full24 VM queue |
| `PINNED_PAYLOAD.json` | Source-file integrity inventory |
| `SOURCE_RELEASE.json`, `VALIDATION.md` | Release provenance and honest validation boundary |
| `payload/` | Original source ZIP and proven Windows hotfix |
| `SHA256SUMS.txt` | Checksums of this new wrapper package, except itself |

The original `R1_XML_BATCH_v1` documentation is retained inside the unchanged source ZIP as historical evidence. Its old remaining-22 commands and pre-run status statements are **not the entry instructions for this release**. Use the guides in this folder.

The final data archive is a separate artifact created by the VM. It is not embedded in this source package.
