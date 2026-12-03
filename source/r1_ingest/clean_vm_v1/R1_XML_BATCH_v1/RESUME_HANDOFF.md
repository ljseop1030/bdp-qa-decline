# Continuation notes for the next review

## Preserve the objective and authorization

Complete selected24 StackExchange R1 ingestion on the default CDH5.4.3/CentOS6.6 practice VM under a short deadline. User permits host unchanged-XML extraction and VM configuration changes; guest installs and host parsing/loading/webserver are forbidden. Do not reopen the approved host-extraction question. Keep new processing in the VM and preserve the old VM/results.

The assistant cannot directly operate the user's Windows VMware instance from its preparation workspace. User runs one host script and one VM launcher. Do not claim remote execution or background monitoring of the user's machine without access evidence.

## State at release creation

User actually completed Crafts pilot v2 and Unix scale v1 on the clean VM. The latest Unix output is recorded in OBSERVED_VM_PROGRESS.json. It shows 338.265 seconds for 4,299,586 rows across three tables; all writers were fresh writes. Remaining22 execution is not yet observed when this package is created.

New queue: R1_XML_BATCH_v1. Default host PREPARE_REMAINING.ps1 prepares22 input directories; START_REMAINING.sh uses existing Crafts/Unix and creates ~/r1_clean_runs/selected24_batch_v1. It processes Physics first, then descending pinned archive size, with Votes/Posts/Users per site. Host and guest can run concurrently; guest waits for atomically published INPUT_MANIFEST.json. Site engine is byte-identical to successful scale v1.

## Main diagnostics

User command: bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/STATUS_REMAINING.sh

- Windows state: C:\BigData\R1_Work\R1_XML_BATCH_v1\HOST_BATCH_STATE.json and HOST_BATCH_RESULT.json.
- Guest queue state: ~/r1_clean_runs/selected24_batch_v1/BATCH_STATE.json, BATCH_RUN.json and batch.log.
- Per-site state: sites/<site>/state.json, supervisor.log, units/<table>/unit.json and spark_*.log.
- New scripts frozen under batch/code; engine frozen separately per site.
- Final coverage: COVERAGE72.json; final complete receipt BATCH_RESULT.json.
- Final binaries: delivery/ and delivery.tar.gz; export receipt inside delivery.

Check state AND live process lock. COMPLETE with process NO is normal. STOPPED is failure, not incomplete printing. WAITING_HOST_XML is expected while host extraction proceeds. If a site worker continues after the queue is stopped, the same launcher adopts it; do not kill it merely because queue status stopped.

Queue failures preserve artifacts and stop; there is no infinite retry. Resuming skips complete sites after receipt checks but may reverify already committed tables inside a partially completed site. New-run benchmark and commit re-verification timings remain distinct. Never patch run identities or claim old measurements as new ones.

## Output contract

24 sites;72units;24,897,500rows;959yearlyParquetfiles. Remaining22:66units;20,546,837rows;883parts. Final R2 tree contains canonical parquet/<table>/site=<host>/year=<YYYY>/part-YYYY.parquet and parquet/_status/<host>.<table>.json. Seven status fields, v0.4-rc1 compatibility, dump_date2024-04-02. Producer identity is separate r1-xml-clean-v1 plus writer revision and exact code hashes. R2 registration and /project replacement are not performed by this batch.

## Verification boundaries

The old mutable RDD.aggregate zero-value bug was corrected before successful Crafts v2/Unix runs. Do not reintroduce it or modern Spark APIs. Proven engine uses Python2.7/Spark1.3/local[1], 1g heap, Snappy, replication1, explicit schema, independent reference aggregates and exact TSV/Parquet rows.

New local tests: batch23 + exporter24 PASS. Actual Windows multi-site wrapper and final Hadoop export are still subject to VM execution. New exporter rechecks CURRENT HDFS layouts/footer/block checksums/metadata and copies actual data, then hashes localfiles/archive. It does not repeat full XML/TSV semantic comparison. If exporter fails, 72 ingestion outputs remain; fix/export separately with proper new release identity instead of reparsing everything.

## Full fresh reproduction

PREPARE_REMAINING.ps1 -All24 + START_FULL24.sh creates a separate ~/r1_clean_runs/full24_fresh_v1 and requires no prior run directories. Do not run both queues at once on the1vCPU VM. Full reproduction manual is REPRODUCE_DEFAULT_VM.md. Existing current user should use remaining22.

## Package identity

The ZIP delivery message gives its actual final SHA-256 and filename. SHA256SUMS.txt inside covers source/docs/reference files except itself. Retain exact ZIP bytes when continuing across sessions. The proven engine identity is 0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97. Selected-sites pin is 01b2deda003de7b4e4fa61f46349c73a1335b770cd1f47aac4a731f081297f24; expected72 pin is 7cbe5024c23bf313223c3b580b8c8137d8a4b7311e0b810cad9d1e7b5a5b98ec.
