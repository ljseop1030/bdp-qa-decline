# Data acquisition and exact source inventory

## 1. Prefer the existing matching archives

For the completed project, use the already downloaded selected `.7z` files. Put them in:

```text
C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis
```

The package expects exactly the selected 24 sites (A12/B12), with three unchanged members from each archive: `Posts.xml`, `Users.xml`, and `Votes.xml`. Other members may exist but are not extracted for the main R1 pipeline. The archive files total **4,272,838,827 bytes**. This is the selected source total, not the full Stack Exchange network dump.

## 2. Historical source and current availability

The historical corrected April 2024 item is:

- Item: https://archive.org/details/stackexchange_20240402_bis
- Download pattern: `https://archive.org/download/stackexchange_20240402_bis/<site>.7z`

The corrected-April item and download pattern are corroborated by a published comparison on Meta Stack Exchange (the April 2024 fixed-dump example): https://meta.stackexchange.com/questions/405448/posts-from-deleted-users-are-missing-from-data-explorer-and-data-dump

**Current availability is not established.** The Archive.org item and metadata endpoints were inaccessible through the documentation lookup on 30 November 2026. Therefore this manual does not claim a new successful remote download, verified current hosting availability, or a newly retrieved publisher checksum. The host folder name alone is not the provenance proof.

If acquiring the files anew, use the above item on the host or obtain an authorized copy of the same archived bytes from the project's retained source collection. Verify every file against the fixed project manifest before processing. If a remote endpoint requires sign-in or is unavailable, use its normal authorized access process or obtain the matching retained files; do not silently substitute a newer snapshot, the unfixed release, or merely a same-sized file.

The course-provided original VM image is a separate dependency. Its official distribution URL/checksum was not provided in this session; obtain that from the course distribution rather than inferring a third-party image URL.

## 3. Exact files

Full SHA-256 values and historical download URLs are supplied in `SOURCE_ARCHIVES.json` and the original `source_manifest.original.json` inside the installed payload. They are project-pinned source identities, not claimed to be freshly obtained publisher hash values.

| Archive file | Group | Bytes |
| --- | --- | ---: |
| `civicrm.stackexchange.com.7z` | A | 25,745,967 |
| `codereview.stackexchange.com.7z` | A | 508,596,604 |
| `crafts.stackexchange.com.7z` | B | 8,667,456 |
| `cstheory.stackexchange.com.7z` | A | 44,836,938 |
| `diy.stackexchange.com.7z` | B | 227,459,493 |
| `elementaryos.stackexchange.com.7z` | A | 15,343,127 |
| `fitness.stackexchange.com.7z` | B | 34,959,036 |
| `gaming.stackexchange.com.7z` | A | 241,256,276 |
| `gardening.stackexchange.com.7z` | B | 43,596,356 |
| `interpersonal.stackexchange.com.7z` | B | 36,147,734 |
| `italian.stackexchange.com.7z` | A | 11,102,757 |
| `japanese.stackexchange.com.7z` | A | 71,906,152 |
| `mechanics.stackexchange.com.7z` | B | 65,574,895 |
| `outdoors.stackexchange.com.7z` | B | 31,445,654 |
| `parenting.stackexchange.com.7z` | B | 45,517,811 |
| `pets.stackexchange.com.7z` | B | 27,410,072 |
| `physics.stackexchange.com.7z` | A | 729,272,818 |
| `pt.stackoverflow.com.7z` | A | 456,535,036 |
| `scifi.stackexchange.com.7z` | A | 338,096,971 |
| `security.stackexchange.com.7z` | A | 260,037,012 |
| `unix.stackexchange.com.7z` | A | 705,946,631 |
| `ux.stackexchange.com.7z` | B | 127,002,751 |
| `woodworking.stackexchange.com.7z` | B | 15,364,781 |
| `workplace.stackexchange.com.7z` | B | 201,016,499 |

## 4. Integrity and extraction

The host preparer automatically performs the source checks. Before extracting a site, it verifies the pinned manifest/selection identity, the archive size, and full archive SHA-256. It verifies exact-case requested member names, extracts only the three XML files using Windows `tar.exe`, records their sizes and SHA-256 values, and publishes the completed directory with `INPUT_MANIFEST.json`. Existing input directories are reused only after their identities and current XML hashes match.

A mismatch stops preparation without replacing the input. The VM then validates the received XML bytes against that manifest while interpreting the XML. Copying the original archive or extracting XML on the host does not move XML parsing, data loading, or HDFS processing out of the course VM.

Microsoft documents the Windows built-in tar format support: https://learn.microsoft.com/en-us/windows/tar/

## 5. What to submit

Submit the source package with this acquisition guide, selected-site mapping, fixed archive identities, and the final R1 data artifact/receipts. Retain the original archives separately or provide the team's authorized data-acquisition location. The source ZIP does not embed the 4.27 GB source collection or the VM image.
