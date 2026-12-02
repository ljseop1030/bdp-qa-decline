from __future__ import print_function

"""Read saved run receipts and print compact evidence; never read HDFS data."""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time

try:
    integer_types = (int, long)
    string_types = (basestring,)
except NameError:
    integer_types = (int,)
    string_types = (str,)

EXPECTED_SHA = '7cbe5024c23bf313223c3b580b8c8137d8a4b7311e0b810cad9d1e7b5a5b98ec'
TABLES = set(('posts', 'users', 'votes'))
PHYSICAL = {
    'posts': [['id', 'INT64'], ['post_type_id', 'INT32'], ['creation_date', 'INT64'],
              ['parent_id', 'INT64'], ['month', 'INT32']],
    'users': [['id', 'INT64'], ['creation_date', 'INT64'], ['month', 'INT32']],
    'votes': [['id', 'INT64'], ['vote_type_id', 'INT32'], ['creation_date', 'INT64'], ['month', 'INT32']]
}
SHA = re.compile(r'\A[0-9a-f]{64}\Z')
MAX_JSON_BYTES = 8 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha_value(value, label):
    require(isinstance(value, string_types) and SHA.match(value), label + ' is not a SHA-256')
    return value


def count(value, label, positive=False):
    require(isinstance(value, integer_types) and not isinstance(value, bool) and
            value >= (1 if positive else 0), label + ' is not a valid count')
    return value


def seconds(value, label):
    require(isinstance(value, integer_types + (float,)) and not isinstance(value, bool),
            label + ' is not numeric')
    value = float(value)
    require(value >= 0 and not math.isnan(value) and not math.isinf(value), label + ' is invalid')
    return value


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON key: ' + key)
        result[key] = value
    return result


def read_json(path):
    require(os.path.isfile(path), 'Missing metadata file: ' + path)
    require(os.path.getsize(path) <= MAX_JSON_BYTES, 'Metadata file exceeds size bound: ' + path)
    with open(path, 'rb') as stream:
        data = stream.read(MAX_JSON_BYTES + 1)
    require(len(data) <= MAX_JSON_BYTES, 'Metadata grew beyond size bound: ' + path)
    value = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object)
    require(isinstance(value, dict), 'Expected JSON object: ' + path)
    return value, hashlib.sha256(data).hexdigest()


def inside(root, path, label):
    resolved = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    require(resolved.startswith(os.path.realpath(root) + os.sep), label + ' escapes its run directory')
    return resolved


def fresh_resources(run_dir):
    disk = os.statvfs(run_dir)
    memory = {}
    try:
        with open('/proc/meminfo', 'r') as stream:
            for line in stream:
                name, value = line.split(':', 1)
                if name in ('SwapTotal', 'SwapFree'):
                    memory[name] = int(value.split()[0])
    except (IOError, OSError):
        pass
    swap_used = None
    if 'SwapTotal' in memory and 'SwapFree' in memory:
        swap_used = memory['SwapTotal'] - memory['SwapFree']
    return {'observed_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'run_filesystem_free_bytes': disk.f_bavail * disk.f_frsize,
            'run_filesystem_total_bytes': disk.f_blocks * disk.f_frsize,
            'swap_total_kib': memory.get('SwapTotal'), 'swap_free_kib': memory.get('SwapFree'),
            'swap_used_kib': swap_used,
            'scope': 'CURRENT_MACHINE_RUN_DIRECTORY_FILESYSTEM_AND_SWAP_NOT_HDFS_REPORT'}


def grouped_post_types(value):
    result = {'1': 0, '2': 0, 'other': 0}
    for key, number in value.items():
        result[key if key in ('1', '2') else 'other'] += count(number, 'PostType count')
    return result


def check_quality(actual, expected, label):
    for key in ('sum_id', 'null_parent_id', 'post_type_counts', 'observed_month_counts'):
        if key in expected:
            require(key in actual, label + ' lacks ' + key)
            left, right = actual[key], expected[key]
            if key == 'post_type_counts':
                left, right = grouped_post_types(left), grouped_post_types(right)
            require(left == right, label + ' differs for ' + key)


