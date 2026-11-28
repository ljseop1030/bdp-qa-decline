#!/bin/bash
# Publish R3 / R4 results into the fixed serving paths and refresh Impala.
#
#   publish_serving.sh metrics <r3-run-id>          R3 site_metrics_monthly
#   publish_serving.sh q2 <local-dir>               R4 site_trend_model / site_trend_summary /
#                                                   q2_group_summary, each <table>.parquet or <table>.csv
#                                                   (.parquet wins if both; group summary optional)
#   add --dry-run as the last argument to only print what would happen.
#
# Serving paths are fixed (/project/serving/<table>) so the API and the
# web page never change when a new run is published. The previous files are
# moved to /project/serving/_prev/<table>.<UTC time> (not deleted).
#
# metrics: needs /project/statistics/<run-id>/_R3_SUCCESS.json with
#          complete=true and full_scope=true, and rows = expected_rows.
#          R3's own register_serving.hql changes the table LOCATION instead;
#          R2 copies so the serving path stays fixed (11/21 decision).
set -u
declare -A KIND
DB=qa_decline
SERVING=/project/serving
STAT=/project/statistics
LOGDIR=${R2_LOG_DIR:-/data/work/r2/logs}
DRY=0
for a in "$@"; do [ "$a" = "--dry-run" ] && DRY=1; done
mkdir -p "$LOGDIR"
LOG="$LOGDIR/publish_serving.log"
NOW=$(date -u +%Y%m%dT%H%M%SZ)

say() { echo "$*" | tee -a "$LOG"; }
run() { say "+ $*"; [ $DRY -eq 1 ] && return 0; "$@" || { say "FAIL: $*"; exit 1; }; }
impala_count() {
  impala-shell -B -q "REFRESH $DB.$1; SELECT COUNT(*) FROM $DB.$1" 2>/dev/null | tail -1
}

# swap <table> <source-kind> <source...>: stage, move old aside, move new in
swap_dir() {
  local table=$1; shift
  local stage="$SERVING/_stage/$table.$NOW"
  run hdfs dfs -mkdir -p "$stage" "$SERVING/_prev"
  "$@" "$stage"                       # caller fills the stage dir
  if hdfs dfs -test -d "$SERVING/$table"; then
    run hdfs dfs -mv "$SERVING/$table" "$SERVING/_prev/$table.$NOW"
  fi
  run hdfs dfs -mv "$stage" "$SERVING/$table"
}

case "${1:-}" in
  metrics)
    RUN=${2:?usage: publish_serving.sh metrics <r3-run-id>}
    SRC="$STAT/$RUN/site_metrics_monthly"
    RECEIPT=$(hdfs dfs -cat "$STAT/$RUN/_R3_SUCCESS.json" 2>/dev/null) \
      || { say "FAIL: no $STAT/$RUN/_R3_SUCCESS.json"; exit 1; }
    read COMPLETE FULL ROWS EXP SCOPE <<EOF
