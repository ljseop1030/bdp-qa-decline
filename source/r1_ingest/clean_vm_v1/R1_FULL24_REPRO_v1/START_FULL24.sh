#!/bin/bash
set -eu
r1_entry=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$r1_entry" != /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1 ]; then
    printf 'Use /mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1/START_FULL24.sh\n' >&2
    exit 1
fi
printf 'R1_FULL24_RELEASE=R1_FULL24_REPRO_v1\n'
exec bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/START_FULL24.sh
