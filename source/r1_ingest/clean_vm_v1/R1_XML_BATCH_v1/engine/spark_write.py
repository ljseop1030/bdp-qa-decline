from __future__ import print_function

"""Stock Python 2.7 / Spark 1.3 writer for one completed XML projection.

Only the caller-owned /user/training/r1_clean_<runid> tree is writable.
The controller owns queue locking, timeouts, XML identity, and queue recovery.
No canonical /project path is read or changed. Failed attempts are retained.
"""

import argparse
import errno
import fcntl
import hashlib
import json
import os
import re
import sys
import time
import traceback
import uuid

try:
    integer64 = long
    integer_types = (int, long)
    string_types = (basestring,)
except NameError:
    integer64 = int
    integer_types = (int,)
    string_types = (str,)

PRODUCER = "r1-xml-clean-v1"
WRITER_REVISION = "r1-clean-writer-v2-partition-stats"
# Each item collected is seven fields plus at most 12 month/3 type counters.
# The limit is checked before collecting any partition summaries.
MAX_STATS_PARTITIONS = 4096
SCHEMAS = {
    "posts": [("id", "bigint"), ("post_type_id", "int"),
              ("creation_date", "bigint"), ("parent_id", "bigint"),
              ("month", "int")],
    "users": [("id", "bigint"), ("creation_date", "bigint"),
              ("month", "int")],
    "votes": [("id", "bigint"), ("vote_type_id", "int"),
              ("creation_date", "bigint"), ("month", "int")]
}
STATUS_KEYS = set(["site", "table", "rows", "parser_version", "dump_date",
                   "finished_at", "years"])
SHA_RE = re.compile(r"\A[0-9a-f]{64}\Z")


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def emit(phase, **values):
    values.update({"phase": phase, "at_utc": utc_now()})
    print("R1_WRITE " + json.dumps(values, sort_keys=True))
    sys.stdout.flush()


def integer(value, label):
    check(isinstance(value, integer_types) and not isinstance(value, bool),
          label + " must be an integer")
    return integer64(value)


def sha_value(value, label):
    check(isinstance(value, string_types) and SHA_RE.match(value),
          label + " must be a lowercase SHA-256")
    return value


def grouped_post_types(counts):
    result = {"1": 0, "2": 0, "other": 0}
    for kind, count in counts.items():
        check(integer(count, "post type count") >= 0, "Negative post type count")
        result[kind if kind in ("1", "2") else "other"] += count
    return result


def compare_quality(actual, expected, label):
    for key in ("sum_id", "null_parent_id", "post_type_counts", "observed_month_counts"):
        if key in actual and key in expected:
            left, right = actual[key], expected[key]
            if key == "post_type_counts":
                left, right = grouped_post_types(left), grouped_post_types(right)
            check(left == right, label + " quality mismatch: " + key)


def file_identity(path):
    before = os.stat(path)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    after = os.stat(path)
    check((before.st_ino, before.st_size, before.st_mtime) ==
          (after.st_ino, after.st_size, after.st_mtime),
          "File changed while hashing: " + path)
    return {"bytes": after.st_size, "sha256": digest.hexdigest()}


def load_json(path):
    check(os.path.getsize(path) <= 8 * 1024 * 1024,
          "Unexpectedly large JSON: " + path)
    with open(path, "rb") as handle:
        payload = handle.read()
    return json.loads(payload.decode("utf-8")), hashlib.sha256(payload).hexdigest()


def require_guest_path(path):
    """Reject known host/network mounts without invoking external programs."""
    real = os.path.realpath(path)
    mounts = []
    with open("/proc/mounts", "r") as handle:
        for line in handle:
            fields = line.split()
            if len(fields) >= 3:
                mountpoint = fields[1].replace("\\040", " ").replace("\\134", "\\")
                if real == mountpoint or real.startswith(mountpoint.rstrip("/") + "/"):
                    mounts.append((len(mountpoint), fields[2]))
    check(mounts, "Cannot identify the filesystem for " + real)
    kind = max(mounts)[1].lower()
    check("hgfs" not in kind and kind not in ("nfs", "nfs4", "cifs", "smbfs", "9p"),
          "Projection and receipt must be on guest disk, not " + kind)
    return real


