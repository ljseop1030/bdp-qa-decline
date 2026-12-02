from __future__ import print_function

"""Fresh, standard-library-only XML projection for the stock course VM.

Production execution belongs inside the CentOS/CDH guest.  This module does
not unpack archives, install software, invoke Spark, filter source rows, or
publish a successful R1 table.  A projection.json receipt means only that a
complete XML document was projected into closed, hashed numeric TSV files.
"""

import calendar
import collections
import datetime
import hashlib
import json
import os
import re
import stat
import sys
import time
import xml.etree.cElementTree as ET

try:
    integer64 = long
except NameError:
    integer64 = int


PRODUCER_VERSION = "r1-xml-clean-v1"
RECEIPT_FORMAT = "r1-xml-projection-v1"
RECEIPT_NAME = "projection.json"
DEFAULT_MIN_FREE_BYTES = 256 * 1024 * 1024
MAX_OPEN_YEARS = 32

SCHEMAS = {
    "posts": ["id", "post_type_id", "creation_date", "parent_id", "month"],
    "users": ["id", "creation_date", "month"],
    "votes": ["id", "vote_type_id", "creation_date", "month"]
}
_INTEGER = re.compile(r"\A-?[0-9]+\Z")
_DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})T"
                   r"([0-9]{2}):([0-9]{2}):([0-9]{2})"
                   r"(?:\.[0-9]+)?(?:Z)?\Z")
_SITE = re.compile(r"\A[a-z0-9][a-z0-9.-]*[a-z0-9]\Z")


class ProjectionError(Exception):
    pass


def _required(attrs, name):
    value = attrs.get(name)
    if value is None or value == "":
        raise ProjectionError("Missing required attribute: " + name)
    return value


def _integer(value, field, width):
    if not _INTEGER.match(value):
        raise ProjectionError("Invalid integer in " + field)
    if len(value.lstrip("-").lstrip("0")) > (19 if width == 64 else 10):
        raise ProjectionError("Integer outside signed %d-bit range: %s" % (width, field))
    number = integer64(value)
    if number < -(1 << (width - 1)) or number > (1 << (width - 1)) - 1:
        raise ProjectionError("Integer outside signed %d-bit range: %s" % (width, field))
    return number


def _utc(value):
    match = _DATE.match(value)
    if match is None:
        raise ProjectionError("CreationDate must be ISO UTC without an offset, optionally ending in Z")
    try:
        fields = [int(part) for part in match.groups()]
        date = datetime.datetime(*fields)
    except (ValueError, OverflowError):
        raise ProjectionError("Invalid calendar date in CreationDate")
    # Fractional seconds are deliberately discarded: the R2 contract is whole
    # UTC epoch seconds. calendar.timegm does not use the guest's local timezone.
    epoch = integer64(calendar.timegm(date.utctimetuple()))
    return date.year, date.month, epoch


def convert_row(table, attrs):
    """Return (year, epoch, tuple) without applying analytical row filters."""
    if table not in SCHEMAS:
        raise ProjectionError("Unsupported table: " + str(table))
    row_id = _integer(_required(attrs, "Id"), "Id", 64)
    year, month, epoch = _utc(_required(attrs, "CreationDate"))
    if table == "posts":
        post_type = int(_integer(_required(attrs, "PostTypeId"), "PostTypeId", 32))
        raw_parent = attrs.get("ParentId")
        parent = None if raw_parent is None or raw_parent == "" else _integer(raw_parent, "ParentId", 64)
        values = (row_id, post_type, epoch, parent, month)
    elif table == "users":
        values = (row_id, epoch, month)
    else:
        vote_type = int(_integer(_required(attrs, "VoteTypeId"), "VoteTypeId", 32))
        values = (row_id, vote_type, epoch, month)
    return year, epoch, values


def _default_progress(event):
    print("R1_PROJECT_PROGRESS=" + json.dumps(event, sort_keys=True))
    sys.stdout.flush()


