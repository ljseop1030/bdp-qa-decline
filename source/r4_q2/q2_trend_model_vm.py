# -*- coding: utf-8 -*-
"""
Q2 trend model, VM edition (R4) -- same method and outputs as q2_trend_model_v2.py,
rewritten for the course VM's own Python (2.6 / 2.7 standard library only).

No numpy, pandas or pyarrow, nothing to install. The results match q2_trend_model_v2.py
(the 11/28 final run) to the printed precision; the permutation test reproduces numpy's
RandomState(seed) draws exactly, so the p-values are the same too.

Input  (one of):
    --input site_metrics_monthly.csv       R3's local CSV (comma, header row)
    --table qa_decline.site_metrics_monthly
                                           read the R2 serving table (hive -S -e; --engine impala
                                           uses impala-shell instead)
    columns used: site, month(YYYY-MM), domain_group, questions_count, new_users_count,
    answered_rate, downvote_ratio (optional is_meta -> meta rows dropped). Only groups A/B.
Output (in --out), CSV only:
    site_trend_model.csv      site x metric x month x model_id
    site_trend_summary.csv    site x metric x model_id
    q2_group_summary.csv      metric-level DID, permutation p, placebo DID, break signal
    q2_backtest.csv, q2_backtest_detail.csv, run_meta.json
    R2's publish_serving.sh q2 <out> loads the three CSVs and Hive rewrites them as Parquet.

Run on the VM:
    python q2_trend_model_vm.py --table qa_decline.site_metrics_monthly --n-perm 9999 --seed 527 --out out
    python q2_trend_model_vm.py --input site_metrics_monthly.csv --sites selected_sites.json --out out
Sensitivity options are the same as v2: --fit-start, --log1p, --exclude-site, --sites, --no-loo.
"""
from __future__ import division, print_function

import csv
import hashlib
import itertools
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from optparse import OptionParser

VERSION = 'q2v2'          # model_id prefix kept identical to v2 so the API and web stay unchanged
METRICS = ['questions_count', 'new_users_count', 'answered_rate', 'downvote_ratio']
COUNT_METRICS = ('questions_count', 'new_users_count')
FIT_START = '2019-01'
FIT_END = '2022-11'
POST_START = '2022-12'
POST_END = {'questions_count': '2024-02', 'new_users_count': '2024-02',
            'answered_rate': '2024-01', 'downvote_ratio': '2024-02'}
POST_12M_END = '2023-11'
PLACEBO_BREAKS = ['2020-07', '2021-01', '2021-07', '2021-11']
PLACEBO_WINDOW = 12
BACKTEST_CUTOFFS = ['2020-12', '2021-06', '2021-11']   # last training month; predict next 12
BREAK_SEARCH = ('2020-06', '2023-06')
MODELS = ('trend', 'seas')                              # linear trend / linear trend + 11 month dummies
NAN = float('nan')

MODEL_COLS = ['site', 'metric', 'month', 'domain_group', 'model_id', 'segment',
              'actual', 'counterfactual', 'band_low', 'band_high', 'gap', 'unit']
SUMMARY_COLS = ['site', 'metric', 'domain_group', 'model_id', 'fit_start', 'fit_end', 'post_start',
                'post_end', 'pre_trend_pct_per_year', 'post_gap_pct', 'placebo_min', 'placebo_max',
                'beyond_placebo', 'break_month', 'break_strength',
                'unit', 'post_gap_12m', 'placebo_values', 'n_fit_months', 'n_zero_months_excluded',
                'n_out_of_range', 'smearing_factor', 'is_primary', 'note']
# Column order is fixed by R2's create_serving_q2.hql (31 columns). Do not reorder.
GROUP_COLS = ['metric', 'unit', 'n_sites_A', 'n_sites_B', 'did_12m', 'did_12m_perm_p',
              'did_12m_cluster_se_logpt', 'did_full', 'did_full_perm_p', 'perm_type', 'n_perm',
              'did_placebo_2020_07', 'did_placebo_2021_01', 'did_placebo_2021_07', 'did_placebo_2021_11',
              'did_placebo_min', 'did_placebo_max', 'did_beyond_placebo', 'did_12m_loo_min',
              'did_12m_loo_max', 'trend_gap12_median_A', 'trend_gap12_median_B', 'trend_gap12_A_minus_B',
              'share_sites_beyond_placebo_A', 'share_sites_beyond_placebo_B', 'primary_model',
              'same_sign_trend_vs_did', 'break_signal', 'break_signal_strict',
              'A_minus_B_break_month', 'A_minus_B_break_strength']
BACKTEST_COLS = ['metric', 'model', 'median_error', 'median_bias', 'n', 'chosen', 'bias_criterion_agrees']
DETAIL_COLS = ['site', 'metric', 'cutoff', 'model', 'error', 'bias']


# ---------------------------------------------------------------- small numeric helpers
def isfin(v):
    return v is not None and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v)))


def mean(v):
    return sum(v) / len(v) if v else NAN


def median(v):
    """pandas Series.median(): NaN skipped, mean of the two middle values."""
    v = sorted(x for x in v if isfin(x))
    n = len(v)
    if n == 0:
        return NAN
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def pyround(x, nd):
    """Python 3 round(x, nd) (correctly rounded, ties to even) on Python 2 as well."""
    return float('%.*f' % (nd, x))


def nround(x, nd):
    """numpy / pandas .round(nd): rint(x * 10**nd) / 10**nd."""
    if not isfin(x):
        return x
    s = 10.0 ** nd
    y = x * s
    f = math.floor(y)
    d = y - f
    if d > 0.5 or (d == 0.5 and f % 2 == 1):
        f += 1.0
    return f / s


