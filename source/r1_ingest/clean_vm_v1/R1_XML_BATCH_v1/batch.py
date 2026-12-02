from __future__ import print_function

"""Guest-only queue around the unchanged, actual-VM-verified scale engine.

Host XML inputs are published separately. All parsing, loading, checks and
data export run inside the course VM. No packages or services are installed.
"""

import argparse
import errno
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import traceback
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'engine'))
import runner as engine
import summarize_run as evidence

REVISION = 'R1_XML_BATCH_v1'
ENGINE_SHA = '0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97'
CRAFTS_SHA = 'b6c5899597fb510bda5a9e25e24b87b1c88bfec755e72042c49bc486ac076dba'
PYTHON = '/usr/local/bin/python2.7'
GIB = 1024 ** 3
INPUT_WAIT_SECONDS = 8 * 3600
ORPHAN_WAIT_SECONDS = engine.SPARK_LIMIT_SECONDS + 300
EXPORT_LIMIT_SECONDS = 7200
CODE_FILES = (('batch.py', 'export_r2.py', 'test_batch.py', 'test_export_r2.py',
               'PREPARE_REMAINING.ps1', 'EXPECTED72.reference.json',
               'source_manifest.original.json', 'selected_sites.json') +
              tuple('engine/' + name for name in engine.KIT_FILES) +
              ('engine/test_runner.py',))

require = engine.require
utc = engine.utc
atomic_json = engine.atomic_json


def read_json(path):
    return evidence.read_json(path)[0]


def fingerprint(directory):
    value = hashlib.sha256()
    for name in CODE_FILES:
        path = os.path.join(directory, name)
        require(os.path.isfile(path) and not os.path.islink(path),
                'Missing regular release file: ' + name)
        value.update(name.encode('ascii') + b'\x00')
        with open(path, 'rb') as stream:
            value.update(stream.read())
    return value.hexdigest()


def reference(directory=HERE):
    engine_dir = os.path.join(directory, 'engine')
    require(engine.code_identity(engine_dir) == ENGINE_SHA,
            'VM-proven engine bytes changed; refusing a mixed run')
    source = engine.pinned_inputs(engine_dir)
    for name, wanted in (('EXPECTED72.reference.json', engine.EXPECTED_SHA),
                         ('source_manifest.original.json', engine.SOURCE_SHA),
                         ('selected_sites.json', engine.SELECTION_SHA)):
        require(engine.digest(os.path.join(directory, name)) == wanted,
                'Top-level reference changed: ' + name)
    selected = read_json(os.path.join(directory, 'selected_sites.json'))['sites']
    expected = read_json(os.path.join(directory, 'EXPECTED72.reference.json'))
    require(len(selected) == 24 and set(selected) == set(source['sources']),
            'Pinned scope must contain exactly the same 24 sites')
    keys = [(item['site'], item['table']) for item in expected['units']]
    require(len(keys) == 72 and len(set(keys)) == 72 and
            set(keys) == set((site, table) for site in selected for table in engine.TABLES),
            'Expected reference must cover exactly 72 unique units')
    return selected, source['sources'], expected


def plan(mode, run_dir, home, directory=HERE):
    selected, sources, expected = reference(directory)
    require(mode in ('remaining22', 'all24'), 'Unknown batch mode')
    prior = []
    if mode == 'remaining22':
        prior = [
            {'site': 'crafts.stackexchange.com',
             'run_dir': os.path.join(home, 'r1_clean_runs', 'crafts_pilot_v2'),
             'code_sha256': CRAFTS_SHA, 'origin': 'previous_verified_run'},
            {'site': 'unix.stackexchange.com',
             'run_dir': os.path.join(home, 'r1_clean_runs', 'unix_scale_v1'),
             'code_sha256': ENGINE_SHA, 'origin': 'previous_verified_run'}]
    previous = set(item['site'] for item in prior)
    ordered = sorted((site for site in selected if site not in previous),
                     key=lambda site: (-sources[site]['bytes'], site))
    queued = [{'site': site, 'run_dir': os.path.join(run_dir, 'sites', site),
               'code_sha256': ENGINE_SHA, 'origin': 'this_batch'} for site in ordered]
    return prior, queued, expected


