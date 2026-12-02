from __future__ import print_function

"""Synthetic-only tests; no real dump processing outside the course VM.

Run with stock Python 2.7 inside the guest, or Python 3 for local source checks:
    python test_project_xml.py
Local Python 3 success is not evidence of CDH/Spark execution.
"""

import hashlib
import json
import os
import shutil
import tempfile
import unittest

import project_xml as projection


SITE = "crafts.stackexchange.com"


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="r1_project_test_")
        self.source = os.path.join(self.root, "input.xml")
        self.out = os.path.join(self.root, "projection")
        self.events = []

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, text):
        raw = text.encode("utf-8") if not isinstance(text, bytes) else text
        with open(self.source, "wb") as stream:
            stream.write(raw)
        return raw

    def run_projection(self, xml, table="posts", **kwargs):
        self.write(xml)
        return projection.project(self.source, self.out, SITE, table,
                                  progress=kwargs.pop("progress", self.events.append),
                                  min_free_bytes=kwargs.pop("min_free_bytes", 0), **kwargs)

    def assert_no_receipt(self):
        self.assertFalse(os.path.exists(os.path.join(self.out, "projection.json")))

    def reject(self, xml, table="posts"):
        self.write(xml)
        try:
            projection.project(self.source, self.out, SITE, table,
                               progress=self.events.append, min_free_bytes=0)
        except (projection.ProjectionError, projection.ET.ParseError, ValueError, IOError):
            self.assert_no_receipt()
        else:
            self.fail("Invalid XML/data was accepted")

    def test_posts_schema_values_quality_and_hashes(self):
        xml = ('<?xml version="1.0" encoding="utf-8"?>\n<posts>\n'
               '<row Id="4000000001" PostTypeId="2" ParentId="1" '
               'CreationDate="2024-01-01T00:00:00.000" Body="A &amp; B"/>\n'
               '<row Id="1" PostTypeId="1" '
               'CreationDate="2020-02-29T23:59:59.999"/>\n'
               '<row Id="2" PostTypeId="1" ParentId="" '
               'CreationDate="2024-01-02T00:00:00Z"/>\n</posts>\n')
        receipt = self.run_projection(xml)
        self.assertEqual(receipt["rows"], 3)
        self.assertEqual(receipt["schema"], ["id", "post_type_id", "creation_date", "parent_id", "month"])
        self.assertEqual(receipt["xml"]["sha256"], hashlib.sha256(xml.encode("utf-8")).hexdigest())
        self.assertEqual(receipt["xml"]["bytes"], len(xml.encode("utf-8")))
        expected = {"2020": b"1\t1\t1583020799\t\\N\t2\n",
                    "2024": b"4000000001\t2\t1704067200\t1\t1\n2\t1\t1704153600\t\\N\t1\n"}
        for year, data in expected.items():
            info = receipt["years"][year]
            with open(info["path"], "rb") as stream:
                self.assertEqual(stream.read(), data)
            self.assertEqual(info["bytes"], len(data))
            self.assertEqual(info["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(receipt["quality"], {
            "sum_id": 4000000004, "null_parent_id": 2,
            "observed_month_counts": {"2020-02": 1, "2024-01": 2},
            "post_type_counts": {"1": 2, "2": 1}})
        with open(os.path.join(self.out, "projection.json"), "r") as stream:
            self.assertEqual(json.load(stream), receipt)
        self.assertEqual(self.events[0]["event"], "START")
        self.assertEqual(self.events[-1]["event"], "EOF_VALIDATED")
        self.assertEqual(self.events[-1]["rows"], 3)

    def test_negative_user_and_leap_day(self):
        receipt = self.run_projection(
            '<users><row Id="-1" CreationDate="2008-08-01T00:00:00"/>'
            '<row Id="4000000002" CreationDate="2024-02-29T12:34:56.789Z"/></users>',
            "users")
        self.assertEqual(receipt["rows"], 2)
        self.assertEqual(receipt["min_creation_epoch_utc"], 1217548800)
        self.assertEqual(receipt["max_creation_epoch_utc"], 1709210096)
        self.assertEqual(receipt["quality"]["sum_id"], 4000000001)
        with open(receipt["years"]["2008"]["path"], "rb") as stream:
            self.assertEqual(stream.read(), b"-1\t1217548800\t8\n")

    def test_votes(self):
        receipt = self.run_projection(
            '<votes><row Id="4000000003" VoteTypeId="16" '
            'CreationDate="2024-03-31T00:00:00.000"/></votes>', "votes")
        with open(receipt["years"]["2024"]["path"], "rb") as stream:
            self.assertEqual(stream.read(), b"4000000003\t16\t1711843200\t3\n")

    def test_empty_document_table_is_explicit_zero_projection(self):
        receipt = self.run_projection("<users/>\n", "users")
        self.assertEqual(receipt["rows"], 0)
        self.assertEqual(receipt["years"], {})
        self.assertIsNone(receipt["min_creation_epoch_utc"])

    def test_truncated_xml_never_publishes_receipt(self):
        self.reject('<posts><row Id="1" PostTypeId="1" CreationDate="2024-01-01T00:00:00"/>')

    def test_missing_required_attribute(self):
        self.reject('<posts><row Id="1" CreationDate="2024-01-01T00:00:00"/></posts>')

    def test_invalid_calendar_date(self):
        self.reject('<users><row Id="1" CreationDate="2023-02-29T00:00:00"/></users>', "users")

    def test_timezone_offset_is_not_silently_discarded(self):
        self.reject('<users><row Id="1" CreationDate="2024-01-01T00:00:00+09:00"/></users>', "users")

    def test_int64_overflow(self):
        self.reject('<users><row Id="9223372036854775808" CreationDate="2024-01-01T00:00:00"/></users>', "users")

    def test_int32_overflow(self):
        self.reject('<votes><row Id="1" VoteTypeId="2147483648" CreationDate="2024-01-01T00:00:00"/></votes>', "votes")

    def test_non_numeric_required_attribute(self):
        self.reject('<users><row Id="NaN" CreationDate="2024-01-01T00:00:00"/></users>', "users")

    def test_wrong_root(self):
        self.reject('<users/>', "posts")

    def test_unexpected_nested_row(self):
        self.reject('<posts><row Id="1" PostTypeId="1" CreationDate="2024-01-01T00:00:00"><row/></row></posts>')

    def test_unexpected_child(self):
        self.reject('<posts><other/></posts>')

    def test_dtd_is_rejected(self):
        self.reject('<!DOCTYPE posts [<!ENTITY x "expanded">]><posts/>')

    def test_text_validation_across_tiny_read_boundaries(self):
        original_read = projection._HashedReader.read

        def tiny_read(reader, size=16384):
            return original_read(reader, min(size, 1))

        projection._HashedReader.read = tiny_read
        try:
            self.reject('<posts><row Id="1" PostTypeId="1" CreationDate="2024-01-01T00:00:00"/>ILLEGAL</posts>')
        finally:
            projection._HashedReader.read = original_read

    def test_bad_text_before_first_row(self):
        self.reject('<posts>ILLEGAL<row Id="1" PostTypeId="1" CreationDate="2024-01-01T00:00:00"/></posts>')

    def test_lru_reopen_keeps_all_unordered_year_rows(self):
        old_maximum = projection.MAX_OPEN_YEARS
        projection.MAX_OPEN_YEARS = 2
        try:
            xml = '<users>' + ''.join(
                '<row Id="%d" CreationDate="%04d-01-01T00:00:00"/>' % (i, year)
                for i, year in enumerate([2020, 2021, 2022, 2020, 2021, 2022])) + '</users>'
            receipt = self.run_projection(xml, "users")
            self.assertEqual(receipt["rows"], 6)
            for year in ("2020", "2021", "2022"):
                info = receipt["years"][year]
                self.assertEqual(info["rows"], 2)
                with open(info["path"], "rb") as stream:
                    content = stream.read()
                self.assertEqual(len(content.splitlines()), 2)
                self.assertEqual(hashlib.sha256(content).hexdigest(), info["sha256"])
        finally:
            projection.MAX_OPEN_YEARS = old_maximum

    def test_changed_input_metadata_rejected(self):
        self.write('<users><row Id="1" CreationDate="2024-01-01T00:00:00"/></users>')

        def mutate_on_start(event):
            if event["event"] == "START":
                info = os.stat(self.source)
                os.utime(self.source, (info.st_atime, info.st_mtime + 10))

        with self.assertRaises(projection.ProjectionError):
            projection.project(self.source, self.out, SITE, "users",
                               progress=mutate_on_start, min_free_bytes=0)
        self.assert_no_receipt()

    def test_existing_attempt_not_overwritten(self):
        self.run_projection('<users/>', "users")
        with open(os.path.join(self.out, "projection.json"), "rb") as stream:
            first = stream.read()
        with self.assertRaises(projection.ProjectionError):
            projection.project(self.source, self.out, SITE, "users",
                               progress=self.events.append, min_free_bytes=0)
        with open(os.path.join(self.out, "projection.json"), "rb") as stream:
            self.assertEqual(first, stream.read())

    def test_low_disk_reserve_stops_before_receipt(self):
        self.write('<users/>')
        with self.assertRaises(projection.ProjectionError):
            projection.project(self.source, self.out, SITE, "users",
                               progress=self.events.append, min_free_bytes=1 << 62)
        self.assert_no_receipt()

    def test_integer_boundaries_and_no_whitespace_normalization(self):
        for value in ("-9223372036854775808", "9223372036854775807"):
            row = projection.convert_row("users", {"Id": value, "CreationDate": "2024-01-01T00:00:00"})
            self.assertEqual(row[2][0], projection.integer64(value))
        with self.assertRaises(projection.ProjectionError):
            projection.convert_row("users", {"Id": "1\n", "CreationDate": "2024-01-01T00:00:00"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
