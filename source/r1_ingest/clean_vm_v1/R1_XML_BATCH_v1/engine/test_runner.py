from __future__ import print_function

"""Synthetic POSIX controller checks; does not bypass or test enforce_guest.

These exercise pure helpers and owned test subprocesses. They do not run Spark,
touch HDFS, or establish production execution. Python 2.7 compatible.
"""

import hashlib
import collections
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import runner


SITE = 'crafts.stackexchange.com'


def running(pid):
    try:
        with open('/proc/%d/stat' % pid, 'r') as stream:
            state = stream.read().split(') ', 1)[1].split()[0]
        return state not in ('Z', 'X')
    except IOError:
        return False


class RunnerHelperTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='r1_runner_test_')
        self.code = os.path.join(self.root, 'code')
        self.inputs = os.path.join(self.root, 'input')
        os.mkdir(self.code)
        os.mkdir(self.inputs)
        self.saved_pins = (runner.EXPECTED_SHA, runner.SOURCE_SHA, runner.SELECTION_SHA)
        for name in runner.KIT_FILES:
            self.write(os.path.join(self.code, name), ('synthetic ' + name).encode('ascii'))
        self.source_manifest = {'sources': {SITE: {'sha256': 'a' * 64, 'bytes': 123}}}
        values = (('EXPECTED72.reference.json', {'synthetic_only': True}),
                  ('source_manifest.original.json', self.source_manifest),
                  ('selected_sites.json', {'sites': {SITE: 'B'}}))
        for name, value in values:
            self.write_json(os.path.join(self.code, name), value)
        runner.EXPECTED_SHA = runner.digest(os.path.join(self.code, values[0][0]))
        runner.SOURCE_SHA = runner.digest(os.path.join(self.code, values[1][0]))
        runner.SELECTION_SHA = runner.digest(os.path.join(self.code, values[2][0]))
        self.receipt = {'format': 'r1-host-xml-input-v1', 'site': SITE,
                        'dump_date': '2024-04-02', 'archive_sha256': 'a' * 64,
                        'archive_bytes': 123, 'tables': {}}
        for table in runner.TABLES:
            data = ('<' + table + '/>\n').encode('ascii')
            name = runner.FILENAMES[table]
            self.write(os.path.join(self.inputs, name), data)
            self.receipt['tables'][table] = {'file': name, 'bytes': len(data),
                                            'sha256': hashlib.sha256(data).hexdigest()}
        self.receipt_path = os.path.join(self.inputs, 'INPUT_MANIFEST.json')
        self.write_json(self.receipt_path, self.receipt)

    def tearDown(self):
        runner.EXPECTED_SHA, runner.SOURCE_SHA, runner.SELECTION_SHA = self.saved_pins
        shutil.rmtree(self.root)

    def write(self, path, data):
        with open(path, 'wb') as stream:
            stream.write(data)

    def write_json(self, path, value):
        self.write(path, (json.dumps(value, sort_keys=True) + '\n').encode('utf-8'))

    def test_atomic_json_replaces_complete_value(self):
        path = os.path.join(self.root, 'state.json')
        runner.atomic_json(path, {'state': 'READY', 'unicode': u'\uac80\uc99d'})
        runner.atomic_json(path, {'state': 'RUNNING', 'rows': 5})
        self.assertEqual(runner.load_json(path), {'state': 'RUNNING', 'rows': 5})
        self.assertFalse([name for name in os.listdir(self.root) if '.tmp_' in name])

    def test_atomic_json_failed_rename_preserves_old_value(self):
        path = os.path.join(self.root, 'state.json')
        runner.atomic_json(path, {'state': 'READY'})
        original = runner.os.rename

        def fail_rename(source, target):
            raise OSError('synthetic rename failure')

        runner.os.rename = fail_rename
        try:
            with self.assertRaises(OSError):
                runner.atomic_json(path, {'state': 'COMPLETE'})
        finally:
            runner.os.rename = original
        self.assertEqual(runner.load_json(path), {'state': 'READY'})

    def test_frozen_code_hash_changes_on_one_byte_edit(self):
        frozen = runner.code_identity(self.code)
        self.assertEqual(frozen, runner.code_identity(self.code))
        with open(os.path.join(self.code, 'project_xml.py'), 'ab') as stream:
            stream.write(b'\n')
        with self.assertRaises(RuntimeError):
            runner.require(runner.code_identity(self.code) == frozen, 'changed code')

    def test_pinned_reference_accepts_matching_bytes_rejects_tamper(self):
        self.assertEqual(runner.pinned_inputs(self.code), self.source_manifest)
        with open(os.path.join(self.code, 'source_manifest.original.json'), 'ab') as stream:
            stream.write(b' ')
        with self.assertRaises(RuntimeError):
            runner.pinned_inputs(self.code)

    def test_input_receipt_valid_and_wrong_archive_rejected(self):
        receipt, digest = runner.input_contract(self.inputs, SITE, self.code)
        self.assertEqual(receipt, self.receipt)
        self.assertEqual(digest, runner.digest(self.receipt_path))
        self.receipt['archive_sha256'] = 'b' * 64
        self.write_json(self.receipt_path, self.receipt)
        with self.assertRaises(RuntimeError):
            runner.input_contract(self.inputs, SITE, self.code)

    def test_input_receipt_xml_size_tamper_rejected(self):
        self.receipt['tables']['posts']['bytes'] += 1
        self.write_json(self.receipt_path, self.receipt)
        with self.assertRaises(RuntimeError):
            runner.input_contract(self.inputs, SITE, self.code)

    def test_input_receipt_wrong_snapshot_rejected(self):
        self.receipt['dump_date'] = '2025-04-02'
        self.write_json(self.receipt_path, self.receipt)
        with self.assertRaises(RuntimeError):
            runner.input_contract(self.inputs, SITE, self.code)

    def test_exclusive_flock_observed_across_processes(self):
        self.assertFalse(runner.lock_is_held(self.root))
        script = ('import fcntl,sys,time\n'
                  'stream=open(sys.argv[1],"a+")\n'
                  'fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
                  'sys.stdout.write("READY\\n");sys.stdout.flush()\n'
                  'time.sleep(20)\n')
        child = subprocess.Popen([sys.executable, '-c', script,
                                  os.path.join(self.root, 'worker.lock')],
                                 stdout=subprocess.PIPE, preexec_fn=os.setsid,
                                 universal_newlines=True)
        try:
            self.assertEqual(child.stdout.readline().strip(), 'READY')
            self.assertTrue(runner.lock_is_held(self.root))
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                pass
            child.wait()
            child.stdout.close()
        self.assertFalse(runner.lock_is_held(self.root))

    def test_terminate_owned_removes_term_resistant_descendant(self):
        descendant = ('import signal,sys,time\n'
                      'signal.signal(signal.SIGTERM,signal.SIG_IGN)\n'
                      'sys.stdout.write("READY\\n");sys.stdout.flush()\n'
                      'time.sleep(20)\n')
        leader = ('import subprocess,sys,time\n'
                  'child=subprocess.Popen([sys.executable,"-c",sys.argv[1]],stdout=subprocess.PIPE)\n'
                  'child.stdout.readline()\n'
                  'sys.stdout.write(str(child.pid)+"\\n");sys.stdout.flush()\n'
                  'time.sleep(20)\n')
        child = subprocess.Popen([sys.executable, '-c', leader, descendant],
                                 stdout=subprocess.PIPE, preexec_fn=os.setsid,
                                 universal_newlines=True)
        try:
            descendant_pid = int(child.stdout.readline().strip())
            self.assertTrue(running(descendant_pid))
            runner.terminate_owned(child)
            until = time.time() + 1
            while running(descendant_pid) and time.time() < until:
                time.sleep(0.05)
            self.assertFalse(running(descendant_pid),
                             'TERM-resistant descendant survived owned-group cleanup')
            self.assertIsNotNone(child.poll())
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                pass
            child.wait()
            child.stdout.close()