def load_contract(args):
    projection_path = require_guest_path(args.projection)
    projection, projection_sha = load_json(projection_path)
    expected, expected_sha = load_json(args.expected)
    check(expected_sha == sha_value(args.expected_sha256, "expected SHA"),
          "Expected manifest SHA-256 mismatch")
    sha_value(args.code_sha256, "code SHA")
    check(projection.get("format") == "r1-xml-projection-v1" and
          projection.get("producer_version") == PRODUCER,
          "Unsupported projection receipt")
    site, table = projection.get("site"), projection.get("table")
    check(isinstance(site, string_types) and
          re.match(r"\A[a-z0-9-]+(?:\.[a-z0-9-]+)+\Z", site), "Unsafe site name")
    check(table in SCHEMAS, "Unsupported table")
    matches = [unit for unit in expected["units"]
               if unit.get("site") == site and unit.get("table") == table]
    check(len(matches) == 1, "Expected manifest must contain exactly one matching unit")
    baseline = matches[0]
    rows = integer(projection["rows"], "projection rows")
    check(rows > 0 and rows == integer(baseline["rows"], "expected rows") and
          rows == integer(baseline["unique_ids"], "expected unique IDs"),
          "Total/unique row-count contract mismatch")
    years = projection["years"]
    check(isinstance(years, dict) and years, "Projection must contain annual TSVs")
    check(all(re.match(r"\A[0-9]{4}\Z", year) for year in years), "Invalid year key")
    year_numbers = sorted(int(year) for year in years)
    check(year_numbers == sorted(baseline["years"]) and
          set(years) == set(baseline["year_rows"]), "Expected year set mismatch")
    xml = projection["xml"]
    sha_value(xml["sha256"], "XML SHA")
    check(integer(xml["bytes"], "XML bytes") > 0, "Empty source XML identity")
    quality = baseline["quality"]
    for key in ("min_creation_epoch_utc", "max_creation_epoch_utc"):
        check(integer(projection[key], key) == integer(quality[key], "expected " + key),
              "Expected epoch range mismatch: " + key)
    compare_quality(projection.get("quality", {}), quality, "Projection/reference")
    directory = os.path.dirname(projection_path)
    descriptors = []
    for year in sorted(years):
        item = years[year]
        check(integer(item["rows"], "annual rows") > 0 and
              item["rows"] == integer(baseline["year_rows"][year], "expected annual rows"),
              "Expected annual count mismatch: " + year)
        path = item["path"]
        check(isinstance(path, string_types), "TSV path is not a string")
        path = require_guest_path(os.path.join(directory, path))
        check(path.startswith(directory + os.sep) and os.path.isfile(path),
              "TSV must be a regular file inside its projection directory")
        check(integer(item["bytes"], "TSV bytes") > 0, "Empty TSV")
        sha_value(item["sha256"], "TSV SHA")
        low = integer(item["min_creation_epoch_utc"], "annual minimum epoch")
        high = integer(item["max_creation_epoch_utc"], "annual maximum epoch")
        check(low <= high and time.gmtime(low).tm_year == int(year) and
              time.gmtime(high).tm_year == int(year), "Invalid annual epoch range")
        descriptors.append((year, item, path))
    check(sum(item["rows"] for _, item, _ in descriptors) == rows,
          "Annual counts do not sum to total")
    check(min(item["min_creation_epoch_utc"] for _, item, _ in descriptors) ==
          projection["min_creation_epoch_utc"] and
          max(item["max_creation_epoch_utc"] for _, item, _ in descriptors) ==
          projection["max_creation_epoch_utc"], "Global/annual epoch range mismatch")
    check(re.match(r"\A/user/training/r1_clean_[A-Za-z0-9_-]+\Z", args.hdfs_run_root),
          "HDFS run root must be a scoped /user/training/r1_clean_<runid> path")
    receipt = require_guest_path(args.receipt)
    check(os.path.isdir(os.path.dirname(receipt)), "Receipt parent directory must exist")
    return projection, projection_sha, baseline, descriptors, receipt


