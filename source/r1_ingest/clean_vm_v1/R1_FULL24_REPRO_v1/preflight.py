from __future__ import print_function

"""Check release/environment without launching a data queue or changing old runs.

Uses Python standard library only. Guest mode writes a new diagnostic directory;
the inherited unit tests create isolated temporary fixtures. --source-only is a
preparation-workspace check and can never produce a VM preflight PASS label.
"""

import argparse
import hashlib
import json
import os
import pwd
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = '/mnt/hgfs/R1_Work/R1_XML_BATCH_v1'
EXPECTED_BATCH = '7d1571cd572fb61abad6ac9a8c27de38bbe871e6bcc71e1bcc28d10793345ca0'
EXPECTED_ENGINE = '0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(path):
    value = hashlib.sha256()
    with open(path, 'rb') as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            value.update(block)
    return value.hexdigest()


def read_json(path):
    with open(path, 'rb') as stream:
        return json.loads(stream.read().decode('utf-8'))


def on_path(name):
    for directory in os.environ.get('PATH', '').split(os.pathsep):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def command(args, output_dir, name, allowed=(0,)):
    path = os.path.join(output_dir, name + '.log')
    environment = dict(os.environ)
    environment['PYTHONDONTWRITEBYTECODE'] = '1'
    environment['LC_ALL'] = 'C'
    with open(path, 'wb') as stream:
        result = subprocess.call(args, stdout=stream, stderr=subprocess.STDOUT,
                                 env=environment)
    with open(path, 'rb') as stream:
        text = stream.read().decode('utf-8', 'replace')
    require(result in allowed, '%s failed with exit %s; inspect %s' % (name, result, path))
    return text


def check_file(root, entry):
    relative = entry['path']
    require(not os.path.isabs(relative) and '..' not in relative.replace('\\', '/').split('/'),
            'Unsafe pinned file path')
    path = os.path.join(root, *relative.split('/'))
    require(os.path.isfile(path) and not os.path.islink(path), 'Missing regular file: ' + path)
    require(os.path.getsize(path) == entry['bytes'] and sha256(path) == entry['sha256'],
            'Pinned file differs: ' + path)


