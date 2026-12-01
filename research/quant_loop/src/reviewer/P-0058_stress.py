"""P-0058 review: independent re-implementation + stress tests (reviewer; checks only, no new rules).

Usage: python -I P-0058_stress.py [--with-gap-files]
Default reads ONLY the monthly files (gap_*.parquet excluded) so numbers are reproducible against V-0058,
which was computed before the gap back-fill.

What it does (train = cycles <= 2025-11-03, test = 2025-11-04 .. 2026-11-06):
 1. reproduce V-0058 cell A (k0 / k0.5) with the validator's handling ('orig')
 2. 'gapinv': missing weekday (non-holiday) sessions and the following session are invalid
    (no signal, not in the rolling window)  -> brief's main convention
 3. alternative price conventions that do not use the 12:00-12:05 time-weighted entry bar
 4. dose / threshold contrast, by year
 5. payoff shape: streaks, drawdown, months
 6. spreads on trigger days, entry-bar drift
"""
import os, sys, glob
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')

WITH_GAP = '--with-gap-files' in sys.argv
ROOT = os.path.expanduser('~/Data/tws_etf')
TZ = 'America/New_York'
END = pd.Timestamp('2026-11-07', tz=TZ)
SPLIT_TT = pd.Timestamp('2025-11-04')
SYMS = ['TQQQ', 'SOXL']
HALF = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03', '2025-11-28', '2025-12-24'])
FOMC = pd.to_datetime(['2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01',
                       '2024-06-12', '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19',
                       '2025-05-07', '2025-06-18', '2025-07-30', '2025-09-17', '2025-10-29', '2025-12-10', '2026-01-28',
                       '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28'])
HOLI = pd.to_datetime(['2023-07-04', '2023-09-04', '2023-11-23', '2023-12-25', '2024-01-01', '2024-01-15', '2024-02-19',
                       '2024-03-29', '2024-05-27', '2024-06-19', '2024-07-04', '2024-09-02', '2024-11-28', '2024-12-25',
                       '2025-01-01', '2025-01-09', '2025-01-20', '2025-02-17', '2025-04-18', '2025-05-26', '2025-06-19',
                       '2025-07-04', '2025-09-01', '2025-11-27', '2025-12-25', '2026-01-01', '2026-01-19', '2026-02-16',
                       '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07'])
NB, SEED = 10000, 5801


def load(sym, what):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    if not WITH_GAP:
        fs = [f for f in fs if not os.path.basename(f).startswith('gap_')]
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(TZ)
    d = d[d['ts'] < END].drop_duplicates('ts').sort_values('ts')
    mins = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    d = d[(mins >= 570) & (mins < 960)].copy()
    d['day'] = d['ts'].dt.tz_localize(None).dt.normalize()
    d['hm'] = d['ts'].dt.strftime('%H:%M')
    return d


def table(sym, gapinv):
    tr, ba = load(sym, 'TRADES'), load(sym, 'BID_ASK')
    nba = ba.groupby('day').size()
    full = nba.index[(nba >= 70) & ~nba.index.isin(HALF)]
    cal = pd.bdate_range(nba.index.min(), nba.index.max()); cal = cal[~cal.isin(HOLI)]
    ntr = tr.groupby('day').size()
    missing = cal[~cal.isin(nba.index[nba >= 70]) | ~cal.isin(ntr.index[ntr >= 70])]
    cl = tr.pivot_table(index='day', columns='hm', values='close', aggfunc='first')
    op = tr.pivot_table(index='day', columns='hm', values='open', aggfunc='first')
    g = pd.DataFrame(index=full)
    prev = cl['15:55'].reindex(full).shift(1)
    g['m'] = cl['11:55'].reindex(full) / prev - 1
    bad = pd.DatetimeIndex([])
    if gapinv:
        nxt = [full[full > d][0] for d in missing if (full > d).any()]
        bad = pd.DatetimeIndex(sorted(set(nxt) | set(missing)))
        g.loc[g.index.isin(bad), 'm'] = np.nan
    a = g['m'].abs().dropna()
    g['q'] = a.rolling(60, min_periods=60).quantile(0.80).shift(1).reindex(full)
    g['ok'] = g['m'].notna() & g['q'].notna() & ~full.isin(FOMC)
    g['trig'] = g['ok'] & (g['m'].abs() >= g['q'])
    g['d'] = np.sign(g['m'])
    for hm in ('11:55', '12:00', '12:05', '13:55', '14:00', '14:05'):
        b = ba[ba['hm'] == hm].drop_duplicates('day').set_index('day').reindex(full)
        g['mid' + hm] = (b['open'] + b['close']) / 2; g['hs' + hm] = (b['close'] - b['open']) / 2
        g['tc' + hm] = cl[hm].reindex(full); g['to' + hm] = op[hm].reindex(full)
    return g, missing, bad


