# Host XML preparation

`PREPARE_REMAINING.ps1` targets Windows PowerShell 5.1 and the already available
Windows `tar.exe`. It extracts only unchanged `Posts.xml`, `Users.xml`, and
`Votes.xml`. XML interpretation, numeric projection, Spark, HDFS, validation of
data rows, and web services run in the course VM.

## Scope and paths

- Default scope: the 22 selected sites other than Crafts and Unix, ordered by
  descending pinned archive byte count, then hostname. The first site is Physics.
- `-All24` selects all 24 sites for a later reproduction from the default image.
  It does not delete or overwrite existing XML directories.
- Sources: `C:\BigData\StackExchange_2024Q1\stackexchange_20240402_bis`.
- Input publication: `C:\BigData\R1_Work\xml\<site>`.
- Kit and host status: `C:\BigData\R1_Work\R1_XML_BATCH_v1`.
- Guest-visible status: `/mnt/hgfs/R1_Work/R1_XML_BATCH_v1/HOST_BATCH_STATE.json`.

Keep the preparing PowerShell window open. The guest queue may be started while
Windows extraction continues: it sees a site's final input directory only after
all three selected members, archive identity and XML byte hashes are verified.

## Integrity and publication

The source manifest and selected-sites JSON are checked against their fixed
SHA-256 values before use. Every planned source archive must exist with its
recorded size before extraction begins. The current site's full archive hash is
checked before extraction and again before publication. Exact-case member
listing must contain each requested XML member once. The three output files must
be regular, nonempty files; their sizes and SHA-256 values are recorded in
`INPUT_MANIFEST.json`. A same-volume directory move publishes the finished site.

Existing site directories are reused only after the manifest identity and all
three current XML content hashes match. A mismatch stops the batch. Files and
failed staging directories are never deleted automatically. Re-running the
script rechecks already prepared inputs and proceeds to the first unfinished
site. It does not resume at a byte offset inside a partially extracted archive.

`HOST_PREPARE.lock` is held using an exclusive Windows file handle. A second
preparation process exits without replacing the running process's status.
Changing between default scope and `-All24` therefore requires the existing
preparation to finish or stop first.

## Capacity and process controls

Each new site extraction requires 20 GiB of current host free space. While
`tar.exe` runs, the script checks approximately once per second for an 8 GiB free
reserve, a 12 GiB total selected-XML growth limit, and a 1,800-second extraction
limit. These numbers are operational stop thresholds; they do not claim a site's
actual XML size or runtime. Prepared XML from every site is retained.

Both native output pipes are drained asynchronously. Failure or interruption
terminates only the owned `tar.exe` process and retains its standard output and
error logs inside the staging directory. The script installs no software,
changes no PowerShell execution policy, and changes no machine power settings.

## Guest coordination

Host state is atomically replaced and has these relevant fields:

| Field | Meaning |
| --- | --- |
| `batch_revision` | `R1_XML_BATCH_v1` |
| `scope` | `remaining22` or `all24` |
| `state` | `RUNNING`, `COMPLETE`, or `STOPPED_REVIEW_REQUIRED` |
| `phase` | Current preparation phase |
| `site` | Current site, or null before/after the site loop |
| `expected_sites` | Ordered list for the selected scope; empty only during initial precheck |
| `expected_count` | 22 or 24 |
| `completed_sites` | Sites checked and prepared in this invocation |
| `updated_at` | UTC timestamp of the last state write |
| `error` | Failure text, or null |
| `active_stage` | Retained stage path when relevant |
| `progress` | Current extraction elapsed seconds, XML bytes and free bytes |

During extraction, state is refreshed about every 15 seconds. Archive listing,
file hashing, and existing-input verification are synchronous and do not have a
15-second heartbeat. A stopped or forcibly closed host console can leave the
last state as `RUNNING`; the guest must use its bounded wait, not treat that state
as proof that a Windows process remains alive. `HOST_BATCH_RESULT.json` is a host
preparation receipt only. It does not establish VM parsing or HDFS completion.

## Validation scope

The owned-process extraction pattern was exercised successfully by the user on
the same host for Crafts and Unix. The new multi-site Windows wrapper has not
been executed in that Windows environment at packaging time. Local static checks
can verify pinned plan selection and the script's structural safeguards, but
they do not substitute for Windows PowerShell execution.