def verified_site(item):
    report = evidence.summarize(item['run_dir'], require_code_sha=item['code_sha256'])
    require(report.get('site') == item['site'] and report.get('record_check') == 'PASS' and
            report.get('state') == 'COMPLETE' and report.get('completed_units') == 3,
            'Site lacks three consistent COMPLETE receipts: ' + item['site'])
    # Crafts used an earlier frozen supervisor file list. Its known receipt
    # identity is checked above; do not incorrectly hash it using scale's list.
    if item['code_sha256'] == ENGINE_SHA:
        require(engine.code_identity(os.path.join(item['run_dir'], 'code')) == ENGINE_SHA,
                'Frozen site engine files changed: ' + item['site'])
    return report


def lock_file(path):
    stream = open(path, 'a+')
    try:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return stream
    except IOError as error:
        stream.close()
        if error.errno in (errno.EACCES, errno.EAGAIN):
            return None
        raise


def unlock(stream):
    if stream is not None:
        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()


def host_status(path):
    if not os.path.isfile(path):
        return None
    value = read_json(path)
    require(value.get('batch_revision') == REVISION, 'Host status belongs to another batch revision')
    return value


def missing_input_failure(host, site):
    if host is None:
        return None
    if host.get('state') == 'STOPPED_REVIEW_REQUIRED':
        return 'Windows XML preparation stopped: ' + str(host.get('error'))[:1500]
    if host.get('state') == 'COMPLETE':
        return 'Windows reports COMPLETE but this XML input is missing: ' + site
    return None


def input_ready(input_root, site):
    path = os.path.join(input_root, site)
    if not os.path.isfile(os.path.join(path, 'INPUT_MANIFEST.json')):
        return False
    engine.input_contract(path, site, os.path.join(HERE, 'engine'))
    return True


def wait_input(manifest, item, update):
    started = time.time()
    while not input_ready(manifest['input_root'], item['site']):
        host = host_status(manifest['host_state'])
        error = missing_input_failure(host, item['site'])
        require(error is None, error)
        elapsed = time.time() - started
        require(elapsed <= INPUT_WAIT_SECONDS,
                'Waited 8 hours for XML; check Windows preparation, then resume the batch')
        update(phase='WAITING_HOST_XML', site=item['site'], input_wait_seconds=round(elapsed, 1),
               host_phase=host.get('phase') if host else 'NO_HOST_STATUS_YET',
               host_site=host.get('site') if host else None)
        time.sleep(5)


def writer_locks(run_dir):
    result = []
    for table in engine.TABLES:
        unit = os.path.join(run_dir, 'units', table)
        if os.path.isdir(unit) and engine.lock_is_held(unit, 'writer.lock'):
            result.append(table)
    return result


def site_disposition(run_dir):
    if not os.path.isdir(run_dir):
        return 'NEW', None
    manifest = read_json(os.path.join(run_dir, 'run.json'))
    require(manifest.get('code_sha256') == ENGINE_SHA,
            'Existing site run has another engine identity')
    require(engine.code_identity(os.path.join(run_dir, 'code')) == ENGINE_SHA,
            'Existing site run code was modified')
    state = read_json(os.path.join(run_dir, 'state.json'))
    if engine.lock_is_held(run_dir):
        return 'LIVE_WORKER', state
    if writer_locks(run_dir):
        return 'LIVE_ORPHAN_WRITER', state
    if state.get('state') == 'COMPLETE':
        return 'COMPLETE', state
    return 'RESUMABLE', state


