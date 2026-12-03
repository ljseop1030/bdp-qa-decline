from __future__ import print_function

import copy
import json
import os
import shutil
import tarfile
import tempfile
import unittest

import export_r2 as exporter


class FileInfo(object):
    def isFile(self):
        return True


class FakeHdfs(object):
    def __init__(self):
        self.payload = b'PAR1' + b'1234567890' * 4 + b'PAR1'
        self.details = {'bytes': len(self.payload), 'codecs': ['SNAPPY'], 'replication': 1,
                        'footer_rows': 2, 'physical_schema': [['id', 'INT64']],
                        'hdfs_block_checksum': 'MD5-of-0MD5-of-512CRC32C:1234',
                        'hdfs_block_checksum_algorithm': 'MD5-of-0MD5-of-512CRC32C'}
        self.fs = self
        self.Path = lambda value: value
        self.metadata = {}
        self.copies = 0
        self.footer_calls = 0
        self.after_copy_change = False

    def read_json(self, path):
        return copy.deepcopy(self.metadata[path])

    def exact_names(self, path, required, optional=()):
        return dict((name, FileInfo()) for name in required)

    def footer(self, path, table, rows):
        self.footer_calls += 1
        result = copy.deepcopy(self.details)
        if self.after_copy_change and self.copies:
            result['hdfs_block_checksum'] += '-changed'
        return result

    def copyToLocalFile(self, delete_source, source, target, raw_local):
        if delete_source or not raw_local:
            raise AssertionError('Unsafe Hadoop copy arguments')
        self.copies += 1
        with open(target, 'wb') as stream:
            stream.write(self.payload)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp(prefix='r1_export_test_')
        self.original_free = exporter.require_free
        exporter.require_free = lambda unused_path, needed=exporter.GIB: 9 * exporter.GIB
        self.hdfs = FakeHdfs()
        self.receipt = {'site': 'example.test', 'table': 'posts', 'rows': 2, 'years': [2024],
                        'hdfs_unit_root': '/user/training/r1_clean_fixture/units/example.test.posts',
                        'provenance': {'finished_at_utc': '2026-11-29T17:02:46Z',
                                       'years': {'2024': dict(self.hdfs.details, rows=2)}}}
        root = self.receipt['hdfs_unit_root']
        self.hdfs.metadata[root + '/PROVENANCE.json'] = copy.deepcopy(self.receipt['provenance'])
        self.hdfs.metadata[root + '/parquet/_status/example.test.posts.json'] = exporter.wanted_status(
            self.receipt, '2024-04-02')

    def tearDown(self):
        exporter.require_free = self.original_free
        shutil.rmtree(self.directory)

    def save(self, relative, payload):
        path = os.path.join(self.directory, relative)
        parent = os.path.dirname(path)
        if not os.path.isdir(parent):
            os.makedirs(parent)
        with open(path, 'wb') as stream:
            stream.write(payload)
        return path

    def test_copy_matches_original_bytes_and_rechecks_hdfs(self):
        target = os.path.join(self.directory, 'part-2024.parquet')
        identity = exporter.check_part(self.hdfs, self.receipt, '2024', target)
        self.assertEqual(self.hdfs.copies, 1)
        self.assertEqual(self.hdfs.footer_calls, 2)
        self.assertEqual(identity, exporter.file_identity(target))
        with open(target, 'rb') as stream:
            self.assertEqual(stream.read(), self.hdfs.payload)

    def test_changed_hdfs_checksum_stops_before_copy(self):
        self.hdfs.details['hdfs_block_checksum'] = 'changed'
        with self.assertRaises(RuntimeError):
            exporter.check_part(self.hdfs, self.receipt, '2024', os.path.join(self.directory, 'part'))
        self.assertEqual(self.hdfs.copies, 0)

    def test_hdfs_change_during_copy_is_not_published(self):
        self.hdfs.after_copy_change = True
        target = os.path.join(self.directory, 'part')
        with self.assertRaises(RuntimeError):
            exporter.check_part(self.hdfs, self.receipt, '2024', target)
        self.assertEqual(self.hdfs.copies, 1)
        self.assertTrue(os.path.isfile(target))  # failed staging is retained

    def test_short_copy_is_rejected(self):
        self.hdfs.payload = b'PAR1'
        with self.assertRaises(RuntimeError):
            exporter.check_part(self.hdfs, self.receipt, '2024', os.path.join(self.directory, 'part'))

    def test_bad_parquet_envelope_is_rejected(self):
        self.hdfs.payload = b'FAIL' + self.hdfs.payload[4:]
        with self.assertRaises(RuntimeError):
            exporter.check_part(self.hdfs, self.receipt, '2024', os.path.join(self.directory, 'part'))

    def test_current_provenance_must_equal_saved(self):
        path = self.receipt['hdfs_unit_root'] + '/PROVENANCE.json'
        self.hdfs.metadata[path]['unexpected'] = 1
        with self.assertRaises(RuntimeError):
            exporter.verify_current_metadata(self.hdfs, self.receipt, '2024-04-02')

    def test_status_has_exact_seven_fields(self):
        path = self.receipt['hdfs_unit_root'] + '/parquet/_status/example.test.posts.json'
        self.hdfs.metadata[path]['producer'] = 'extra'
        with self.assertRaises(RuntimeError):
            exporter.verify_current_metadata(self.hdfs, self.receipt, '2024-04-02')

    def test_status_completion_time_matches_committed_provenance(self):
        path = self.receipt['hdfs_unit_root'] + '/parquet/_status/example.test.posts.json'
        self.hdfs.metadata[path]['finished_at'] = '2026-11-29T18:02:46Z'
        with self.assertRaises(RuntimeError):
            exporter.verify_current_metadata(self.hdfs, self.receipt, '2024-04-02')

    def test_duplicate_json_key_rejected(self):
        path = self.save('dup.json', b'{"result":"PASS","result":"FAIL"}')
        with self.assertRaises(RuntimeError):
            exporter.read_json(path)

    def test_relative_path_rejects_traversal(self):
        for value in ('../data', '/absolute', 'x/../data', 'x//data', 'x\\data', 'x\ndata'):
            with self.assertRaises(RuntimeError):
                exporter.relative_path(value)
        self.assertEqual(exporter.relative_path(u'parquet/posts/part.parquet'), u'parquet/posts/part.parquet')

    def test_existing_exported_file_is_not_overwritten(self):
        path = self.save('keep', b'original')
        with self.assertRaises(RuntimeError):
            exporter.copy_hdfs_file(self.hdfs, '/source', path)
        with open(path, 'rb') as stream:
            self.assertEqual(stream.read(), b'original')

    def test_checksum_manifest_detects_changed_bytes(self):
        path = self.save('parquet/data', b'original')
        exporter.create_checksums(self.directory)
        self.assertEqual(len(exporter.verify_checksums(self.directory)), 1)
        with open(path, 'wb') as stream:
            stream.write(b'modified')
        with self.assertRaises(RuntimeError):
            exporter.verify_checksums(self.directory)

    def test_checksum_manifest_detects_missing_files(self):
        path = self.save('parquet/data', b'original')
        exporter.create_checksums(self.directory)
        os.unlink(path)
        with self.assertRaises(RuntimeError):
            exporter.verify_checksums(self.directory)

    def test_checksum_manifest_detects_extra_files(self):
        self.save('parquet/data', b'original')
        exporter.create_checksums(self.directory)
        self.save('parquet/unlisted', b'extra')
        with self.assertRaises(RuntimeError):
            exporter.verify_checksums(self.directory)

    def test_checksum_manifest_rejects_symlink(self):
        path = self.save('parquet/data', b'original')
        exporter.create_checksums(self.directory)
        os.symlink(path, os.path.join(self.directory, 'link'))
        with self.assertRaises(RuntimeError):
            exporter.verify_checksums(self.directory)

    def test_archive_readback_and_idempotent_reuse(self):
        self.save('parquet/data', b'original')
        checksums = exporter.create_checksums(self.directory)
        path, identity = exporter.make_archive(self.directory, checksums)
        try:
            self.assertEqual(exporter.make_archive(self.directory, checksums), (path, identity))
        finally:
            os.unlink(path)

    def test_archive_missing_data_is_rejected(self):
        self.save('parquet/data', b'original')
        checksums = exporter.create_checksums(self.directory)
        bad_archive = self.directory + '.bad.tar.gz'
        try:
            with tarfile.open(bad_archive, 'w:gz') as archive:
                path = os.path.join(self.directory, 'SHA256SUMS.txt')
                archive.add(path, arcname=os.path.basename(self.directory) + '/SHA256SUMS.txt')
            with self.assertRaises(RuntimeError):
                exporter.verify_archive(bad_archive, self.directory, checksums)
        finally:
            os.unlink(bad_archive)


