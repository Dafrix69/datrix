"""P-0040 analyze: training-period returns for the 4 primary cells + report items (spec sections 3-7).
Reads src/proposer/P-0040_tables/legs.parquet (built train-only through levetf_common.load_bars)."""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0040_tables')
legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs = legs[legs['cycle'] < pd.Timestamp('2025-11-04')]            # time wall: first step after reading (entry 09:30 < 2025-11-03 20:00 ET)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
SEED, NB, DISP_MED = 40, 10000, 1.34
legs = legs[~legs['half_day']].copy()


def fills(d, k, e='e_', x='x_'):
    """long / short net returns per leg at fill parameter k; NaN if unfillable"""
    ok = np.ones(len(d), bool)
    for p in (e, x):
        h = d[p + 'half'] / d[p + 'mid']
        ok &= d[p + 'mid'].notna().values & (d[p + 'bid'] > 0).values & (h <= 0.02).values
    comm = 0.0 if k == 0 else 2 * np.maximum(1.0, 0.005 * 10000 / d['e_mid']) / 10000
    buy_e, sell_x = d[e + 'mid'] + k * d[e + 'half'], d[x + 'mid'] - k * d[x + 'half']
    sell_e, buy_x = d[e + 'mid'] - k * d[e + 'half'], d[x + 'mid'] + k * d[x + 'half']
    L = (sell_x / buy_e - 1 - comm).where(ok)
    S = (1 - buy_x / sell_e - comm).where(ok)
    return L, S


def cells(d, k, key='z', n_sel=2, e='e_', x='x_', ssr_skip=False):
    """per-cycle table: c1..c4, benchmarks, leg excesses"""
    d = d.dropna(subset=[key]).copy()
    d['L'], d['S'] = fills(d, k, e, x)
    nz = d.groupby('cycle')[key].transform('size')
    d = d[nz >= 5].copy()
    d['rk_hi'] = d.groupby('cycle')[key].rank(ascending=False, method='first')
    d['rk_lo'] = d.groupby('cycle')[key].rank(ascending=True, method='first')
    d['H'] = d['rk_hi'] <= n_sel; d['Lo'] = d['rk_lo'] <= n_sel
    rows = {}
    for cyc, g in d.groupby('cycle'):
        H, Lo = g[g['H']], g[g['Lo']]
        sH = H['S'].where(~H['ssr_prev']) if ssr_skip else H['S']
        sL = Lo['S'].where(~Lo['ssr_prev']) if ssr_skip else Lo['S']
        r = {}
        def ls(longs, shorts):
            if longs.notna().sum() == 0 or shorts.notna().sum() == 0:
                return np.nan
            return np.nanmean(np.r_[longs.values, shorts.values])
        r['c1'] = ls(Lo['L'], sH); r['c2'] = ls(H['L'], sL)
        r['c3'] = Lo['L'].mean(); r['c4'] = H['L'].mean()
        r['uL'] = g['L'].mean(); r['uS'] = g['S'].mean()
        r['b'] = 0.5 * (r['uL'] + r['uS'])
        r['disp'] = g[key].max() - g[key].min()
        r['unfill'] = int(g.loc[g['H'] | g['Lo'], 'L'].isna().sum())
        rows[cyc] = r
    t = pd.DataFrame(rows).T
    t['d1'] = t['c1'] - t['b']; t['d2'] = t['c2'] - t['b']
    t['d3'] = t['c3'] - t['uL']; t['d4'] = t['c4'] - t['uL']
    t['aL'] = t['c3'] - t['uL']; t['aS'] = t['uL'] - t['c4']      # C1 leg excesses (C2: negated)
    return t, d


def boot(s, alpha=(0.05, 0.0125), seed=SEED):
    """stationary block bootstrap over ISO weeks (circular, mean block 4 weeks); statistic = sum / count"""
    s = s.dropna()
    iso = s.index.isocalendar()
    wk = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
    u, inv = np.unique(wk, return_inverse=True)
    W = len(u)
    sums = np.bincount(inv, weights=s.values, minlength=W); cnts = np.bincount(inv, minlength=W)
    rng = np.random.default_rng(seed)
    start = rng.integers(0, W, size=(NB, W)); new = rng.random((NB, W)) < 0.25
    new[:, 0] = True
    idx = np.empty((NB, W), dtype=np.int64)
    idx[:, 0] = start[:, 0]
    for j in range(1, W):
        idx[:, j] = np.where(new[:, j], start[:, j], (idx[:, j - 1] + 1) % W)
    m = sums[idx].sum(1) / cnts[idx].sum(1)
    out = {'n': len(s), 'mean': s.mean()}
    for a in alpha:
        out[f'lo{a}'], out[f'hi{a}'] = np.quantile(m, [a / 2, 1 - a / 2])
    out['p'] = (m <= 0).mean()
    return out


def fmt(o):
    return 'n %d mean %+.1f  95%% [%+.1f, %+.1f]  98.75%% [%+.1f, %+.1f]  p %.3f' % (
        o['n'], o['mean'] * 1e4, o['lo0.05'] * 1e4, o['hi0.05'] * 1e4, o['lo0.0125'] * 1e4, o['hi0.0125'] * 1e4, o['p'])


