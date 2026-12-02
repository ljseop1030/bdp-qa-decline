from __future__ import print_function

"""Guest-only selected-24 data export, using stock Spark/Hadoop to read HDFS.

No HDFS source is changed. Current HDFS footer/block checksums and metadata
are compared with the completed writer receipts before local publication.
The writer's previous full TSV/Parquet comparison is not repeated here.
"""

import argparse
import errno
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import time
import traceback
import uuid

ENGINE_SHA = '0db0ab68cb6784393e4831a984ce3a2c79b41fa0308a7ceb78a630311beadb97'
CRAFTS_SHA = 'b6c5899597fb510bda5a9e25e24b87b1c88bfec755e72042c49bc486ac076dba'
EXPECTED_SHA = '7cbe5024c23bf313223c3b580b8c8137d8a4b7311e0b810cad9d1e7b5a5b98ec'
SELECTED_SHA = '01b2deda003de7b4e4fa61f46349c73a1335b770cd1f47aac4a731f081297f24'
TABLES = ('posts', 'users', 'votes')
GIB = 1024 ** 3
SCOPE = ('CURRENT_HDFS_LAYOUT_METADATA_FOOTER_BLOCK_CHECKSUM_AND_LOCAL_FILE_SHA256;'
         'PRIOR_EXACT_TSV_TO_PARQUET_ROW_VERIFICATION_FROM_SAVED_WRITER_RECEIPTS;'
         'NO_NEW_XML_OR_TSV_CONTENT_READ')
FOOTER_KEYS = ('bytes', 'codecs', 'replication', 'footer_rows', 'physical_schema',
               'hdfs_block_checksum', 'hdfs_block_checksum_algorithm')
STATUS_KEYS = set(('site', 'table', 'rows', 'parser_version', 'dump_date', 'finished_at', 'years'))
SHA_RE = re.compile(r'\A[0-9a-f]{64}\Z')
try:
    string_types = (basestring,)
except NameError:
    string_types = (str,)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def utc():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def emit(phase, **values):
    values.update({'phase': phase, 'at_utc': utc()})
    print('R1_EXPORT ' + json.dumps(values, sort_keys=True))
    sys.stdout.flush()


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'Duplicate JSON key: ' + key)
        value[key] = item
    return value


def read_json(path):
    require(os.path.isfile(path) and not os.path.islink(path), 'Missing regular metadata: ' + path)
    require(os.path.getsize(path) <= 8 * 1024 * 1024, 'Metadata is too large: ' + path)
    with open(path, 'rb') as stream:
        payload = stream.read(8 * 1024 * 1024 + 1)
    require(len(payload) <= 8 * 1024 * 1024, 'Metadata grew while reading: ' + path)
    value = json.loads(payload.decode('utf-8-sig'), object_pairs_hook=unique_object)
    require(isinstance(value, dict), 'Expected metadata object: ' + path)
    return value, hashlib.sha256(payload).hexdigest()


def file_identity(path):
    require(os.path.isfile(path) and not os.path.islink(path), 'Missing regular file: ' + path)
    before = os.stat(path)
    sha = hashlib.sha256()
    count = 0
    with open(path, 'rb') as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            sha.update(block)
            count += len(block)
    after = os.stat(path)
    require((before.st_ino, before.st_size, before.st_mtime) ==
            (after.st_ino, after.st_size, after.st_mtime) and count == after.st_size,
            'File changed while hashing: ' + path)
    return {'bytes': count, 'sha256': sha.hexdigest()}


def mkdir_new(path):
    require(not os.path.lexists(path), 'Refusing existing destination: ' + path)
    os.mkdir(path, 0o700)


def parent_dirs(path):
    parent = os.path.dirname(path)
    if not os.path.isdir(parent):
        os.makedirs(parent, 0o700)


