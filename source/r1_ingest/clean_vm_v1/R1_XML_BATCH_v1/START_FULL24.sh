#!/bin/bash
set -eu
r1_batch_kit=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/local/bin/python2.7 "$r1_batch_kit/batch.py" start \
  --mode all24 --run-dir "$HOME/r1_clean_runs/full24_fresh_v1"