def run_owned(command, log_path, run_dir, update, phase, limit):
    env = os.environ.copy()
    env.update({'PYSPARK_PYTHON': PYTHON, 'PYSPARK_DRIVER_PYTHON': PYTHON,
                'PYTHONUNBUFFERED': '1', 'SPARK_LOCAL_IP': '127.0.0.1'})
    with open(log_path, 'ab', 0) as log, open(os.devnull, 'rb') as null:
        child = subprocess.Popen(command, stdin=null, stdout=log, stderr=log, env=env,
                                 close_fds=True, preexec_fn=os.setsid)
        started, last = time.time(), 0
        try:
            while child.poll() is None:
                elapsed = time.time() - started
                engine.require_free_space(run_dir, GIB)
                require(elapsed < limit, phase + ' reached its time limit; inspect ' + log_path)
                if time.time() - last >= 15:
                    update(phase=phase, command_seconds=round(elapsed, 1), command_log=log_path)
                    last = time.time()
                time.sleep(1)
            require(child.returncode == 0, phase + ' exit %s; inspect %s' % (child.returncode, log_path))
        finally:
            engine.terminate_owned(child)


def monitor_site(item, update):
    absent_since = None
    while True:
        run_dir = item['run_dir']
        state = read_json(os.path.join(run_dir, 'state.json'))
        alive = engine.lock_is_held(run_dir)
        update(phase='PROCESSING_SITE', site=item['site'], active_run_dir=run_dir,
               active_table=state.get('table'), active_phase=state.get('phase'),
               active_completed_units=state.get('completed_units', 0),
               active_spark_seconds=state.get('spark_seconds'),
               active_spark_log=state.get('spark_log'),
               active_xml_progress=state.get('progress'), active_worker_alive=alive)
        if not alive:
            if state.get('state') == 'COMPLETE':
                return verified_site(item)
            if state.get('state') == 'STOPPED_REVIEW_REQUIRED':
                raise RuntimeError('Site stopped: %s; %s; inspect %s' %
                                   (item['site'], state.get('error'),
                                    state.get('spark_log', os.path.join(run_dir, 'supervisor.log'))))
            if absent_since is None:
                absent_since = time.time()
            require(time.time() - absent_since < 15,
                    'Site worker disappeared before completion; resume the same batch after reviewing ' + run_dir)
        else:
            absent_since = None
        time.sleep(2)


def process_site(manifest, item, update):
    update(site=item['site'], active_run_dir=item['run_dir'], active_table=None,
           active_phase=None, active_spark_log=None, active_xml_progress=None,
           active_completed_units=0, active_spark_seconds=None, active_worker_alive=False,
           host_site=None, host_phase=None, input_wait_seconds=None,
           command_log=None, orphan_writer_tables=[])
    disposition, state = site_disposition(item['run_dir'])
    if disposition == 'COMPLETE':
        update(phase='REUSING_COMPLETE_SITE', site=item['site'])
        return verified_site(item)
    if disposition == 'LIVE_WORKER':
        update(phase='ADOPTING_LIVE_SITE_WORKER', site=item['site'], active_run_dir=item['run_dir'])
        return monitor_site(item, update)
    started = time.time()
    while disposition == 'LIVE_ORPHAN_WRITER':
        update(phase='WAITING_PRIOR_WRITER', site=item['site'],
               active_run_dir=item['run_dir'], orphan_writer_tables=writer_locks(item['run_dir']))
        require(time.time() - started <= ORPHAN_WAIT_SECONDS,
                'Prior writer is still active after the bounded wait; inspect it before resuming')
        time.sleep(5)
        disposition, state = site_disposition(item['run_dir'])
        if disposition == 'LIVE_WORKER':
            return monitor_site(item, update)
        if disposition == 'COMPLETE':
            return verified_site(item)
    wait_input(manifest, item, update)
    engine.require_free_space(manifest['run_dir'], 2 * GIB)
    log = os.path.join(manifest['run_dir'], 'logs', item['site'] + '_launch.log')
    command = [PYTHON, os.path.join(HERE, 'engine', 'runner.py'), 'start',
               '--run-dir', item['run_dir'], '--site', item['site'],
               '--input-dir', os.path.join(manifest['input_root'], item['site'])]
    update(site=item['site'], active_run_dir=item['run_dir'], active_completed_units=0,
           active_spark_log=None, active_xml_progress=None)
    run_owned(command, log, manifest['run_dir'], update, 'STARTING_SITE_WORKER', 600)
    return monitor_site(item, update)


