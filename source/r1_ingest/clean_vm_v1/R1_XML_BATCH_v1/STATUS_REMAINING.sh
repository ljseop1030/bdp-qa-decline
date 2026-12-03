#!/bin/bash
set -eu
exec /usr/local/bin/python2.7 "$HOME/r1_clean_runs/selected24_batch_v1/code/batch.py" status \
  --run-dir "$HOME/r1_clean_runs/selected24_batch_v1"