T = {k: cells(legs, k) for k in (0, 0.5, 1)}
t05, d05 = T[0.5]
ncyc = len(t05)
print('eligible cycles', ncyc, t05.index.min().date(), t05.index.max().date(), '; unfillable selected legs', int(t05['unfill'].sum()))
half = t05.index[ncyc // 2]
print('half split at', half.date())

print('\n=== PRIMARY CELLS (bp per cycle) ===')
for c, dcol, nm in (('c1', 'd1', 'C1 reversal LS'), ('c2', 'd2', 'C2 continuation LS'), ('c3', 'd3', 'C3 reversal long-only'), ('c4', 'd4', 'C4 continuation long-only')):
    print(f'\n-- {nm}')
    for k in (0, 0.5, 1):
        print(f'  k {k}:   ', fmt(boot(T[k][0][c])))
    for k in (0, 0.5, 1):
        print(f'  D k {k}: ', fmt(boot(T[k][0][dcol])))
    a, b = t05[t05.index < half], t05[t05.index >= half]
    print('  halves k0.5: %+.1f / %+.1f ; D halves %+.1f / %+.1f' % (a[c].mean() * 1e4, b[c].mean() * 1e4, a[dcol].mean() * 1e4, b[dcol].mean() * 1e4))
    print('  by year k0.5:', (t05.groupby(t05.index.year)[c].mean() * 1e4).round(1).to_dict(), ' D:', (t05.groupby(t05.index.year)[dcol].mean() * 1e4).round(1).to_dict())
    s = t05[c].sort_values(ascending=False)
    print('  drop best 5 cycles k0.5: %+.1f ; win rate %.3f ; sd %.0f bp' % (s.iloc[5:].mean() * 1e4, (t05[c] > 0).mean(), t05[c].std() * 1e4))

print('\n=== unconditional (bp): equal-weight all-long uL / all-short uS / random-LS b ===')
for k in (0, 0.5, 1):
    x = T[k][0]
    print(f'  k {k}: uL %+.1f  uS %+.1f  b %+.1f' % (x['uL'].mean() * 1e4, x['uS'].mean() * 1e4, x['b'].mean() * 1e4))
print('  uL k0:', fmt(boot(T[0][0]['uL'])))

print('\n=== leg excesses (C1 orientation), k0 and k0.5 ===')
for k in (0, 0.5):
    x = T[k][0]
    print(f'  k {k}: A_L (low-z long - all long)', fmt(boot(x['aL'])))
    print(f'  k {k}: A_S (all long - high-z long)', fmt(boot(x['aS'])))

print('\n=== beta regression of C1 (k0) on equal-weight basket gross return ===')
x0 = T[0][0].dropna(subset=['c1', 'uL'])
B = np.polyfit(x0['uL'], x0['c1'], 1)
print('  beta %.3f  alpha %+.1f bp' % (B[0], B[1] * 1e4))

print('\n=== G6 per member: selected net - own every-day net, k0.5 (signed: long when in Lo, short when in H, C1 orientation) ===')
for s, g in d05.groupby('sym'):
    lo, hi = g[g['Lo']], g[g['H']]
    eL = lo['L'].mean() - g['L'].mean(); eS = hi['S'].mean() - g['S'].mean()
    n1, n2 = lo['L'].notna().sum(), hi['S'].notna().sum()
    comb = (eL * n1 + eS * n2) / (n1 + n2)
    print(f'  {s}: long-when-low n {n1} excess %+.1f ; short-when-high n {n2} excess %+.1f ; combined C1 %+.1f (C2 %+.1f) ; own all-long k0.5 %+.1f' % (
        eL * 1e4, eS * 1e4, comb * 1e4, -comb * 1e4, g['L'].mean() * 1e4))
print('  long-only C3 per member (long-when-low excess) and C4 (long-when-high excess):')
for s, g in d05.groupby('sym'):
    print(f'  {s}: C3 %+.1f  C4 %+.1f' % ((g[g['Lo']]['L'].mean() - g['L'].mean()) * 1e4, (g[g['H']]['L'].mean() - g['L'].mean()) * 1e4))

print('\n=== REPORT: dose split on z range (>= 1.34 vs <) ===')
for k in (0, 0.5):
    x = T[k][0]
    hi, lo = x[x['disp'] >= DISP_MED], x[x['disp'] < DISP_MED]
    print(f'  k {k} wide : c1', fmt(boot(hi['c1'])), '| d3 %+.1f d4 %+.1f' % (hi['d3'].mean() * 1e4, hi['d4'].mean() * 1e4))
    print(f'  k {k} tight: c1', fmt(boot(lo['c1'])), '| d3 %+.1f d4 %+.1f' % (lo['d3'].mean() * 1e4, lo['d4'].mean() * 1e4))

print('\n=== REPORT: variants (k0 / k0.5 mean bp of c1, c2; D of c3, c4 at k0.5) ===')
def line(nm, **kw):
    a, _ = cells(legs, 0, **kw); b, _ = cells(legs, 0.5, **kw)
    print(f'  {nm}: n {len(b)} c1 k0 %+.1f k0.5 %+.1f | c2 k0.5 %+.1f | d3 %+.1f d4 %+.1f | c1 k0.5 ' % (
        a['c1'].mean() * 1e4, b['c1'].mean() * 1e4, b['c2'].mean() * 1e4, b['d3'].mean() * 1e4, b['d4'].mean() * 1e4) + fmt(boot(b['c1'])))
line('base')
line('rank by r/L', key='r_on_lev')
line('3 vs 3', n_sel=3)
line('exit 16:00 bar', x='x16_')
line('entry 09:35 bar', e='e935_')
line('SSR short legs skipped', ssr_skip=True)

t05.to_csv(os.path.join(OUT, 'cycles_k05.csv')); T[0][0].to_csv(os.path.join(OUT, 'cycles_k0.csv')); T[1][0].to_csv(os.path.join(OUT, 'cycles_k1.csv'))