def check_unit(run_dir, manifest, table, output, expected, expected_sha):
    site, code_sha = manifest['site'], manifest['code_sha256']
    unit_dir = inside(run_dir, os.path.join(run_dir, 'units', table), 'Unit directory')
    unit, _ = read_json(os.path.join(unit_dir, 'unit.json'))
    require(unit.get('state') == 'COMPLETE', table + ' unit is not COMPLETE')
    receipt_path = inside(unit_dir, unit['writer_receipt'], 'Writer receipt')
    require(receipt_path == os.path.realpath(os.path.join(unit_dir, 'writer_receipt.json')),
            table + ' writer receipt path is unexpected')
    receipt, _ = read_json(receipt_path)
    require(receipt == output, table + ' result output differs from its saved writer receipt')
    require(receipt.get('format') == 'r1-clean-writer-receipt-v1' and receipt.get('result') == 'PASS',
            table + ' lacks a PASS writer receipt')
    require(receipt.get('site') == site and receipt.get('table') == table, 'Writer site/table mismatch')
    rows = count(receipt['rows'], table + ' rows', positive=True)
    require(rows == expected['rows'] and count(receipt['unique_ids'], 'Unique IDs') ==
            expected['unique_ids'] == rows, table + ' count/unique-ID reference mismatch')
    years = sorted(expected['years'])
    year_keys = set(str(year) for year in years)
    require(receipt['years'] == years and receipt['year_rows'] == expected['year_rows'] and
            set(receipt['year_rows']) == year_keys, table + ' year/count reference mismatch')
    require(sum(count(value, 'Annual row count', positive=True)
                for value in receipt['year_rows'].values()) == rows, 'Annual counts do not sum to rows')
    final_root = manifest['hdfs_run_root'] + '/units/' + site + '.' + table
    require(receipt.get('hdfs_unit_root') == final_root, table + ' HDFS unit root mismatch')
    provenance = receipt['provenance']
    require(provenance.get('format') == 'r1-clean-unit-provenance-v1' and
            provenance.get('producer_version') == 'r1-xml-clean-v1', 'Unexpected provenance format/producer')
    require(provenance.get('writer_revision') == 'r1-clean-writer-v2-partition-stats',
            'Writer revision does not identify the corrected statistics writer')
    require(provenance.get('site') == site and provenance.get('table') == table and
            provenance.get('rows') == rows and provenance.get('unique_ids') == rows,
            table + ' provenance unit/count mismatch')
    require(provenance.get('code_sha256') == code_sha and
            provenance.get('expected_manifest_sha256') == expected_sha,
            table + ' provenance code/reference identity mismatch')
    sha_value(provenance['writer_source_sha256'], 'Writer source identity')
    require(provenance.get('hdfs_unit_root') == final_root and
            isinstance(provenance.get('hdfs_filesystem_uri'), string_types) and
            provenance['hdfs_filesystem_uri'].startswith('hdfs://'), 'Provenance HDFS identity mismatch')
    require(provenance.get('compatibility_status_parser_version') == 'v0.4-rc1' and
            provenance.get('logical_equivalence') == 'exact_TSV_to_Parquet_rows',
            'Missing compatibility or exact-row evidence')
    require(provenance.get('master') == 'local[1]' and
            provenance.get('spark_version', '').startswith('1.3.'), 'Unexpected recorded Spark runtime')
    projection_dir = inside(unit_dir, unit['projection_dir'], 'Projection directory')
    projection, projection_sha = read_json(os.path.join(projection_dir, 'projection.json'))
    require(provenance.get('projection_receipt_sha256') == projection_sha,
            table + ' projection receipt SHA-256 mismatch')
    require(projection.get('format') == 'r1-xml-projection-v1' and
            projection.get('producer_version') == 'r1-xml-clean-v1' and
            projection.get('site') == site and projection.get('table') == table and
            projection.get('rows') == rows, 'Projection identity/count mismatch')
    require(set(projection['years']) == year_keys and set(provenance['years']) == year_keys,
            'Projection/provenance year set mismatch')
    xml = projection['xml']
    source = manifest['input_manifest']['tables'][table]
    xml_sha = sha_value(xml['sha256'], 'Source XML identity')
    xml_bytes = count(xml['bytes'], 'XML bytes', positive=True)
    require(xml_sha == source['sha256'] == provenance.get('source_xml_sha256') and
            xml_bytes == source['bytes'] == provenance.get('source_xml_bytes'),
            table + ' source XML identity mismatch')
    for key in ('min_creation_epoch_utc', 'max_creation_epoch_utc'):
        require(projection[key] == expected['quality'][key], 'Projection/reference epoch mismatch')
    check_quality(provenance['measured_quality'], expected['quality'], table + ' measured quality')
    check_quality(projection['quality'], expected['quality'], table + ' projection quality')
    parquet_bytes, tsv_bytes = 0, 0
    for year in sorted(year_keys):
        part, tsv = provenance['years'][year], projection['years'][year]
        expected_rows = expected['year_rows'][year]
        require(part.get('rows') == tsv.get('rows') == part.get('footer_rows') == expected_rows,
                table + '/' + year + ' stored row/footer evidence mismatch')
        require(part.get('physical_schema') == PHYSICAL[table] and part.get('codecs') == ['SNAPPY'] and
                part.get('replication') == 1 and part.get('exact_tsv_row_comparison') == 'PASS',
                table + '/' + year + ' lacks verified schema/codec/replication/exact-row evidence')
        require(bool(part.get('hdfs_block_checksum')) and bool(part.get('hdfs_block_checksum_algorithm')),
                'Missing saved HDFS block checksum evidence')
        for key in ('min_creation_epoch_utc', 'max_creation_epoch_utc'):
            require(part[key] == tsv[key], 'Annual projection/Parquet epoch evidence mismatch')
        sha_value(tsv['sha256'], 'TSV identity')
        parquet_bytes += count(part['bytes'], 'Parquet bytes', positive=True)
        tsv_bytes += count(tsv['bytes'], 'TSV bytes', positive=True)
    reverified = receipt.get('reverified_existing_commit')
    require(isinstance(reverified, bool), 'Missing writer re-verification timing label')
    return {'table': table, 'rows': rows, 'years': len(years), 'parquet_files': len(years),
            'parquet_bytes_recorded': parquet_bytes, 'xml_bytes_recorded': xml_bytes,
            'tsv_bytes_recorded': tsv_bytes,
            'projection_saved_seconds': seconds(projection['elapsed_seconds'], 'Projection duration'),
            'writer_last_invocation_seconds': seconds(receipt['duration_seconds'], 'Writer duration'),
            'unit_last_attempt_seconds': seconds(unit['last_attempt_seconds'], 'Unit attempt duration'),
            'writer_measurement': 'REVERIFICATION_INVOCATION' if reverified else 'WRITE_INVOCATION',
            'reverified_existing_commit': reverified,
            'writer_source_sha256': provenance['writer_source_sha256'],
            'hdfs_filesystem_uri': provenance['hdfs_filesystem_uri']}


