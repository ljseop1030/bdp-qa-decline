from __future__ import print_function

"""Guest-only, restartable single-site pilot supervisor; no dependencies installed."""
import argparse
import errno
import fcntl
import hashlib
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import time
import traceback
import uuid

PYTHON = '/usr/local/bin/python2.7'
PRODUCER = 'r1-xml-clean-v1'
KIT_REVISION = 'R1_XML_SCALE_v1'
TABLES = ('votes', 'posts', 'users')
SPARK_LIMIT_SECONDS = 7200
MIN_FREE_BEFORE_SPARK = 2 * 1024 * 1024 * 1024
MIN_FREE_DURING_SPARK = 1024 * 1024 * 1024
FILENAMES = {'posts': 'Posts.xml', 'users': 'Users.xml', 'votes': 'Votes.xml'}
EXPECTED_SHA = '7cbe5024c23bf313223c3b580b8c8137d8a4b7311e0b810cad9d1e7b5a5b98ec'
SOURCE_SHA = 'd34877175e98acb6016dbf48d9bb35e40e699d6acdc4a2b4c46354f01a9493aa'
SELECTION_SHA = '01b2deda003de7b4e4fa61f46349c73a1335b770cd1f47aac4a731f081297f24'
KIT_FILES = ('runner.py', 'project_xml.py', 'spark_write.py', 'test_project_xml.py',
             'test_spark_stats.py', 'summarize_run.py', 'test_summarize_run.py',
             'EXPECTED72.reference.json', 'source_manifest.original.json', 'selected_sites.json')


def utc():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def load_json(path):
    with open(path, 'rb') as stream:
        return json.loads(stream.read().decode('utf-8-sig'))


def atomic_json(path, value):
    temporary = path + '.tmp_' + uuid.uuid4().hex
    with open(temporary, 'w') as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(temporary, path)
    directory = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def digest(path, progress=None):
    sha = hashlib.sha256()
    total = 0
    last = time.time()
    with open(path, 'rb') as stream:
        while True:
            data = stream.read(1024 * 1024)
            if not data:
                break
            sha.update(data)
            total += len(data)
            if progress is not None and time.time() - last >= 10:
                progress({'event': 'identity_read', 'bytes': total})
                last = time.time()
    return sha.hexdigest()


def code_identity(directory):
    sha = hashlib.sha256()
    for name in KIT_FILES:
        sha.update(name.encode('ascii') + b'\x00')
        with open(os.path.join(directory, name), 'rb') as stream:
            sha.update(stream.read())
    return sha.hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def require_free_space(path, minimum):
    info = os.statvfs(path)
    available = info.f_bavail * info.f_frsize
    require(available >= minimum,
            'Guest free-space guard: available_bytes=%d required_bytes=%d' % (available, minimum))
    return available


def require_run_policy(manifest):
    require(isinstance(manifest.get('tables'), list),
            'Run tables must be an explicit list')
    require(tuple(manifest.get('tables', [])) == TABLES,
            'Run table order differs from this frozen scale policy')
    require(manifest.get('spark_limit_seconds') == SPARK_LIMIT_SECONDS and
            manifest.get('min_free_before_spark') == MIN_FREE_BEFORE_SPARK and
            manifest.get('min_free_during_spark') == MIN_FREE_DURING_SPARK,
            'Run timeout or disk policy differs from this frozen scale policy')


def enforce_guest():
    require(sys.version_info[:2] == (2, 7) and os.path.isfile('/etc/centos-release'),
            'Run inside the course VM with stock /usr/local/bin/python2.7')
    require(os.getuid() != 0, 'Use the normal training account, not root')


def pinned_inputs(directory):
    for name, expected in (('EXPECTED72.reference.json', EXPECTED_SHA),
                           ('source_manifest.original.json', SOURCE_SHA),
                           ('selected_sites.json', SELECTION_SHA)):
        require(digest(os.path.join(directory, name)) == expected,
                'Pinned reference differs: ' + name)
    return load_json(os.path.join(directory, 'source_manifest.original.json'))


