"""P-0062 stage A (build): QQQ price-caliber check + event table. NO post-event prices are read here
(only bars <= event bar t for the signal; the TQQQ half-spread of the entry bar t+1 is read as COST data only).
Train only: load_bars applies the wall (bar start < 2025-11-03 20:00 ET) as the first step after reading,
and it is re-applied below.
Usage: P-0062_build.py            -> price check + count grid (q x tol) + balance table for the frozen cell
Output: P-0062_tables/{build_report.txt, events.parquet}
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from levetf_common import load_bars, WALL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0062_tables'); os.makedirs(OUT, exist_ok=True)
NWIN = 6            # bars in the drop window (t-5..t) = 30 min
LOOKQ = 60          # trailing cycles for the same-session percentile
MINQ = 40
QS = (2, 5, 10)     # candidate percentiles (signal distribution only)
TOLS = (0.05, 0.10, 0.25)
Q_MAIN, TOL_MAIN = 5, 0.10
OFFS = [round(0.5 * i, 1) for i in range(10)]     # 0 = round-5 grid, 2.5 = placebo, 1..4 = $1 dose, others = offset placebo family
LAST_ENTRY = {'POST': 19 * 60 + 25, 'ON': 3 * 60 + 15, 'PRE': 9 * 60}   # entry bar start (min of day) latest, = 30 min before session's last exit bar

lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

q = load_bars('QQQ', 'TRADES')
q = q[q.index < WALL].copy()                      # time wall (train): bar start < 2025-11-03 20:00 ET
P('QQQ TRADES bars', len(q), q.index.min(), q.index.max(), 'cycles', q['cycle'].nunique(), q.groupby('sess').size().to_dict())

# ---------- 1. price caliber: actual traded prices? ----------
rth = q[q.sess == 'RTH']
for col in ('close', 'low', 'high', 'open'):
    c = rth[col] * 100
    P(f'RTH {col}: share on 0.01 grid', round(float((np.abs(c - np.round(c)) < 1e-6).mean()), 4),
      ' by year', {y: round(float((np.abs(g * 100 - np.round(g * 100)) < 1e-6).mean()), 4) for y, g in rth[col].groupby(rth.index.year)})
ext = q[q.sess != 'RTH']
c = ext['low'] * 100
P('EXT low: share on 0.01 grid', round(float((np.abs(c - np.round(c)) < 1e-6).mean()), 4), ' by sess',
  {s: round(float((np.abs(g * 100 - np.round(g * 100)) < 1e-6).mean()), 4) for s, g in ext['low'].groupby(ext.sess)})
KNOWN = {'2023-09-29': 358.27, '2023-12-29': 409.52, '2024-06-28': 479.11, '2024-12-31': 511.23, '2025-06-30': 551.64}   # official closes from memory (unadjusted)
for d, v in KNOWN.items():
    g = rth[rth.index.normalize() == pd.Timestamp(d, tz='America/New_York')]
    if len(g):
        lc = g['close'].iloc[-1]
        P(f'  {d} last RTH bar close {lc:.2f} vs remembered official close {v:.2f}  dev {1e4 * (lc / v - 1):+.1f} bp  (bars {len(g)})')
    else:
        P(f'  {d} no RTH bars')
dc = rth.groupby('cycle')['close'].last()
P('daily last-RTH close: first', dc.index[0].date(), round(dc.iloc[0], 2), ' last', dc.index[-1].date(), round(dc.iloc[-1], 2), ' min', round(dc.min(), 2), dc.idxmin().date(), ' max', round(dc.max(), 2), dc.idxmax().date())
r = dc.pct_change().abs()
P('largest close-to-close moves (split / adjustment breakpoints would show here):', {str(k.date()): round(v * 100, 2) for k, v in r.sort_values().tail(5).items()})
# dividend-adjustment test: on ex-dividend dates nothing to see in unadjusted data; adjusted data = prices scaled by non-round factors -> off-grid

# ---------- 2. signal ----------
CLEAN_SLOTS = (4 * 60, 8 * 60, 8 * 60 + 5, 16 * 60, 16 * 60 + 5)   # venue-open / late-print slots: symmetric outlier wicks (see spec 2.2); high = low = close there
Q0 = q


def frame(clean):
    q = Q0.copy()
    t = q.index
    mins = (t.hour * 60 + t.minute).values
    q['mins'] = mins
    if clean:
        m = np.isin(mins, CLEAN_SLOTS)
        q.loc[m, 'high'] = q.loc[m, 'close']; q.loc[m, 'low'] = q.loc[m, 'close']
    isext = (q.sess != 'RTH').values
    lo, hi, cl = q['low'].values, q['high'].values, q['close'].values
    ts_ns = t.as_unit('ns').asi8
    n = len(q)
    ok = np.zeros(n, bool); R = np.full(n, np.nan); prevmin = np.full(n, np.nan); prevmin_c = np.full(n, np.nan)
    for i in range(NWIN - 1, n):
        j = i - NWIN + 1
        if not isext[j:i + 1].all():
            continue
        if (ts_ns[i] - ts_ns[j]) > 35 * 60 * 1e9:       # contiguous (the 03:50-04:00 venue gap is allowed)
            continue
        ok[i] = True
        R[i] = lo[i] / hi[j:i + 1].max() - 1
        prevmin[i] = lo[j:i].min()
        prevmin_c[i] = cl[j:i].min()
    q['ok'], q['R'], q['prevmin'], q['prevmin_c'] = ok, R, prevmin, prevmin_c
    # entry bar = next bar must start exactly 5 min later, be ext, and be early enough
    nxt = np.r_[ts_ns[1:], 0]
    nsess = np.array(list(q['sess'].values[1:]) + ['X'])
    nmins = np.r_[mins[1:], -1]
    elig = ok & ((nxt - ts_ns) == 5 * 60 * 1e9) & (nsess != 'RTH') & (nsess != 'X')
    le = np.array([LAST_ENTRY.get(s, -1) for s in nsess])
    ent_ok = np.where(nsess == 'ON', (nmins >= 20 * 60) | (nmins <= le), (nmins <= le))
    q['elig'] = elig & ent_ok
    q['esess'] = nsess
    # trailing same-session percentile of R (prior cycles only)
    cyc = np.array(sorted(q['cycle'].unique()))
    thr = {qq: pd.Series(np.nan, index=q.index) for qq in QS}
    for s in ('POST', 'ON', 'PRE'):
        g = q[(q.sess == s) & q.ok]
        by = {c: v.values for c, v in g.groupby('cycle')['R']}
        for ci, c in enumerate(cyc):
            if c not in by:
                continue
            prior = [by[x] for x in cyc[max(0, ci - LOOKQ):ci] if x in by]
            if len(prior) < MINQ:
                continue
            pool = np.concatenate(prior)
            idx = g.index[g['cycle'].values == c]
            for qq in QS:
                thr[qq].loc[idx] = np.percentile(pool, qq)
    for qq in QS:
        q[f'thr{qq}'] = thr[qq]
    return q


QRAW = frame(False)
q = frame(True)
P('\nbars: ext ok', int(q.ok.sum()), ' with threshold', int(q['thr5'].notna().sum()), ' eligible(entry) ', int((q.elig & q['thr5'].notna()).sum()),
  ' cycles with threshold', q.loc[q['thr5'].notna(), 'cycle'].nunique())
P('threshold (R, bp) median by sess (cleaned):', {qq: {s: round(float(q.loc[q.sess == s, f'thr{qq}'].median() * 1e4), 1) for s in ('POST', 'ON', 'PRE')} for qq in QS})
P('threshold (R, bp) median by sess (raw):', {qq: {s: round(float(QRAW.loc[QRAW.sess == s, f'thr{qq}'].median() * 1e4), 1) for s in ('POST', 'ON', 'PRE')} for qq in QS})


def events(qq, tol, off, touch='low', q=None):
    q = globals()['q'] if q is None else q
    """first-per-cycle event on grid 5k+off: bar t sharp (R<=thr), prior 5 bars' lows all > L+tol, low_t <= L+tol (no lower bound)."""
    pm = q['prevmin'].values if touch == 'low' else q['prevmin_c'].values
    x = q['low'].values if touch == 'low' else q['close'].values
    L = 5 * np.floor((pm - tol - off - 1e-9) / 5) + off          # highest grid level with L+tol < prevmin
    hit = (x <= L + tol + 1e-9) & (q['R'].values <= q[f'thr{qq}'].values) & q['elig'].values
    e = q[hit].copy()
    e['L'] = L[hit]; e['off'] = off
    e = e[~e['cycle'].duplicated()]
    return e


