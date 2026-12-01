"""P-0040 build: one row per (symbol, cycle) with the overnight signal and the entry / exit quote bars.
Spec: proposals/P-0040.md sections 2-4. Reads only through levetf_common.load_bars (train only).
This script computes NO returns of the 09:30-16:00 window; with --prelook it prints signal / cost / calendar
statistics only (allowed before the spec is frozen). Returns are computed in P-0040_analyze.py.
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars  # noqa: E402

OUT = os.path.join(HERE, 'P-0040_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
SYMS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
# exchange early closes (13:00 ET), known in advance from the NYSE calendar; excluded cycles
HALF = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03',
                       '2025-11-28', '2025-12-24', '2026-07-02'])
SIG_WIN, SIG_MIN = 60, 20
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)


def hm(idx):
    return idx.hour * 60 + idx.minute


def at(df, minute, cols, prefix):
    x = df[hm(df.index) == minute].set_index('cycle')[cols]
    x.columns = [prefix + c for c in cols]
    return x


def lev(sym, cyc):
    """leverage multiple on a cycle (report item only; the primary signal does not use it)"""
    if sym in ('TQQQ', 'SOXL'):
        return 3.0
    if sym == 'TSLL':
        return 1.5 if cyc < pd.Timestamp('2024-04-02') else 2.0
    if sym in ('NVDL', 'CONL'):
        return 1.5 if cyc < pd.Timestamp('2024-02-01') else 2.0
    return 2.0


def build(sym):
    tr = load_bars(sym, 'TRADES'); tr = tr[tr.index < WALL]          # time wall: first step after reading
    ba = load_bars(sym, 'BID_ASK'); ba = ba[ba.index < WALL]         # time wall: first step after reading
    m = hm(tr.index)
    rth = tr[(m >= 570) & (m < 960)]
    d = pd.DataFrame({'n_rth': rth.groupby('cycle').size()})
    d['half_day'] = d.index.isin(HALF)
    last_full = rth.groupby('cycle')['close'].last()
    last_half = rth[hm(rth.index) < 780].groupby('cycle')['close'].last()
    d['sess_close'] = np.where(d['half_day'], last_half.reindex(d.index), last_full.reindex(d.index))
    d['last_rth_min'] = rth.groupby('cycle').apply(lambda x: hm(x.index).max())
    d['prev_close'] = d['sess_close'].shift(1)
    # signal price: close of the last pre-market TRADES bar starting 09:00 ... 09:25 (staleness cap 30 min)
    pre = tr[(m >= 540) & (m < 570)]
    d['p_sig'] = pre.groupby('cycle')['close'].last()
    d['p_sig_min'] = pre.groupby('cycle').apply(lambda x: hm(x.index).max())
    d['r_on'] = d['p_sig'] / d['prev_close'] - 1
    # own-volatility standardisation: trailing 60-cycle std of own overnight returns, excluding today
    d['sigma'] = d['r_on'].shift(1).rolling(SIG_WIN, min_periods=SIG_MIN).std()
    d['z'] = d['r_on'] / d['sigma']
    d['lev'] = [lev(sym, c) for c in d.index]
    d['r_on_lev'] = d['r_on'] / d['lev']                              # report-only alternative
    day_low = rth.groupby('cycle')['low'].min()
    d['ssr_prev'] = (day_low <= 0.9 * d['prev_close']).shift(1).fillna(False).astype(bool)   # Rule 201 carried over
    cols = ['bid', 'ask', 'mid', 'half']
    d = d.join(at(ba, 570, cols, 'e_')).join(at(ba, 955, cols, 'x_'))
    d = d.join(at(ba, 575, cols, 'e935_')).join(at(ba, 960, cols, 'x16_'))   # report-only alternatives (spec section 6)
    d = d.join(at(tr, 955, ['close'], 't1555_')).join(at(tr, 570, ['open'], 't0930_'))
    d['sym'] = sym
    return d.reset_index()


if __name__ == '__main__':
    legs = pd.concat([build(s) for s in SYMS], ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'), index=False)
    print('rows', len(legs), 'cycles', legs['cycle'].nunique(), legs['cycle'].min(), legs['cycle'].max())

    if '--prelook' in sys.argv:
        print('\n=== PRELOOK: signal / calendar / cost statistics only (no window returns) ===')
        for s in SYMS:
            x = legs[legs['sym'] == s]
            print(f'\n-- {s}: cycles {len(x)} first {x["cycle"].min().date()}, half days in data:', [str(c.date()) for c in x[x['half_day']]['cycle']])
            short = x[(x['last_rth_min'] < 955) & ~x['half_day']]
            print('  non-half cycles whose last RTH bar < 15:55:', [(str(c.date()), int(v)) for c, v in zip(short['cycle'], short['last_rth_min'])][:12])
            e = x[~x['half_day'] & x['prev_close'].notna()]
            print('  eligible', len(e), 'p_sig missing', int(e['p_sig'].isna().sum()), 'signal bar not 09:25:', int((e['p_sig_min'] < 565).sum()),
                  'z missing', int(e['z'].isna().sum()))
            print('  r_on %%: mean %.3f std %.3f |r| q50 %.2f q90 %.2f ; sigma %% median %.2f ; P(r_on>0) %.3f' % (
                e['r_on'].mean() * 100, e['r_on'].std() * 100, e['r_on'].abs().median() * 100, e['r_on'].abs().quantile(.9) * 100,
                e['sigma'].median() * 100, (e['r_on'] > 0).mean()))
            print('  |r_on| > 20 %:', [(str(c.date()), round(v, 3)) for c, v in zip(e['cycle'][e['r_on'].abs() > 0.2], e['r_on'][e['r_on'].abs() > 0.2])])
            for p, nm in (('e_', '09:30 bar'), ('x_', '15:55 bar')):
                h = e[p + 'half'] / e[p + 'mid'] * 1e4
                bad = e[p + 'mid'].isna() | (e[p + 'bid'] <= 0) | (h > 200)
                print(f'  {nm}: missing {int(e[p + "mid"].isna().sum())}, unfillable {int(bad.sum())}, half-spread bp median %.2f mean %.2f p90 %.2f' % (h.median(), h.mean(), h.quantile(.9)))
            px = e['e_mid']
            print('  entry mid price: min %.2f median %.2f max %.2f' % (px.min(), px.median(), px.max()),
                  '; commission bp per side mean %.2f' % (np.maximum(1.0, 0.005 * 10000 / px) / 10000 * 1e4).mean())
            print('  SSR carried over from previous day:', int(e['ssr_prev'].sum()))
            r = (x['t1555_close'] / x['x_mid'] - 1).abs()
            print('  TRADES 15:55 close vs BID_ASK 15:55 mid |ratio-1| > 2 %% on %d days' % int((r > 0.02).sum()))
        # cross-section statistics
        e = legs[~legs['half_day']].dropna(subset=['z'])
        nz = e.groupby('cycle').size()
        print('\ncycles by number of members with z:', nz.value_counts().sort_index().to_dict())
        full = e[e['cycle'].isin(nz[nz >= 5].index)]
        g = full.groupby('cycle')
        disp = g['z'].max() - g['z'].min()
        print('eligible cycles (>= 5 members with z): %d, %s .. %s' % (g.ngroups, full['cycle'].min().date(), full['cycle'].max().date()))
        print('z range (max - min) quantiles:', disp.quantile([.1, .25, .5, .75, .9]).round(3).tolist())
        zw = full.pivot(index='cycle', columns='sym', values='z')
        print('mean pairwise corr of r_on z-scores: %.3f' % zw.corr().where(~np.eye(len(zw.columns), dtype=bool)).stack().mean())
        rk = zw.rank(axis=1, ascending=False)
        print('share of cycles in top-2 (highest z):', (rk <= 2).mean().round(3).to_dict())
        print('share of cycles in bottom-2 (lowest z):', zw.rank(axis=1).le(2).mean().round(3).to_dict())
        # overlap with leverage-normalised ranking (report-only alternative)
        lw = full.pivot(index='cycle', columns='sym', values='r_on_lev')
        same_top = ((rk <= 2) & (lw.rank(axis=1, ascending=False) <= 2)).sum(axis=1)
        print('top-2 overlap z vs r/L ranking: mean %.2f of 2' % same_top.mean())
        print('cycles per year:', full.groupby(full['cycle'].dt.year)['cycle'].nunique().to_dict())