def ba_ret(g, e, x, k):
    """direction-following return, BID_ASK bars e -> x, k x half-spread, IBKR fixed commission (0 if k == 0)."""
    me, he, mx, hx = g['mid' + e], g['hs' + e], g['mid' + x], g['hs' + x]
    good = me.notna() & mx.notna() & (he >= 0) & (hx >= 0) & (he / me <= 0.02) & (hx / mx <= 0.02)
    be, se, bx, sx = me + k * he, me - k * he, mx + k * hx, mx - k * hx
    f = (lambda px: np.maximum(1.0, 0.005 * 1e4 / px) / 1e4) if k > 0 else (lambda px: 0.0 * px)
    L = sx / be - 1 - 2 * f(be); S = 1 - bx / se - 2 * f(se)
    return pd.Series(np.where(g['d'] > 0, L, S), index=g.index).where(good), L.where(good)


def px_ret(g, ce, cx):
    L = g[cx] / g[ce] - 1
    return pd.Series(np.where(g['d'] > 0, L, -L), index=g.index), L


class Boot:
    def __init__(self, days):
        self.W = np.array(sorted(set(self.wk(days)))); self.NW = len(self.W); self.P = {w: i for i, w in enumerate(self.W)}
        rng = np.random.default_rng(SEED)
        I = np.empty((NB, self.NW), dtype=np.int64); I[:, 0] = rng.integers(0, self.NW, NB)
        r = rng.random((NB, self.NW)) < 0.25; z = rng.integers(0, self.NW, (NB, self.NW))
        for j in range(1, self.NW):
            I[:, j] = np.where(r[:, j], z[:, j], (I[:, j - 1] + 1) % self.NW)
        self.I = I

    @staticmethod
    def wk(idx):
        iso = pd.DatetimeIndex(idx).isocalendar()
        return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values

    def bm(self, s):
        s = s.dropna(); num = np.zeros(self.NW); den = np.zeros(self.NW)
        p = np.array([self.P[w] for w in self.wk(s.index)]); np.add.at(num, p, s.values); np.add.at(den, p, 1.0)
        d = den[self.I].sum(1); return num[self.I].sum(1) / np.where(d > 0, d, np.nan)

    def st(self, s):
        s = s.dropna(); b = self.bm(s)
        return '%+7.2f [%+7.2f, %+7.2f] p1 %.4f n %d' % (s.mean() * 1e4, np.nanpercentile(b, 2.5) * 1e4, np.nanpercentile(b, 97.5) * 1e4, np.nanmean(b <= 0), len(s))

    def diff(self, a, b):
        x = self.bm(a) - self.bm(b)
        return '%+7.2f [%+7.2f, %+7.2f] p1 %.4f' % ((a.dropna().mean() - b.dropna().mean()) * 1e4, np.nanpercentile(x, 2.5) * 1e4, np.nanpercentile(x, 97.5) * 1e4, np.nanmean(x <= 0))


def basket(G, col, mask='trig'):
    """per-day equal-weight mean over members with mask true."""
    parts = []
    for s in SYMS:
        g = G[s]; parts.append(g[col].where(g[mask]).rename(s))
    return pd.concat(parts, axis=1).mean(axis=1, skipna=True)


def period(s, which):
    return s[s.index < SPLIT_TT] if which == 'train' else s[s.index >= SPLIT_TT]


def conc(v):
    v = v.dropna().sort_values()
    return 'median %+.1f win %.1f%% sd %.0f | drop best 1/3/5/10: %+.1f %+.1f %+.1f %+.1f' % (
        v.median() * 1e4, 100 * (v > 0).mean(), v.std() * 1e4, *[v.iloc[:-n].mean() * 1e4 for n in (1, 3, 5, 10)])


