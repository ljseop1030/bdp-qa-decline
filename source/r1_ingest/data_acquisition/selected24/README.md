# R1 selected-24 source acquisition

This directory records the exact source inputs for the clean-VM R1 pipeline. It contains metadata and acquisition instructions; the raw archives and extracted XML are kept outside Git.

## What is fixed

- Selection: 24 sites, with 12 sites in group A and 12 in group B.
- Snapshot identity: the project-retained corrected April 2024 collection, `stackexchange_20240402_bis`.
- Required members per site: unchanged `Posts.xml`, `Users.xml`, and `Votes.xml`.
- Archive identities: file names, byte sizes, and SHA-256 values in the supplied manifests.
- Source files total: 4,272,838,827 bytes for the selected 24 archives.

| File | Purpose |
| --- | --- |
| [selected_sites.json](selected_sites.json) | Byte-identical R1 group mapping; preserve its original CRLF bytes |
| [source_manifest.original.json](source_manifest.original.json) | Original source manifest consumed by the frozen parser payload |
| [SOURCE_ARCHIVES.json](SOURCE_ARCHIVES.json) | Readable selected-archive list with project-pinned hashes and historical source URLs |
| [DATA_ACQUISITION.md](DATA_ACQUISITION.md) | Exact names, acquisition steps, provenance limits, and host extraction rules |

The selection SHA-256 is `01b2deda003de7b4e4fa61f46349c73a1335b770cd1f47aac4a731f081297f24`. The original source-manifest SHA-256 is `d34877175e98acb6016dbf48d9bb35e40e699d6acdc4a2b4c46354f01a9493aa`. These are retained project identities, not newly obtained publisher checksums. The source documentation records that current remote availability was not verified; matching local archives are sufficient for reproduction.

## Where the actual files belong

On the Windows host, the unchanged `.7z` archives belong in:

```text
C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis
```

The release host preparer verifies each archive, extracts the three required XML files, and publishes their input manifest under:

```text
C:\BigData\R1_Work\xml\<site>
```

The course VM sees that share at `/mnt/hgfs/R1_Work`. XML interpretation, projection to TSV, Spark conversion, HDFS storage, verification, and data export run inside the original course VM. No additional VM package installation is required by this source package.

## How to reproduce

Start at [the R1 README](../../README.md). Download the exact [R1_FULL24_REPRO_v1.zip](../../packages/R1_FULL24_REPRO_v1.zip) and [checksum](../../packages/R1_FULL24_REPRO_v1.zip.sha256) from this repository, then follow the [teammate quick start](../../docs/TEAMMATE_QUICKSTART_KO.md). A GitHub Release is not required. The Git-readable wrapper also includes its embedded ZIP; use the packaged ZIP at the documented fixed shared-folder location for execution.

The wrapper covers all 24 sites without requiring the earlier Crafts or Unix runs. Its source checks have been recorded, while a new combined Windows-and-VM full-24 rehearsal is still marked `NOT_RUN`. The completed data artifact came from the verified Crafts and Unix pilots followed by the remaining 22-site batch. See [the retained source-release record](../../clean_vm_v1/R1_FULL24_REPRO_v1/SOURCE_RELEASE.json) for that distinction.
