# -*- coding: utf-8 -*-
"""Compare two Q2 output folders cell by cell (Python 2.6 / 2.7 / 3, standard library only).

    python compare_q2_outputs.py <reference_dir> <new_dir>

Numbers are compared as floats (relative tolerance 1e-9), booleans case-insensitively,
empty / nan as missing. Used to show that q2_trend_model_vm.py on the VM reproduces the
11/28 final run of q2_trend_model_v2.py. Exit code 0 = no mismatch.
"""
from __future__ import print_function

import csv
import os
import sys

TABLES = ['site_trend_model', 'site_trend_summary', 'q2_group_summary', 'q2_backtest',
          'q2_backtest_detail']


def norm(v):
    v = v.strip()
    if v.lower() in ('true', 'false'):
        return v.lower()
    if v.lower() in ('', 'nan', 'none'):
        return ''
    try:
        return float(v)
    except ValueError:
        return v


def read(path):
    f = open(path, 'rU' if sys.version_info[0] < 3 else 'r')
    rows = list(csv.reader(f))
    f.close()
    return rows


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    ref, new = sys.argv[1], sys.argv[2]
    total = 0
    for name in TABLES:
        pa, pb = os.path.join(ref, name + '.csv'), os.path.join(new, name + '.csv')
        if not os.path.exists(pa) or not os.path.exists(pb):
            print('%-20s skipped (missing in %s)' % (name, ref if not os.path.exists(pa) else new))
            continue
        a, b = read(pa), read(pb)
        bad, cells, maxd = 0, 0, 0.0
        if a[0] != b[0]:
            print('%-20s HEADER differs' % name)
            bad += 1
        if len(a) != len(b):
            print('%-20s row count %d vs %d' % (name, len(a) - 1, len(b) - 1))
            bad += 1
        for ra, rb in zip(a[1:], b[1:]):
            for c in range(min(len(ra), len(rb))):
                cells += 1
                x, y = norm(ra[c]), norm(rb[c])
                if isinstance(x, float) and isinstance(y, float):
                    d = abs(x - y)
                    maxd = max(maxd, d)
                    if d <= 1e-9 * max(1.0, abs(x)):
                        continue
                elif x == y:
                    continue
                bad += 1
                if bad <= 5:
                    print('  %s %s %s: %r vs %r' % (name, a[0][c], ','.join(ra[:3]), ra[c], rb[c]))
        print('%-20s rows=%d cells=%d mismatches=%d max_abs_diff=%g' % (name, len(a) - 1, cells, bad, maxd))
        total += bad
    print('TOTAL mismatches: %d' % total)
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()