def write_json_new(path, value):
    require(not os.path.lexists(path), 'Refusing existing metadata: ' + path)
    parent_dirs(path)
    with open(path, 'wb') as stream:
        stream.write((json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8'))
        stream.flush()
        os.fsync(stream.fileno())


def fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def require_free(path, needed=GIB):
    disk = os.statvfs(path)
    free = disk.f_bavail * disk.f_frsize
    require(free >= needed, 'Export disk guard: free_bytes=%d required_bytes=%d' % (free, needed))
    return free


def relative_path(value):
    require(isinstance(value, string_types) and value and not value.startswith('/') and
            '\\' not in value and '\n' not in value and '\r' not in value and
            all(part not in ('', '.', '..') for part in value.split('/')),
            'Unsafe package relative path: ' + repr(value))
    return value


def validate_coverage(coverage, expected, selected):
    require(coverage.get('format') == 'r1-clean-batch-coverage-v1' and
            coverage.get('state') == 'COMPLETE', 'Coverage does not identify a complete clean batch')
    entries = coverage.get('sites')
    require(isinstance(entries, list) and len(entries) == 24, 'Coverage must identify exactly 24 sites')
    required_sites = set(selected['sites'])
    require(len(required_sites) == 24 and set(expected['sites']) == required_sites,
            'Pinned site references disagree')
    names = [entry.get('site') for entry in entries]
    require(len(set(names)) == len(names) and set(names) == required_sites,
            'Coverage has missing, duplicate, or unselected sites')
    for entry in entries:
        site = entry['site']
        require(re.match(r'\A[a-z0-9-]+(?:\.[a-z0-9-]+)+\Z', site), 'Unsafe site name')
        path = entry.get('run_dir', '')
        require(isinstance(path, string_types) and os.path.isabs(path) and
                os.path.realpath(path).startswith('/home/training/r1_clean_runs/'),
                'Coverage run is outside the clean guest run directory')
        allowed_shas = (ENGINE_SHA, CRAFTS_SHA) if site == 'crafts.stackexchange.com' else (ENGINE_SHA,)
        require(entry.get('code_sha256') in allowed_shas, 'Unexpected producer code for ' + site)
    totals = {'sites': 24, 'units': len(expected['units']),
              'rows': sum(unit['rows'] for unit in expected['units']),
              'parts': sum(len(unit['years']) for unit in expected['units'])}
    require(totals == {'sites': 24, 'units': 72, 'rows': 24897500, 'parts': 959},
            'Pinned complete-scope totals differ')
    for name in ('rows', 'units', 'parts'):
        require(coverage.get('expected_' + name) == totals[name],
                'Coverage target differs from pinned reference: ' + name)
    return totals


def wanted_status(receipt, dump_date):
    value = {'site': receipt['site'], 'table': receipt['table'], 'rows': receipt['rows'],
             'parser_version': 'v0.4-rc1', 'dump_date': dump_date,
             'finished_at': receipt['provenance']['finished_at_utc'], 'years': receipt['years']}
    time.strptime(value['finished_at'], '%Y-%m-%dT%H:%M:%SZ')
    return value


def verify_current_metadata(hdfs, receipt, dump_date):
    root = receipt['hdfs_unit_root']
    provenance = hdfs.read_json(root + '/PROVENANCE.json')
    require(provenance == receipt['provenance'], 'Current HDFS provenance differs: ' + root)
    status_path = root + '/parquet/_status/' + receipt['site'] + '.' + receipt['table'] + '.json'
    status = hdfs.read_json(status_path)
    require(set(status) == STATUS_KEYS and status == wanted_status(receipt, dump_date),
            'Current HDFS seven-field status differs: ' + root)
    return status


def verify_footer(details, saved, label):
    require(set(details) == set(FOOTER_KEYS), 'Unexpected current footer fields: ' + label)
    for key in FOOTER_KEYS:
        require(details[key] == saved[key], 'Current HDFS ' + key + ' differs: ' + label)


def copy_hdfs_file(hdfs, source, target, expected_bytes=None):
    require(not os.path.lexists(target), 'Refusing existing exported file: ' + target)
    parent_dirs(target)
    require_free(os.path.dirname(target), GIB + (expected_bytes or 1024 * 1024))
    # Hadoop 2.6 four-argument overload: do not delete HDFS source; no local .crc file.
    hdfs.fs.copyToLocalFile(False, hdfs.Path(source), hdfs.Path(target), True)
    identity = file_identity(target)
    if expected_bytes is not None:
        require(identity['bytes'] == expected_bytes, 'Exported file size differs: ' + source)
    return identity


def verify_parquet_magic(path):
    require(os.path.getsize(path) >= 12, 'Truncated exported Parquet: ' + path)
    with open(path, 'rb') as stream:
        first = stream.read(4)
        stream.seek(-4, os.SEEK_END)
        last = stream.read(4)
    require(first == b'PAR1' and last == b'PAR1', 'Invalid exported Parquet envelope: ' + path)


def check_part(hdfs, receipt, year, target=None):
    site, table = receipt['site'], receipt['table']
    source_dir = receipt['hdfs_unit_root'] + '/parquet/' + table + '/site=' + site + '/year=' + year
    name = 'part-' + year + '.parquet'
    entries = hdfs.exact_names(source_dir, [name], ['_SUCCESS'])
    require(all(info.isFile() for info in entries.values()), 'Unexpected annual HDFS subdirectory')
    source = source_dir + '/' + name
    saved = receipt['provenance']['years'][year]
    details = hdfs.footer(source, table, saved['rows'])
    verify_footer(details, saved, source)
    identity = None
    if target is not None:
        identity = copy_hdfs_file(hdfs, source, target, saved['bytes'])
        verify_parquet_magic(target)
        # Catch changed content/length during the download, using the saved commit identity.
        after = hdfs.footer(source, table, saved['rows'])
        verify_footer(after, saved, source)
    return identity


def copy_local_new(source, target):
    require(not os.path.lexists(target), 'Refusing existing evidence file: ' + target)
    parent_dirs(target)
    before = file_identity(source)
    shutil.copyfile(source, target)
    require(file_identity(target) == before and file_identity(source) == before,
            'Local evidence changed during export: ' + source)


def tree_files(root):
    result = []
    for directory, dirs, files in os.walk(root):
        for name in dirs:
            require(not os.path.islink(os.path.join(directory, name)), 'Package directory is a symlink')
        for name in files:
            path = os.path.join(directory, name)
            require(not os.path.islink(path) and os.path.isfile(path), 'Package has a nonregular file')
            relative = os.path.relpath(path, root).replace(os.sep, '/')
            result.append(relative_path(relative))
    return sorted(result)


def create_checksums(root):
    entries = []
    for relative in tree_files(root):
        require(relative != 'SHA256SUMS.txt', 'Checksum manifest already exists')
        entries.append((relative, file_identity(os.path.join(root, relative))['sha256']))
    with open(os.path.join(root, 'SHA256SUMS.txt'), 'wb') as stream:
        for relative, sha in entries:
            stream.write((sha + '  ' + relative + '\n').encode('utf-8'))
        stream.flush()
        os.fsync(stream.fileno())
    return dict(entries)


def verify_data_layout(root, runs):
    required = set()
    for run in runs:
        for receipt in run['result']['outputs']:
            site, table = receipt['site'], receipt['table']
            status_relative = '_status/' + site + '.' + table + '.json'
            required.add(status_relative)
            status, _ = read_json(os.path.join(root, 'parquet', status_relative))
            require(status == wanted_status(receipt, '2024-04-02') and set(status) == STATUS_KEYS,
                    'Exported R2 status differs from its writer receipt')
            for year in receipt['years']:
                year = str(year)
                required.add(table + '/site=' + site + '/year=' + year + '/part-' + year + '.parquet')
    require(len(required) == 1031 and set(tree_files(os.path.join(root, 'parquet'))) == required,
            'R2 data layout must contain exactly 959 parts and 72 statuses')


def verify_checksums(root):
    path = os.path.join(root, 'SHA256SUMS.txt')
    require(os.path.isfile(path) and not os.path.islink(path), 'Missing checksum manifest')
    expected = {}
    with open(path, 'rb') as stream:
        for raw in stream:
            line = raw.decode('utf-8').rstrip('\n')
            require(len(line) > 66 and line[64:66] == '  ' and SHA_RE.match(line[:64]),
                    'Malformed SHA256SUMS entry')
            relative = relative_path(line[66:])
            require(relative not in expected and relative != 'SHA256SUMS.txt',
                    'Duplicate or self-referential checksum entry')
            expected[relative] = line[:64]
    require(set(tree_files(root)) == set(expected) | set(['SHA256SUMS.txt']),
            'Export contains missing or unlisted files')
    for relative, sha in expected.items():
        require(file_identity(os.path.join(root, relative))['sha256'] == sha,
                'Export SHA-256 mismatch: ' + relative)
    return expected


def verify_archive(path, root, checksums):
    expected = dict(checksums)
    expected['SHA256SUMS.txt'] = file_identity(os.path.join(root, 'SHA256SUMS.txt'))['sha256']
    prefix = os.path.basename(root) + '/'
    observed = set()
    with tarfile.open(path, 'r:gz') as archive:
        for member in archive:
            require(member.isfile() and member.name.startswith(prefix), 'Unexpected tar member')
            relative = relative_path(member.name[len(prefix):])
            require(relative in expected and relative not in observed, 'Extra/duplicate tar member')
            stream = archive.extractfile(member)
            sha = hashlib.sha256()
            try:
                while True:
                    block = stream.read(1024 * 1024)
                    if not block:
                        break
                    sha.update(block)
            finally:
                stream.close()
            require(sha.hexdigest() == expected[relative], 'Tar member SHA-256 mismatch: ' + relative)
            observed.add(relative)
    require(observed == set(expected), 'Archive is missing package files')


def make_archive(root, checksums):
    path = root + '.tar.gz'
    if os.path.lexists(path):
        require(os.path.isfile(path) and not os.path.islink(path), 'Archive is not a regular file')
        verify_archive(path, root, checksums)
        return path, file_identity(path)
    temporary = path + '.partial_' + uuid.uuid4().hex[:12]
    members = tree_files(root)
    needed = sum(os.path.getsize(os.path.join(root, name)) for name in members)
    require_free(os.path.dirname(root), GIB + needed + 16 * 1024 * 1024)
    with tarfile.open(temporary, 'w:gz', compresslevel=1) as archive:
        for name in members:
            require_free(os.path.dirname(root))
            archive.add(os.path.join(root, name), arcname=os.path.basename(root) + '/' + name,
                        recursive=False)
    verify_archive(temporary, root, checksums)
    with open(temporary, 'rb') as stream:
        os.fsync(stream.fileno())
    require(not os.path.lexists(path), 'Archive destination appeared during creation')
    os.rename(temporary, path)
    fsync_directory(os.path.dirname(root))
    return path, file_identity(path)


def gather_runs(coverage, reader, expected_path):
    result = []
    filesystems = set()
    for entry in sorted(coverage['sites'], key=lambda item: item['site']):
        run_dir = os.path.realpath(entry['run_dir'])
        summary = reader.summarize(run_dir, require_code_sha=entry['code_sha256'],
                                   expected_path=expected_path)
        require(summary['record_check'] == 'PASS' and summary['state'] == 'COMPLETE' and
                summary['site'] == entry['site'], 'Saved run proof is incomplete: ' + entry['site'])
        manifest, manifest_sha = read_json(os.path.join(run_dir, 'run.json'))
        stored, stored_sha = read_json(os.path.join(run_dir, 'PILOT_RESULT.json'))
        unused_state, state_sha = read_json(os.path.join(run_dir, 'state.json'))
        for receipt in stored['outputs']:
            filesystems.add(receipt['provenance']['hdfs_filesystem_uri'])
        result.append({'entry': entry, 'run_dir': run_dir, 'manifest': manifest,
                       'result': stored, 'summary': summary,
                       'metadata_shas': {'run.json': manifest_sha, 'PILOT_RESULT.json': stored_sha,
                                         'state.json': state_sha}})
    require(len(filesystems) == 1, 'Saved runs name different HDFS filesystems')
    return result, list(filesystems)[0]


def perform(args):
    require(sys.version_info[:2] == (2, 7) and os.path.isfile('/etc/centos-release') and os.getuid() != 0,
            'Run inside the course VM as training using the stock Python 2.7')
    engine_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'engine')
    sys.path.insert(0, engine_dir)
    import runner
    import summarize_run as reader
    import spark_write as writer
    require(runner.code_identity(engine_dir) == ENGINE_SHA, 'Exporter engine differs from the validated scale engine')
    coverage_path = writer.require_guest_path(os.path.abspath(args.coverage))
    coverage, coverage_sha = read_json(coverage_path)
    expected_path = os.path.join(engine_dir, 'EXPECTED72.reference.json')
    expected, expected_sha = read_json(expected_path)
    selected_path = os.path.join(engine_dir, 'selected_sites.json')
    selected, selected_sha = read_json(selected_path)
    require(expected_sha == EXPECTED_SHA and selected_sha == SELECTED_SHA, 'Pinned export scope differs')
    totals = validate_coverage(coverage, expected, selected)
    output = writer.require_guest_path(os.path.abspath(args.output_dir))
    require(output.startswith('/home/training/r1_clean_runs/') and
            os.path.isdir(os.path.dirname(output)) and not os.path.islink(args.output_dir),
            'Export destination must be inside the existing guest clean-run directory')
    lock_path = output + '.lock'
    with open(lock_path, 'a+') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except IOError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN):
                raise RuntimeError('An exporter already holds this delivery lock')
            raise
        runs, filesystem = gather_runs(coverage, reader, expected_path)
        required_bytes = sum(run['summary']['totals']['parquet_bytes_recorded'] for run in runs)
        require_free(os.path.dirname(output), max(2 * GIB, 2 * required_bytes + GIB))
        reused = os.path.isdir(output)
        if reused:
            receipt, _ = read_json(os.path.join(output, 'EXPORT_RECEIPT.json'))
            require(receipt.get('result') == 'PASS' and receipt.get('coverage_sha256') == coverage_sha and
                    receipt.get('totals') == totals and receipt.get('scope') == SCOPE,
                    'Existing export belongs to another coverage or is incomplete')
            checksums = verify_checksums(output)
            verify_data_layout(output, runs)
            stage = None
        else:
            require(not os.path.lexists(output), 'Existing export target is not a directory')
            stage = output + '.staging_' + uuid.uuid4().hex[:12]
            mkdir_new(stage)
            emit('STAGING_CREATED', directory=stage)
        from pyspark import SparkConf, SparkContext
        conf = SparkConf().setAppName('R1Selected24CurrentHdfsExport').set('spark.ui.enabled', 'false')
        sc = SparkContext(conf=conf)
        units_done, parts_done, copied_bytes = 0, 0, 0
        started = time.time()
        try:
            require(sc.version.startswith('1.3.') and sc.master == 'local[1]',
                    'Exporter needs course Spark 1.3 with local[1]')
            hdfs = writer.Hdfs(sc)
            require(str(hdfs.fs.getUri()) == filesystem, 'Current HDFS URI differs from saved runs')
            for run in runs:
                site = run['entry']['site']
                for receipt in sorted(run['result']['outputs'], key=lambda item: item['table']):
                    table = receipt['table']
                    require_free(os.path.dirname(output))
                    writer.check_layout(hdfs, receipt['hdfs_unit_root'], site, table,
                                        [str(year) for year in receipt['years']])
                    status = verify_current_metadata(hdfs, receipt, expected['dump_date'])
                    for year in receipt['years']:
                        year = str(year)
                        relative = 'parquet/' + table + '/site=' + site + '/year=' + year + '/part-' + year + '.parquet'
                        identity = check_part(hdfs, receipt, year,
                                              None if reused else os.path.join(stage, relative))
                        parts_done += 1
                        if identity:
                            copied_bytes += identity['bytes']
                    if not reused:
                        stem = site + '.' + table
                        for suffix, source, value in (
                                ('parquet/_status/' + stem + '.json',
                                 receipt['hdfs_unit_root'] + '/parquet/_status/' + stem + '.json', status),
                                ('evidence/provenance/' + stem + '.json',
                                 receipt['hdfs_unit_root'] + '/PROVENANCE.json', receipt['provenance'])):
                            target = os.path.join(stage, suffix)
                            copy_hdfs_file(hdfs, source, target)
                            actual, _ = read_json(target)
                            require(actual == value, 'Copied current HDFS metadata differs: ' + suffix)
                        unit_dir = os.path.join(run['run_dir'], 'units', table)
                        unit_state, _ = read_json(os.path.join(unit_dir, 'unit.json'))
                        copy_local_new(os.path.join(unit_dir, 'writer_receipt.json'),
                                       os.path.join(stage, 'evidence/receipts/' + stem + '.writer.json'))
                        copied_receipt, _ = read_json(os.path.join(stage, 'evidence/receipts/' + stem + '.writer.json'))
                        require(copied_receipt == receipt, 'Saved writer receipt changed during export')
                        copy_local_new(os.path.join(unit_state['projection_dir'], 'projection.json'),
                                       os.path.join(stage, 'evidence/receipts/' + stem + '.projection.json'))
                        require(read_json(os.path.join(stage, 'evidence/receipts/' + stem + '.projection.json'))[1]
                                == receipt['provenance']['projection_receipt_sha256'],
                                'Saved projection receipt changed during export')
                    verify_current_metadata(hdfs, receipt, expected['dump_date'])
                    units_done += 1
                    emit('UNIT_VERIFIED', site=site, table=table, units=units_done,
                         parts=parts_done, bytes_copied=copied_bytes, reused_export=reused)
                if not reused:
                    for name in ('run.json', 'state.json', 'PILOT_RESULT.json'):
                        copy_local_new(os.path.join(run['run_dir'], name),
                                       os.path.join(stage, 'evidence/runs/' + site + '/' + name))
                        require(read_json(os.path.join(stage, 'evidence/runs/' + site + '/' + name))[1]
                                == run['metadata_shas'][name], 'Saved run metadata changed during export')
            require(units_done == totals['units'] and parts_done == totals['parts'],
                    'Current HDFS export did not cover all expected units/parts')
            # Catch changes to the coverage and saved records while the HDFS traversal ran.
            require(read_json(coverage_path)[1] == coverage_sha, 'Coverage changed during export')
            final_runs, unused_filesystem = gather_runs(coverage, reader, expected_path)
            require([(run['entry']['site'], run['metadata_shas']) for run in final_runs] ==
                    [(run['entry']['site'], run['metadata_shas']) for run in runs],
                    'Saved run metadata changed during current HDFS verification')
        finally:
            sc.stop()
        if not reused:
            verify_data_layout(stage, runs)
            copy_local_new(coverage_path, os.path.join(stage, 'COVERAGE.json'))
            copy_local_new(selected_path, os.path.join(stage, 'selected_sites.json'))
            copy_local_new(expected_path, os.path.join(stage, 'EXPECTED72.reference.json'))
            receipt = {'format': 'r1-clean-selected24-export-v1', 'result': 'PASS', 'scope': SCOPE,
                       'created_at_utc': utc(), 'coverage_sha256': coverage_sha,
                       'expected_sha256': EXPECTED_SHA, 'selected_sites_sha256': SELECTED_SHA,
                       'engine_sha256': ENGINE_SHA, 'hdfs_filesystem_uri': filesystem,
                       'totals': totals, 'parquet_bytes': copied_bytes,
                       'current_hdfs_validation_seconds': round(time.time() - started, 3),
                       'compatibility_status_parser_version': 'v0.4-rc1',
                       'source_data_changed': False, 'r2_registration': 'NOT_RUN',
                       'checksum_scope': 'SHA256SUMS.txt lists every package file except itself'}
            write_json_new(os.path.join(stage, 'EXPORT_RECEIPT.json'), receipt)
            checksums = create_checksums(stage)
            verify_checksums(stage)
            fsync_directory(stage)
            require(not os.path.lexists(output), 'Export destination appeared before publication')
            os.rename(stage, output)
            fsync_directory(os.path.dirname(output))
            emit('DIRECTORY_PUBLISHED', directory=output)
        archive, archive_identity = make_archive(output, checksums)
        emit('PASS', output_dir=output, archive=archive, archive_sha256=archive_identity['sha256'],
             archive_bytes=archive_identity['bytes'], totals=totals, reused_export=reused,
             scope=SCOPE, current_hdfs_checked_at_utc=utc())
        print('R1_EXPORT_RESULT=PASS')
        print('R1_EXPORT_DIRECTORY=' + output)
        print('R1_EXPORT_ARCHIVE=' + archive)
        print('R1_EXPORT_ARCHIVE_SHA256=' + archive_identity['sha256'])
        print('R1_EXPORT_ARCHIVE_BYTES=%d' % archive_identity['bytes'])
        return {'directory': output, 'archive': archive, 'archive_sha256': archive_identity['sha256']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--coverage', required=True)
    parser.add_argument('--output-dir', required=True)
    args = parser.parse_args()
    try:
        perform(args)
        return 0
    except Exception as error:
        emit('FAIL', error=str(error), incomplete_export='preserved for diagnosis')
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