class CoverageTests(unittest.TestCase):
    def setUp(self):
        engine = os.environ.get('R1_EXPORT_TEST_ENGINE_DIR',
                                os.path.join(os.path.dirname(os.path.abspath(__file__)), 'engine'))
        self.expected = exporter.read_json(os.path.join(engine, 'EXPECTED72.reference.json'))[0]
        self.selected = exporter.read_json(os.path.join(engine, 'selected_sites.json'))[0]
        self.coverage = {'format': 'r1-clean-batch-coverage-v1', 'state': 'COMPLETE',
                         'expected_units': 72, 'expected_rows': 24897500, 'expected_parts': 959,
                         'sites': []}
        for site in sorted(self.selected['sites']):
            code = exporter.CRAFTS_SHA if site == 'crafts.stackexchange.com' else exporter.ENGINE_SHA
            self.coverage['sites'].append({'site': site, 'run_dir': '/home/training/r1_clean_runs/' + site,
                                           'code_sha256': code})

    def test_pinned_whole_scope_totals(self):
        totals = exporter.validate_coverage(self.coverage, self.expected, self.selected)
        self.assertEqual(totals, {'sites': 24, 'units': 72, 'rows': 24897500, 'parts': 959})

    def test_duplicate_site_is_rejected(self):
        self.coverage['sites'][-1] = self.coverage['sites'][0]
        with self.assertRaises(RuntimeError):
            exporter.validate_coverage(self.coverage, self.expected, self.selected)

    def test_missing_site_is_rejected(self):
        self.coverage['sites'].pop()
        with self.assertRaises(RuntimeError):
            exporter.validate_coverage(self.coverage, self.expected, self.selected)

    def test_wrong_code_version_is_rejected(self):
        self.coverage['sites'][0]['code_sha256'] = 'a' * 64
        with self.assertRaises(RuntimeError):
            exporter.validate_coverage(self.coverage, self.expected, self.selected)

    def test_fresh_all24_crafts_uses_the_validated_scale_engine(self):
        for entry in self.coverage['sites']:
            if entry['site'] == 'crafts.stackexchange.com':
                entry['code_sha256'] = exporter.ENGINE_SHA
        totals = exporter.validate_coverage(self.coverage, self.expected, self.selected)
        self.assertEqual(totals['units'], 72)

    def test_non_guest_run_is_rejected(self):
        self.coverage['sites'][0]['run_dir'] = '/mnt/hgfs/R1_Work/fake'
        with self.assertRaises(RuntimeError):
            exporter.validate_coverage(self.coverage, self.expected, self.selected)

    def test_target_row_typo_is_rejected(self):
        self.coverage['expected_rows'] = 24997500
        with self.assertRaises(RuntimeError):
            exporter.validate_coverage(self.coverage, self.expected, self.selected)


if __name__ == '__main__':
    unittest.main()
