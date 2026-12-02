# R1 output contract

This contract describes the preserved XML projection and Spark writer, together with the actual completed data delivery. The executable definitions are [project_xml.py](../clean_vm_v1/R1_XML_BATCH_v1/engine/project_xml.py) and [spark_write.py](../clean_vm_v1/R1_XML_BATCH_v1/engine/spark_write.py). The exporter is [export_r2.py](../clean_vm_v1/R1_XML_BATCH_v1/export_r2.py).

## Execution and input boundary

The Windows host extracts the original `Posts.xml`, `Users.xml`, and `Votes.xml` members from each selected `.7z` archive. These are transferred as unchanged XML inputs. XML parsing, numeric projection, Spark processing, HDFS data writing and data validation run inside the course VM, using its existing Python 2.7 and Spark installation. Repository preparation outside the VM copies source, documentation and evidence; it does not execute the production data pipeline.

The site list contains 24 selected communities. Each site has three input tables, producing 72 site/table units. The declared dump date is `2024-04-02`. The parser retains all rows in each selected table; it does not apply the later analysis window or select only question and answer post types.

## Physical columns

Column order is part of the TSV-to-Parquet contract. `bigint` maps to Spark `LongType` / Parquet `INT64`; `int` maps to Spark `IntegerType` / Parquet `INT32`.

| Table | Columns in stored order |
| --- | --- |
| `posts` | `id bigint`, `post_type_id int`, `creation_date bigint`, `parent_id bigint`, `month int` |
| `users` | `id bigint`, `creation_date bigint`, `month int` |
| `votes` | `id bigint`, `vote_type_id int`, `creation_date bigint`, `month int` |

Only `posts.parent_id` is nullable. A missing or empty XML `ParentId` becomes null. The other fields are required. Integer fields are checked against their signed 32-bit or 64-bit ranges. IDs must be unique within each site/table unit; IDs are not assumed unique across different sites or tables.

`creation_date` stores whole UTC Unix epoch seconds. The projection interprets the accepted dump timestamp as UTC and discards fractional seconds. `month` is the integer calendar month, from 1 through 12. The UTC calendar year is represented by the partition directory. This date conversion does not depend on the guest's local timezone.

This is a deliberate numeric-column projection. Text bodies, titles and user-profile attributes are not included. The Votes output does not include `PostId`; downstream code must use the documented stored columns. All observed `PostTypeId` and `VoteTypeId` values are retained rather than filtered during R1 ingestion.

## Layout and status

The exported data artifact contains paths of this form:

```text
delivery/parquet/posts/site=crafts.stackexchange.com/year=2016/part-2016.parquet
delivery/parquet/users/site=crafts.stackexchange.com/year=2016/part-2016.parquet
delivery/parquet/votes/site=crafts.stackexchange.com/year=2016/part-2016.parquet
delivery/parquet/_status/crafts.stackexchange.com.posts.json
```

`site` and `year` are partition-directory values; they are not extra fields in the physical schemas listed above. The writer creates one canonical Parquet part for each nonempty site/table/year combination, with Snappy compression. The actual 24-site delivery contains 959 parts across the 72 units.

Each status JSON has exactly these keys: `site`, `table`, `rows`, `parser_version`, `dump_date`, `finished_at`, and `years`. `years` is a sorted list of integer years. The compatibility value `parser_version: v0.4-rc1` is retained for the downstream status interface. It is not the identity of the clean XML implementation. Clean producer identities, code hashes and writer revisions are recorded separately in provenance and receipts.

The writer first verifies a unit in an isolated attempt location and then commits it under its run-specific HDFS root. Recorded roots are listed in [COVERAGE.json](../evidence/20261130/archive/COVERAGE.json). They must not be confused with an already registered R2 warehouse location. The original writer does not publish to the canonical `/project` path.

## Validation represented by the artifact

The preserved writer checks required types, whole-unit ID uniqueness, annual row counts and UTC date ranges, available reference quality counters, Parquet schema and codec, footer row counts, and exact projected TSV-to-Parquet rows. The export checks current HDFS layout, metadata, footers and block checksums, then computes local file SHA-256 values. The [export receipt](../evidence/20261130/archive/EXPORT_RECEIPT.json) states the precise scope.

An interrupted XML table must be projected again from that table's start. Completed verified units or sites can be reused by the controller. This is not arbitrary byte-offset recovery within an unfinished XML file. A new intentional VM power-off/recovery experiment is not claimed by this release.

## Observed completed totals

| Table | Rows | Parquet parts | Parquet bytes |
| --- | ---: | ---: | ---: |
| Posts | 3,304,101 | 324 | 39,575,778 |
| Users | 2,782,659 | 312 | 25,200,108 |
| Votes | 18,810,740 | 323 | 104,562,369 |
| Total | 24,897,500 | 959 | 169,338,255 |

These values come from [per_table_summary.json](../evidence/20261130/audit/per_table_summary.json), cross-checked against the saved VM receipts and archive inventory. They describe the completed November 30 delivery, not a newly measured execution of the full24 wrapper.

## R2 handoff boundary

The new archive records `r2_registration: NOT_RUN`. Its R1 output contract and compatibility status files are present, but a fresh Hive/Impala registration or downstream acceptance must be recorded separately if performed. The [November 28 R2 results](../../r2_storage/tests/RESULTS_2026-11-28_selected24.md) belong to the earlier delivery and must not be relabeled as acceptance of this archive.
