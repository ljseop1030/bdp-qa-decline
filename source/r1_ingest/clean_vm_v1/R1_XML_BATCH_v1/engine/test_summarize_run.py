from __future__ import print_function

import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

try:
    from StringIO import StringIO
except ImportError:
    from io import StringIO

import summarize_run as reader


def save(path, value):
    with open(path, 'wb') as stream:
        stream.write((json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8'))
    with open(path, 'rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


class SavedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='r1_evidence_test_')
        self.run = os.path.join(self.directory, 'run')
        os.mkdir(self.run)
        os.mkdir(os.path.join(self.run, 'units'))
        self.site = 'example.test'
        self.code = 'a' * 64
        self.root = '/user/training/r1_clean_test_run'
        self.expected_path = os.path.join(self.directory, 'expected.json')
        expected_units = []
        inputs = {}
        self.projections = {}
        for index, table in enumerate(('posts', 'users', 'votes')):
            unit_dir = os.path.join(self.run, 'units', table)
            os.mkdir(unit_dir)
            projection_dir = os.path.join(unit_dir, 'projection_fixture')
            os.mkdir(projection_dir)
            quality = {'sum_id': 6, 'observed_month_counts': {'2023-01': 1, '2024-01': 2},
                       'min_creation_epoch_utc': 1672531200, 'max_creation_epoch_utc': 1704153600}
            if table == 'posts':
                quality.update({'null_parent_id': 2, 'post_type_counts': {'1': 1, '2': 1, 'other': 1}})
            expected_units.append({'site': self.site, 'table': table, 'rows': 3, 'unique_ids': 3,
                                   'years': [2023, 2024], 'year_rows': {'2023': 1, '2024': 2},
                                   'quality': quality})
            inputs[table] = {'sha256': str(index + 1) * 64, 'bytes': 1000 + index}
            projection = {'format': 'r1-xml-projection-v1', 'producer_version': 'r1-xml-clean-v1',
                          'site': self.site, 'table': table, 'rows': 3, 'xml': inputs[table],
                          'elapsed_seconds': 1.25, 'quality': copy.deepcopy(quality),
                          'min_creation_epoch_utc': 1672531200, 'max_creation_epoch_utc': 1704153600,
                          'years': {'2023': {'rows': 1, 'bytes': 50, 'sha256': '4' * 64,
                                            'min_creation_epoch_utc': 1672531200,
                                            'max_creation_epoch_utc': 1672531200},
                                    '2024': {'rows': 2, 'bytes': 100, 'sha256': '5' * 64,
                                            'min_creation_epoch_utc': 1704067200,
                                            'max_creation_epoch_utc': 1704153600}}}
            if table == 'posts':
                projection['quality']['post_type_counts'] = {'1': 1, '2': 1, '3': 1}
            projection_path = os.path.join(projection_dir, 'projection.json')
            projection_sha = save(projection_path, projection)
            self.projections[table] = (projection_path, projection, projection_sha)
            save(os.path.join(unit_dir, 'unit.json'),
                 {'state': 'COMPLETE', 'projection_dir': projection_dir,
                  'writer_receipt': os.path.join(unit_dir, 'writer_receipt.json'),
                  'last_attempt_seconds': 4.0})
        self.expected = {'dump_date': '2024-04-02', 'units': expected_units}
        self.expected_sha = save(self.expected_path, self.expected)
        self.manifest = {'format': 'r1-clean-run-v1', 'run_id': 'test_run', 'site': self.site,
                         'producer_version': 'r1-xml-clean-v1', 'kit_revision': 'R1_XML_PILOT_v2',
                         'code_sha256': self.code, 'hdfs_run_root': self.root,
                         'tables': ['posts', 'users', 'votes'], 'input_manifest_sha256': '9' * 64,
                         'input_manifest': {'format': 'r1-host-xml-input-v1', 'site': self.site,
                                            'dump_date': '2024-04-02', 'tables': inputs}}
        save(os.path.join(self.run, 'run.json'), self.manifest)
        self.state = {'state': 'COMPLETE', 'phase': 'COMPLETE', 'site': self.site,
                      'completed_units': 3, 'error': None, 'updated_at': '2026-11-29T00:00:00Z'}
        save(os.path.join(self.run, 'state.json'), self.state)
        self.result = dict((key, self.manifest[key]) for key in
                           ('site', 'run_id', 'code_sha256', 'hdfs_run_root', 'producer_version', 'kit_revision'))
        self.result.update({'result': 'PASS', 'outputs': [], 'this_attempt_seconds': 13.0,
                            'finished_at': '2026-11-29T00:00:00Z'})
        for expected in expected_units:
            table = expected['table']
            _, projection, projection_sha = self.projections[table]
            provenance = {'format': 'r1-clean-unit-provenance-v1', 'producer_version': 'r1-xml-clean-v1',
                          'writer_revision': 'r1-clean-writer-v2-partition-stats',
                          'site': self.site, 'table': table, 'rows': 3, 'unique_ids': 3,
                          'code_sha256': self.code, 'expected_manifest_sha256': self.expected_sha,
                          'writer_source_sha256': '8' * 64, 'hdfs_filesystem_uri': 'hdfs://localhost:8020',
                          'hdfs_unit_root': self.root + '/units/' + self.site + '.' + table,
                          'compatibility_status_parser_version': 'v0.4-rc1',
                          'logical_equivalence': 'exact_TSV_to_Parquet_rows', 'master': 'local[1]',
                          'spark_version': '1.3.0-cdh5.4.3', 'projection_receipt_sha256': projection_sha,
                          'source_xml_sha256': inputs[table]['sha256'], 'source_xml_bytes': inputs[table]['bytes'],
                          'measured_quality': expected['quality'], 'years': {}}
            for year, tsv in projection['years'].items():
                provenance['years'][year] = {'rows': tsv['rows'], 'footer_rows': tsv['rows'],
                    'min_creation_epoch_utc': tsv['min_creation_epoch_utc'],
                    'max_creation_epoch_utc': tsv['max_creation_epoch_utc'],
                    'bytes': 80, 'physical_schema': reader.PHYSICAL[table], 'codecs': ['SNAPPY'],
                    'replication': 1, 'exact_tsv_row_comparison': 'PASS',
                    'hdfs_block_checksum': 'fixture-checksum', 'hdfs_block_checksum_algorithm': 'fixture-algorithm'}
            receipt = {'format': 'r1-clean-writer-receipt-v1', 'result': 'PASS', 'site': self.site,
                       'table': table, 'rows': 3, 'unique_ids': 3, 'years': [2023, 2024],
                       'year_rows': {'2023': 1, '2024': 2}, 'provenance': provenance,
                       'hdfs_unit_root': provenance['hdfs_unit_root'], 'duration_seconds': 2.5,
                       'reverified_existing_commit': False}
            self.result['outputs'].append(receipt)
        self.persist_outputs()

    def tearDown(self):
        shutil.rmtree(self.directory)

    def persist_outputs(self):
        for output in self.result['outputs']:
            save(os.path.join(self.run, 'units', output['table'], 'writer_receipt.json'), output)
        save(os.path.join(self.run, 'PILOT_RESULT.json'), self.result)

    def inspect(self, **kwargs):
        return reader.summarize(self.run, expected_path=self.expected_path,
                                expected_sha=self.expected_sha, **kwargs)

    def invoke_cli(self, arguments):
        original, original_stdout = reader.summarize, sys.stdout
        captured = StringIO()
        def fixture_summary(run_dir, require_code_sha=None, min_free_gib=None):
            return original(run_dir, require_code_sha, min_free_gib,
                            expected_path=self.expected_path, expected_sha=self.expected_sha)
        reader.summarize, sys.stdout = fixture_summary, captured
        try:
            code = reader.main(['--run-dir', self.run] + arguments)
            return code, captured.getvalue()
        finally:
            reader.summarize, sys.stdout = original, original_stdout

    def test_complete_summary_counts_sizes_timings_and_read_only(self):
        def snapshot():
            result = {}
            for directory, _, names in os.walk(self.run):
                for name in names:
                    path = os.path.join(directory, name)
                    with open(path, 'rb') as stream:
                        result[path] = stream.read()
            return result
        before = snapshot()
        report = self.inspect(require_code_sha=self.code)
        self.assertEqual(report['record_check'], 'PASS')
        self.assertEqual(report['totals']['rows'], 9)
        self.assertEqual(report['totals']['parquet_files'], 6)
        self.assertEqual(report['totals']['parquet_bytes_recorded'], 480)
        self.assertEqual(report['totals']['xml_bytes_recorded'], 3003)
        self.assertEqual(report['totals']['tsv_bytes_recorded'], 450)
        self.assertEqual(report['totals']['projection_saved_seconds_sum'], 3.75)
        self.assertEqual(report['totals']['writer_last_invocation_seconds_sum'], 7.5)
        self.assertEqual(report['totals']['supervisor_last_attempt_seconds'], 13.0)
        self.assertEqual(before, snapshot())

    def test_wrong_required_code_and_tampered_reference_rejected(self):
        with self.assertRaises(RuntimeError):
            self.inspect(require_code_sha='b' * 64)
        self.expected['units'][0]['rows'] = 99
        save(self.expected_path, self.expected)
        with self.assertRaises(RuntimeError):
            self.inspect()

    def test_complete_state_with_missing_unit_rejected(self):
        os.unlink(os.path.join(self.run, 'units', 'votes', 'unit.json'))
        with self.assertRaises(RuntimeError):
            self.inspect()

    def test_output_receipt_and_duplicate_table_tampering_rejected(self):
        self.result['outputs'][0]['duration_seconds'] = 999
        save(os.path.join(self.run, 'PILOT_RESULT.json'), self.result)
        with self.assertRaises(RuntimeError):
            self.inspect()
        self.result['outputs'][2] = copy.deepcopy(self.result['outputs'][0])
        save(os.path.join(self.run, 'PILOT_RESULT.json'), self.result)
        with self.assertRaises(RuntimeError):
            self.inspect()

    def test_projection_receipt_and_xml_identity_tampering_rejected(self):
        path, projection, _ = self.projections['posts']
        projection['elapsed_seconds'] = 7
        save(path, projection)
        with self.assertRaises(RuntimeError):
            self.inspect()
        projection['elapsed_seconds'] = 1.25
        save(path, projection)
        self.result['outputs'][0]['provenance']['source_xml_sha256'] = '0' * 64
        self.persist_outputs()
        with self.assertRaises(RuntimeError):
            self.inspect()

    def test_missing_stored_codec_and_exact_row_evidence_rejected(self):
        part = self.result['outputs'][0]['provenance']['years']['2023']
        part['codecs'] = ['GZIP']
        self.persist_outputs()
        with self.assertRaises(RuntimeError):
            self.inspect()
        part['codecs'] = ['SNAPPY']
        part['exact_tsv_row_comparison'] = 'FAIL'
        self.persist_outputs()
        with self.assertRaises(RuntimeError):
            self.inspect()

    def test_reverification_duration_is_explicitly_labelled(self):
        self.result['outputs'][0]['reverified_existing_commit'] = True
        self.persist_outputs()
        report = self.inspect()
        self.assertEqual(report['units'][0]['writer_measurement'], 'REVERIFICATION_INVOCATION')
        self.assertEqual(report['totals']['reverified_writer_invocations'], 1)

    def test_incomplete_status_without_result_is_nonfatal_unless_required(self):
        self.state.update({'state': 'RUNNING', 'phase': 'SPARK_WRITING_AND_VERIFYING',
                           'completed_units': 1, 'spark_seconds': 27.0})
        save(os.path.join(self.run, 'state.json'), self.state)
        os.unlink(os.path.join(self.run, 'PILOT_RESULT.json'))
        code, text = self.invoke_cli([])
        self.assertEqual(code, 0)
        self.assertIn('R1_EVIDENCE_RECORD_CHECK=NOT_COMPLETE', text)
        self.assertIn('27.0', text)
        code, _ = self.invoke_cli(['--require-complete'])
        self.assertEqual(code, 3)

    def test_free_space_gate_uses_fresh_run_filesystem_snapshot(self):
        original = reader.fresh_resources
        reader.fresh_resources = lambda path: {'run_filesystem_free_bytes': 3 * 1024 ** 3,
                                               'swap_used_kib': 123, 'scope': 'TEST_SNAPSHOT'}
        try:
            code, text = self.invoke_cli(['--require-complete', '--min-free-gib', '4'])
            self.assertEqual(code, 4)
            self.assertIn('R1_EVIDENCE_FREE_SPACE_GATE=FAIL', text)
            self.assertIn('123', text)
        finally:
            reader.fresh_resources = original

    def test_projection_path_escape_and_duplicate_json_keys_rejected(self):
        unit_path = os.path.join(self.run, 'units', 'posts', 'unit.json')
        unit, _ = reader.read_json(unit_path)
        unit['projection_dir'] = self.directory
        save(unit_path, unit)
        with self.assertRaises(RuntimeError):
            self.inspect()
        bad = os.path.join(self.directory, 'duplicate.json')
        with open(bad, 'w') as stream:
            stream.write('{"state":"COMPLETE","state":"RUNNING"}')
        with self.assertRaises(RuntimeError):
            reader.read_json(bad)


if __name__ == '__main__':
    unittest.main(verbosity=2)