def input_contract(input_dir, site, code_dir):
    sources = pinned_inputs(code_dir)['sources']
    require(site in sources, 'Site is not in the selected-24 reference')
    receipt_path = os.path.join(input_dir, 'INPUT_MANIFEST.json')
    receipt = load_json(receipt_path)
    require(receipt.get('format') == 'r1-host-xml-input-v1', 'Wrong host input receipt format')
    require(receipt.get('site') == site and receipt.get('dump_date') == '2024-04-02',
            'Host input site or snapshot differs')
    require(receipt.get('archive_sha256') == sources[site]['sha256'],
            'Archive identity differs from the selected snapshot')
    require(receipt.get('archive_bytes') == sources[site]['bytes'], 'Archive byte count differs')
    require(set(receipt.get('tables', {})) == set(TABLES), 'Input receipt needs all three XML files')
    for table in TABLES:
        item = receipt['tables'][table]
        require(item.get('file') == FILENAMES[table], 'Unexpected XML filename')
        path = os.path.join(input_dir, FILENAMES[table])
        require(os.path.isfile(path) and not os.path.islink(path), 'Missing regular XML file: ' + path)
        require(os.path.getsize(path) == item.get('bytes') and item['bytes'] > 0,
                'XML byte count differs: ' + table)
        require(len(item.get('sha256', '')) == 64, 'Missing XML SHA-256: ' + table)
    return receipt, digest(receipt_path)


def lock_is_held(run_dir, name='worker.lock'):
    path = os.path.join(run_dir, name)
    with open(path, 'a+') as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except IOError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN):
                return True
            raise
        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    return False


def report_status(run_dir):
    state_path = os.path.join(run_dir, 'state.json')
    require(os.path.isfile(state_path), 'No run state at ' + run_dir)
    state = load_json(state_path)
    print('R1_RUN=' + run_dir)
    print('R1_PROCESS_ALIVE=' + ('YES' if lock_is_held(run_dir) else 'NO'))
    for key in ('state', 'site', 'table', 'phase', 'updated_at', 'completed_units',
                'spark_seconds', 'spark_log_bytes', 'spark_log', 'error'):
        if key in state:
            print('R1_%s=%s' % (key.upper(), state[key]))
    if 'resources' in state:
        print('R1_GUEST_FREE_BYTES=%s' % state['resources'].get('guest_free_bytes'))
    if state.get('progress'):
        print('R1_XML_PROGRESS=' + json.dumps(state['progress'], sort_keys=True))
    print('R1_LOG=' + os.path.join(run_dir, 'supervisor.log'))
    print('R1_RESUME_COMMAND=bash /mnt/hgfs/R1_Work/R1_XML_SCALE_v1/START_UNIX.sh')
    if state.get('state') == 'STOPPED_REVIEW_REQUIRED':
        detail = state.get('spark_log', os.path.join(run_dir, 'supervisor.log'))
        if os.path.realpath(detail).startswith(os.path.realpath(run_dir) + os.sep) and os.path.isfile(detail):
            print('R1_FAILURE_LOG_TAIL=' + detail)
            with open(detail, 'rb') as stream:
                stream.seek(max(0, os.path.getsize(detail) - 32768))
                print(b''.join(stream.readlines()[-60:]).decode('utf-8', 'replace'))
    return state