def perform(args, output_dir, result):
    pins = read_json(os.path.join(HERE, 'PINNED_PAYLOAD.json'))
    require(pins.get('format') == 'r1-full24-payload-pins-v1', 'Unexpected payload manifest')
    require(sha256(os.path.join(HERE, 'payload', 'R1_XML_BATCH_v1.zip')) == pins['base_archive_sha256'],
            'Embedded original source ZIP differs')
    base = os.path.abspath(args.base_kit or BASE)
    for entry in pins['base_files']:
        check_file(base, entry)
    for entry in pins['hostfix_files']:
        check_file(base, entry)
        check_file(os.path.join(HERE, 'payload'), entry)
    result['pinned_files_checked'] = len(pins['base_files']) + len(pins['hostfix_files'])
    result['base_kit'] = base
    sys.path.insert(0, base)
    import batch
    require(batch.fingerprint(base) == EXPECTED_BATCH, 'Frozen batch code fingerprint differs')
    require(batch.engine.code_identity(os.path.join(base, 'engine')) == EXPECTED_ENGINE,
            'Frozen parser/writer fingerprint differs')
    prior, queued, expected = batch.plan('all24', '/home/training/r1_clean_runs/full24_fresh_v1',
                                        '/home/training', directory=base)
    require(prior == [] and len(queued) == 24 and len(expected['units']) == 72,
            'Full24 plan has prior-run dependencies or wrong scope')
    require(sum(entry['rows'] for entry in expected['units']) == 24897500,
            'Full24 expected row total differs')
    result['full24_plan'] = {'sites': len(queued), 'units': len(expected['units']),
                             'prior_run_dependencies': len(prior),
                             'expected_rows': 24897500}

    if not args.source_only:
        require(os.path.abspath(HERE) == '/mnt/hgfs/R1_Work/R1_FULL24_REPRO_v1',
                'Use the documented R1_Work shared-folder path')
        require(base == BASE, 'Guest preflight requires the documented payload path')
        require(sys.version_info[:3] == (2, 7, 8) and os.path.abspath(sys.executable) == '/usr/local/bin/python2.7',
                'Use the stock /usr/local/bin/python2.7 (2.7.8)')
        require(pwd.getpwuid(os.getuid()).pw_name == 'training', 'Run as the existing training user')
        with open('/etc/centos-release', 'r') as stream:
            result['os_release'] = stream.read().strip()
        require(result['os_release'] == 'CentOS release 6.6 (Final)', 'Course OS release differs')
        result['cpu_count'] = os.sysconf('SC_NPROCESSORS_ONLN')
        with open('/proc/meminfo', 'r') as stream:
            memory = dict((line.split(':', 1)[0], line.split(':', 1)[1].strip()) for line in stream)
        result['memory_total_kib'] = int(memory['MemTotal'].split()[0])
        require(result['memory_total_kib'] >= 5500000, 'Configure approximately 6 GiB VM memory before running')
        disk = os.statvfs(os.path.expanduser('~'))
        result['guest_home_free_bytes'] = disk.f_bavail * disk.f_frsize
        require(result['guest_home_free_bytes'] >= 4 * 1024 ** 3, 'Fresh full24 start needs at least 4 GiB free')
        require(os.path.isdir('/mnt/hgfs/R1_Work/xml'), 'Run Windows INSTALL_SOURCE.ps1 first')
        for tool in ('rpm', 'java', 'spark-submit', 'hdfs', 'timeout'):
            require(on_path(tool) is not None, 'Missing preinstalled tool: ' + tool)
        for tool in ('7z', '7za'):
            require(on_path(tool) is None, 'Unexpected guest archiver; use an original clean course image: ' + tool)
        packages = command(['rpm', '-q', 'python', 'spark-core', 'hadoop-client'], output_dir, 'course_packages')
        require('python-2.6.6-' in packages and 'spark-core-1.3.0+cdh5.4.3' in packages and
                'hadoop-client-2.6.0+cdh5.4.3' in packages, 'Course package versions differ')
        absence = command(['rpm', '-q', 'p7zip', 'p7zip-plugins'], output_dir, 'guest_archiver_absence', allowed=(1, 2))
        require('package p7zip is not installed' in absence and 'package p7zip-plugins is not installed' in absence,
                'Unexpected guest archive packages')
        java = command(['java', '-version'], output_dir, 'java_version')
        require('1.7.0_67' in java, 'Observed course Java version differs')
        hdfs = command(['timeout', '-s', 'KILL', '20', 'hdfs', 'dfsadmin', '-report'], output_dir, 'hdfs_report')
        require('Live datanodes (1)' in hdfs and 'Missing blocks: 0' in hdfs and
                'Blocks with corrupt replicas: 0' in hdfs,
                'Expected one live DataNode and no missing/corrupt blocks; inspect HDFS report')
        result['hdfs_readiness'] = 'PASS'

    # These are inherited isolated local-fixture tests, not a Spark data run.
    require(on_path('timeout') is not None, 'timeout is required for bounded self-tests')
    for name in ('test_batch.py', 'test_export_r2.py'):
        command(['timeout', '-s', 'KILL', '60', sys.executable, os.path.join(base, name)],
                output_dir, name[:-3])
    result['inherited_batch_export_tests'] = 'PASS'
    result['batch_code_sha256'] = EXPECTED_BATCH
    result['engine_code_sha256'] = EXPECTED_ENGINE
    result['result'] = 'PASS'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-only', action='store_true', help='Preparation-only; cannot establish a VM PASS')
    parser.add_argument('--base-kit', help='Used only with --source-only')
    args = parser.parse_args()
    require(args.source_only or not args.base_kit, '--base-kit is a source-only check option')
    root = None if args.source_only else os.path.expanduser('~')
    output_dir = tempfile.mkdtemp(prefix='r1_full24_preflight_', dir=root)
    result = {'format': 'r1-full24-preflight-v1', 'release': 'R1_FULL24_REPRO_v1',
              'scope': 'LOCAL_SOURCE_CHECK_ONLY' if args.source_only else 'GUEST_ENVIRONMENT_SOURCE_AND_ISOLATED_TESTS',
              'full_data_run': 'NOT_RUN', 'existing_runs_modified': False,
              'hdfs_data_modified': False, 'python': sys.version,
              'started_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              'result': 'FAIL'}
    code = 0
    try:
        perform(args, output_dir, result)
    except Exception as error:
        result['error'] = str(error)
        code = 1
    result['finished_at_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    receipt = os.path.join(output_dir, 'PREFLIGHT_RESULT.json')
    with open(receipt, 'w') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write('\n')
    print(('R1_FULL24_SOURCE_CHECK=' if args.source_only else 'R1_FULL24_PREFLIGHT=') + result['result'])
    print('R1_FULL24_DATA_RUN=NOT_RUN')
    print('R1_FULL24_PREFLIGHT_RECEIPT=' + receipt)
    if 'error' in result:
        print('R1_FULL24_PREFLIGHT_ERROR=' + result['error'])
    return code


if __name__ == '__main__':
    sys.exit(main())