def verify_tsv_files(descriptors):
    for year, item, path in descriptors:
        emit("HASH_TSV", year=int(year))
        check(file_identity(path) == {"bytes": item["bytes"], "sha256": item["sha256"]},
              "TSV bytes/SHA mismatch: " + path)


def parse_tsv(line, table, year):
    tokens = line.split("\t")
    schema = SCHEMAS[table]
    check(len(tokens) == len(schema), "Wrong TSV column count")
    values = []
    for token, (name, kind) in zip(tokens, schema):
        if name == "parent_id" and token == "\\N":
            values.append(None)
            continue
        value = integer64(token)
        check(token == str(value), "Noncanonical TSV integer in " + name)
        lower, upper = ((-2147483648, 2147483647) if kind == "int" else
                        (-9223372036854775808, 9223372036854775807))
        check(lower <= value <= upper, "Integer overflow in " + name)
        values.append(int(value) if kind == "int" else value)
    row = tuple(values)
    epoch = row[1 if table == "users" else 2]
    date = time.gmtime(epoch)
    check(date.tm_year == int(year) and date.tm_mon == row[-1],
          "UTC epoch/year/month disagreement")
    return row


def parser_for(table, year):
    def parse(line):
        return parse_tsv(line, table, year)
    return parse


def source_rdd(sc, table, year, path):
    # local[1] is mandatory: the same guest hosts driver and Python worker.
    uri = sc._jvm.java.io.File(path).toURI().toString()
    return sc.textFile(str(uri), 1).map(parser_for(table, year))


def year_stat_add(table):
    epoch_index = 1 if table == "users" else 2
    def add(stats, row):
        epoch = row[epoch_index]
        stats[0] += 1
        if stats[1] is None or epoch < stats[1]:
            stats[1] = epoch
        if stats[2] is None or epoch > stats[2]:
            stats[2] = epoch
        stats[3] += row[0]
        if table == "posts":
            stats[4] += int(row[3] is None)
            kind = str(row[1]) if row[1] in (1, 2) else "other"
            stats[5][kind] = stats[5].get(kind, 0) + 1
        stats[6][str(row[-1])] = stats[6].get(str(row[-1]), 0) + 1
        return stats
    return add


def stat_merge(left, right):
    if not right[0]:
        return left
    left[0] += right[0]
    left[1] = right[1] if left[1] is None else min(left[1], right[1])
    left[2] = right[2] if left[2] is None else max(left[2], right[2])
    left[3] += right[3]
    left[4] += right[4]
    for index in (5, 6):
        for key, value in right[index].items():
            left[index][key] = left[index].get(key, 0) + value
    return left


def fresh_stats():
    return [0, None, None, 0, 0, {}, {}]


def year_partition_stats(table):
    add = year_stat_add(table)
    def summarize(iterator):
        # Allocate inside each worker's partition invocation, not in a closure
        # or an aggregate zeroValue. Spark 1.3's aggregate/fold pipeline shares
        # mutable zeros (SPARK-6551), which doubled the v1 counters.
        stats = fresh_stats()
        for row in iterator:
            add(stats, row)
        yield stats
    return summarize


def compute_year_stats(source, table):
    check(table in SCHEMAS, "Unsupported statistics table")
    partitions = int(source.getNumPartitions())
    check(0 <= partitions <= MAX_STATS_PARTITIONS,
          "Statistics partition count exceeds safe summary bound: " + str(partitions))
    # Only one bounded summary per input partition crosses to the driver.
    # Raw TSV rows are never collected. This deliberately avoids aggregate,
    # fold, and their mutable-zero semantics in the stock Spark version.
    summaries = source.mapPartitions(year_partition_stats(table)).collect()
    check(len(summaries) == partitions, "Expected one statistics summary per partition")
    result = fresh_stats()
    for summary in summaries:
        check(isinstance(summary, list) and len(summary) == 7,
              "Malformed partition statistics summary")
        stat_merge(result, summary)
    return result


def check_annual_stats(year, item, stats):
    expected = (item["rows"], item["min_creation_epoch_utc"], item["max_creation_epoch_utc"])
    observed = tuple(stats[:3])
    check(observed == expected,
          "TSV annual count/range mismatch: year=%s expected_rows=%s observed_rows=%s "
          "expected_epoch_range=[%s,%s] observed_epoch_range=[%s,%s]" %
          (year, expected[0], observed[0], expected[1], expected[2], observed[1], observed[2]))