def coverage(manifest, reports):
    planned = manifest['prior_sites'] + manifest['queued_sites']
    require(len(planned) == 24 and len(reports) == 24 and
            set(reports) == set(item['site'] for item in planned),
            'Cannot publish full coverage without all 24 sites')
    totals = dict((key, sum(report['totals'][key] for report in reports.values())) for key in
                  ('rows', 'parquet_files', 'parquet_bytes_recorded', 'xml_bytes_recorded', 'tsv_bytes_recorded'))
    expected = reference()[2]
    require(totals['rows'] == sum(unit['rows'] for unit in expected['units']) and
            totals['parquet_files'] == sum(len(unit['years']) for unit in expected['units']),
            'Full-24 count/part totals differ from the pinned reference')
    sites = []
    for item in planned:
        report = reports[item['site']]
        require(report.get('record_check') == 'PASS' and report.get('completed_units') == 3,
                'Unverified site in coverage: ' + item['site'])
        entry = dict(item)
        entry.update({'run_id': report['run_id'], 'hdfs_run_root': report['hdfs_run_root'],
                      'totals': report['totals'], 'finished_at': report['finished_at']})
        sites.append(entry)
    return {'format': 'r1-clean-batch-coverage-v1', 'state': 'COMPLETE',
            'scope': 'SAVED_RECEIPT_CONSISTENCY_24_SITES_72_UNITS',
            'batch_id': manifest['batch_id'], 'batch_revision': REVISION,
            'batch_code_sha256': manifest['batch_code_sha256'],
            'expected_manifest_sha256': engine.EXPECTED_SHA,
            'selected_sites_sha256': engine.SELECTION_SHA, 'dump_date': '2024-04-02',
            'created_at': manifest['created_at'], 'sites': sites,
            'expected_units': 72, 'expected_rows': totals['rows'],
            'expected_parts': totals['parquet_files'], 'totals': totals,
            'timing_scope': 'Per-site saved projection and last invocations; prior failed time not reconstructed',
            'current_hdfs_content_check': 'DEFERRED_TO_EXPORT_RECEIPT'}


def status(run_dir):
    state = read_json(os.path.join(run_dir, 'BATCH_STATE.json'))
    alive = engine.lock_is_held(run_dir, 'batch_worker.lock')
    print('R1_BATCH_RUN=' + run_dir)
    print('R1_BATCH_PROCESS_ALIVE=' + ('YES' if alive else 'NO'))
    for key in ('state', 'phase', 'site', 'active_table', 'active_phase', 'active_worker_alive',
                'completed_site_count', 'new_completed_site_count', 'completed_units',
                'active_completed_units', 'updated_at', 'attempt_elapsed_seconds',
                'guest_free_bytes', 'host_site', 'host_phase', 'input_wait_seconds',
                'error', 'delivery_directory', 'delivery_archive', 'delivery_archive_sha256'):
        if key in state:
            value = state[key]
            print('R1_BATCH_%s=%s' % (key.upper(), str(value).replace('\n', '\\n')))
    print('R1_BATCH_LOG=' + os.path.join(run_dir, 'batch.log'))
    manifest = read_json(os.path.join(run_dir, 'BATCH_RUN.json'))
    script = 'START_REMAINING.sh' if manifest['mode'] == 'remaining22' else 'START_FULL24.sh'
    print('R1_BATCH_RESUME_COMMAND=bash /mnt/hgfs/R1_Work/R1_XML_BATCH_v1/' + script)
    print('R1_BATCH_STATUS_SCOPE=SAVED_STATE_AND_CURRENT_PROCESS_LOCKS')
    if state.get('state') == 'STOPPED_REVIEW_REQUIRED':
        paths = [state.get('active_spark_log'), state.get('command_log'), os.path.join(run_dir, 'batch.log')]
        for path in paths:
            if path and os.path.isfile(path) and os.path.realpath(path).startswith(os.path.realpath(run_dir) + os.sep):
                print('R1_BATCH_FAILURE_LOG=' + path)
                with open(path, 'rb') as stream:
                    stream.seek(max(0, os.path.getsize(path) - 16384))
                    print(b''.join(stream.readlines()[-35:]).decode('utf-8', 'replace'))
                break
    if not alive and state.get('state') in ('RUNNING', 'READY'):
        print('R1_BATCH_HINT=Worker not currently locked; if startup has finished, resume with the command above')
    return state