class ScalePolicyTests(unittest.TestCase):
    def policy(self):
        # These values express the chosen scale-run contract independently of
        # the implementation constants, so accidental policy drift fails.
        return {'tables': ['votes', 'posts', 'users'],
                'spark_limit_seconds': 7200,
                'min_free_before_spark': 2147483648,
                'min_free_during_spark': 1073741824}

    def free_space_call(self, blocks, block_size, minimum):
        class Space(object):
            f_bavail = blocks
            f_frsize = block_size
            # Reserved/root-only blocks must not count as available capacity.
            f_bfree = blocks + 100000000

        previous = runner.os.statvfs
        runner.os.statvfs = lambda unused_path: Space()
        try:
            return runner.require_free_space('/synthetic/guest/run', minimum)
        finally:
            runner.os.statvfs = previous

    def test_exact_requested_policy_is_accepted(self):
        manifest = self.policy()
        runner.require_run_policy(manifest)
        self.assertEqual(manifest, self.policy())

    def test_wrong_table_is_rejected(self):
        manifest = self.policy()
        manifest['tables'] = ['votes', 'posts', 'comments']
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_repeated_table_is_rejected(self):
        manifest = self.policy()
        manifest['tables'] = ['votes', 'posts', 'posts']
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_missing_table_is_rejected(self):
        manifest = self.policy()
        manifest['tables'] = ['votes', 'posts']
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_omitted_table_field_is_rejected(self):
        manifest = self.policy()
        del manifest['tables']
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_same_tables_in_wrong_order_are_rejected(self):
        manifest = self.policy()
        manifest['tables'] = ['posts', 'users', 'votes']
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_extra_table_entry_is_rejected(self):
        manifest = self.policy()
        manifest['tables'].append('users')
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_mapping_cannot_impersonate_the_ordered_table_list(self):
        manifest = self.policy()
        manifest['tables'] = collections.OrderedDict(
            [('votes', True), ('posts', True), ('users', True)])
        with self.assertRaises(RuntimeError):
            runner.require_run_policy(manifest)

    def test_changed_timeout_is_rejected(self):
        for timeout in (1800, 7199, 7201):
            manifest = self.policy()
            manifest['spark_limit_seconds'] = timeout
            with self.assertRaises(RuntimeError):
                runner.require_run_policy(manifest)

    def test_changed_disk_floors_are_rejected(self):
        for field in ('min_free_before_spark', 'min_free_during_spark'):
            for change in (-1, 1):
                manifest = self.policy()
                manifest[field] += change
                with self.assertRaises(RuntimeError):
                    runner.require_run_policy(manifest)

    def test_omitted_timeout_or_floor_is_rejected(self):
        for field in ('spark_limit_seconds', 'min_free_before_spark', 'min_free_during_spark'):
            manifest = self.policy()
            del manifest[field]
            with self.assertRaises(RuntimeError):
                runner.require_run_policy(manifest)

    def test_exact_disk_floors_are_accepted(self):
        for floor in (1073741824, 2147483648):
            self.assertEqual(self.free_space_call(floor // 4096, 4096, floor), floor)

    def test_one_byte_below_either_floor_is_rejected(self):
        for floor in (1073741824, 2147483648):
            try:
                self.free_space_call(floor - 1, 1, floor)
            except RuntimeError as error:
                self.assertIn('available_bytes=%d' % (floor - 1), str(error))
                self.assertIn('required_bytes=%d' % floor, str(error))
            else:
                self.fail('A free-space value below the reserve was accepted')

    def test_capacity_above_floor_returns_measured_bytes(self):
        self.assertEqual(self.free_space_call(786432, 4096, 2147483648), 3221225472)


if __name__ == '__main__':
    unittest.main(verbosity=2)