def sign(x):
    if not isfin(x):
        return NAN
    return (x > 0) - (x < 0)


def dot(a, b):
    s = 0.0
    for i in range(len(a)):
        s += a[i] * b[i]
    return s


# ---------------------------------------------------------------- least squares (Householder QR)
def lstsq(cols, y):
    """Least squares y ~ cols (list of columns). A column that is (numerically) zero or
    dependent on the earlier ones gets coefficient 0, which is numpy's minimum-norm answer for
    the case that occurs here (a month-of-year dummy with no fit month)."""
    n, k = len(y), len(cols)
    a = [list(c) for c in cols]
    b = list(y)
    piv = []           # (column index, pivot row)
    r = 0
    for j in range(k):
        if r >= n:
            break
        cj = a[j]
        orig = math.sqrt(sum(v * v for v in cols[j]))
        norm = math.sqrt(sum(cj[i] * cj[i] for i in range(r, n)))
        if orig == 0.0 or norm <= 1e-10 * orig:
            continue
        alpha = -norm if cj[r] >= 0 else norm
        v = [0.0] * n
        v[r] = cj[r] - alpha
        for i in range(r + 1, n):
            v[i] = cj[i]
        vv = sum(v[i] * v[i] for i in range(r, n))
        if vv == 0.0:
            continue
        for jj in range(j, k):
            c = a[jj]
            s = 0.0
            for i in range(r, n):
                s += v[i] * c[i]
            s = 2.0 * s / vv
            if s != 0.0:
                for i in range(r, n):
                    c[i] -= s * v[i]
        s = 0.0
        for i in range(r, n):
            s += v[i] * b[i]
        s = 2.0 * s / vv
        for i in range(r, n):
            b[i] -= s * v[i]
        piv.append((j, r))
        r += 1
    beta = [0.0] * k
    for idx in range(len(piv) - 1, -1, -1):
        j, row = piv[idx]
        s = b[row]
        for j2, _ in piv[idx + 1:]:
            s -= a[j2][row] * beta[j2]
        beta[j] = s / a[j][row]
    return beta


def predict_cols(cols, beta):
    n = len(cols[0])
    out = [0.0] * n
    for c, bj in zip(cols, beta):
        if bj != 0.0:
            for i in range(n):
                out[i] += c[i] * bj
    return out


# ---------------------------------------------------------------- month helpers
def mnum(m):
    return int(m[:4]) * 12 + int(m[5:7]) - 1