def stats_test_fixtures():
    # Hand-calculated expectations; these do not call the implementation under test.
    return {
        "posts": (
            [(integer64(1), 1, integer64(1704067200), None, 1),
             (integer64(4000000001), 2, integer64(1704153600), integer64(1), 1),
             (integer64(9), 3, integer64(1709251200), None, 3),
             (integer64(7), 2, integer64(1706745600), integer64(1), 2)],
            [4, 1704067200, 1709251200, integer64(4000000018), 2,
             {"1": 1, "2": 2, "other": 1}, {"1": 2, "2": 1, "3": 1}]),
        "users": (
            [(integer64(-1), integer64(1704067200), 1),
             (integer64(4000000002), integer64(1709210096), 2),
             (integer64(5), integer64(1706745600), 2)],
            [3, 1704067200, 1709210096, integer64(4000000006), 0, {}, {"1": 1, "2": 2}]),
        "votes": (
            [(integer64(10), 2, integer64(1704067200), 1),
             (integer64(4000000003), 16, integer64(1711843200), 3),
             (integer64(12), 1, integer64(1706745600), 2)],
            [3, 1704067200, 1711843200, integer64(4000000025), 0, {},
             {"1": 1, "2": 1, "3": 1}])
    }


def stats_runtime_self_test(sc):
    emit("STATS_SELF_TEST_START", writer_revision=WRITER_REVISION)
    cases = 0
    for table, (rows, expected) in sorted(stats_test_fixtures().items()):
        for partitions in (1, 5):
            observed = compute_year_stats(sc.parallelize(rows, partitions), table)
            check(observed == expected,
                  "Runtime statistics self-test failed: table=%s partitions=%d expected=%r observed=%r" %
                  (table, partitions, expected, observed))
            cases += 1
        # Five partitions above also exercise empty partitions among real rows.
        observed = compute_year_stats(sc.parallelize([], 2), table)
        check(observed == fresh_stats(), "Empty-input statistics self-test failed: " + table)
        cases += 1
    emit("STATS_SELF_TEST_PASS", cases=cases, writer_revision=WRITER_REVISION)
    return cases


def add_measured_quality(quality, stats, table, year):
    quality["sum_id"] += stats[3]
    for month, count in stats[6].items():
        quality["observed_month_counts"]["%s-%02d" % (year, int(month))] = count
    if table == "posts":
        quality["null_parent_id"] += stats[4]
        for kind, count in stats[5].items():
            quality["post_type_counts"][kind] += count


def keyed(row):
    return (row[0], tuple(row))


def different(pair):
    left, right = pair[1]
    return left is None or right is None or left != right


def normalized_reader(names, table, site, year):
    physical = [name for name, _ in SCHEMAS[table]]
    indices = [names.index(name) for name in physical]
    extras = [(names.index(name), name) for name in names if name not in physical]
    def normalize(row):
        for index, name in extras:
            value = row[index]
            check(value == site if name == "site" else str(value) == year,
                  "Discovered partition value mismatch: " + name)
        return tuple(row[index] for index in indices)
    return normalize


def worker_identity(unused):
    return {"python": os.path.realpath(sys.executable),
            "version": list(sys.version_info[:3])}