def summarize(run_dir, require_code_sha=None, min_free_gib=None,
              expected_path=None, expected_sha=EXPECTED_SHA):
    run_dir = os.path.realpath(os.path.expanduser(run_dir))
    manifest, _ = read_json(os.path.join(run_dir, 'run.json'))
    state, state_sha = read_json(os.path.join(run_dir, 'state.json'))
    require(manifest.get('format') == 'r1-clean-run-v1', 'Unexpected run manifest format')
    site, run_id = manifest['site'], manifest['run_id']
    code_sha = sha_value(manifest['code_sha256'], 'Run code identity')
    require(state.get('site') == site, 'State/manifest site mismatch')
    require(isinstance(run_id, string_types) and re.match(r'\A[A-Za-z0-9_-]+\Z', run_id) and
            manifest.get('hdfs_run_root') == '/user/training/r1_clean_' + run_id,
            'Run ID/HDFS root mismatch')
    require(isinstance(manifest.get('tables'), list) and len(manifest['tables']) == 3 and
            set(manifest['tables']) == TABLES, 'Run must identify three unique tables')
    if require_code_sha is not None:
        require(code_sha == sha_value(require_code_sha, 'Required code identity'),
                'Run code SHA differs from the required validated pilot')
    resources = fresh_resources(run_dir)
    required_free_bytes = None
    if min_free_gib is not None:
        required_free_bytes = seconds(min_free_gib, 'Minimum free GiB') * 1024 ** 3
    report = {'run_dir': run_dir, 'site': site, 'run_id': run_id, 'code_sha256': code_sha,
              'hdfs_run_root': manifest['hdfs_run_root'], 'state': state.get('state'),
              'phase': state.get('phase'), 'completed_units': state.get('completed_units'),
              'updated_at': state.get('updated_at'), 'error': state.get('error'),
              'resources_now': resources, 'record_check': 'NOT_COMPLETE',
              'min_free_gib': min_free_gib,
              'free_space_gate': None if required_free_bytes is None else
                  resources['run_filesystem_free_bytes'] >= required_free_bytes}
    if state.get('state') != 'COMPLETE':
        report['last_status_timing'] = {
            'spark_seconds': state.get('spark_seconds'),
            'projection_elapsed_seconds': state.get('progress', {}).get('elapsed_seconds'),
            'projection_rows': state.get('progress', {}).get('rows')}
        return report
    require(state.get('completed_units') == 3 and state.get('error') is None,
            'COMPLETE state does not record three error-free units')
    if expected_path is None:
        expected_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'EXPECTED72.reference.json')
    reference, reference_sha = read_json(expected_path)
    require(reference_sha == sha_value(expected_sha, 'Expected reference identity'),
            'Pinned EXPECTED72 SHA-256 mismatch')
    result, _ = read_json(os.path.join(run_dir, 'PILOT_RESULT.json'))
    require(result.get('result') == 'PASS', 'Missing PASS pilot result')
    for key in ('site', 'run_id', 'code_sha256', 'hdfs_run_root', 'producer_version', 'kit_revision'):
        require(result.get(key) == manifest.get(key), 'Result/manifest identity mismatch: ' + key)
    input_manifest = manifest['input_manifest']
    require(input_manifest.get('format') == 'r1-host-xml-input-v1' and
            input_manifest.get('site') == site and input_manifest.get('dump_date') == reference['dump_date'] and
            set(input_manifest.get('tables', {})) == TABLES, 'Saved input manifest identity mismatch')
    sha_value(manifest['input_manifest_sha256'], 'Saved input-manifest identity')
    outputs = result['outputs']
    require(isinstance(outputs, list) and len(outputs) == 3 and
            set(output.get('table') for output in outputs) == TABLES,
            'Result must contain exactly three unique table receipts')
    units = []
    for table in manifest['tables']:
        baseline = [item for item in reference['units'] if item['site'] == site and item['table'] == table]
        require(len(baseline) == 1, 'Reference lacks a unique site/table unit')
        output = [item for item in outputs if item['table'] == table][0]
        units.append(check_unit(run_dir, manifest, table, output, baseline[0], reference_sha))
    require(len(set(unit['hdfs_filesystem_uri'] for unit in units)) == 1,
            'Units name different HDFS filesystems')
    require(len(set(unit['writer_source_sha256'] for unit in units)) == 1,
            'Units name different writer source identities')
    totals = dict((key, sum(unit[key] for unit in units)) for key in
                  ('rows', 'parquet_files', 'parquet_bytes_recorded', 'xml_bytes_recorded', 'tsv_bytes_recorded'))
    for key in ('projection_saved_seconds', 'writer_last_invocation_seconds', 'unit_last_attempt_seconds'):
        totals[key + '_sum'] = round(sum(unit[key] for unit in units), 3)
    totals['supervisor_last_attempt_seconds'] = seconds(result['this_attempt_seconds'], 'Supervisor attempt')
    totals['reverified_writer_invocations'] = sum(int(unit['reverified_existing_commit']) for unit in units)
    _, end_state_sha = read_json(os.path.join(run_dir, 'state.json'))
    require(end_state_sha == state_sha, 'Run state changed during evidence read; retry')
    report.update({'record_check': 'PASS', 'expected_sha256': reference_sha,
                   'units': units, 'totals': totals, 'finished_at': result.get('finished_at')})
    return report