print('gap files included:', WITH_GAP)
for mode in ('orig', 'gapinv'):
    G = {}
    for s in SYMS + ['SOXS']:
        g, missing, bad = table(s, mode == 'gapinv')
        if mode == 'orig':
            print(s, 'missing weekday sessions:', [str(d.date()) for d in missing])
        g['below'] = g['ok'] & ~g['trig'] & (g['m'] != 0); g['all'] = g['ok'] & (g['m'] != 0)
        for nm, (e, x) in dict(main=('12:00', '14:00'), skip=('12:05', '14:00'), skip2=('12:05', '14:05')).items():
            for k in (0.0, 0.5, 1.0):
                g['%s_k%s' % (nm, k)], g['%sL_k%s' % (nm, k)] = ba_ret(g, e, x, k)
        g['tc_end'], _ = px_ret(g, 'tc12:00', 'tc14:00')      # last trade 12:05:00 -> last trade 14:05:00
        g['tc_inst'], _ = px_ret(g, 'tc11:55', 'tc13:55')     # last trade 12:00:00 -> last trade 14:00:00
        g['to_open'], _ = px_ret(g, 'to12:00', 'to14:00')     # first trade after 12:00 -> first trade after 14:00
        g['drift_in'] = g['d'] * (g['mid12:00'] / g['tc11:55'] - 1)   # signal price -> assumed entry mid, along d
        g['drift_out'] = g['d'] * (g['mid14:00'] / g['tc13:55'] - 1)
        g['drift_bar'] = g['d'] * (g['mid12:05'] / g['mid12:00'] - 1)
        G[s] = g
    # SOXS long leg for cell B (signal from SOXL)
    gs = G['SOXS'].reindex(G['SOXL'].index)
    for k in (0.5, 1.0):
        _, Lx = ba_ret(gs.assign(d=1.0), '12:00', '14:00', k)
        G['SOXL']['soxsL_k%s' % k] = Lx
    for per in ('train', 'test'):
        days = sorted(set().union(*[set(period(G[s]['m'], per).index) for s in SYMS]))
        B = Boot(days)
        P = lambda s: period(s, per)
        print('\n==== mode %s | %s | weeks %d ====' % (mode, per, B.NW))
        A5 = P(basket(G, 'main_k0.5'))
        print('tradeable days %d | triggered %d | TQQQ trig %d SOXL trig %d' % (
            int(P(pd.concat([G[s]['ok'] for s in SYMS], axis=1).any(axis=1)).sum()), A5.notna().sum(),
            int(P(G['TQQQ']['trig']).sum()), int(P(G['SOXL']['trig']).sum())))
        for k in (0.0, 0.5, 1.0):
            print('A main  BA12:00->BA14:00 k%.1f: %s' % (k, B.st(P(basket(G, 'main_k%s' % k)))))
        print('   conc k0.5:', conc(A5))
        hs = SPLIT_TT if per == 'train' else pd.Timestamp('2026-05-06'); hs = pd.Timestamp('2024-09-01') if per == 'train' else hs
        print('   halves k0.5: %+.1f (n %d) / %+.1f (n %d)' % (A5[A5.index < hs].mean() * 1e4, A5[A5.index < hs].notna().sum(), A5[A5.index >= hs].mean() * 1e4, A5[A5.index >= hs].notna().sum()))
        for s in SYMS:
            print('   %s k0.5: %s' % (s, B.st(P(G[s]['main_k0.5'].where(G[s]['trig'])))))
        up = pd.concat([G[s]['main_k0.5'].where(G[s]['trig'] & (G[s]['d'] > 0)).rename(s) for s in SYMS], axis=1).mean(axis=1)
        dn = pd.concat([G[s]['main_k0.5'].where(G[s]['trig'] & (G[s]['d'] < 0)).rename(s) for s in SYMS], axis=1).mean(axis=1)
        print('   long leg k0.5: %s' % B.st(P(up))); print('   short leg k0.5: %s' % B.st(P(dn)))
        # cell B (long-only expression)
        for k in (0.5, 1.0):
            cols = [G['TQQQ']['mainL_k%s' % k].where(G['TQQQ']['trig'] & (G['TQQQ']['d'] > 0)).rename('TQQQ'),
                    G['SOXL']['mainL_k%s' % k].where(G['SOXL']['trig'] & (G['SOXL']['d'] > 0)).rename('SOXL'),
                    G['SOXL']['soxsL_k%s' % k].where(G['SOXL']['trig'] & (G['SOXL']['d'] < 0)).rename('SOXS')]
            Bc = pd.concat(cols, axis=1)
            print('B long-only k%.1f: %s' % (k, B.st(P(Bc.mean(axis=1)))))
            if k == 0.5:
                print('   B conc:', conc(P(Bc.mean(axis=1))))
                print('   B buy TQQQ/SOXL legs only: %s' % B.st(P(Bc[['TQQQ', 'SOXL']].mean(axis=1))))
                print('   B SOXS leg only: %s' % B.st(P(Bc['SOXS'])))
        print('-- alternative price conventions (trigger days) --')
        print('skip entry bar BA12:05->BA14:00 k0  : %s' % B.st(P(basket(G, 'skip_k0.0'))))
        print('skip entry bar BA12:05->BA14:00 k0.5: %s' % B.st(P(basket(G, 'skip_k0.5'))))
        print('BA12:05->BA14:05 k0.5               : %s' % B.st(P(basket(G, 'skip2_k0.5'))))
        print('last trade 12:05:00 -> 14:05:00 gross: %s' % B.st(P(basket(G, 'tc_end'))))
        print('last trade 12:00:00 -> 14:00:00 gross: %s' % B.st(P(basket(G, 'tc_inst'))))
        print('first trade >=12:00 -> >=14:00 gross : %s' % B.st(P(basket(G, 'to_open'))))
        print('drift signal px(11:55 close) -> TW mid 12:00-05 along d: %s' % B.st(P(basket(G, 'drift_in'))))
        print('drift 13:55 close -> TW mid 14:00-05 along d           : %s' % B.st(P(basket(G, 'drift_out'))))
        print('drift TW mid 12:00-05 -> TW mid 12:05-10 along d       : %s' % B.st(P(basket(G, 'drift_bar'))))
        print('-- threshold contrast (follow m) --')
        T0, T5 = P(basket(G, 'main_k0.0')), A5
        b0, b5 = P(basket(G, 'main_k0.0', 'below')), P(basket(G, 'main_k0.5', 'below'))
        a0 = P(basket(G, 'main_k0.0', 'all'))
        print('below threshold k0: %s' % B.st(b0)); print('every day k0      : %s' % B.st(a0))
        print('below threshold skip-bar k0: %s' % B.st(P(basket(G, 'skip_k0.0', 'below'))))
        print('triggered - below k0  : %s' % B.diff(T0, b0)); print('triggered - below k0.5: %s' % B.diff(T5, b5))
        for y, v in a0.groupby(a0.index.year):
            w = b0[b0.index.year == y]; t = T0[T0.index.year == y]
            print('   %d: every day %+.1f (n %d) | below %+.1f (n %d) | triggered %+.1f (n %d)' % (y, v.mean() * 1e4, v.notna().sum(), w.mean() * 1e4, w.notna().sum(), t.mean() * 1e4, t.notna().sum()))
        print('-- payoff shape, A k0.5 --')
        v = A5.dropna().sort_index(); c = (v * 1e4).cumsum(); dd = c - c.cummax()
        run = best = 0; cur = worst = 0.0
        for x in v.values:
            run = run + 1 if x <= 0 else 0; best = max(best, run)
        print('sum %+.0f bp | max drawdown %.0f bp (trough %s) | longest losing streak %d trades | worst 10-trade sum %+.0f | worst 20-trade sum %+.0f' % (
            c.iloc[-1], dd.min(), dd.idxmin().date(), best, (v * 1e4).rolling(10).sum().min(), (v * 1e4).rolling(20).sum().min()))
        mo = (v * 1e4).groupby(v.index.to_period('M')).agg(['size', 'sum'])
        print('months: %d with trades, %d negative; worst month %+.0f, best %+.0f; top-10 days sum %+.0f of %+.0f' % (
            len(mo), (mo['sum'] < 0).sum(), mo['sum'].min(), mo['sum'].max(), (v.sort_values().iloc[-10:] * 1e4).sum(), c.iloc[-1]))
        print('-- spreads on trigger legs (bp of mid; mean / median / p90) and bar volume --')
        for s in SYMS + ['SOXS']:
            g = G[s] if s != 'SOXS' else G['SOXS'].reindex(G['SOXL'].index)
            msk = G[s]['trig'] if s != 'SOXS' else (G['SOXL']['trig'] & (G['SOXL']['d'] < 0))
            for hm in ('12:00', '14:00'):
                h = P((g['hs' + hm] / g['mid' + hm]).where(msk)).dropna() * 1e4
                print('   %s %s half-spread: mean %.2f median %.2f p90 %.2f max %.2f (n %d) | mid price median %.2f' % (s, hm, h.mean(), h.median(), h.quantile(.9), h.max(), len(h), P(g['mid' + hm].where(msk)).median()))
        if mode == 'gapinv' and per == 'test':
            out = pd.DataFrame({'A_k0': T0, 'A_k05': T5})
            out.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'P-0058_stress_test_daily_gapinv%s.csv' % ('_withgap' if WITH_GAP else '')))
    if mode == 'orig':
        for s in SYMS:
            g = G[s]; print(s, '2026-07-02 / 2025-12-02 signal rows (orig):')
            print(g.loc[g.index.isin(pd.to_datetime(['2025-12-02', '2026-07-02'])), ['m', 'q', 'trig', 'main_k0.5']].to_string())