def start(args):
    enforce_guest()
    code_dir = os.path.dirname(os.path.abspath(__file__))
    input_dir = os.path.abspath(args.input_dir)
    source_receipt, input_sha = input_contract(input_dir, args.site, code_dir)
    bundle_sha = code_identity(code_dir)
    run_dir = os.path.abspath(os.path.expanduser(args.run_dir))
    if os.path.isdir(run_dir):
        manifest = load_json(os.path.join(run_dir, 'run.json'))
        require_run_policy(manifest)
        require(manifest['site'] == args.site and manifest['input_dir'] == input_dir,
                'Existing run belongs to another input; use its recorded command')
        require(manifest['input_manifest_sha256'] == input_sha and manifest['code_sha256'] == bundle_sha,
                'Input or code changed; refusing to mix it into the existing run')
        if lock_is_held(run_dir):
            return report_status(run_dir)
        if load_json(os.path.join(run_dir, 'state.json'))['state'] == 'COMPLETE':
            print('R1_ALREADY_COMPLETE=YES (recorded result; no new benchmark run)')
            return report_status(run_dir)
    else:
        parent = os.path.dirname(run_dir)
        if not os.path.isdir(parent):
            os.makedirs(parent, 0o700)
        staging_run = run_dir + '.starting_' + uuid.uuid4().hex[:10]
        os.mkdir(staging_run, 0o700)
        os.mkdir(os.path.join(staging_run, 'code'))
        os.mkdir(os.path.join(staging_run, 'units'))
        for name in KIT_FILES:
            shutil.copyfile(os.path.join(code_dir, name), os.path.join(staging_run, 'code', name))
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_' + uuid.uuid4().hex[:10]
        manifest = {'format': 'r1-clean-run-v1', 'run_id': run_id, 'site': args.site,
                    'producer_version': PRODUCER, 'kit_revision': KIT_REVISION, 'created_at': utc(),
                    'input_dir': input_dir, 'input_manifest_sha256': input_sha,
                    'input_manifest': source_receipt, 'code_sha256': bundle_sha,
                    'hdfs_run_root': '/user/training/r1_clean_' + run_id,
                    'tables': list(TABLES), 'spark_limit_seconds': SPARK_LIMIT_SECONDS,
                    'min_free_before_spark': MIN_FREE_BEFORE_SPARK,
                    'min_free_during_spark': MIN_FREE_DURING_SPARK,
                    'driver_memory': '1g', 'spark_master': 'local[1]'}
        atomic_json(os.path.join(staging_run, 'run.json'), manifest)
        atomic_json(os.path.join(staging_run, 'state.json'),
                    {'state': 'READY', 'site': args.site, 'completed_units': 0,
                     'updated_at': utc(), 'phase': 'READY'})
        os.rename(staging_run, run_dir)
    require(code_identity(os.path.join(run_dir, 'code')) == manifest['code_sha256'],
            'Guest working code differs from the frozen run')
    self_test_path = os.path.join(run_dir, 'SELF_TEST_PASS.json')
    if not os.path.isfile(self_test_path):
        for test_name in ('test_project_xml.py', 'test_spark_stats.py', 'test_summarize_run.py'):
            self_test_log = os.path.join(run_dir, test_name[:-3] + '.log')
            with open(self_test_log, 'wb') as stream:
                test_exit = subprocess.call([PYTHON, os.path.join(run_dir, 'code', test_name)],
                                            stdout=stream, stderr=subprocess.STDOUT)
            if test_exit != 0:
                with open(self_test_log, 'rb') as stream:
                    print(stream.read().decode('utf-8', 'replace'))
            require(test_exit == 0, 'Guest Python tests failed; inspect ' + self_test_log)
        atomic_json(self_test_path, {'result': 'PASS', 'code_sha256': manifest['code_sha256'],
                                    'tests': ['test_project_xml.py', 'test_spark_stats.py',
                                              'test_summarize_run.py'],
                                    'python': sys.version, 'finished_at': utc()})
    print('R1_GUEST_PROJECTOR_TESTS=PASS')
    print('R1_GUEST_STATS_REGRESSION_TESTS=PASS')
    print('R1_GUEST_EVIDENCE_TESTS=PASS')
    print('R1_KIT_REVISION=' + KIT_REVISION)
    log = open(os.path.join(run_dir, 'supervisor.log'), 'ab', 0)
    null = open(os.devnull, 'rb')
    child = subprocess.Popen([PYTHON, os.path.join(run_dir, 'code', 'runner.py'),
                              'work', '--run-dir', run_dir],
                             stdin=null, stdout=log, stderr=log, close_fds=True,
                             preexec_fn=os.setsid)
    log.close()
    null.close()
    print('R1_START_REQUEST_PID=%d' % child.pid)
    time.sleep(1)
    return report_status(run_dir)


class StopRequested(Exception):
    pass


def stop_signal(signum, unused_frame):
    raise StopRequested('Received signal %d' % signum)


def terminate_owned(child):
    # Every caller created this child with setsid. Keep addressing its owned
    # process group even when the leader exits before its descendants.
    def group_alive():
        try:
            os.killpg(child.pid, 0)
            return True
        except OSError as error:
            if error.errno == errno.ESRCH:
                return False
            raise

    if not group_alive():
        child.wait()
        return
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except OSError as error:
        if error.errno != errno.ESRCH:
            raise
    until = time.time() + 5
    while group_alive() and time.time() < until:
        child.poll()
        time.sleep(0.2)
    if group_alive():
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise
    child.wait()


def resource_snapshot(run_dir):
    disk = os.statvfs(run_dir)
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    memory = {}
    with open('/proc/meminfo', 'r') as stream:
        for line in stream:
            name, value = line.split(':', 1)
            if name in ('MemTotal', 'MemFree', 'Buffers', 'Cached', 'SwapTotal', 'SwapFree'):
                memory[name + '_KiB'] = int(value.split()[0])
    return {'guest_free_bytes': disk.f_bavail * disk.f_frsize,
            'guest_memory': memory,
            'supervisor_peak_rss_KiB': own.ru_maxrss,
            'supervisor_user_cpu_seconds': own.ru_utime,
            'supervisor_system_cpu_seconds': own.ru_stime,
            'reaped_children_peak_rss_KiB_cumulative': children.ru_maxrss,
            'reaped_children_user_cpu_seconds_cumulative': children.ru_utime,
            'reaped_children_system_cpu_seconds_cumulative': children.ru_stime}