def madd(m, k):
    n = mnum(m) + k
    return '%04d-%02d' % (n // 12, n % 12 + 1)


def tmonth(tv):
    n = int(round(tv))
    return '%04d-%02d' % (n // 12, n % 12 + 1)


# ---------------------------------------------------------------- loading
def to_num(v):
    if v is None:
        return NAN
    v = v.strip()
    if v.upper() in NULLS:
        return NAN
    try:
        return float(v)
    except ValueError:
        return NAN


SITE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.-]*$')
MONTH_RE = re.compile(r'^\d{4}-\d{2}')
NUM_RE = re.compile(r'^-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$')
NULLS = ('', 'NULL', '\\N', 'NAN', 'NONE', 'NA')


def check_row(f):
    """Reason a query result row is malformed (e.g. a log line spliced into it), or None."""
    if not SITE_RE.match(f[0].strip()):
        return 'site'
    if not MONTH_RE.match(f[1].strip()):
        return 'month'
    if f[2].strip() not in ('A', 'B', '', 'NULL', '\\N'):
        return 'domain_group'
    for v in f[3:]:
        v = v.strip()
        if v.upper() not in NULLS and not NUM_RE.match(v):
            return 'metric value'
    return None


def read_rows(opts):
    """Returns (list of dict rows with string values, sha256 of the raw input)."""
    if opts.table:
        cols = ['site', 'month', 'domain_group'] + METRICS
        q = 'SELECT %s FROM %s' % (', '.join(cols), opts.table)
        if opts.engine != 'impala':
            # DISTRIBUTE/SORT BY makes Hive run the scan as a MapReduce job instead of a local
            # fetch task. In a fetch task the Parquet reader runs inside the CLI and parquet-mr
            # logs warnings on the same stdout as the result rows, sometimes in the middle of
            # a row. In the job those warnings go to the task logs.
            q += ' DISTRIBUTE BY site SORT BY site, month'
        env = dict(os.environ)
        env['TERM'] = 'dumb'   # impala-shell's readline prints an escape code under xterm
        if opts.engine == 'impala':
            cmd = ['impala-shell', '-i', opts.impalad, '-B', '--output_delimiter=\t', '-q', q]
        else:   # Hive prints DOUBLE with Java's shortest round-trip text, so no digits are lost
            cmd = ['hive', '-S', '-e', q]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        out, err = p.communicate()
        if not isinstance(out, str):   # Python 3
            out = out.decode('utf-8')
            err = err.decode('utf-8', 'replace')
        if p.returncode != 0:
            raise SystemExit('%s failed (%d): %s' % (cmd[0], p.returncode, err[-500:]))
        rows, kept, noise = [], [], 0
        for line in out.splitlines():
            if '\t' not in line:
                # Not a result row: blank lines and log lines that Hive / parquet-mr print on
                # stdout (e.g. "Nov 29, 2026 7:55:56 AM WARNING: parquet.hadoop...").
                if line.strip():
                    noise += 1
                continue
            f = line.split('\t')
            if len(f) != len(cols):
                raise SystemExit('unexpected %s output line: %r' % (cmd[0], line[:200]))
            bad = check_row(f)
            if bad:
                raise SystemExit('unexpected %s output line (%s): %r' % (cmd[0], bad, line[:200]))
            rows.append(dict(zip(cols, f)))
            kept.append(line)
        if noise:
            sys.stdout.write('%s: skipped %d non-data line(s) (log messages)\n' % (cmd[0], noise))
        # hash only the result rows, so the log lines (with timestamps) do not change it
        h = hashlib.sha256('\n'.join(kept).encode('utf-8')).hexdigest()
        return rows, h
    path = opts.input
    raw = open(path, 'rb').read()
    h = hashlib.sha256(raw).hexdigest()
    if path.endswith('.json'):
        data = json.loads(raw.decode('utf-8'))
        rows = [dict((k, None if v is None else str(v)) for k, v in r.items()) for r in data]
        return rows, h
    delim = '\t' if path.endswith('.tsv') else ','
    f = open(path, 'rU' if sys.version_info[0] < 3 else 'r')
    rows = list(csv.DictReader(f, delimiter=delim))
    f.close()
    return rows, h


def load_sites(sites_file):
    s = json.load(open(sites_file))
    if isinstance(s, dict):
        s = s.get('sites', s)
    return s


def load(opts):
    rows, sha = read_rows(opts)
    if not rows:
        raise SystemExit('input has no rows')
    has_meta = 'is_meta' in rows[0]
    smap = load_sites(opts.sites) if opts.sites else None
    exclude = set(opts.exclude_site)
    out = []
    for r in rows:
        if has_meta and str(r.get('is_meta')).strip().lower() in ('1', 'true', '1.0'):
            continue
        site = r['site'].strip()
        grp = (r.get('domain_group') or '').strip()
        if smap is not None:
            if site not in smap:
                continue
            if isinstance(smap, dict):
                grp = smap[site]
        if grp not in ('A', 'B') or site in exclude:
            continue
        month = str(r['month']).strip()[:7]
        d = {'site': site, 'month': month, 'domain_group': grp,
             't': float(mnum(month)), 'moy': int(month[5:7])}
        for m in METRICS:
            d[m] = to_num(r.get(m))
        out.append(d)
    out.sort(key=lambda d: (d['site'], d['month']))
    return out, sha


def by_site(df):
    """{site: rows} with rows in month order, sites sorted (pandas groupby order)."""
    g = {}
    for r in df:
        g.setdefault(r['site'], []).append(r)
    return [(s, g[s]) for s in sorted(g)]


# ---------------------------------------------------------------- per-site trend model
def design(ts, moys, seasonal, t0):
    cols = [[1.0] * len(ts), [(t - t0) / 12.0 for t in ts]]
    if seasonal:
        for k in range(2, 13):
            cols.append([1.0 if mm == k else 0.0 for mm in moys])
    return cols


class Fit(object):
    """Trend fitted on [start, end]. predict() returns values on the ORIGINAL scale
    (counts: Duan-smeared exp of the log trend; rates: the rate itself)."""

    def __init__(self, x, m, start, end, seasonal, log1p=False):
        f = [r for r in x if start <= r['month'] <= end and isfin(r[m])]
        self.count = m in COUNT_METRICS
        self.log1p = log1p
        self.n_zero_excluded = 0
        if self.count and not log1p:
            self.n_zero_excluded = sum(1 for r in f if r[m] <= 0)
            f = [r for r in f if r[m] > 0]
        self.n = len(f)
        self.seasonal = seasonal
        self.t0 = mnum(start)
        k = 13 if seasonal else 2
        self.ok = self.n >= k + 6            # at least 6 residual d.o.f.
        if not self.ok:
            return
        y = [r[m] for r in f]
        if self.count:
            y = [math.log(1.0 + v) for v in y] if log1p else [math.log(v) for v in y]
        X = design([r['t'] for r in f], [r['moy'] for r in f], seasonal, self.t0)
        self.beta = lstsq(X, y)
        fitted = predict_cols(X, self.beta)
        resid = [y[i] - fitted[i] for i in range(len(y))]
        # Duan smearing: E[exp(e)] -- exp(log-trend) is a median, not a mean
        self.smear = mean([math.exp(e) for e in resid]) if self.count else 1.0

    def predict(self, ts, moys):
        z = predict_cols(design(ts, moys, self.seasonal, self.t0), self.beta)
        if not self.count:
            return z
        if self.log1p:
            return [math.exp(v) * self.smear - 1.0 for v in z]
        return [math.exp(v) * self.smear for v in z]

    def slope_per_year(self):
        b = self.beta[1]
        return (math.exp(b) - 1) * 100 if self.count else b * 100   # %/yr  or  %p/yr


def window(x, m, start, end):
    return [r for r in x if start <= r['month'] <= end and isfin(r[m])]


def gap(x, m, fit, start, end):
    """Counts: sum(actual)/sum(trend) - 1 in %, zero months INCLUDED (actual 0).
    Rates: mean(actual - trend) in %p."""
    p = window(x, m, start, end)
    if len(p) == 0 or not fit.ok:
        return NAN
    cf = fit.predict([r['t'] for r in p], [r['moy'] for r in p])
    a = [r[m] for r in p]
    if m in COUNT_METRICS:
        return (sum(a) / sum(cf) - 1) * 100
    return mean([a[i] - cf[i] for i in range(len(a))]) * 100


def mape(x, m, fit, start, end):
    p = window(x, m, start, end)
    if not fit.ok or len(p) == 0:
        return NAN
    cf = fit.predict([r['t'] for r in p], [r['moy'] for r in p])
    a = [r[m] for r in p]
    if m in COUNT_METRICS:
        e = [abs(a[i] - cf[i]) / a[i] for i in range(len(a)) if a[i] > 0]
        return mean(e) * 100 if e else NAN
    return mean([abs(a[i] - cf[i]) for i in range(len(a))]) * 100    # MAE in %p for rates


def base_2019(x, m):
    """R3 rule: 2019 needs 12 valid months and a positive mean, else no index."""
    v = [r[m] for r in x if r['month'].startswith('2019') and isfin(r[m])]
    return mean(v) if len(v) == 12 and mean(v) > 0 else None


def best_break(t, moy, y, lo, hi):
    """Single level+slope break with month-of-year dummies. Returns (break t, SSE reduction 0..1).
    t is centred internally (same fitted values, better conditioning)."""
    if len(y) < 20:
        return None, NAN
    c = sum(t) / len(t)
    tc = [v - c for v in t]
    base = [[1.0] * len(t), tc] + [[1.0 if mm == k else 0.0 for mm in moy] for k in range(2, 13)]

    def sse(cols):
        f = predict_cols(cols, lstsq(cols, y))
        return sum((y[i] - f[i]) ** 2 for i in range(len(y)))

    s0 = sse(base)
    cand = sorted(set(v for v in t if lo <= v <= hi))
    if not cand or s0 <= 0:
        return None, NAN
    best = None
    for k in cand:
        kc = k - c
        cols = base + [[1.0 if v >= k else 0.0 for v in t], [max(v - kc, 0.0) for v in tc]]
        s = (sse(cols), k)
        if best is None or s < best:
            best = s
    return best[1], 1 - best[0] / s0


# ---------------------------------------------------------------- backtest (seasonality choice)
def backtest(df, fit_start, log1p):
    rows = []
    for site, x in by_site(df):
        for m in METRICS:
            for c in BACKTEST_CUTOFFS:
                s, e = madd(c, 1), madd(c, 12)
                for mod in MODELS:
                    f = Fit(x, m, fit_start, c, mod == 'seas', log1p)
                    rows.append({'site': site, 'metric': m, 'cutoff': c, 'model': mod,
                                 'error': mape(x, m, f, s, e), 'bias': gap(x, m, f, s, e)})
    agg = []
    choice = {}
    for m in sorted(METRICS):
        a = {}
        for mod in sorted(MODELS):
            sel = [r for r in rows if r['metric'] == m and r['model'] == mod]
            a[mod] = {'metric': m, 'model': mod,
                      'median_error': median([r['error'] for r in sel]),
                      'median_bias': median([r['bias'] for r in sel]),
                      'n': sum(1 for r in sel if isfin(r['error']))}
        e_t, e_s = a['trend']['median_error'], a['seas']['median_error']
        choice[m] = 'seas' if (isfin(e_s) and isfin(e_t) and e_s < e_t) else 'trend'
        # second criterion: smaller |median bias|; if it disagrees, flag for reporting
        b_t, b_s = abs(a['trend']['median_bias']), abs(a['seas']['median_bias'])
        by_bias = 'seas' if b_s < b_t else 'trend'
        for mod in sorted(MODELS):
            a[mod]['chosen'] = mod == choice[m]
            a[mod]['bias_criterion_agrees'] = by_bias == choice[m]
            agg.append(a[mod])
    return rows, agg, choice


# ---------------------------------------------------------------- per-site outputs
def build_site(df, fit_start, choice, log1p, suffix):
    model_rows, summary_rows = [], []
    for site, x in by_site(df):
        grp = x[0]['domain_group']
        for m in METRICS:
            is_count = m in COUNT_METRICS
            unit = 'index' if is_count else 'rate'
            post_end = POST_END[m]
            base = base_2019(x, m) if is_count else 1.0
            brk = None   # the change point does not depend on the model: compute once
            for mod in MODELS:
                model_id = '%s_%s%s' % (VERSION, mod, suffix)
                fit = Fit(x, m, fit_start, FIT_END, mod == 'seas', log1p)
                if not fit.ok:
                    summary_rows.append({'site': site, 'metric': m, 'domain_group': grp,
                                         'model_id': model_id, 'fit_start': fit_start, 'fit_end': FIT_END,
                                         'post_start': POST_START, 'post_end': post_end, 'unit': unit,
                                         'is_primary': mod == choice[m],
                                         'note': 'insufficient fit months (%d)' % fit.n})
                    continue
                g_full = gap(x, m, fit, POST_START, post_end)
                g_12 = gap(x, m, fit, POST_START, POST_12M_END)
                pl = []
                for b in PLACEBO_BREAKS:
                    pf = Fit(x, m, fit_start, madd(b, -1), mod == 'seas', log1p)
                    pl.append(gap(x, m, pf, b, madd(b, PLACEBO_WINDOW - 1)))
                plf = [v for v in pl if isfin(v)]
                pl_min = min(plf) if plf else NAN
                pl_max = max(plf) if plf else NAN
                beyond = bool(isfin(g_12) and plf and (g_12 < pl_min or g_12 > pl_max))

                if brk is None:
                    # change point on the whole observed series (log for counts, zero months dropped)
                    s = [r for r in x if isfin(r[m]) and r['month'] <= post_end]
                    if is_count:
                        s = [r for r in s if r[m] > 0]
                        yv = [math.log(r[m]) for r in s]
                    else:
                        yv = [r[m] for r in s]
                    brk = best_break([r['t'] for r in s], [r['moy'] for r in s], yv,
                                     mnum(BREAK_SEARCH[0]), mnum(BREAK_SEARCH[1]))
                bk, bs = brk

                rows = [r for r in x if fit_start <= r['month'] <= post_end]
                cf_all = fit.predict([r['t'] for r in rows], [r['moy'] for r in rows])
                if is_count:
                    n_oor = sum(1 for v in cf_all if v < 0)
                else:
                    n_oor = sum(1 for v in cf_all if v < 0 or v > 1)

                summary_rows.append({
                    'site': site, 'metric': m, 'domain_group': grp, 'model_id': model_id,
                    'fit_start': fit_start, 'fit_end': FIT_END, 'post_start': POST_START, 'post_end': post_end,
                    'pre_trend_pct_per_year': pyround(fit.slope_per_year(), 3),
                    'post_gap_pct': pyround(g_full, 3) if isfin(g_full) else NAN,
                    'placebo_min': pyround(pl_min, 3) if isfin(pl_min) else NAN,
                    'placebo_max': pyround(pl_max, 3) if isfin(pl_max) else NAN,
                    'beyond_placebo': beyond,
                    'break_month': tmonth(bk) if bk is not None else None,
                    'break_strength': pyround(bs, 4) if isfin(bs) else None,
                    'unit': unit,
                    'post_gap_12m': pyround(g_12, 3) if isfin(g_12) else NAN,
                    'placebo_values': ';'.join('%s:%s' % (b, 'NA' if not isfin(v) else fmt(pyround(v, 3)))
                                               for b, v in zip(PLACEBO_BREAKS, pl)),
                    'n_fit_months': fit.n,
                    'n_zero_months_excluded': fit.n_zero_excluded,
                    'n_out_of_range': n_oor,
                    'smearing_factor': pyround(fit.smear, 5),
                    'is_primary': mod == choice[m],
                    'note': None})

                # month rows. counts -> 2019=100 index, rates -> raw rate (0..1)
                scale = (100.0 / base) if (is_count and base) else (1.0 if not is_count else None)
                if scale is None:
                    continue           # no valid 2019 base: summary only, no index rows
                for i, r in enumerate(rows):
                    post = r['month'] >= POST_START
                    cf = cf_all[i] * scale
                    act = None if not isfin(r[m]) else pyround(r[m] * scale, 4)
                    if post and isfin(pl_min):
                        # band = where actual would sit if the method erred as at the placebo breaks
                        if is_count:
                            bl, bh = cf * (1 + pl_min / 100.0), cf * (1 + pl_max / 100.0)
                        else:
                            bl, bh = cf + pl_min / 100.0, cf + pl_max / 100.0
                        bl, bh = pyround(bl, 4), pyround(bh, 4)
                    else:
                        bl = bh = None
                    model_rows.append({
                        'site': site, 'metric': m, 'month': r['month'], 'domain_group': grp,
                        'model_id': model_id, 'segment': 'post' if post else 'fit',
                        'actual': act, 'counterfactual': pyround(cf, 4), 'band_low': bl, 'band_high': bh,
                        'gap': None if act is None else pyround(act - cf, 4), 'unit': unit})
    return model_rows, summary_rows


# ---------------------------------------------------------------- DID (two-way FE) + permutation test
def twfe_demean(v, si, ti, ns, nt, tol=1e-10, iters=500):
    """Residual of v on site + month fixed effects (alternating projections, works for unbalanced panels)."""
    v = [float(a) for a in v]
    n = len(v)
    cs, ct = [0] * ns, [0] * nt
    for i in range(n):
        cs[si[i]] += 1
        ct[ti[i]] += 1
    cs = [c if c else 1 for c in cs]
    ct = [c if c else 1 for c in ct]
    for _ in range(iters):
        acc = [0.0] * ns
        for i in range(n):
            acc[si[i]] += v[i]
        ms = [acc[s] / cs[s] for s in range(ns)]
        for i in range(n):
            v[i] -= ms[si[i]]
        acc = [0.0] * nt
        for i in range(n):
            acc[ti[i]] += v[i]
        mt = [acc[t] / ct[t] for t in range(nt)]
        dmax = 0.0
        for i in range(n):
            d = mt[ti[i]]
            v[i] -= d
            if abs(d) > dmax:
                dmax = abs(d)
        if dmax < tol:
            break
    return v


def comb(n, k):
    if k < 0 or k > n:
        return 0
    r = 1
    for i in range(1, k + 1):
        r = r * (n - k + i) // i
    return r


class NumpyRandomState(object):
    """numpy.random.RandomState(seed).permutation() for a 1-d array, bit for bit
    (MT19937 seeded with init_genrand; legacy Fisher-Yates with masked rejection)."""

    def __init__(self, seed):
        mt = [0] * 624
        mt[0] = seed & 0xffffffff
        for i in range(1, 624):
            mt[i] = (1812433253 * (mt[i - 1] ^ (mt[i - 1] >> 30)) + i) & 0xffffffff
        self.mt, self.idx = mt, 624
        self.fast = None
        try:   # the stdlib Mersenne Twister with the same state is much faster
            r = random.Random()
            r.setstate((3, tuple(mt) + (624,), None))
            probe = random.Random()
            probe.setstate((3, tuple(mt) + (624,), None))
            if probe.getrandbits(32) == self._slow32_peek():
                self.fast = r
        except Exception:
            self.fast = None

    def _slow32_peek(self):
        saved = (list(self.mt), self.idx)
        v = self._slow32()
        self.mt, self.idx = saved
        return v

    def _slow32(self):
        mt = self.mt
        if self.idx >= 624:
            for i in range(624):
                y = (mt[i] & 0x80000000) | (mt[(i + 1) % 624] & 0x7fffffff)
                mt[i] = mt[(i + 397) % 624] ^ (y >> 1) ^ (0x9908b0df if y & 1 else 0)
            self.idx = 0
        y = mt[self.idx]
        self.idx += 1
        y ^= y >> 11
        y ^= (y << 7) & 0x9d2c5680
        y ^= (y << 15) & 0xefc60000
        y ^= y >> 18
        return y & 0xffffffff

    def next32(self):
        return self.fast.getrandbits(32) if self.fast is not None else self._slow32()

    def interval(self, mx):
        if mx == 0:
            return 0
        mask = mx
        for s in (1, 2, 4, 8, 16):
            mask |= mask >> s
        while True:
            v = self.next32() & mask
            if v <= mx:
                return v

    def permutation(self, seq):
        x = list(seq)
        for i in range(len(x) - 1, 0, -1):
            j = self.interval(i)
            x[i], x[j] = x[j], x[i]
        return x


class Did(object):
    def __init__(self, df, m, start, end, brk, log1p=False, drop=()):
        x = [r for r in df if start <= r['month'] <= end and isfin(r[m]) and r['site'] not in drop]
        if m in COUNT_METRICS:
            if log1p:
                y = [math.log(1.0 + r[m]) for r in x]
            else:
                x = [r for r in x if r[m] > 0]
                y = [math.log(r[m]) for r in x]
        else:
            y = [r[m] for r in x]
        self.m = m
        self.sites = sorted(set(r['site'] for r in x))
        smap = dict((s, i) for i, s in enumerate(self.sites))
        months = sorted(set(r['month'] for r in x))
        tmap = dict((mm, i) for i, mm in enumerate(months))
        self.si = [smap[r['site']] for r in x]
        self.ti = [tmap[r['month']] for r in x]
        self.ns, self.nt = len(self.sites), len(months)
        self.post = [1.0 if r['month'] >= brk else 0.0 for r in x]
        grp = {}
        for r in x:
            grp.setdefault(r['site'], r['domain_group'])
        self.isA = [grp[s] == 'A' for s in self.sites]
        self.yt = twfe_demean(y, self.si, self.ti, self.ns, self.nt)
        self._parts = None

    def coef(self, isA=None):
        isA = self.isA if isA is None else isA
        raw = [(1.0 if isA[self.si[i]] else 0.0) * self.post[i] for i in range(len(self.si))]
        d = twfe_demean(raw, self.si, self.ti, self.ns, self.nt)
        dd = dot(d, d)
        return (dot(d, self.yt) / dd if dd > 0 else NAN), d

    def estimate(self):
        b, d = self.coef()
        # cluster-robust SE by site (CR1), reference only
        g = [0.0] * self.ns
        for i in range(len(d)):
            g[self.si[i]] += d[i] * (self.yt[i] - b * d[i])
        G = self.ns
        se = math.sqrt(G / (G - 1.0) * sum(v * v for v in g)) / dot(d, d) if G > 1 else NAN
        return b, se

    def _site_parts(self):
        """The demeaning is linear, so the treatment regressor of ANY A/B labelling is the sum
        of per-site pieces D_s = M(1[site=s] * post). Precompute D_s.yt and D_s.D_t once; each
        permutation is then a few additions instead of a full demeaning pass."""
        if self._parts is None:
            D = []
            for s in range(self.ns):
                raw = [self.post[i] if self.si[i] == s else 0.0 for i in range(len(self.si))]
                D.append(twfe_demean(raw, self.si, self.ti, self.ns, self.nt))
            a = [dot(Ds, self.yt) for Ds in D]
            G = [[dot(D[s], D[t]) for t in range(self.ns)] for s in range(self.ns)]
            self._parts = (a, G)
        return self._parts

    def fast_coef(self, lab):
        a, G = self._site_parts()
        idx = [s for s in range(self.ns) if lab[s]]
        num = sum(a[s] for s in idx)
        den = 0.0
        for s in idx:
            row = G[s]
            for t in idx:
                den += row[t]
        return num / den if den > 0 else NAN

    def permutation(self, n_perm, rng):
        nA, G = sum(1 for v in self.isA if v), self.ns
        b_ref = self.fast_coef(self.isA)
        stats = []
        if comb(G, nA) <= n_perm:
            for idx in itertools.combinations(range(G), nA):
                lab = [False] * G
                for i in idx:
                    lab[i] = True
                stats.append(self.fast_coef(lab))
            hits = sum(1 for s in stats if abs(s) >= abs(b_ref) - 1e-12)
            return hits / float(len(stats)), 'exact', len(stats)
        for _ in range(n_perm):
            stats.append(self.fast_coef(rng.permutation(self.isA)))
        hits = sum(1 for s in stats if abs(s) >= abs(b_ref) - 1e-12)
        return (hits + 1) / float(n_perm + 1), 'random', n_perm


def to_unit(m, b):
    if not isfin(b):
        return NAN
    return (math.exp(b) - 1) * 100 if m in COUNT_METRICS else b * 100   # % or %p


def group_analysis(df, fit_start, summary, log1p, n_perm, seed, loo, log):
    rng = NumpyRandomState(seed)
    rows = []
    first_grp = {}
    for r in df:
        first_grp.setdefault(r['site'], r['domain_group'])
    prim = [s for s in summary if s['is_primary'] and s.get('note') is None]
    for m in METRICS:
        t0 = time.time()
        r = {'metric': m, 'unit': 'pct' if m in COUNT_METRICS else 'pctpt',
             'n_sites_A': sum(1 for g in first_grp.values() if g == 'A'),
             'n_sites_B': sum(1 for g in first_grp.values() if g == 'B')}
        # real DID: 12-month matched window and full window
        d12 = Did(df, m, fit_start, POST_12M_END, POST_START, log1p)
        b12, se12 = d12.estimate()
        p12, ptype, nperm = d12.permutation(n_perm, rng)
        dfull = Did(df, m, fit_start, POST_END[m], POST_START, log1p)
        bf, sef = dfull.estimate()
        pf, _, _ = dfull.permutation(n_perm, rng)
        r.update({'did_12m': to_unit(m, b12), 'did_12m_perm_p': p12, 'did_12m_cluster_se_logpt': se12,
                  'did_full': to_unit(m, bf), 'did_full_perm_p': pf, 'perm_type': ptype, 'n_perm': nperm})
        # placebo DID, same 12-month window length
        pls = []
        for b in PLACEBO_BREAKS:
            dp = Did(df, m, fit_start, madd(b, PLACEBO_WINDOW - 1), b, log1p)
            pls.append(to_unit(m, dp.estimate()[0]))
            r['did_placebo_%s' % b.replace('-', '_')] = pls[-1]   # R2 11/28: no hyphens in column names
        r['did_placebo_min'], r['did_placebo_max'] = min(pls), max(pls)
        did_beyond = r['did_12m'] < min(pls) or r['did_12m'] > max(pls)
        r['did_beyond_placebo'] = did_beyond
        # leave-one-site-out range
        if loo:
            vals = [to_unit(m, Did(df, m, fit_start, POST_12M_END, POST_START, log1p, (s,)).estimate()[0])
                    for s in d12.sites]
            r['did_12m_loo_min'], r['did_12m_loo_max'] = min(vals), max(vals)
        # per-site trend extension, group medians (primary model, 12m gap)
        p = [s for s in prim if s['metric'] == m]
        pa = [s for s in p if s['domain_group'] == 'A']
        pb = [s for s in p if s['domain_group'] == 'B']
        ga = median([s['post_gap_12m'] for s in pa])
        gb = median([s['post_gap_12m'] for s in pb])
        r.update({'trend_gap12_median_A': ga, 'trend_gap12_median_B': gb, 'trend_gap12_A_minus_B': ga - gb,
                  'share_sites_beyond_placebo_A': mean([1.0 if s['beyond_placebo'] else 0.0 for s in pa]),
                  'share_sites_beyond_placebo_B': mean([1.0 if s['beyond_placebo'] else 0.0 for s in pb]),
                  'primary_model': p[0]['model_id'] if p else None})
        same_sign = sign(ga - gb) == sign(r['did_12m'])
        r['same_sign_trend_vs_did'] = bool(same_sign)
        # '단절 신호' = real DID beyond placebo range AND trend extension and DID agree in sign
        r['break_signal'] = bool(did_beyond and same_sign)
        # stricter variant: also require permutation p < 0.05 (4 placebo DIDs alone pass null metrics often)
        r['break_signal_strict'] = bool(did_beyond and same_sign and p12 < 0.05)
        # change point on the A-B difference of group medians (log for counts)
        cells = {}
        for row in df:
            v = row[m]
            if not isfin(v) or row['month'] > POST_END[m]:
                continue
            if m in COUNT_METRICS:
                if v <= 0:
                    continue
                v = math.log(v)
            cells.setdefault((row['month'], row['domain_group']), []).append(v)
        months = sorted(set(k[0] for k in cells))
        months = [mm for mm in months if (mm, 'A') in cells and (mm, 'B') in cells]
        if months:
            tt = [float(mnum(mm)) for mm in months]
            moy = [int(mm[5:7]) for mm in months]
            diff = [median(cells[(mm, 'A')]) - median(cells[(mm, 'B')]) for mm in months]
            bk, bs = best_break(tt, moy, diff, mnum(BREAK_SEARCH[0]), mnum(BREAK_SEARCH[1]))
            r['A_minus_B_break_month'] = tmonth(bk) if bk is not None else None
            r['A_minus_B_break_strength'] = bs
        for k in list(r.keys()):
            if isinstance(r[k], float):
                r[k] = nround(r[k], 4)
        rows.append(r)
        log('  %s: DID 12m %.4f, perm p %.4f (%.0fs)' % (m, r['did_12m'], r['did_12m_perm_p'], time.time() - t0))
    return rows


# ---------------------------------------------------------------- output
def fmt(v):
    """CSV cell: empty for missing, lower-case booleans (Hive text tables), shortest float text."""
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return ''
        if sys.version_info[:2] >= (2, 7):
            return repr(v)
        s = ('%.17g' % v) if float('%.15g' % v) != v else ('%.15g' % v)
        if not [c for c in s if c in '.en']:   # like repr on 2.7+: -43.0, not -43
            s += '.0'
        return s
    return str(v)


def write_csv(rows, cols, path):
    f = open(path, 'w')
    f.write(','.join(cols) + '\n')
    for r in rows:
        f.write(','.join(fmt(r.get(c)) for c in cols) + '\n')
    f.close()


def main():
    op = OptionParser(usage='%prog (--input FILE | --table DB.TABLE) [options]')
    op.add_option('--input', help='site_metrics_monthly as .csv / .tsv / .json')
    op.add_option('--table', help='read this Hive/Impala table instead, e.g. qa_decline.site_metrics_monthly')
    op.add_option('--engine', default='hive', choices=['hive', 'impala'], help='how to read --table (default hive)')
    op.add_option('--impalad', default='localhost:21000')
    op.add_option('--out', default='out_vm')
    op.add_option('--fit-start', dest='fit_start', default=FIT_START)
    op.add_option('--log1p', action='store_true', default=False)
    op.add_option('--sites', default=None, help='R3 selected_sites.json ({"sites": {host: "A"|"B"}} or [hosts])')
    op.add_option('--exclude-site', dest='exclude_site', action='append', default=[])
    op.add_option('--n-perm', dest='n_perm', type='int', default=1999)
    op.add_option('--seed', type='int', default=527)
    op.add_option('--no-loo', dest='no_loo', action='store_true', default=False,
                  help='skip leave-one-site-out DID range')
    a, _ = op.parse_args()
    if bool(a.input) == bool(a.table):
        op.error('give exactly one of --input or --table')

    started = time.time()
    if not os.path.isdir(a.out):
        os.makedirs(a.out)
    logf = open(os.path.join(a.out, 'run_log.txt'), 'w')

    def log(msg):
        print(msg)
        logf.write(msg + '\n')
        logf.flush()

    log('python %s, q2_trend_model_vm.py' % sys.version.split()[0])
    df, sha = load(a)
    if a.sites:   # report listed sites missing from the input
        lst = load_sites(a.sites)
        missing = sorted(set(lst) - set(r['site'] for r in df))
        if missing:
            log('WARNING: %d listed site(s) not in input: %s' % (len(missing), ', '.join(missing)))
    sites_a = sorted(set(r['site'] for r in df if r['domain_group'] == 'A'))
    sites_b = sorted(set(r['site'] for r in df if r['domain_group'] == 'B'))
    log('sites per group: A=%d, B=%d' % (len(sites_a), len(sites_b)))
    if len(sites_a) < 2 or len(sites_b) < 2:
        raise SystemExit('need at least 2 sites in each of groups A and B (got A=%d, B=%d)'
                         % (len(sites_a), len(sites_b)))
    if min(r['month'] for r in df) > a.fit_start:
        raise SystemExit('input starts at %s, cannot fit from %s' % (min(r['month'] for r in df), a.fit_start))
    df = [r for r in df if r['month'] >= a.fit_start]
    suffix = ('_fs%s' % a.fit_start[:4] if a.fit_start != FIT_START else '') + ('_log1p' if a.log1p else '')
    log('input: %d rows, %d sites (A %d / B %d), %s..%s' % (
        len(df), len(sites_a) + len(sites_b), len(sites_a), len(sites_b),
        min(r['month'] for r in df), max(r['month'] for r in df)))

    bt, bt_agg, choice = backtest(df, a.fit_start, a.log1p)
    log('seasonality choice (3-cutoff backtest): %s' % ', '.join('%s=%s' % (m, choice[m]) for m in METRICS))
    model, summary = build_site(df, a.fit_start, choice, a.log1p, suffix)
    log('site models done (%.0fs); DID + %d permutations per window ...' % (time.time() - started, a.n_perm))
    group = group_analysis(df, a.fit_start, summary, a.log1p, a.n_perm, a.seed, not a.no_loo, log)

    write_csv(model, MODEL_COLS, os.path.join(a.out, 'site_trend_model.csv'))
    write_csv(summary, SUMMARY_COLS, os.path.join(a.out, 'site_trend_summary.csv'))
    write_csv(group, GROUP_COLS, os.path.join(a.out, 'q2_group_summary.csv'))
    write_csv(bt_agg, BACKTEST_COLS, os.path.join(a.out, 'q2_backtest.csv'))
    write_csv(bt, DETAIL_COLS, os.path.join(a.out, 'q2_backtest_detail.csv'))
    meta = {'version': VERSION, 'implementation': 'q2_trend_model_vm.py (Python %s stdlib)' % sys.version.split()[0],
            'input': a.table if a.table else os.path.basename(a.input), 'input_sha256': sha,
            'fit_start': a.fit_start, 'fit_end': FIT_END, 'post_start': POST_START, 'post_end': POST_END,
            'post_12m_end': POST_12M_END, 'placebo_breaks': PLACEBO_BREAKS, 'placebo_window': PLACEBO_WINDOW,
            'backtest_cutoffs': BACKTEST_CUTOFFS, 'seasonality_choice': choice, 'log1p': a.log1p,
            'excluded_sites': a.exclude_site, 'sites_file': a.sites, 'n_perm': a.n_perm, 'seed': a.seed,
            'n_sites': len(sites_a) + len(sites_b)}
    f = open(os.path.join(a.out, 'run_meta.json'), 'w')
    json.dump(meta, f, indent=2, sort_keys=True)
    f.close()
    log('site_trend_model: %d rows, site_trend_summary: %d rows, q2_group_summary: %d rows'
        % (len(model), len(summary), len(group)))
    log('%-16s %9s %7s %9s %9s %8s %6s %6s %8s' % ('metric', 'did_12m', 'perm_p', 'pl_min', 'pl_max',
                                                  'trendAB', 'signal', 'strict', 'AB_break'))
    for g in group:
        log('%-16s %9.4f %7.4f %9.4f %9.4f %8.4f %6s %6s %8s' % (
            g['metric'], g['did_12m'], g['did_12m_perm_p'], g['did_placebo_min'], g['did_placebo_max'],
            g['trend_gap12_A_minus_B'], fmt(g['break_signal']), fmt(g['break_signal_strict']),
            g.get('A_minus_B_break_month') or ''))
    log('done in %.0fs -> %s' % (time.time() - started, a.out))
    logf.close()


if __name__ == '__main__':
    main()