def sharp_all(qq):
    e = q[(q['R'] <= q[f'thr{qq}']) & q['elig']].copy()
    return e[~e['cycle'].duplicated()]


P('\n== count grid (first event per cycle; signal distribution only, no returns) ==')
P('q tol | ALL sharp | round5 (POST/ON/PRE by entry sess) | placebo2.5 | $1 union(off 1-4) ')
for qq in QS:
    a = sharp_all(qq)
    for tol in TOLS:
        r5 = events(qq, tol, 0.0); pl = events(qq, tol, 2.5)
        d1 = pd.concat([events(qq, tol, o) for o in (1.0, 2.0, 3.0, 4.0)]).sort_index()
        d1 = d1[~d1['cycle'].duplicated()]
        f = lambda e: f"{len(e)} ({(e.esess == 'POST').sum()}/{(e.esess == 'ON').sum()}/{(e.esess == 'PRE').sum()})"
        P(f'q{qq} tol{tol}: ALL {f(a)} | R5 {f(r5)} | PL {f(pl)} | D1 {f(d1)}')

# ---------- 3. frozen cell: event table + balance ----------
qq, tol = Q_MAIN, TOL_MAIN
rows = []
for off in OFFS:
    e = events(qq, tol, off); e['grid'] = f'off{off}'; rows.append(e)
