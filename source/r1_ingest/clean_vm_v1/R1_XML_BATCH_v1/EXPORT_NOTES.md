# R2 actual-data export

`export_r2.py` runs inside the course VM with the existing Python 2.7, Spark 1.3, Hadoop 2.6, and Java. It installs nothing. Its source reader is the exact validated scale engine in `engine/`; the engine bundle SHA-256 must remain `0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97`.

## Interface

The batch controller supplies a guest-local coverage file containing:

```json
{
  "format": "r1-clean-batch-coverage-v1",
  "state": "COMPLETE",
  "expected_rows": 24897500,
  "expected_units": 72,
  "expected_parts": 959,
  "sites": [
    {"site": "example.test", "run_dir": "/home/training/r1_clean_runs/example", "code_sha256": "..."}
  ]
}
```

The example site is only an interface placeholder. A real request must contain exactly the pinned 24 selected sites, each once. Every real run must have three completed, internally consistent table receipts matching the pinned reference. Prior Crafts may use the validated pilot-v2 code identity; a fresh all-24 reproduction may use the validated scale engine for Crafts as well. All other sites require the scale engine identity.

The controller invokes:

```bash
PYSPARK_PYTHON=/usr/local/bin/python2.7 \
PYSPARK_DRIVER_PYTHON=/usr/local/bin/python2.7 \
spark-submit --master 'local[1]' --driver-memory 1g \
  /path/to/frozen/batch/code/export_r2.py \
  --coverage /path/to/batch/COVERAGE.json \
  --output-dir /path/to/batch/delivery
```

The actual paths must lie below `/home/training/r1_clean_runs/`. The batch controller supplies the concrete command; users normally run its launcher instead.

## Export validation

For every unit the exporter checks the saved run/projection/writer receipts with `summarize_run.py`, then reads current HDFS metadata. Current `PROVENANCE.json` must equal the writer's saved provenance. The seven-field R2 status must match the site, table, rows, version, dump date, years, and original completion time.

For each annual file it verifies the current HDFS layout, physical Parquet schema, footer row count, Snappy codec, replication, file length, and HDFS block-checksum value/algorithm against the committed writer evidence. It copies the file to a new guest-local staging tree and repeats the source footer/checksum comparison after the copy. The local file must have the expected length and Parquet envelope. Every local file receives a full SHA-256 digest.

The transfer uses Hadoop 2.6's documented `FileSystem.copyToLocalFile(boolean delSrc, Path src, Path dst, boolean useRawLocalFileSystem)` overload with `delSrc=false` and `useRawLocalFileSystem=true`. Source reads use the normal Hadoop filesystem read path; the exporter does not disable read checksum verification. Raw local output avoids Hadoop-generated `.crc` sidecars in the R2 payload. Official API: <https://hadoop.apache.org/docs/r2.6.0/api/org/apache/hadoop/fs/FileSystem.html>.

The exporter does **not** reparse XML, reread TSV content, or rerun the exact row join. Those full semantic comparisons were performed by the successful VM writer, and their saved evidence is included. Current HDFS footer/block-checksum checks bind this export to those committed files. HDFS block checksums and the package's SHA-256 digests are different checksum schemes and are not described as interchangeable.

Before publication it requires exactly **959 Parquet files plus 72 R2 status files**, covering **24 sites and 24,897,500 rows** according to the pinned, verified unit receipts. It rechecks coverage and saved run metadata for changes during export.

## Output

```text
delivery/
  parquet/posts/site=<site>/year=<year>/part-<year>.parquet
  parquet/users/site=<site>/year=<year>/part-<year>.parquet
  parquet/votes/site=<site>/year=<year>/part-<year>.parquet
  parquet/_status/<site>.<table>.json
  evidence/provenance/...
  evidence/receipts/...
  evidence/runs/...
  COVERAGE.json
  selected_sites.json
  EXPECTED72.reference.json
  EXPORT_RECEIPT.json
  SHA256SUMS.txt
delivery.tar.gz
```

`SHA256SUMS.txt` covers every file in `delivery/` except itself. Metadata is outside the table directories. The status compatibility version remains `v0.4-rc1`; actual producer/code identities remain explicit in the evidence. No Hive/Impala registration or `/project` replacement is performed by this exporter.

The data directory is published by a single rename after validation. The adjacent archive is created separately with standard-library `tarfile`, reread member by member, compared against the local SHA-256 inventory, and atomically renamed. The final output prints the archive path, byte count, and SHA-256. A PASS data directory alone does not mean the archive completed: the controller waits for exporter exit 0 and checks the archive.

## Restart and disk behavior

- An exporter lock prevents two exporters from writing the same destination.
- Before starting, the exporter requires at least 2 GiB free and enough space for two copies of the recorded Parquet bytes plus a 1 GiB reserve. It checks space again before each file and archive member. The batch controller also monitors disk space during the subprocess.
- A failure preserves its staging directory or partial archive for diagnosis. It publishes no new complete data directory before validation. No source or earlier run is deleted.
- A retry with an already published directory requires the identical coverage-file digest, verifies all local file digests and canonical data paths, and rechecks current HDFS. It preserves the original receipt time. A missing archive can then be built; an existing archive must verify exactly and is not overwritten.
- These controls do not make the process continue while the Windows host or VM is powered off or suspended. A restart uses the same batch launcher after the VM is available again.

## Validation performed while preparing this package

Synthetic tests run locally exercise checksum mismatches before and during copy, truncated/bad-envelope copies, changed HDFS metadata, duplicate JSON keys, unsafe paths, accidental overwrite, missing/extra/changed files, symlinks, archive readback, archive reuse, exact coverage totals, duplicate/missing sites, code identities, and target-count typos. Python 2.7 grammar is checked separately. These checks do not constitute an actual Hadoop copy/export run; the first actual VM export is the batch run, and its own log and `EXPORT_RECEIPT.json` record that outcome.
