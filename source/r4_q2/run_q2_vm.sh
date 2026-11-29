#!/bin/bash
# R4 Q2 on the course VM, nothing to install:
#   Hive qa_decline.site_metrics_monthly (R3 result, already published by R2)
#     -> q2_trend_model_vm.py (system Python, standard library only)
#     -> R2 publish_serving.sh q2  (CSV -> Hive rewrites as Parquet -> /project/serving)
#
#   bash run_q2_vm.sh [out-dir] [reference-dir]
#     out-dir        default /data/work/r4_q2/out_<UTC time>
#     reference-dir  optional: a folder with the 11/28 final CSVs; the new output is
#                    compared cell by cell (compare_q2_outputs.py), mismatch = stop before publishing
# Env: R4_PYTHON (default: python, the VM's 2.6), R4_Q2_NPERM (9999), R4_Q2_SEED (527),
#      R4_Q2_TABLE (qa_decline.site_metrics_monthly), R2_STORAGE (../r2_storage), R4_Q2_PUBLISH (1)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${R4_PYTHON:-python}
OUT=${1:-/data/work/r4_q2/out_$(date -u +%Y%m%dT%H%M%SZ)}
REF=${2:-}
R2=${R2_STORAGE:-$HERE/../r2_storage}
TABLE=${R4_Q2_TABLE:-qa_decline.site_metrics_monthly}

echo "== Q2 model ($($PY -V 2>&1)) from $TABLE -> $OUT"
"$PY" "$HERE/q2_trend_model_vm.py" --table "$TABLE" \
  --n-perm "${R4_Q2_NPERM:-9999}" --seed "${R4_Q2_SEED:-527}" --out "$OUT" || { echo "FAIL: q2 model"; exit 1; }

if [ -n "$REF" ]; then
  echo "== compare with reference $REF"
  "$PY" "$HERE/compare_q2_outputs.py" "$REF" "$OUT" || { echo "FAIL: output differs from the reference"; exit 1; }
fi

if [ "${R4_Q2_PUBLISH:-1}" = 1 ]; then
  echo "== publish to serving tables (R2)"
  bash "$R2/load/publish_serving.sh" q2 "$OUT" || { echo "FAIL: publish_serving.sh q2"; exit 1; }
fi
echo "OK $OUT"
