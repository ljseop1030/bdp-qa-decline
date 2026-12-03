from __future__ import print_function

"""Synthetic queue/recovery tests. No production XML, Spark or HDFS execution."""
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='r1_batch_test_')
        self.saved = []

    def tearDown(self):
        for obj, key, old in reversed(self.saved):
            setattr(obj, key, old)
        shutil.rmtree(self.root)

    def patch(self, obj, key, value):
        self.saved.append((obj, key, getattr(obj, key)))
        setattr(obj, key, value)

    def write_json(self, path, value):
        with open(path, 'w') as stream:
            json.dump(value, stream)

    def fixture_run(self, state='RUNNING'):
        run = os.path.join(self.root, 'site')
        os.mkdir(run)
        os.mkdir(os.path.join(run, 'units'))
        for table in batch.engine.TABLES:
            os.mkdir(os.path.join(run, 'units', table))
        shutil.copytree(os.path.join(batch.HERE, 'engine'), os.path.join(run, 'code'))
        self.write_json(os.path.join(run, 'run.json'), {'code_sha256': batch.ENGINE_SHA})
        self.write_json(os.path.join(run, 'state.json'), {'state': state, 'completed_units': 0})
        return run

    def test_proven_engine_identity_is_unchanged(self):
        self.assertEqual(batch.engine.code_identity(os.path.join(batch.HERE, 'engine')), batch.ENGINE_SHA)

    def test_remaining_plan_excludes_only_verified_two(self):
        prior, queued, expected = batch.plan('remaining22', self.root, '/home/training')
        self.assertEqual(len(prior), 2)
        self.assertEqual(len(queued), 22)
        self.assertEqual(queued[0]['site'], 'physics.stackexchange.com')
        self.assertEqual(set(item['site'] for item in prior),
                         set(('crafts.stackexchange.com', 'unix.stackexchange.com')))
        self.assertEqual(len(set(item['site'] for item in prior + queued)), 24)
        selected = set(item['site'] for item in queued)
        units = [item for item in expected['units'] if item['site'] in selected]
        self.assertEqual(sum(item['rows'] for item in units), 20546837)
        self.assertEqual(sum(len(item['years']) for item in units), 883)

    def test_full_plan_has_no_dependency_on_prior_runs(self):
        prior, queued, expected = batch.plan('all24', self.root, '/home/training')
        self.assertEqual(prior, [])
        self.assertEqual(len(queued), 24)
        self.assertTrue(all(item['run_dir'].startswith(self.root + '/sites/') for item in queued))

    def test_host_explicit_failure_not_heartbeat_age(self):
        self.assertIsNone(batch.missing_input_failure(None, 'x'))
        self.assertIsNone(batch.missing_input_failure({'state': 'RUNNING', 'updated_at': 'old'}, 'x'))
        self.assertIn('preparation stopped', batch.missing_input_failure(
            {'state': 'STOPPED_REVIEW_REQUIRED', 'error': 'disk reserve'}, 'x'))
        self.assertIn('missing', batch.missing_input_failure({'state': 'COMPLETE'}, 'x'))

    def test_invalid_host_revision_rejected(self):
        path = os.path.join(self.root, 'host.json')
        self.write_json(path, {'batch_revision': 'wrong', 'state': 'COMPLETE'})
        with self.assertRaises(RuntimeError):
            batch.host_status(path)

    def test_partial_input_not_ready_until_manifest(self):
        site = 'physics.stackexchange.com'
        path = os.path.join(self.root, site)
        os.mkdir(path)
        self.assertFalse(batch.input_ready(self.root, site))
        source = batch.reference()[1][site]
        receipt = {'format': 'r1-host-xml-input-v1', 'site': site, 'dump_date': '2024-04-02',
                   'archive_bytes': source['bytes'], 'archive_sha256': source['sha256'], 'tables': {}}
        for table, name in batch.engine.FILENAMES.items():
            data = b'<synthetic/>\n'
            with open(os.path.join(path, name), 'wb') as stream:
                stream.write(data)
            receipt['tables'][table] = {'file': name, 'bytes': len(data),
                                        'sha256': hashlib.sha256(data).hexdigest()}
        self.write_json(os.path.join(path, 'INPUT_MANIFEST.json'), receipt)
        self.assertTrue(batch.input_ready(self.root, site))
        with open(os.path.join(path, 'Posts.xml'), 'ab') as stream:
            stream.write(b'changed')
        with self.assertRaises(RuntimeError):
            batch.input_ready(self.root, site)

    def test_exclusive_start_lock_blocks_second_process(self):
        path = os.path.join(self.root, 'lock')
        held = batch.lock_file(path)
        try:
            code = ('import fcntl,sys\n'
                    'f=open(sys.argv[1],"a+")\n'
                    'try: fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
                    'except IOError: sys.exit(23)\n'
                    'sys.exit(0)\n')
            self.assertEqual(subprocess.call([sys.executable, '-c', code, path]), 23)
        finally:
            batch.unlock(held)
        other = batch.lock_file(path)
        self.assertIsNotNone(other)
        batch.unlock(other)

    def test_stale_running_state_is_resumable(self):
        run = self.fixture_run('RUNNING')
        self.assertEqual(batch.site_disposition(run)[0], 'RESUMABLE')

    def test_live_worker_adoption_wins_over_stale_complete(self):
        run = self.fixture_run('COMPLETE')
        held = batch.lock_file(os.path.join(run, 'worker.lock'))
        try:
            self.assertEqual(batch.site_disposition(run)[0], 'LIVE_WORKER')
        finally:
            batch.unlock(held)

    def test_orphan_writer_prevents_duplicate_start(self):
        run = self.fixture_run('RUNNING')
        held = batch.lock_file(os.path.join(run, 'units', 'votes', 'writer.lock'))
        try:
            self.assertEqual(batch.site_disposition(run)[0], 'LIVE_ORPHAN_WRITER')
        finally:
            batch.unlock(held)

    def test_frozen_engine_tamper_rejected(self):
        run = self.fixture_run('COMPLETE')
        with open(os.path.join(run, 'code', 'project_xml.py'), 'ab') as stream:
            stream.write(b'\n')
        with self.assertRaises(RuntimeError):
            batch.site_disposition(run)

    def test_wrong_recorded_code_rejected(self):
        run = self.fixture_run('COMPLETE')
        self.write_json(os.path.join(run, 'run.json'), {'code_sha256': 'a' * 64})
        with self.assertRaises(RuntimeError):
            batch.site_disposition(run)

    def test_completed_site_is_checked_without_relaunch(self):
        item = {'site': 'test', 'run_dir': self.root}
        calls = []
        self.patch(batch, 'site_disposition', lambda path: ('COMPLETE', {}))
        self.patch(batch, 'verified_site', lambda value: calls.append(value) or {'saved': True})
        self.patch(batch, 'wait_input', lambda *args: self.fail('Complete site must not wait for host'))
        self.patch(batch, 'run_owned', lambda *args: self.fail('Complete site must not relaunch'))
        self.assertEqual(batch.process_site({}, item, lambda **values: None), {'saved': True})
        self.assertEqual(calls, [item])

    def test_live_worker_is_adopted_without_relaunch(self):
        item = {'site': 'test', 'run_dir': self.root}
        self.patch(batch, 'site_disposition', lambda path: ('LIVE_WORKER', {}))
        self.patch(batch, 'monitor_site', lambda value, update: {'adopted': True})
        self.patch(batch, 'run_owned', lambda *args: self.fail('Live worker must not relaunch'))
        self.assertEqual(batch.process_site({}, item, lambda **values: None), {'adopted': True})

    def test_orphan_writer_must_release_before_resume(self):
        item = {'site': 'test', 'run_dir': self.root}
        steps = iter([('LIVE_ORPHAN_WRITER', {}), ('RESUMABLE', {})])
        calls = []
        self.patch(batch, 'site_disposition', lambda path: next(steps))
        self.patch(batch, 'writer_locks', lambda path: ['votes'])
        self.patch(batch.time, 'sleep', lambda number: calls.append('wait'))
        self.patch(batch, 'wait_input', lambda *args: calls.append('input'))
        self.patch(batch.engine, 'require_free_space', lambda *args: 10 * batch.GIB)
        self.patch(batch, 'run_owned', lambda *args: calls.append('launch'))
        self.patch(batch, 'monitor_site', lambda *args: {'resumed': True})
        manifest = {'run_dir': self.root, 'input_root': self.root}
        self.assertEqual(batch.process_site(manifest, item, lambda **values: None), {'resumed': True})
        self.assertEqual(calls, ['wait', 'input', 'launch'])

    def test_disappeared_worker_stops_with_bounded_grace(self):
        run = self.fixture_run('RUNNING')
        elapsed = [0.0]
        self.patch(batch.time, 'time', lambda: elapsed[0])
        self.patch(batch.time, 'sleep', lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds))
        with self.assertRaises(RuntimeError):
            batch.monitor_site({'site': 'test', 'run_dir': run}, lambda **values: None)
        self.assertLessEqual(elapsed[0], 18)

    def test_stopped_site_is_not_counted_complete(self):
        run = self.fixture_run('STOPPED_REVIEW_REQUIRED')
        with self.assertRaises(RuntimeError):
            batch.monitor_site({'site': 'test', 'run_dir': run}, lambda **values: None)

    def test_missing_prior_pass_is_rejected(self):
        self.patch(batch.evidence, 'summarize', lambda *args, **kwargs:
                   {'site': 'test', 'state': 'COMPLETE', 'record_check': 'NOT_COMPLETE', 'completed_units': 3})
        with self.assertRaises(RuntimeError):
            batch.verified_site({'site': 'test', 'run_dir': self.root, 'code_sha256': batch.CRAFTS_SHA})

    def coverage_fixture(self):
        prior, queued, expected = batch.plan('all24', self.root, '/home/training')
        manifest = {'prior_sites': prior, 'queued_sites': queued, 'batch_id': 'synthetic',
                    'batch_code_sha256': 'a' * 64, 'created_at': '2026-11-30T00:00:00Z'}
        reports = {}
        for item in queued:
            units = [unit for unit in expected['units'] if unit['site'] == item['site']]
            reports[item['site']] = {'record_check': 'PASS', 'completed_units': 3,
                'run_id': 'synthetic', 'hdfs_run_root': '/synthetic', 'finished_at': 'synthetic',
                'totals': {'rows': sum(unit['rows'] for unit in units),
                           'parquet_files': sum(len(unit['years']) for unit in units),
                           'parquet_bytes_recorded': 1, 'xml_bytes_recorded': 1, 'tsv_bytes_recorded': 1}}
        return manifest, reports

    def test_coverage_requires_all_24_not_22(self):
        manifest, reports = self.coverage_fixture()
        del reports[manifest['queued_sites'][-1]['site']]
        with self.assertRaises(RuntimeError):
            batch.coverage(manifest, reports)

    def test_coverage_rejects_wrong_total(self):
        manifest, reports = self.coverage_fixture()
        reports[manifest['queued_sites'][0]['site']]['totals']['rows'] += 1
        with self.assertRaises(RuntimeError):
            batch.coverage(manifest, reports)

    def test_coverage_is_stable_for_export_resume(self):
        manifest, reports = self.coverage_fixture()
        first = batch.coverage(manifest, reports)
        second = batch.coverage(manifest, copy.deepcopy(reports))
        self.assertEqual(first, second)
        self.assertEqual(first['expected_units'], 72)
        self.assertEqual(first['expected_rows'], 24897500)
        self.assertEqual(first['expected_parts'], 959)

    def test_duplicate_json_key_is_rejected(self):
        path = os.path.join(self.root, 'bad.json')
        with open(path, 'w') as stream:
            stream.write('{"state":"RUNNING","state":"COMPLETE"}')
        with self.assertRaises(RuntimeError):
            batch.read_json(path)

    def test_both_real_queue_modes_match_export_contract(self):
        import export_r2
        selected, sources, expected = batch.reference()
        for mode in ('remaining22', 'all24'):
            prior, queued, unused = batch.plan(mode,
                '/home/training/r1_clean_runs/synthetic_batch', '/home/training')
            value = {'format': 'r1-clean-batch-coverage-v1', 'state': 'COMPLETE',
                     'sites': prior + queued, 'expected_rows': 24897500,
                     'expected_units': 72, 'expected_parts': 959}
            totals = export_r2.validate_coverage(value, expected, {'sites': selected})
            self.assertEqual(totals['units'], 72)


if __name__ == '__main__':
    unittest.main()