e = events(qq, tol, 0.0, touch='close'); e['grid'] = 'off0.0_closetouch'; rows.append(e)
e = events(qq, tol, 2.5, touch='close'); e['grid'] = 'off2.5_closetouch'; rows.append(e)
e = events(qq, tol, 0.0, q=QRAW); e['grid'] = 'off0.0_raw'; rows.append(e)
e = events(qq, tol, 2.5, q=QRAW); e['grid'] = 'off2.5_raw'; rows.append(e)
a = sharp_all(qq); a['L'] = np.nan; a['off'] = np.nan; a['grid'] = 'ALL'; rows.append(a)
for q2, t2 in ((5, 0.25), (5, 0.05), (2, 0.10), (10, 0.10)):          # pre-declared sensitivity cells
    for off in (0.0, 2.5):
        e = events(q2, t2, off); e['grid'] = f'sens_q{q2}_tol{t2}_off{off}'; rows.append(e)
E = pd.concat(rows)
E['thr'] = E[f'thr{qq}']
E = E.reset_index().rename(columns={'ts': 'ts', 'index': 'ts'})
keep = ['ts', 'grid', 'off', 'L', 'cycle', 'sess', 'esess', 'R', 'thr', 'low', 'close', 'prevmin', 'volume']
E = E[keep]
E.to_parquet(os.path.join(OUT, 'events.parquet'))

P(f'\n== balance table, frozen cell q{qq} tol{tol} (bar t only) ==')
half = load_bars('TQQQ', 'BID_ASK'); half = half[half.index < WALL]
hb = (half['half'] / half['mid'] * 1e4)
for gname in ('off0.0', 'off2.5', 'D1', 'ALL', 'off0.0_closetouch', 'off2.5_closetouch', 'off0.0_raw', 'off2.5_raw'):
    if gname == 'D1':
        g = E[E.grid.isin(['off1.0', 'off2.0', 'off3.0', 'off4.0'])].sort_values('ts'); g = g[~g['cycle'].duplicated()]
    else:
        g = E[E.grid == gname]
    ent = pd.DatetimeIndex(g['ts']) + pd.Timedelta(minutes=5)
    h = hb.reindex(ent)
    held = (g['low'] >= g['L'] - tol).mean() if gname != 'ALL' else np.nan
    over = ((g['L'] + tol - g['low']) / g['low'] * 1e4).median() if gname != 'ALL' else np.nan
    yr = g['cycle'].dt.year.value_counts().sort_index().to_dict()
    P(f"{gname}: n {len(g)} | entry sess POST/ON/PRE {(g.esess == 'POST').sum()}/{(g.esess == 'ON').sum()}/{(g.esess == 'PRE').sum()} | year {yr} | "
      f"R mean {g.R.mean() * 1e4:.1f} med {g.R.median() * 1e4:.1f} bp | R/thr med {(g.R / g.thr).median():.2f} | price med {g.low.median():.1f} | "
      f"held(low>=L-tol) {held:.2f} | overshoot med {over:.1f} bp | close-low med {((g.close / g.low - 1) * 1e4).median():.1f} bp | "
      f"TQQQ entry-bar half-spread bp mean {h.mean():.2f} med {h.median():.2f} missing {int(h.isna().sum())}")
r5 = E[E.grid == 'off0.0']; pl = E[E.grid == 'off2.5']
P('cycles with both round5 and placebo events:', len(set(r5.cycle) & set(pl.cycle)), ' same bar:', len(set(r5.ts) & set(pl.ts)))
P('offset family n:', {o: int((E.grid == f'off{o}').sum()) for o in OFFS})
P('hour of event bar, round5:', r5['ts'].dt.hour.value_counts().sort_index().to_dict())
P('hour of event bar, placebo:', pl['ts'].dt.hour.value_counts().sort_index().to_dict())
# descriptive: where do sharp-drop bar lows sit modulo 5 (clustering of lows at the level = direct footprint of support)
P('minute-of-hour x hour of event bar (round5), top slots:', r5['ts'].dt.strftime('%H:%M').value_counts().head(8).to_dict())
P('ON bars: trades per 5-min bar median', float(Q0.loc[Q0.sess == 'ON', 'count'].median()), ' share with 0 trades', round(float((Q0.loc[Q0.sess == 'ON', 'count'] == 0).mean()), 3), '; round5 event bars count median by esess', r5.merge(Q0[['count']], left_on='ts', right_index=True).groupby('esess')['count'].median().to_dict())
sh = q[(q['R'] <= q['thr5']) & q.ok]
m = np.mod(sh['low'].values, 5)
P('sharp-drop bars (all, not first-per-cycle) n', len(sh), ' low mod 5 histogram, 0.5 bins centred on 0,0.5,..4.5:',
  np.histogram(np.mod(m + 0.25, 5), bins=np.arange(0, 5.01, 0.5))[0].tolist())
m1 = np.mod(sh['low'].values, 1)
P('  low mod 1 histogram, 0.1 bins centred on .0,.1,...9:', np.histogram(np.mod(m1 + 0.05, 1), bins=np.arange(0, 1.001, 0.1))[0].tolist())
open(os.path.join(OUT, 'build_report.txt'), 'w').write('\n'.join(lines) + '\n')