def _available_bytes(path):
    info = os.statvfs(path)
    return integer64(info.f_bavail) * integer64(info.f_frsize)


def _check_space(path, minimum):
    if minimum and _available_bytes(path) < minimum:
        raise ProjectionError("Guest projection disk is below the free-space reserve (%d bytes)" % minimum)


class _HashedReader(object):
    """Hash the exact bytes consumed by iterparse, rejecting DTD declarations."""

    def __init__(self, stream, tick):
        self.stream = stream
        self.tick = tick
        self.digest = hashlib.sha256()
        self.bytes = 0
        self.eof = False
        self._tail = b""

    def read(self, size=16384):
        # ElementTree iterparse requests bounded reads. Refuse an unexpected
        # unbounded request instead of accidentally materializing a large XML.
        if size is None or size < 0:
            raise ProjectionError("XML parser requested an unbounded input read")
        block = self.stream.read(size)
        if block:
            self.bytes += len(block)
            self.digest.update(block)
            probe = self._tail + block
            if b"<!DOCTYPE" in probe or b"<!ENTITY" in probe:
                raise ProjectionError("DTD and entity declarations are not accepted in dump XML")
            if b"\x00" in block:
                raise ProjectionError("NUL or UTF-16/32 XML is unsupported; expected the original UTF-8 dump")
            self._tail = probe[-16:]
        else:
            self.eof = True
        self.tick()
        return block


class _YearSpool(object):
    def __init__(self, directory, minimum_free):
        self.directory = directory
        self.minimum_free = minimum_free
        self.files = {}
        self.handles = collections.OrderedDict()
        self.total_bytes = 0
        self._last_space_bytes = 0

    def _close_handle(self, year):
        handle = self.handles.pop(year)
        try:
            handle.flush()
            os.fsync(handle.fileno())
        finally:
            handle.close()

    def _handle(self, year):
        if year in self.handles:
            handle = self.handles.pop(year)
            self.handles[year] = handle
            return handle
        if len(self.handles) >= MAX_OPEN_YEARS:
            self._close_handle(next(iter(self.handles)))
        info = self.files.get(year)
        if info is None:
            path = os.path.join(self.directory, "year-%04d.tsv" % year)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            info = {"path": path, "rows": 0, "bytes": 0,
                    "min_creation_epoch_utc": None, "max_creation_epoch_utc": None,
                    "digest": hashlib.sha256()}
            self.files[year] = info
        else:
            fd = os.open(info["path"], os.O_WRONLY | os.O_APPEND)
        handle = os.fdopen(fd, "ab", 65536)
        self.handles[year] = handle
        return handle

    def write(self, year, epoch, values):
        encoded = ("\t".join("\\N" if value is None else str(value)
                             for value in values) + "\n").encode("ascii")
        handle = self._handle(year)
        handle.write(encoded)
        info = self.files[year]
        info["digest"].update(encoded)
        info["rows"] += 1
        info["bytes"] += len(encoded)
        if info["min_creation_epoch_utc"] is None or epoch < info["min_creation_epoch_utc"]:
            info["min_creation_epoch_utc"] = epoch
        if info["max_creation_epoch_utc"] is None or epoch > info["max_creation_epoch_utc"]:
            info["max_creation_epoch_utc"] = epoch
        self.total_bytes += len(encoded)
        if self.total_bytes - self._last_space_bytes >= 8 * 1024 * 1024:
            _check_space(self.directory, self.minimum_free)
            self._last_space_bytes = self.total_bytes

    def close_all(self, ignore_errors=False):
        first_error = None
        for year in list(self.handles):
            try:
                self._close_handle(year)
            except (IOError, OSError) as error:
                if first_error is None:
                    first_error = error
        if first_error is not None and not ignore_errors:
            raise first_error

    def receipt_years(self):
        result = {}
        for year in sorted(self.files):
            info = self.files[year]
            if os.stat(info["path"]).st_size != info["bytes"]:
                raise ProjectionError("Closed TSV size differs from written bytes")
            result[str(year)] = dict((key, value) for key, value in info.items() if key != "digest")
            result[str(year)]["sha256"] = info["digest"].hexdigest()
        return result


