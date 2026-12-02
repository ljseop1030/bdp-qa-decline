# Release validation and evidence scope

## Established before this batch

- User-provided actual VM results: Crafts pilot v2 COMPLETE, three units; Unix scale v1 COMPLETE, three units, 4,299,586 rows, 338.265 supervisor seconds.
- Unix's three writer receipts report fresh writes, not existing-commit re-verification.
- The latest Unix evidence status checked saved receipt consistency; it did not reread current HDFS data. Its resource sample reported 8,448,098,304 bytes free and zero swap used at 2026-11-29T23:20:31Z.
- engine/ identity bytes are exactly the successful scale-v1 source identity 0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97. The new wrapper does not modify the XML projector or Spark writer.

## New local verification

- test_batch.py: 23 synthetic tests PASS using the available local Python 3 runtime.
- test_export_r2.py: 24 synthetic tests PASS using the available local Python 3 runtime.
- Queue tests cover selected/full scope, actual pinned totals, readiness boundary, corrupt input, host failures, duplicate locks, live-worker adoption, orphan-writer waiting, frozen-code mismatch, bounded missing-worker detection, prior evidence rejection, missing/wrong full coverage, deterministic retry records, duplicate JSON, and both queue modes' exporter contract.
- Exporter tests cover metadata/shape/path requirements; missing/duplicate/unselected scope; checksum changes before and during copying; truncation and invalid Parquet envelope; status/provenance mismatch; changed/missing/extra local files; checksum inventories; archive member validation and existing-archive reuse.
- Bash syntax of four launch/status scripts PASS.
- Twelve Python sources passed a legacy-grammar parse. This is not execution under Python 2.7.
- Windows multi-site wrapper received source/ownership/guard review. No PowerShell runtime is available in the preparation workspace; that new wrapper was not executed here. Its unchanged native extraction pattern was previously exercised on the user's host for the successful input path.
- Independent review found and resolved a full-reproduction Crafts producer-identity mismatch and a stale active-log reporting issue.

## Runtime gates on the user's machine

- The guest uses its preinstalled /usr/local/bin/python2.7 and CentOS account checks; no interpreter is installed or substituted.
- The launcher reruns the 47 new synthetic tests under actual guest Python 2.7 before background work.
- Each new site uses the unchanged engine's XML/statistics/evidence self-tests; each Spark writer runs its actual Spark statistics checks.
- Every production XML/table/year must satisfy the same row-level and reference contracts used by the successful Unix run.
- The exporter must inspect the current 959 HDFS Parquet files and 72 statuses, produce actual local binaries and pass the checksum/archive readback before batch COMPLETE.

## Not established by this release ZIP

- Successful execution of the new 22-site Windows/VM batch, actual full-batch elapsed time, actual final disk usage and actual new Hadoop export success.
- Re-running the original old-parser Parquet content comparison. Reference comparison uses the pinned historical aggregates and the new writer's exact source-projection/Parquet comparison.
- A new deliberate power-loss/kill test on the user's production VM. Local lock/recovery fixtures verify the wrapper branches; production fault recovery remains subject to the actual interruption and saved state.
- R2 registration, Hive/Impala query completion, R3/R4 execution or a deployed web service.

## Measurement interpretation

The remaining 22 sites contain 20,546,837 expected rows and 883 annual parts. Each remaining individual table has fewer rows than the corresponding Unix table, but XML widths, Spark startup counts, annual-file overhead and host/guest disk contention differ. Scaling only by rows would give approximately 26.9 minutes; scaling only by annual files gives approximately 101.6 minutes. Neither is a forecast. Treat full-batch progress and final receipts as the measurements.

One complete numeric TSV projection of the remaining expected rows has a conservative text-width upper bound of 1,201,345,659 bytes, assuming the fixed numeric schema and exactly the pinned row counts. This excludes failed attempts, caches/spill, HDFS output/metadata, logs and export copies. Live free-space guards remain necessary.