def start(args):
    engine.enforce_guest()
    home = os.path.realpath(os.path.expanduser('~'))
    run_dir = os.path.abspath(os.path.expanduser(args.run_dir))
    parent = os.path.join(home, 'r1_clean_runs')
    require(os.path.dirname(run_dir) == parent and not os.path.islink(run_dir),
            'Batch run must be a direct normal directory under ~/r1_clean_runs')
    if not os.path.isdir(parent):
        os.makedirs(parent, 0o700)
    starter = lock_file(os.path.join(parent, '.' + os.path.basename(run_dir) + '.start.lock'))
    if starter is None:
        print('R1_BATCH_START_ALREADY_IN_PROGRESS=YES')
        return 0
    try:
        current_sha = fingerprint(HERE)
        prior, queued, expected = plan(args.mode, run_dir, home)
        input_root = os.path.abspath(args.input_root)
        host_path = os.path.abspath(args.host_state)
        require(os.path.isdir(input_root), 'Windows XML share is not visible: ' + input_root)
        if os.path.isdir(run_dir):
            manifest = read_json(os.path.join(run_dir, 'BATCH_RUN.json'))
            require(manifest.get('format') == 'r1-clean-batch-run-v1' and
                    manifest.get('batch_revision') == REVISION and manifest.get('mode') == args.mode and
                    manifest.get('run_dir') == run_dir and manifest.get('input_root') == input_root and
                    manifest.get('host_state') == host_path and manifest.get('batch_code_sha256') == current_sha and
                    manifest.get('prior_sites') == prior and manifest.get('queued_sites') == queued,
                    'Existing batch identity differs; do not edit it or mix source versions')
            require(fingerprint(os.path.join(run_dir, 'code')) == current_sha,
                    'Frozen batch code changed')
            if engine.lock_is_held(run_dir, 'batch_worker.lock'):
                status(run_dir)
                return 0
            if read_json(os.path.join(run_dir, 'BATCH_STATE.json')).get('state') == 'COMPLETE':
                print('R1_BATCH_ALREADY_COMPLETE=YES (saved result; no new benchmark)')
                status(run_dir)
                return 0
        else:
            engine.require_free_space(parent, 4 * GIB)
            for item in prior:
                verified_site(item)
            staging = run_dir + '.starting_' + uuid.uuid4().hex[:10]
            os.mkdir(staging, 0o700)
            os.mkdir(os.path.join(staging, 'code'))
            for name in CODE_FILES:
                target = os.path.join(staging, 'code', name)
                if not os.path.isdir(os.path.dirname(target)):
                    os.makedirs(os.path.dirname(target))
                shutil.copyfile(os.path.join(HERE, name), target)
            for name in ('logs', 'sites'):
                os.mkdir(os.path.join(staging, name))
            manifest = {'format': 'r1-clean-batch-run-v1', 'batch_revision': REVISION,
                        'batch_id': time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_' + uuid.uuid4().hex[:10],
                        'mode': args.mode, 'created_at': utc(), 'run_dir': run_dir,
                        'input_root': input_root, 'host_state': host_path,
                        'batch_code_sha256': current_sha, 'engine_code_sha256': ENGINE_SHA,
                        'prior_sites': prior, 'queued_sites': queued,
                        'policy': {'input_wait_seconds': INPUT_WAIT_SECONDS,
                                   'orphan_wait_seconds': ORPHAN_WAIT_SECONDS,
                                   'export_limit_seconds': EXPORT_LIMIT_SECONDS,
                                   'initial_free_bytes': 4 * GIB, 'minimum_free_bytes': GIB}}
            atomic_json(os.path.join(staging, 'BATCH_RUN.json'), manifest)
            atomic_json(os.path.join(staging, 'BATCH_STATE.json'),
                        {'state': 'READY', 'phase': 'READY', 'updated_at': utc(),
                         'completed_site_count': len(prior), 'new_completed_site_count': 0,
                         'completed_units': len(prior) * 3, 'error': None})
            os.rename(staging, run_dir)
        test_receipt = os.path.join(run_dir, 'BATCH_SELF_TEST_PASS.json')
        if not os.path.isfile(test_receipt):
            for test in ('test_batch.py', 'test_export_r2.py'):
                log_path = os.path.join(run_dir, 'logs', test[:-3] + '.log')
                with open(log_path, 'wb') as log:
                    code = subprocess.call([PYTHON, os.path.join(run_dir, 'code', test)],
                                           stdout=log, stderr=subprocess.STDOUT)
                require(code == 0, 'Guest batch self-test failed; inspect ' + log_path)
            atomic_json(test_receipt, {'result': 'PASS', 'batch_code_sha256': current_sha,
                                      'python': sys.version, 'finished_at': utc()})
        print('R1_BATCH_GUEST_SELF_TESTS=PASS')
        with open(os.path.join(run_dir, 'batch.log'), 'ab', 0) as log, open(os.devnull, 'rb') as null:
            child = subprocess.Popen([PYTHON, os.path.join(run_dir, 'code', 'batch.py'),
                                      'work', '--run-dir', run_dir],
                                     stdin=null, stdout=log, stderr=log, close_fds=True,
                                     preexec_fn=os.setsid)
        print('R1_BATCH_START_REQUEST_PID=%d' % child.pid)
        time.sleep(1)
        status(run_dir)
        return 0
    finally:
        unlock(starter)