def _save_receipt(directory, receipt):
    target = os.path.join(directory, RECEIPT_NAME)
    pending = os.path.join(directory, ".projection.json.pending")
    if os.path.exists(target):
        raise ProjectionError("Refusing to overwrite a projection receipt")
    data = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(pending, target)
    directory_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def project(xml_path, out_dir, site, table, progress=None,
            min_free_bytes=DEFAULT_MIN_FREE_BYTES):
    """Project one complete XML into an empty/new guest directory.

    Empty XML tables are valid projections (zero rows/years). The run controller
    decides whether their expected reference counts permit acceptance. A failed
    attempt retains incomplete TSVs for inspection, with no success receipt.
    A completed projection is reused only by the controller after identity and
    file-hash verification; this function never resumes partial XML parsing.
    """
    if table not in SCHEMAS:
        raise ProjectionError("Unsupported table: " + str(table))
    if not isinstance(site, str) and not isinstance(site, type(u"")):
        raise ProjectionError("Site must be a hostname string")
    if not _SITE.match(site) or ".." in site:
        raise ProjectionError("Invalid site hostname")
    if not isinstance(min_free_bytes, (int, integer64)) or min_free_bytes < 0:
        raise ProjectionError("min_free_bytes must be a nonnegative integer")
    xml_path = os.path.abspath(xml_path)
    out_dir = os.path.abspath(out_dir)
    if os.path.islink(out_dir):
        raise ProjectionError("Projection directory must not be a symlink")
    if not os.path.exists(out_dir):
        os.mkdir(out_dir, 0o700)
    if not os.path.isdir(out_dir) or os.listdir(out_dir):
        raise ProjectionError("Projection directory must be empty")

    lock_path = os.path.join(out_dir, ".projecting")
    lock_fd = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(lock_fd)
    started = time.time()
    callback = _default_progress if progress is None else progress
    spool = _YearSpool(out_dir, min_free_bytes)
    source = None
    reader = None
    state = {"rows": 0, "minimum": None, "maximum": None,
             "last_progress": started, "input_size": None}
    quality = {"sum_id": integer64(0), "observed_month_counts": {}}
    if table == "posts":
        quality.update({"null_parent_id": 0, "post_type_counts": {}})

    def notify(event, force=False):
        now = time.time()
        if force or now - state["last_progress"] >= 10.0:
            _check_space(out_dir, min_free_bytes)
            callback({"event": event, "site": site, "table": table,
                      "rows": state["rows"], "input_bytes": 0 if reader is None else reader.bytes,
                      "input_total_bytes": state["input_size"], "output_bytes": spool.total_bytes,
                      "year_rows": dict((str(year), info["rows"]) for year, info in spool.files.items()),
                      "elapsed_seconds": round(now - started, 3)})
            state["last_progress"] = now

    try:
        _check_space(out_dir, min_free_bytes)
        source = open(xml_path, "rb")
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ProjectionError("XML input must be a regular file")
        state["input_size"] = before.st_size
        reader = _HashedReader(source, lambda: notify("PROJECTING"))
        notify("START", force=True)
        root = None
        previous_row = None
        depth = 0
        root_closed = False
        for event, element in ET.iterparse(reader, events=("start", "end")):
            if event == "start":
                depth += 1
                if depth == 1:
                    if root is not None or root_closed or element.tag != table:
                        raise ProjectionError("Unexpected XML root; expected " + table)
                    root = element
                elif depth == 2:
                    # Tail text may be assigned only after the previous end
                    # event, especially at a parser read boundary. Keep one
                    # cleared row alive until the next structural event.
                    if previous_row is not None and previous_row.tail and previous_row.tail.strip():
                        raise ProjectionError("Unexpected text between XML rows")
                    previous_row = None
                    if root.text and root.text.strip():
                        raise ProjectionError("Unexpected text inside the XML root")
                    if element.tag != "row":
                        raise ProjectionError("Unexpected XML child; expected row")
                else:
                    raise ProjectionError("Nested XML elements inside a row are not supported")
            else:
                if depth == 2:
                    if element.tag != "row":
                        raise ProjectionError("Unexpected XML row close")
                    if (element.text and element.text.strip()) or (element.tail and element.tail.strip()):
                        raise ProjectionError("Unexpected text content around an XML row")
                    if root.text and root.text.strip():
                        raise ProjectionError("Unexpected text inside the XML root")
                    try:
                        year, epoch, values = convert_row(table, element.attrib)
                    except ProjectionError as error:
                        raise ProjectionError("Row %d: %s" % (state["rows"] + 1, error))
                    spool.write(year, epoch, values)
                    state["rows"] += 1
                    quality["sum_id"] += values[0]
                    month_key = "%04d-%02d" % (year, values[-1])
                    quality["observed_month_counts"][month_key] = quality["observed_month_counts"].get(month_key, 0) + 1
                    if table == "posts":
                        if values[3] is None:
                            quality["null_parent_id"] += 1
                        type_key = str(values[1])
                        quality["post_type_counts"][type_key] = quality["post_type_counts"].get(type_key, 0) + 1
                    if state["minimum"] is None or epoch < state["minimum"]:
                        state["minimum"] = epoch
                    if state["maximum"] is None or epoch > state["maximum"]:
                        state["maximum"] = epoch
                    element.clear()
                    root.clear()
                    previous_row = element
                elif depth == 1:
                    if element is not root or root_closed:
                        raise ProjectionError("Unexpected XML root closure")
                    if root.text and root.text.strip():
                        raise ProjectionError("Unexpected text inside the XML root")
                    if previous_row is not None and previous_row.tail and previous_row.tail.strip():
                        raise ProjectionError("Unexpected text before the XML root closes")
                    root_closed = True
                else:
                    raise ProjectionError("Unexpected XML depth")
                depth -= 1
        if root is None or not root_closed or depth != 0 or not reader.eof:
            raise ProjectionError("XML did not finish with a complete root and EOF")
        after = os.fstat(source.fileno())
        current_path = os.stat(xml_path)
        identity = (before.st_size, before.st_mtime)
        if identity != (after.st_size, after.st_mtime) or identity != (current_path.st_size, current_path.st_mtime):
            raise ProjectionError("XML size/mtime changed during projection")
        if reader.bytes != before.st_size:
            raise ProjectionError("Read XML byte count differs from initial file size")
        spool.close_all()
        years = spool.receipt_years()
        if sum(info["rows"] for info in years.values()) != state["rows"]:
            raise ProjectionError("Year totals differ from projected row count")
        notify("EOF_VALIDATED", force=True)
        receipt = {"format": RECEIPT_FORMAT, "producer_version": PRODUCER_VERSION,
                   "site": site, "table": table, "schema": SCHEMAS[table],
                   "xml": {"path": xml_path, "bytes": reader.bytes,
                           "sha256": reader.digest.hexdigest(), "mtime": before.st_mtime},
                   "rows": state["rows"], "years": years,
                   "min_creation_epoch_utc": state["minimum"],
                   "max_creation_epoch_utc": state["maximum"],
                   "quality": quality,
                   "elapsed_seconds": round(time.time() - started, 3),
                   "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "null_encoding": "\\N", "fraction_policy": "discard_fraction_keep_UTC_epoch_seconds",
                   "empty_parent_policy": "absent_or_empty_ParentId_is_NULL",
                   "duplicate_id_check": "DEFERRED_TO_SPARK_WHOLE_TABLE"}
        _save_receipt(out_dir, receipt)
        return receipt
    finally:
        spool.close_all(ignore_errors=True)
        if source is not None:
            source.close()
        if os.path.exists(lock_path):
            os.unlink(lock_path)
