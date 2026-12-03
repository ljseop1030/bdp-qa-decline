# Validation of the full24 entry package

## Observed real-data evidence

The user supplied a completed fresh-course-VM result for 24 selected sites, 72 units, 24,897,500 rows, 959 Parquet parts, and an actual `delivery.tar.gz` with SHA-256:

```text
ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c
```

That execution consisted of two separately completed pilots followed by the remaining-22 batch. This is genuine execution evidence for the retained engine and data export. It is not a run of the new full24 wrappers or a fresh rehearsal following this manual.

## Source checks performed during preparation

| Check | Result / scope |
| --- | --- |
| Embedded original source ZIP | Exact bytes preserved; SHA-256 `770978a1d483cb02bce60b09e9129e51910fce72300e4cacc38c42fc5d116188` |
| Original source files | 31/31 original ZIP members pinned by size and SHA-256 |
| Host correction files | 2/2 sibling files pinned; original host script preserved |
| Batch fingerprint | `7d1571cd572fb61abad6ac9a8c27de38bbe871e6bcc71e1bcc28d10793345ca0` |
| Scale engine fingerprint | `0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97` |
| Full24 queue planning | 24 sites, 72 units, zero previous-run dependencies |
| Exporter compatibility | Existing tests cover both remaining22 and all24 plans; Crafts is allowed with either its pilot producer or the scale engine |
| Inherited batch tests | 23 passed in the preparation environment |
| Inherited exporter tests | 24 passed in the preparation environment |
| New preflight source-only path | PASS with `full_data_run=NOT_RUN` on Python 3.12.14/Linux; receipt retained in release metadata |
| New shell wrappers | `bash -n` syntax checks passed |
| New Windows entry scripts | Source reviewed; native Windows PowerShell runtime unavailable during preparation |

The new preflight is standard-library Python compatible with the documented Python 2.7 interface. The source-only check is a source/fixture check, not a substitute for executing that preflight in the real course VM. It uses a distinct output label, `R1_FULL24_SOURCE_CHECK=PASS`.

## Runtime checks available to the reproducer

After source installation, `CHECK_FULL24.sh` uses the stock guest interpreter and checks environment, source identities, full24 scope, HDFS readiness, and the inherited isolated tests. It can report `R1_FULL24_PREFLIGHT=PASS` only after those checks succeed. Its output also states `R1_FULL24_DATA_RUN=NOT_RUN`. It writes a new diagnostic directory; it does not start a production data queue or change old run/HDFS data.

Starting `START_FULL24.sh` then runs the preserved batch's own guest self-tests before real processing. A final data-run PASS is established only by that run's complete `BATCH_RESULT.json` and exported data, not by the existence of these scripts.

## Not newly demonstrated by this release

- Native Windows execution of `INSTALL_SOURCE.ps1` and `PREPARE_FULL24.ps1`.
- Actual course-VM execution of the new `CHECK_FULL24.sh` entry/preflight.
- A complete all24-from-scratch run through this consolidated manual.
- An intentional VM power-off/kill and recovery experiment with this new entry point.
- Fresh R2 registration or R3/R4 analysis of the new data archive.
- Current Internet Archive availability or a new online source download.

These are explicit evidence boundaries. None implies that the already completed 24-site parsing must be repeated immediately. A focused preflight is sufficient to check the new entry package locally in the user's environment; a clean-start rehearsal is a separate reproducibility demonstration if required for final submission.

## Identity and change policy

No original engine, batch, exporter, input rule, schema, reference count, or frozen release file was edited. The new package supplies installation/integrity checks, full24-only entry wrappers, source inventory, and documentation. The functioning host-state correction remains a separately identified sibling file. Changing a frozen source file to bypass an identity mismatch is not a supported repair path.
