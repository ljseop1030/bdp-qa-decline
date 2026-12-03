#!/bin/bash
set -eu
if [ ! -f "$HOME/r1_clean_runs/full24_fresh_v1/BATCH_RUN.json" ]; then
    printf 'R1_FULL24_STATE=NOT_STARTED\n'
    printf 'R1_FULL24_EXISTING_SELECTED24_RUN=UNCHANGED\n'
    exit 0
fi
exec bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/STATUS_FULL24.sh