$(echo "$RECEIPT" | python -c 'import json,sys; r=json.load(sys.stdin); print("%s %s %s %s %s" % (r.get("complete"), r.get("full_scope"), r.get("rows"), r.get("expected_rows"), r.get("scope_id")))')
EOF
    say "== $NOW metrics run=$RUN scope=$SCOPE complete=$COMPLETE full_scope=$FULL rows=$ROWS expected=$EXP"
    if [ "$COMPLETE" != "True" ] || [ "$FULL" != "True" ] || [ "$ROWS" != "$EXP" ]; then
      say "FAIL: R3 run is not a complete full-scope result (SUBSET ONLY is not published)"; exit 1
    fi
    copy_metrics() { run hdfs dfs -cp "$SRC/*.parquet" "$1/"; }
    swap_dir site_metrics_monthly copy_metrics
    if [ $DRY -eq 0 ]; then
      run hive -S -e "ALTER TABLE $DB.site_metrics_monthly SET TBLPROPERTIES ('r2.data'='R3 run $RUN scope $SCOPE published $NOW')"
      GOT=$(impala_count site_metrics_monthly)
      say "impala rows: $GOT (expected $EXP)"
      [ "$GOT" = "$EXP" ] || { say "FAIL: row count mismatch, previous files are in $SERVING/_prev/site_metrics_monthly.$NOW"; exit 1; }
    fi
    ;;
  q2)
    DIR=${2:?usage: publish_serving.sh q2 <local-dir-with-R4-output>}
    say "== $NOW q2 from $DIR"
    # Parquet: copied as is. CSV: header checked against the table, put into
    # /project/serving/_csv/<table>, then Hive rewrites it as Parquet (Impala 2.2 safe).
    for t in site_trend_model site_trend_summary q2_group_summary; do
      if [ -f "$DIR/$t.parquet" ]; then KIND[$t]=parquet
      elif [ -f "$DIR/$t.csv" ]; then KIND[$t]=csv
      elif [ $t = q2_group_summary ]; then KIND[$t]=none; say "skip $t (no file)"
      else say "FAIL: missing $DIR/$t.parquet or $DIR/$t.csv"; exit 1; fi
    done
    for t in site_trend_model site_trend_summary q2_group_summary; do
      case ${KIND[$t]} in
        parquet)
          say "$t <- $t.parquet"
          put_pq() { run hdfs dfs -put "$DIR/$t.parquet" "$1/"; }
          swap_dir $t put_pq ;;
        csv)
          say "$t <- $t.csv (Hive rewrite to Parquet)"
          want=$(hive -S -e "DESCRIBE $DB.$t" 2>/dev/null | awk '{print $1}' | grep -v '^#' | grep -v '^$' | paste -sd, -)
          got=$(head -1 "$DIR/$t.csv" | tr -d '\r' | tr '-' '_' | tr 'A-Z' 'a-z')
          if [ "$got" != "$(echo "$want" | tr 'A-Z' 'a-z')" ]; then
            say "FAIL: $t.csv header does not match table columns (order matters)"
            say "  csv  : $got"; say "  table: $want"; exit 1
          fi
          first=${want%%,*}
          run hdfs dfs -mkdir -p "$SERVING/_csv/$t"
          run hdfs dfs -rm -r -f -skipTrash "$SERVING/_csv/$t/*"
          run hdfs dfs -put "$DIR/$t.csv" "$SERVING/_csv/$t/"
          if hdfs dfs -test -d "$SERVING/$t"; then
            run hdfs dfs -mv "$SERVING/$t" "$SERVING/_prev/$t.$NOW"
          fi
          run hdfs dfs -mkdir -p "$SERVING/$t"
          run hive -S -e "SET parquet.compression=SNAPPY;
INSERT OVERWRITE TABLE $DB.$t SELECT * FROM $DB.${t}_csv WHERE $first <> '$first'" ;;
      esac
    done
    if [ $DRY -eq 0 ]; then
      # Impala reads Parquet by position, Hive by name: equal non-null counts of the
      # a late, always-filled, lower-case column in both engines = columns are where the DDL says.
      for tc in site_trend_model:unit site_trend_summary:is_primary q2_group_summary:primary_model; do
        t=${tc%%:*}; c=${tc#*:}
        [ "${KIND[$t]}" = none ] && continue
        n_imp=$(impala_count $t)
        c_imp=$(impala-shell -B -q "SELECT COUNT($c) FROM $DB.$t" 2>/dev/null | tail -1)
        c_hive=$(hive -S -e "SELECT COUNT($c) FROM $DB.$t" 2>/dev/null | tail -1)
        say "rows $t: $n_imp  count($c) impala=$c_imp hive=$c_hive"
        if [ -z "$n_imp" ] || [ "$c_imp" != "$n_imp" ] || [ "$c_hive" != "$n_imp" ]; then
          say "FAIL: $t column check (previous files are in $SERVING/_prev/$t.$NOW)"; exit 1
        fi
      done
    fi
    ;;
  *)
    sed -n '2,8p' "$0"; exit 2 ;;
esac
say "OK"
