# R1 clean-VM selected24 source and data

This release packages the R1 full-24 reproduction entry point and the already completed clean-VM data from the original Cloudera CDH 5.4.3 course environment.

## Download and run

Download **R1_FULL24_REPRO_v1.zip** and its `.sha256` file. Verify the hash, extract under `C:\BigData\R1_Work`, and follow `REPRODUCTION_MANUAL_EN.md` or `QUICKSTART_KO.md` inside the package. Use this named asset rather than GitHub's automatic Source code ZIP: the runnable package contains the required byte-pinned payload ZIP.

Windows extracts unchanged XML. The course VM performs XML parsing, TSV projection, Spark/HDFS processing, verification, and data export. No additional VM packages are part of the workflow.

## Included assets

| Asset | Bytes | Purpose |
| --- | ---: | --- |
| `R1_FULL24_REPRO_v1.zip` | 254,460 | Full-24 source and runtime installation package |
| `delivery.tar.gz` | 107,600,237 | Completed data and detailed receipts |
| `R1_FINAL_MATERIALS_20261130.zip` | 2,029,217 | R1 presentation, report, figures, manuals, and audit records |
| `RELEASE_SHA256SUMS.txt` | — | SHA-256 values of the three assets above |

The corresponding `.sha256` sidecars for the two ZIP files are also attached.

## Observed result

- 24 sites; 72 site/table units.
- 24,897,500 rows; 959 Parquet files; 169,338,255 Parquet bytes.
- The completed VM run consists of Crafts and Unix followed by the remaining 22-site batch.
- The recorded remaining-22 invocation lasted 2,619.38 seconds, including waiting and export; it excludes the two earlier site runs.

## Validation boundary

The completed clean-VM output is retained evidence. The new full-24 entry point reuses the exact engine and proven host fix; its source checks passed, while a new combined Windows/VM full-24 rehearsal remains `NOT_RUN`.

The new archive records **r2_registration=NOT_RUN**. Earlier R2 acceptance belongs to the separate `r1-data-selected24-20261128` release and is preserved.

An already completed VM does not need another parse to use or archive these results. The source manual explains how to start a fresh reproduction in a separate run directory.

## SHA-256

```text
9237ce9f42115e011aa5a8e006705ce21ac22a6d897638ebae3a3736e9ba4216  R1_FULL24_REPRO_v1.zip
ee5c1605fc5c6a0a953a3fcd17e80cbd05bd90bb85f4e4ae32792d43f2e7f43c  delivery.tar.gz
f7904e9bb62bfeac71e7c82365ba1e62dc3826c390452a1fdbb3476373c427ce  R1_FINAL_MATERIALS_20261130.zip
```