def work(run_dir):
    engine.enforce_guest()
    held = lock_file(os.path.join(run_dir, 'batch_worker.lock'))
    if held is None:
        print('R1_BATCH_ALREADY_RUNNING=YES')
        return 0
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, engine.stop_signal)
    signal.signal(signal.SIGINT, engine.stop_signal)
    started = time.time()
    state = {'state': 'RUNNING', 'phase': 'PRECHECK', 'error': None,
             'pid': os.getpid(), 'completed_site_count': 0,
             'new_completed_site_count': 0, 'completed_units': 0}

    def update(**values):
        state.update(values)
        state['updated_at'] = utc()
        state['attempt_elapsed_seconds'] = round(time.time() - started, 1)
        info = os.statvfs(run_dir)
        state['guest_free_bytes'] = info.f_bavail * info.f_frsize
        atomic_json(os.path.join(run_dir, 'BATCH_STATE.json'), state)
        print(json.dumps(state, sort_keys=True))
        sys.stdout.flush()

    try:
        manifest = read_json(os.path.join(run_dir, 'BATCH_RUN.json'))
        require(manifest['run_dir'] == os.path.abspath(run_dir) and
                fingerprint(HERE) == manifest['batch_code_sha256'], 'Frozen batch identity changed')
        expected_prior, expected_queue, unused = plan(manifest['mode'], run_dir, os.path.expanduser('~'))
        require(manifest['prior_sites'] == expected_prior and manifest['queued_sites'] == expected_queue,
                'Frozen queue changed')
        reports = {}
        update()
        for item in manifest['prior_sites']:
            reports[item['site']] = verified_site(item)
            update(phase='PRIOR_RUN_RECEIPTS_VERIFIED', site=item['site'],
                   completed_site_count=len(reports), completed_units=3 * len(reports))
        new_count = 0
        for item in manifest['queued_sites']:
            engine.require_free_space(run_dir, GIB)
            reports[item['site']] = process_site(manifest, item, update)
            new_count += 1
            update(phase='SITE_COMPLETE', site=item['site'], active_completed_units=0,
                   active_worker_alive=False, completed_site_count=len(reports),
                   new_completed_site_count=new_count, completed_units=3 * len(reports))
        record = coverage(manifest, reports)
        coverage_path = os.path.join(run_dir, 'COVERAGE72.json')
        if os.path.isfile(coverage_path):
            require(read_json(coverage_path) == record, 'Existing coverage record changed')
        else:
            atomic_json(coverage_path, record)
        update(phase='INGESTION_72_COMPLETE', completed_units=72, active_completed_units=0,
               active_spark_log=None, active_run_dir=None, active_table=None, active_phase=None)
        destination = os.path.join(run_dir, 'delivery')
        scratch = os.path.join(run_dir, 'export_spark_local_' + uuid.uuid4().hex[:10])
        os.mkdir(scratch)
        export_log = os.path.join(run_dir, 'logs', 'export_' + uuid.uuid4().hex[:10] + '.log')
        command = ['spark-submit', '--master', 'local[1]', '--driver-memory', '1g',
                   '--conf', 'spark.local.dir=' + scratch, '--conf', 'spark.hadoop.dfs.replication=1',
                   os.path.join(HERE, 'export_r2.py'), '--coverage', coverage_path,
                   '--output-dir', destination]
        run_owned(command, export_log, run_dir, update, 'EXPORTING_AND_CHECKING_R2_DATA', EXPORT_LIMIT_SECONDS)
        export_receipt = read_json(os.path.join(destination, 'EXPORT_RECEIPT.json'))
        require(export_receipt.get('result') == 'PASS', 'Exporter did not publish a PASS receipt')
        archive = destination + '.tar.gz'
        require(os.path.isfile(archive), 'Exporter did not publish its data archive')
        result = {'result': 'PASS', 'batch_id': manifest['batch_id'], 'batch_revision': REVISION,
                  'scope': '24_SITES_72_UNITS_AND_CURRENT_HDFS_DATA_EXPORT',
                  'coverage': coverage_path, 'totals': record['totals'],
                  'delivery_directory': destination, 'delivery_archive': archive,
                  'delivery_archive_bytes': os.path.getsize(archive),
                  'delivery_archive_sha256': engine.digest(archive),
                  'this_batch_attempt_seconds': round(time.time() - started, 3),
                  'timing_note': 'Includes waiting, site work and export on this invocation; reused prior runs excluded',
                  'finished_at': utc(), 'export_receipt': export_receipt}
        atomic_json(os.path.join(run_dir, 'BATCH_RESULT.json'), result)
        update(state='COMPLETE', phase='COMPLETE', error=None,
               delivery_directory=destination, delivery_archive=archive,
               delivery_archive_sha256=result['delivery_archive_sha256'])
        print('R1_BATCH_RESULT=PASS')
        return 0
    except (Exception, KeyboardInterrupt) as error:
        update(state='STOPPED_REVIEW_REQUIRED', error=str(error))
        traceback.print_exc()
        print('R1_BATCH_RESULT=STOPPED_REVIEW_REQUIRED')
        return 1
    finally:
        unlock(held)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')
    starter = sub.add_parser('start')
    starter.add_argument('--run-dir', required=True)
    starter.add_argument('--mode', choices=('remaining22', 'all24'), default='remaining22')
    starter.add_argument('--input-root', default='/mnt/hgfs/R1_Work/xml')
    starter.add_argument('--host-state', default='/mnt/hgfs/R1_Work/R1_XML_BATCH_v1/HOST_BATCH_STATE.json')
    for name in ('work', 'status'):
        sub.add_parser(name).add_argument('--run-dir', required=True)
    args = parser.parse_args(argv)
    if args.command == 'start':
        return start(args)
    if args.command == 'work':
        return work(os.path.abspath(os.path.expanduser(args.run_dir)))
    if args.command == 'status':
        status(os.path.abspath(os.path.expanduser(args.run_dir)))
        return 0
    parser.error('Choose start, work or status')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('R1_BATCH_LAUNCH_ERROR=' + str(error))
        traceback.print_exc()
        sys.exit(1)