class Hdfs(object):
    def __init__(self, sc):
        self.sc = sc
        self.jvm = sc._jvm
        self.Path = self.jvm.org.apache.hadoop.fs.Path
        self.conf = sc._jsc.hadoopConfiguration()
        self.conf.set("dfs.replication", "1")
        self.fs = self.jvm.org.apache.hadoop.fs.FileSystem.get(self.conf)
        check(str(self.fs.getUri().getScheme()) == "hdfs", "Default filesystem is not HDFS")

    def exists(self, path):
        return self.fs.exists(self.Path(path))

    def mkdir(self, path):
        check(self.fs.mkdirs(self.Path(path)) and
              self.fs.getFileStatus(self.Path(path)).isDirectory(), "Cannot create " + path)

    def rename_new(self, source, target):
        check(not self.exists(target), "Refusing existing destination: " + target)
        # The per-unit writer flock stays held even if the supervisor dies.
        # The controller must use the same unit directory for every retry.
        check(self.fs.rename(self.Path(source), self.Path(target)), "HDFS rename failed")
        check(not self.exists(source) and self.exists(target), "HDFS rename was not completed")

    def names(self, path):
        return dict((str(item.getPath().getName()), item)
                    for item in self.fs.listStatus(self.Path(path)))

    def exact_names(self, path, required, optional=()):
        names = self.names(path)
        check(set(required) <= set(names) <= set(required) | set(optional),
              "Unexpected HDFS directory contents: " + path)
        return names

    def read_json(self, path):
        info = self.fs.getFileStatus(self.Path(path))
        check(info.isFile() and 0 < info.getLen() <= 1024 * 1024,
              "Invalid HDFS JSON file: " + path)
        reader = self.jvm.java.io.BufferedReader(self.jvm.java.io.InputStreamReader(
            self.fs.open(self.Path(path)), "UTF-8"))
        lines = []
        try:
            while True:
                line = reader.readLine()
                if line is None:
                    break
                lines.append(line)
        finally:
            reader.close()
        return json.loads("\n".join(lines))

    def write_json(self, path, value):
        check(not self.exists(path), "Refusing existing metadata: " + path)
        # One ASCII line also keeps Py4J metadata readback to one readLine RPC.
        payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        stream = self.fs.create(self.Path(path), False)
        try:
            stream.writeBytes(payload)
        finally:
            stream.close()
        check(self.read_json(path) == value, "Metadata readback mismatch: " + path)

    def canonicalize_part(self, year_dir, year):
        entries = self.names(year_dir)
        parts = [item for name, item in entries.items()
                 if name.startswith("part-") and item.isFile()]
        check(len(parts) == 1, "Spark did not produce one annual part")
        target = year_dir + "/part-" + year + ".parquet"
        source = str(parts[0].getPath().toUri().getPath())
        if source != target:
            self.rename_new(source, target)
        # Summary files can contain the original Spark part name. These two
        # files are derived metadata inside this newly created attempt only.
        for name in ("_metadata", "_common_metadata"):
            path = year_dir + "/" + name
            if self.exists(path):
                check(self.fs.getFileStatus(self.Path(path)).isFile() and
                      self.fs.delete(self.Path(path), False), "Cannot remove stale summary metadata")
        return target

    def footer(self, path, table, rows):
        info = self.fs.getFileStatus(self.Path(path))
        check(info.isFile() and info.getLen() > 0, "Missing/empty Parquet part")
        check(info.getReplication() == 1, "Parquet replication is not 1")
        footer = self.jvm.parquet.hadoop.ParquetFileReader.readFooter(self.conf, self.Path(path))
        fields = footer.getFileMetaData().getSchema().getFields()
        physical = []
        for index in range(fields.size()):
            field = fields.get(index)
            check(field.isPrimitive(), "Unexpected nested Parquet field")
            physical.append((str(field.getName()),
                             str(field.asPrimitiveType().getPrimitiveTypeName().name())))
        check(physical == [(name, "INT64" if kind == "bigint" else "INT32")
                           for name, kind in SCHEMAS[table]], "Physical Parquet schema mismatch")
        blocks, codecs, footer_rows = footer.getBlocks(), set(), 0
        for index in range(blocks.size()):
            block = blocks.get(index)
            footer_rows += block.getRowCount()
            columns = block.getColumns()
            for column in range(columns.size()):
                codecs.add(str(columns.get(column).getCodec().name()))
        check(codecs == set(["SNAPPY"]) and footer_rows == rows,
              "Parquet footer codec/count mismatch")
        checksum = self.fs.getFileChecksum(self.Path(path))
        check(checksum is not None, "HDFS returned no file checksum")
        return {"bytes": int(info.getLen()), "codecs": ["SNAPPY"], "replication": 1,
                "footer_rows": int(footer_rows), "physical_schema": [list(pair) for pair in physical],
                "hdfs_block_checksum": str(checksum.toString()),
                "hdfs_block_checksum_algorithm": str(checksum.getAlgorithmName())}