def emit(key, value):
    if isinstance(value, string_types):
        value = value.replace('\n', '\\n')
    else:
        value = json.dumps(value, sort_keys=True, separators=(',', ':'))
    print('R1_EVIDENCE_' + key + '=' + value)


def print_report(report):
    emit('SCOPE', 'SAVED_RECEIPT_CONSISTENCY_ONLY_NO_CURRENT_HDFS_OR_XML_TSV_CONTENT_READ')
    for key in ('run_dir', 'state', 'record_check', 'site', 'run_id', 'code_sha256', 'hdfs_run_root',
                'expected_sha256', 'phase', 'completed_units', 'updated_at', 'finished_at'):
        if key in report:
            emit(key.upper(), report[key])
    if report.get('error'):
        emit('ERROR', str(report['error'])[:2000])
    if 'last_status_timing' in report:
        emit('LAST_STATUS_TIMING', report['last_status_timing'])
    for unit in report.get('units', []):
        emit('UNIT_' + unit['table'].upper(), dict((key, value) for key, value in unit.items()
             if key not in ('writer_source_sha256', 'hdfs_filesystem_uri', 'table')))
    if 'totals' in report:
        emit('TOTALS', report['totals'])
        emit('TIMING_SCOPE', 'SAVED_PROJECTION_AND_LAST_INVOCATIONS; PRIOR_FAILED_ATTEMPT_TIME_NOT_RECONSTRUCTED')
    emit('RESOURCES_NOW', report['resources_now'])
    if report['free_space_gate'] is not None:
        emit('MIN_FREE_GIB', report['min_free_gib'])
        emit('FREE_SPACE_GATE', 'PASS' if report['free_space_gate'] else 'FAIL')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True)
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--require-code-sha')
    parser.add_argument('--min-free-gib', type=float)
    args = parser.parse_args(argv)
    try:
        report = summarize(args.run_dir, args.require_code_sha, args.min_free_gib)
        print_report(report)
        if report['free_space_gate'] is False:
            return 4
        if args.require_complete and report['record_check'] != 'PASS':
            emit('REQUIRED_COMPLETION', 'FAIL')
            return 3
        return 0
    except (Exception, KeyboardInterrupt) as error:
        emit('RECORD_CHECK', 'FAIL')
        emit('ERROR', str(error)[:2000])
        return 2


if __name__ == '__main__':
    sys.exit(main())
