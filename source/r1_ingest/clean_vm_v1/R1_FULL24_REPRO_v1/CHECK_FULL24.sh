#!/bin/bash
set -eu
r1_entry=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec /usr/local/bin/python2.7 "$r1_entry/preflight.py"