def validate_year(sc, sql_ctx, hdfs, source, table, site, year, item, year_dir):
    canonical = "part-" + year + ".parquet"
    entries = hdfs.exact_names(year_dir, [canonical], ["_SUCCESS"])
    check(all(info.isFile() for info in entries.values()), "Unexpected annual subdirectory")
    path = year_dir + "/" + canonical
    details = hdfs.footer(path, table, item["rows"])
    frame = sql_ctx.parquetFile(path)
    fields = [(field.name, field.dataType.simpleString()) for field in frame.schema.fields]
    physical = [pair for pair in fields if pair[0] not in ("site", "year")]
    check(physical == SCHEMAS[table] and len(set(name for name, _ in fields)) == len(fields) and
          all(name in dict(SCHEMAS[table]) or name in ("site", "year") for name, _ in fields),
          "Spark readback schema mismatch")
    observed = frame.rdd.map(normalized_reader([name for name, _ in fields], table, site, year))
    check(observed.count() == item["rows"], "Parquet annual row-count mismatch")
    mismatch = source.map(keyed).fullOuterJoin(observed.map(keyed), 1).filter(different).take(1)
    check(not mismatch, "Exact TSV/Parquet row comparison failed: " + repr(mismatch[:1]))
    details.update({"rows": item["rows"], "min_creation_epoch_utc": item["min_creation_epoch_utc"],
                    "max_creation_epoch_utc": item["max_creation_epoch_utc"],
                    "exact_tsv_row_comparison": "PASS"})
    return details


def check_layout(hdfs, unit, site, table, years):
    hdfs.exact_names(unit, ["parquet", "PROVENANCE.json"])
    hdfs.exact_names(unit + "/parquet", [table, "_status"])
    hdfs.exact_names(unit + "/parquet/" + table, ["site=" + site])
    hdfs.exact_names(unit + "/parquet/" + table + "/site=" + site,
                     ["year=" + year for year in years])
    hdfs.exact_names(unit + "/parquet/_status", [site + "." + table + ".json"])


def validate_status(status, projection, baseline):
    check(set(status) == STATUS_KEYS, "Status must contain exactly seven fields")
    wanted = {"site": projection["site"], "table": projection["table"],
              "rows": projection["rows"], "parser_version": "v0.4-rc1",
              "dump_date": baseline["dump_date"], "years": sorted(int(y) for y in projection["years"])}
    check(all(status.get(key) == value for key, value in wanted.items()), "Status contract mismatch")
    time.strptime(status["finished_at"], "%Y-%m-%dT%H:%M:%SZ")