def work(run_dir):
    enforce_guest()
    run_dir = os.path.abspath(run_dir)
    held_lock = open(os.path.join(run_dir, 'worker.lock'), 'a+')
    try:
        fcntl.flock(held_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except IOError as error:
        if error.errno in (errno.EACCES, errno.EAGAIN):
            print('R1_ALREADY_RUNNING=YES')
            return 0
        raise
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    manifest = load_json(os.path.join(run_dir, 'run.json'))
    code_dir = os.path.dirname(os.path.abspath(__file__))
    state_path = os.path.join(run_dir, 'state.json')
    state = {'state': 'RUNNING', 'site': manifest['site'], 'completed_units': 0,
             'pid': os.getpid(), 'phase': 'PRECHECK'}
    started = time.time()

    def update(**values):
        state.update(values)
        state['updated_at'] = utc()
        state['resources'] = resource_snapshot(run_dir)
        atomic_json(state_path, state)
        print(json.dumps(state, sort_keys=True))
        sys.stdout.flush()

    def progress(event):
        state['progress'] = event
        update()

    try:
        require(code_identity(code_dir) == manifest['code_sha256'], 'Working code identity changed')
        require_run_policy(manifest)
        current_inputs, current_sha = input_contract(manifest['input_dir'], manifest['site'], code_dir)
        require(current_sha == manifest['input_manifest_sha256'], 'Input manifest changed')
        update()
        # Test source compatibility inside the actual guest before touching real XML.
        import project_xml
        outputs = []
        for table in manifest['tables']:
            update(table=table, phase='PRECHECK', progress={})
            unit_dir = os.path.join(run_dir, 'units', table)
            if not os.path.isdir(unit_dir):
                os.mkdir(unit_dir)
            unit_state_path = os.path.join(unit_dir, 'unit.json')
            unit_state = load_json(unit_state_path) if os.path.isfile(unit_state_path) else {}
            expected_input = current_inputs['tables'][table]
            xml_path = os.path.join(manifest['input_dir'], FILENAMES[table])
            projection_dir = unit_state.get('projection_dir')
            projection_path = os.path.join(projection_dir, 'projection.json') if projection_dir else None
            unit_started = time.time()
            if projection_path and os.path.isfile(projection_path):
                update(phase='VERIFY_REUSABLE_XML')
                require(digest(xml_path, progress) == expected_input['sha256'],
                        'XML content changed before resuming ' + table)
                projection = load_json(projection_path)
                require(projection['xml']['sha256'] == expected_input['sha256'],
                        'Saved projection belongs to another XML')
                require(projection['producer_version'] == PRODUCER,
                        'Saved projection belongs to another producer')
                require(projection['site'] == manifest['site'] and projection['table'] == table,
                        'Saved projection belongs to another unit')
                update(phase='PROJECTION_REUSED')
            else:
                projection_dir = os.path.join(unit_dir, 'projection_' + uuid.uuid4().hex[:12])
                os.mkdir(projection_dir)
                unit_state.update({'projection_dir': projection_dir, 'state': 'PROJECTING'})
                atomic_json(unit_state_path, unit_state)
                update(phase='PROJECTING')
                projection = project_xml.project(xml_path, projection_dir, manifest['site'], table,
                                                 progress=progress, min_free_bytes=1024 * 1024 * 1024)
                projection_path = os.path.join(projection_dir, 'projection.json')
                require(projection['xml']['sha256'] == expected_input['sha256'] and
                        projection['xml']['bytes'] == expected_input['bytes'],
                        'Extracted XML SHA/size differs from transfer receipt')
            unit_state['state'] = 'PROJECTION_READY'
            atomic_json(unit_state_path, unit_state)
            orphan_wait_started = time.time()
            while lock_is_held(unit_dir, 'writer.lock'):
                update(phase='WAITING_EXISTING_WRITER')
                require(time.time() - orphan_wait_started < 60,
                        'A prior writer is still active. Its output is protected; retry after it finishes.')
                time.sleep(2)
            require_free_space(run_dir, manifest['min_free_before_spark'])
            update(phase='SPARK_WRITING_AND_VERIFYING')
            receipt_path = os.path.join(unit_dir, 'writer_receipt.json')
            attempt_log = os.path.join(unit_dir, 'spark_' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
                                       + '_' + uuid.uuid4().hex[:6] + '.log')
            local_scratch = os.path.join(unit_dir, 'spark_local_' + uuid.uuid4().hex[:8])
            os.mkdir(local_scratch)
            command = ['spark-submit', '--master', 'local[1]', '--driver-memory', '1g',
                       '--conf', 'spark.default.parallelism=1',
                       '--conf', 'spark.hadoop.dfs.replication=1',
                       '--conf', 'spark.local.dir=' + local_scratch,
                       os.path.join(code_dir, 'spark_write.py'),
                       '--projection', projection_path,
                       '--expected', os.path.join(code_dir, 'EXPECTED72.reference.json'),
                       '--expected-sha256', EXPECTED_SHA,
                       '--hdfs-run-root', manifest['hdfs_run_root'],
                       '--receipt', receipt_path, '--code-sha256', manifest['code_sha256']]
            env = os.environ.copy()
            env.update({'PYSPARK_PYTHON': PYTHON, 'PYSPARK_DRIVER_PYTHON': PYTHON,
                        'PYTHONUNBUFFERED': '1', 'SPARK_LOCAL_IP': '127.0.0.1'})
            with open(attempt_log, 'ab', 0) as stream, open(os.devnull, 'rb') as null:
                child = subprocess.Popen(command, stdin=null, stdout=stream, stderr=stream,
                                         close_fds=True, preexec_fn=os.setsid, env=env)
                spark_started = time.time()
                last_update = 0
                try:
                    while child.poll() is None:
                        elapsed = time.time() - spark_started
                        require_free_space(run_dir, manifest['min_free_during_spark'])
                        if elapsed > manifest['spark_limit_seconds']:
                            raise RuntimeError('Pilot Spark limit reached; inspect ' + attempt_log)
                        if time.time() - last_update >= 15:
                            update(spark_log=attempt_log, spark_seconds=round(elapsed, 1),
                                   spark_log_bytes=os.path.getsize(attempt_log))
                            last_update = time.time()
                        time.sleep(1)
                    require(child.returncode == 0, 'Spark exit %d; inspect %s' % (child.returncode, attempt_log))
                finally:
                    terminate_owned(child)
            receipt = load_json(receipt_path)
            require(receipt.get('result') == 'PASS', 'Writer did not publish a PASS receipt')
            require(receipt.get('site') == manifest['site'] and receipt.get('table') == table,
                    'Writer receipt belongs to another unit')
            unit_state.update({'state': 'COMPLETE', 'writer_receipt': receipt_path,
                               'last_attempt_seconds': round(time.time() - unit_started, 3),
                               'finished_at': utc()})
            atomic_json(unit_state_path, unit_state)
            outputs.append(receipt)
            update(completed_units=len(outputs), phase='UNIT_COMPLETE')
        summary = {'result': 'PASS', 'scope': 'ONE_SELECTED_SITE_THREE_UNITS',
                   'producer_version': PRODUCER, 'kit_revision': KIT_REVISION, 'site': manifest['site'],
                   'run_id': manifest['run_id'], 'code_sha256': manifest['code_sha256'],
                   'hdfs_run_root': manifest['hdfs_run_root'], 'outputs': outputs,
                   'this_attempt_seconds': round(time.time() - started, 3),
                   'finished_at': utc(),
                   'limits': ['No full-24 throughput claim',
                              'Reference comparison covers recorded aggregates, not old Parquet row equality',
                              'Publication is isolated per-unit artifacts, not /project replacement']}
        atomic_json(os.path.join(run_dir, 'PILOT_RESULT.json'), summary)
        update(state='COMPLETE', phase='COMPLETE', completed_units=3, error=None)
        print('R1_PILOT_RESULT=PASS')
        print('R1_PILOT_RESULT_FILE=' + os.path.join(run_dir, 'PILOT_RESULT.json'))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        update(state='STOPPED_REVIEW_REQUIRED', phase=state.get('phase', 'UNKNOWN'), error=str(error))
        traceback.print_exc()
        print('R1_PILOT_RESULT=STOPPED_REVIEW_REQUIRED')
        return 1
    finally:
        fcntl.flock(held_lock.fileno(), fcntl.LOCK_UN)
        held_lock.close()


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command')
    starter = sub.add_parser('start')
    starter.add_argument('--run-dir', required=True)
    starter.add_argument('--site', required=True)
    starter.add_argument('--input-dir', required=True)
    for name in ('work', 'status'):
        item = sub.add_parser(name)
        item.add_argument('--run-dir', required=True)
    args = parser.parse_args()
    if args.command == 'start':
        start(args)
        return 0
    if args.command == 'status':
        report_status(os.path.abspath(os.path.expanduser(args.run_dir)))
        return 0
    if args.command == 'work':
        return work(args.run_dir)
    parser.error('Choose start or status')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('R1_LAUNCH_ERROR=' + str(error))
        traceback.print_exc()
        sys.exit(1)