def local_receipt(path, value):
    temporary = path + ".tmp." + uuid.uuid4().hex
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        json.dump(value, handle, sort_keys=True, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.rename(temporary, path)
    directory_fd = os.open(os.path.dirname(path), os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _run_locked(args):
    started = time.time()
    check(sys.version_info[:2] == (2, 7), "Use stock Python 2.7 through spark-submit")
    projection, projection_sha, baseline, descriptors, receipt_path = load_contract(args)
    site, table = projection["site"], projection["table"]
    writer_sha = file_identity(os.path.abspath(__file__))["sha256"]
    verify_tsv_files(descriptors)
    from pyspark import SparkConf, SparkContext, StorageLevel
    from pyspark.sql import SQLContext
    from pyspark.sql.types import StructType, StructField, LongType, IntegerType

    conf = SparkConf().setAppName("R1 clean writer " + site + "." + table)
    conf.set("spark.hadoop.dfs.replication", "1")
    emit("SPARK_START", site=site, table=table)
    sc = SparkContext(conf=conf)
    receipt = None
    try:
        check(sc.master == "local[1]" and sc.version.startswith("1.3."),
              "Writer requires Spark 1.3 --master local[1]")
        worker = sc.parallelize([0], 1).map(worker_identity).collect()[0]
        check(worker["version"][:2] == [2, 7] and
              worker["python"] == os.path.realpath("/usr/local/bin/python2.7"),
              "Unexpected Python worker runtime")
        stats_runtime_self_test(sc)
        hdfs = Hdfs(sc)
        final = args.hdfs_run_root + "/units/" + site + "." + table
        identity = {"format": "r1-clean-unit-provenance-v1", "producer_version": PRODUCER,
                    "writer_revision": WRITER_REVISION,
                    "code_sha256": args.code_sha256, "writer_source_sha256": writer_sha,
                    "projection_receipt_sha256": projection_sha,
                    "expected_manifest_sha256": args.expected_sha256,
                    "source_xml_sha256": projection["xml"]["sha256"],
                    "source_xml_bytes": projection["xml"]["bytes"],
                    "site": site, "table": table, "rows": projection["rows"],
                    "hdfs_unit_root": final, "hdfs_filesystem_uri": str(hdfs.fs.getUri()),
                    "compatibility_status_parser_version": "v0.4-rc1"}
        if os.path.exists(receipt_path):
            old_receipt, _ = load_json(receipt_path)
            old_provenance = old_receipt.get("provenance", {})
            check(all(old_provenance.get(k) == v for k, v in identity.items()),
                  "Refusing a local receipt for different inputs/code")
        resumed = hdfs.exists(final)
        if resumed:
            provenance = hdfs.read_json(final + "/PROVENANCE.json")
            check(all(provenance.get(k) == v for k, v in identity.items()),
                  "Existing final unit has different provenance")
            check_layout(hdfs, final, site, table, projection["years"])
            status = hdfs.read_json(final + "/parquet/_status/" + site + "." + table + ".json")
            validate_status(status, projection, baseline)
            check(status["finished_at"] == provenance.get("finished_at_utc"),
                  "Existing status/provenance completion time differs")
            work = final
            emit("REVERIFY_COMMITTED_UNIT", hdfs_unit_root=final)
        else:
            work = args.hdfs_run_root + "/attempts/" + site + "." + table + "." + uuid.uuid4().hex
            check(not hdfs.exists(work), "Unexpected existing attempt path")
            hdfs.mkdir(work)
            emit("ATTEMPT_CREATED", hdfs_attempt=work)
        sql_ctx = SQLContext(sc)
        sql_ctx.setConf("spark.sql.parquet.compression.codec", "snappy")
        sql_ctx.setConf("spark.sql.shuffle.partitions", "1")
        check(sql_ctx.getConf("spark.sql.parquet.compression.codec", "") == "snappy",
              "Snappy setting not retained")
        schema = StructType([StructField(name, LongType() if kind == "bigint" else IntegerType(),
                                        name == "parent_id") for name, kind in SCHEMAS[table]])

        emit("CHECK_GLOBAL_UNIQUE_IDS", rows=projection["rows"])
        all_sources = [source_rdd(sc, table, year, path) for year, _, path in descriptors]
        unique_ids = sc.union(all_sources).map(lambda row: row[0]).distinct(1).count()
        check(unique_ids == projection["rows"], "Whole-unit IDs are duplicated/missing")
        results = {}
        measured_quality = {"sum_id": 0, "observed_month_counts": {}}
        if table == "posts":
            measured_quality.update({"null_parent_id": 0,
                                     "post_type_counts": {"1": 0, "2": 0, "other": 0}})
        for year, item, path in descriptors:
            emit("CHECK_TSV_YEAR", year=int(year), rows=item["rows"])
            source = source_rdd(sc, table, year, path).persist(StorageLevel.DISK_ONLY)
            try:
                stats = compute_year_stats(source, table)
                check_annual_stats(year, item, stats)
                add_measured_quality(measured_quality, stats, table, year)
                year_dir = work + "/parquet/" + table + "/site=" + site + "/year=" + year
                if not resumed:
                    emit("WRITE_YEAR", year=int(year))
                    check(not hdfs.exists(year_dir), "Unexpected existing annual output")
                    frame = sql_ctx.createDataFrame(source.coalesce(1), schema)
                    frame.save(path=year_dir, source="parquet", mode="error")
                    hdfs.canonicalize_part(year_dir, year)
                emit("VERIFY_PARQUET_YEAR", year=int(year))
                results[year] = validate_year(sc, sql_ctx, hdfs, source, table, site,
                                              year, item, year_dir)
                emit("YEAR_VERIFIED", year=int(year), rows=item["rows"])
            finally:
                source.unpersist()
        verify_tsv_files(descriptors)
        compare_quality(measured_quality, baseline["quality"], "Measured TSV/reference")
        compare_quality(measured_quality, projection.get("quality", {}), "Measured TSV/projection")
        check(file_identity(args.projection)["sha256"] == projection_sha and
              file_identity(args.expected)["sha256"] == args.expected_sha256 and
              file_identity(os.path.abspath(__file__))["sha256"] == writer_sha,
              "Receipt, reference manifest, or writer changed during execution")
        if resumed:
            check(provenance.get("years") == results and provenance.get("unique_ids") == unique_ids and
                  provenance.get("measured_quality") == measured_quality,
                  "Committed file evidence differs from original provenance")
        else:
            finished = utc_now()
            status = {"site": site, "table": table, "rows": projection["rows"],
                      "parser_version": "v0.4-rc1", "dump_date": baseline["dump_date"],
                      "finished_at": finished, "years": sorted(int(y) for y in projection["years"])}
            validate_status(status, projection, baseline)
            provenance = dict(identity)
            provenance.update({"finished_at_utc": finished, "years": results, "unique_ids": unique_ids,
                               "measured_quality": measured_quality,
                               "reference_checks": "counts_years_epoch_ranges_available_quality",
                               "logical_equivalence": "exact_TSV_to_Parquet_rows",
                               "spark_version": sc.version, "master": sc.master, "worker": worker})
            hdfs.mkdir(work + "/parquet/_status")
            hdfs.write_json(work + "/parquet/_status/" + site + "." + table + ".json", status)
            hdfs.write_json(work + "/PROVENANCE.json", provenance)
            check_layout(hdfs, work, site, table, projection["years"])
            hdfs.mkdir(args.hdfs_run_root + "/units")
            emit("COMMIT_UNIT", hdfs_unit_root=final)
            hdfs.rename_new(work, final)
            check(hdfs.read_json(final + "/PROVENANCE.json") == provenance and
                  hdfs.read_json(final + "/parquet/_status/" + site + "." + table + ".json") == status,
                  "Committed metadata readback mismatch")
        receipt = {"format": "r1-clean-writer-receipt-v1", "result": "PASS", "site": site,
                   "table": table, "rows": projection["rows"], "years": sorted(int(y) for y in results),
                   "year_rows": dict((year, item["rows"]) for year, item, _ in descriptors),
                   "unique_ids": unique_ids, "hdfs_unit_root": final, "provenance": provenance,
                   "reverified_existing_commit": resumed, "verified_at_utc": utc_now()}
    finally:
        sc.stop()
    receipt["duration_seconds"] = round(time.time() - started, 3)
    local_receipt(receipt_path, receipt)
    emit("PASS", receipt=receipt_path, hdfs_unit_root=receipt["hdfs_unit_root"],
         duration_seconds=receipt["duration_seconds"])
    return receipt


def run(args):
    # projection.json lives in <stable-unit-dir>/projection_<uuid>/.
    # All attempts for this unit therefore share one lock, independent of
    # the controller's lifetime and the selected projection attempt.
    unit_directory = require_guest_path(os.path.dirname(os.path.dirname(
        os.path.abspath(args.projection))))
    check(os.path.isdir(unit_directory), "Unit lock directory does not exist")
    lock_path = os.path.join(unit_directory, "writer.lock")
    descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.fcntl(descriptor, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (IOError, OSError) as error:
            if error.errno in (errno.EACCES, errno.EAGAIN):
                raise RuntimeError("WRITER_ALREADY_ACTIVE: " + lock_path)
            raise
        emit("WRITER_LOCK_ACQUIRED", lock=lock_path, pid=os.getpid())
        return _run_locked(args)
    finally:
        os.close(descriptor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("projection", "expected", "expected-sha256", "hdfs-run-root", "receipt", "code-sha256"):
        parser.add_argument("--" + name, required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        emit("FAIL", error=str(error))
        traceback.print_exc()
        sys.exit(1)
