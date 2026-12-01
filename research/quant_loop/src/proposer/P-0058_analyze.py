"""P-0058 training-period reproduction + description (spec proposals/P-0058.md sections 2-5, written before this ran).
Pre-noon momentum: m = close(11:55) / previous full day's close(15:55) - 1 on TRADES; |m| >= own trailing-60-day 80th pct of |m|;
enter the 12:00 BID_ASK bar in the direction of m, exit the 14:00 bar. Basket TQQQ + SOXL.
Independent of P-0052_analyze.py (long-format trade table; nothing imported from it).
Data only via levetf_common.load_bars (train only); the wall is re-asserted as the first step after each read.
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0058_tables'); os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']; INV = {'SOXL': 'SOXS'}
LOOK, PCT, MCELLS, NB, SEED = 60, 0.80, 2, 10000, 58
SPLIT = pd.Timestamp('2024-09-01')
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
FOMC = pd.to_datetime(['2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01', '2024-06-12',
                       '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19', '2025-05-07', '2025-06-18',
                       '2025-07-30', '2025-09-17', '2025-10-29'])
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60); pd.set_option('display.max_rows', 200)


def read(sym):
    ba = load_bars(sym, 'BID_ASK'); ba = ba[ba.index < WALL]          # time wall (also inside load_bars)
    tr = load_bars(sym, 'TRADES'); tr = tr[tr.index < WALL]           # time wall
    ba = ba[ba['sess'] == 'RTH'].copy(); tr = tr[tr['sess'] == 'RTH'].copy()
    ba['hm'] = ba.index.strftime('%H:%M'); tr['hm'] = tr.index.strftime('%H:%M')
    return ba, tr


def quote(ba, hm, days):
    q = ba[ba['hm'] == hm].drop_duplicates('cycle').set_index('cycle')[['bid', 'mid', 'half']].reindex(days)
    ok = q['mid'].notna() & q['half'].notna() & (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)
    return q['mid'], q['half'], ok


def fee(px, mode):
    return 1e-4 if mode == 'min' else np.maximum(1.0, 0.005 * 1e4 / px) / 1e4


def rets(ba, days, k, x='14:00', mode='main'):
    """long and short return per day (NaN if either bar unfillable)."""
    me, he, oe = quote(ba, '12:00', days); mx, hx, ox = quote(ba, x, days)
    buy_e, sell_e = me + k * he, me - k * he
    buy_x, sell_x = mx + k * hx, mx - k * hx
    cl = fee(buy_e, mode) + fee(sell_x, mode) if k > 0 else 0.0
    cs = fee(sell_e, mode) + fee(buy_x, mode) if k > 0 else 0.0
    good = oe & ox
    return (sell_x / buy_e - 1 - cl).where(good), (1 - buy_x / sell_e - cs).where(good)


RAW = {s: read(s) for s in SYMS + ['SOXS']}
INFO = {}


def sig_table(sym, true_prev=False):
    """per full day: m, q, tradeable flag, trig, Rule-201 flag."""
    ba, tr = RAW[sym]
    cnt = ba.groupby('cycle').size()
    full = cnt.index[(cnt >= 70) & ~cnt.index.isin(HALF_DAYS)]
    INFO[sym] = dict(cycles=len(cnt), half=int(cnt.index.isin(HALF_DAYS).sum()), short=int(((cnt < 70) & ~cnt.index.isin(HALF_DAYS)).sum()), full=len(full))
    c1155 = tr[tr['hm'] == '11:55'].drop_duplicates('cycle').set_index('cycle')['close'].reindex(full)
    c1555 = tr[tr['hm'] == '15:55'].drop_duplicates('cycle').set_index('cycle')['close'].reindex(full)
    last = tr.groupby('cycle')['close'].last()                       # last RTH trade of every session incl. half days
    prev_true = last.shift(1)
    prev = prev_true.reindex(full) if true_prev else c1555.shift(1)
    m = c1155 / prev - 1
    a = m.abs().dropna()
    q = a.rolling(LOOK, min_periods=LOOK).quantile(PCT).shift(1).reindex(full)
    ok = m.notna() & q.notna() & ~full.isin(FOMC)
    # Rule 201 flag (approx.): morning low <= 0.9 x previous regular close, or previous session triggered at any time
    low_am = tr[tr['hm'] < '12:00'].groupby('cycle')['low'].min()
    low_day = tr.groupby('cycle')['low'].min()
    hit_day = low_day <= 0.9 * prev_true
    ssr = ((low_am <= 0.9 * prev_true.reindex(low_am.index)) | hit_day.shift(1).reindex(low_am.index).fillna(False)).reindex(full).fillna(False)
    return pd.DataFrame(dict(m=m, q=q, ok=ok, trig=ok & (m.abs() >= q), ssr=ssr, nosig=m.isna()), index=full)


def trades(k, x='14:00', mode='main', true_prev=False, thr='trig'):
    """long-format legs. cell A: dir*instrument itself. Also carries the SOXS leg for cell B."""
    rows = []
    for s in SYMS:
        g = sig_table(s, true_prev)
        L, S = rets(RAW[s][0], g.index, k, x, mode)
        t = g[g['ok']].copy(); t['sym'] = s; t['L'] = L[t.index]; t['S'] = S[t.index]
        if s in INV:
            Li, _ = rets(RAW[INV[s]][0], g.index, k, x, mode); t['Linv'] = Li[t.index]
        else:
            t['Linv'] = np.nan
        t['d'] = np.sign(t['m'])
        if thr == 'trig':
            t['act'] = t['trig']
        elif thr == 'all':
            t['act'] = t['m'] != 0
        elif thr == 'below':
            t['act'] = ~t['trig'] & (t['m'] != 0)
        t['rA'] = np.where(t['d'] > 0, t['L'], t['S'])
        t['rA'] = t['rA'].where(t['act'])
        t['ratio'] = (t['m'].abs() / t['q']).where(t['trig'])
        rows.append(t.reset_index().rename(columns={'cycle': 'day', 'index': 'day'}))
    return pd.concat(rows, ignore_index=True)


# ---------- bootstrap ----------
T0 = trades(0.0)
DAYS = pd.DatetimeIndex(sorted(T0['day'].unique()))


def wkey(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


ALLC = pd.DatetimeIndex(sorted(set(RAW['TQQQ'][0]['cycle']) | set(RAW['SOXL'][0]['cycle'])))   # weeks of every training cycle
WEEKS = np.array(sorted(set(wkey(ALLC)))); NW = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, NW), dtype=np.int64); IDX[:, 0] = rng.integers(0, NW, NB)
_restart = rng.random((NB, NW)) < 0.25; _where = rng.integers(0, NW, (NB, NW))
for j in range(1, NW):
    IDX[:, j] = np.where(_restart[:, j], _where[:, j], (IDX[:, j - 1] + 1) % NW)


def bm(s):
    s = s.dropna(); num = np.zeros(NW); den = np.zeros(NW)
    if len(s):
        pos = np.array([WPOS[w] for w in wkey(s.index)])
        np.add.at(num, pos, s.values); np.add.at(den, pos, 1.0)
    d = den[IDX].sum(1)
    return num[IDX].sum(1) / np.where(d > 0, d, np.nan)


def ci(pt, b, pre=''):
    a = 100 * 0.05 / MCELLS / 2
    return {pre + 'mean': pt * 1e4, pre + 'lo': np.nanpercentile(b, 2.5) * 1e4, pre + 'hi': np.nanpercentile(b, 97.5) * 1e4,
            pre + 'loB': np.nanpercentile(b, a) * 1e4, pre + 'hiB': np.nanpercentile(b, 100 - a) * 1e4, pre + 'p1': float(np.nanmean(b <= 0))}


def st(s, pre=''):
    s = s.dropna(); d = ci(s.mean(), bm(s), pre) if len(s) else {}; d[pre + 'n'] = len(s); return d


def fmt(d, pre=''):
    return '%+.2f [%+.2f, %+.2f] (Bonf [%+.2f, %+.2f]) p1 %.4f n %d' % (d[pre + 'mean'], d[pre + 'lo'], d[pre + 'hi'], d[pre + 'loB'], d[pre + 'hiB'], d[pre + 'p1'], d[pre + 'n'])


# ---------- cell A ----------
def cellA(T, syms=SYMS, drop_ssr_shorts=False):
    t = T[T['sym'].isin(syms)].copy()
    if drop_ssr_shorts:
        t.loc[(t['d'] < 0) & t['ssr'], 'rA'] = np.nan
    S = t.groupby('day')['rA'].mean()                                   # NaN if no leg held
    dbar = t[t['rA'].notna()].groupby('day')['d'].mean().reindex(S.index)
    U = t.groupby('day')['L'].mean()                                    # long every tradeable day
    return S, dbar, U


def DA(T, **kw):
    S, dbar, U = cellA(T, **kw)
    pt = S.mean() - dbar.mean() * U.mean()
    return ci(pt, bm(S) - bm(dbar) * bm(U), 'D_'), U


def cellB(T):
    t = T.copy()
    legs = []
    up = t[t['act'] & (t['d'] > 0)]; legs.append(pd.DataFrame(dict(day=up['day'], inst=up['sym'], r=up['L'])))
    dn = t[t['act'] & (t['d'] < 0) & t['sym'].isin(INV)]; legs.append(pd.DataFrame(dict(day=dn['day'], inst=dn['sym'].map(INV), r=dn['Linv'])))
    lg = pd.concat(legs, ignore_index=True)
    unfill = int(lg['r'].isna().sum()); lg = lg.dropna(subset=['r'])
    S = lg.groupby('day')['r'].mean()
    w = lg.assign(one=1.0).pivot_table(index='day', columns='inst', values='one', aggfunc='sum').reindex(columns=['TQQQ', 'SOXL', 'SOXS']).fillna(0.0)
    w = w.div(w.sum(axis=1), axis=0)
    Uj = {'TQQQ': t[t['sym'] == 'TQQQ'].set_index('day')['L'], 'SOXL': t[t['sym'] == 'SOXL'].set_index('day')['L'], 'SOXS': t[t['sym'] == 'SOXL'].set_index('day')['Linv']}
    return S, w, Uj, lg, unfill


def DB(S, w, Uj):
    pt = S.mean() - sum(w[j].mean() * Uj[j].mean() for j in Uj)
    b = bm(S) - sum(bm(w[j]) * bm(Uj[j]) for j in Uj)
    return ci(pt, b, 'D_')


def halves_years(v):
    v = v.dropna(); o = {}
    o['h1'] = v[v.index < SPLIT].mean() * 1e4; o['n_h1'] = int((v.index < SPLIT).sum()); o['h2'] = v[v.index >= SPLIT].mean() * 1e4; o['n_h2'] = int((v.index >= SPLIT).sum())
    for y in (2023, 2024, 2025):
        o[f'y{y}'] = v[v.index.year == y].mean() * 1e4; o[f'n{y}'] = int((v.index.year == y).sum())
    return o


def conc(v):
    v = v.dropna().sort_values(); o = {'median': v.median() * 1e4, 'win': 100 * (v > 0).mean(), 'sd': v.std() * 1e4}
    for nd in (1, 3, 5, 10):
        o[f'drop_best{nd}'] = v.iloc[:-nd].mean() * 1e4; o[f'trim{nd}'] = v.iloc[nd:-nd].mean() * 1e4
    return o


print('=== P-0058 training reproduction ===')
for s in SYMS + ['SOXS']:
    ba, tr = RAW[s]; print(s, 'BID_ASK', ba.index.min(), '->', ba.index.max(), '| TRADES ->', tr.index.max())
TK = {k: trades(k) for k in (0.0, 0.5, 1.0)}
TKmin = {k: trades(k, mode='min') for k in (0.5, 1.0)}
print('day info', INFO)

print('\n-- 10. signal distribution --')
rows = []
for s in SYMS:
    t = TK[0.0][TK[0.0]['sym'] == s]; g = sig_table(s)
    ba = RAW[s][0]
    r = dict(sym=s, tradeable=len(t), nosig=int(g['nosig'].sum()), trig=int(t['trig'].sum()), trig_pct=100 * t['trig'].mean(), up=int((t['trig'] & (t['d'] > 0)).sum()), dn=int((t['trig'] & (t['d'] < 0)).sum()),
             q_med=t['q'].median() * 1e4, absm_med=t['m'].abs().median() * 1e4, unfill_trig=int((t['trig'] & t['L'].isna()).sum()), unfill_all=int(t['L'].isna().sum()),
             ssr_days=int(t['ssr'].sum()), ssr_short_legs=int((t['trig'] & (t['d'] < 0) & t['ssr']).sum()))
    for hm in ('12:00', '14:00'):
        mid, half, ok = quote(ba, hm, t['day']); r['half_mean_' + hm] = (half / mid)[ok].mean() * 1e4; r['half_med_' + hm] = (half / mid)[ok].median() * 1e4
    rows.append(r)
SG = pd.DataFrame(rows); print(SG.round(2).to_string(index=False)); SG.to_csv(os.path.join(OUT, 'signal.csv'), index=False)

print('\n-- 1. CELL A (long/short basket) --')
resA = {}
for k in (0.0, 0.5, 1.0):
    S, dbar, U = cellA(TK[k]); resA[k] = S
    print('k %.1f: %s' % (k, fmt(st(S))))
S0, dbar0, U0 = cellA(TK[0.0])
dA, _ = DA(TK[0.0])
print('tradeable days %d | triggered days %d (%.1f%%) | up-only %d down-only %d mixed %d' % (U0.notna().sum(), S0.notna().sum(), 100 * S0.notna().sum() / U0.notna().sum(),
      (dbar0 == 1).sum(), (dbar0 == -1).sum(), ((dbar0.abs() < 1) & dbar0.notna()).sum()))
print('unconditional long 12:00->14:00 k0 %.2f (n %d) | dbar %.3f' % (U0.mean() * 1e4, U0.notna().sum(), dbar0.mean()))
print('D_A = %+.2f [%+.2f, %+.2f] (Bonf [%+.2f, %+.2f]) P(D<=0) %.4f' % (dA['D_mean'], dA['D_lo'], dA['D_hi'], dA['D_loB'], dA['D_hiB'], dA['D_p1']))
print('RECONCILE vs P-0052 alt.csv prevclose_signal (sign flipped): days 499, n 145, k0 +50.46, D +49.94 [+17.49, +83.55]')
print('halves/years k0.5:', {k: round(v, 2) for k, v in halves_years(resA[0.5]).items()})
print('halves/years k0  :', {k: round(v, 2) for k, v in halves_years(resA[0.0]).items()})
print('R-direction k0.5 (for reconciliation with P-0052: -55.33; halves -77.03 / -36.69):')
tR = TK[0.5].copy(); tR['rA'] = np.where(tR['d'] > 0, tR['S'], tR['L']); tR['rA'] = tR['rA'].where(tR['act']); vR = tR.groupby('day')['rA'].mean()
print('   %.2f  halves %s' % (vR.mean() * 1e4, {k: round(v, 2) for k, v in halves_years(vR).items() if k in ('h1', 'h2', 'n_h1', 'n_h2')}))
print('concentration k0.5:', {k: round(v, 2) for k, v in conc(resA[0.5]).items()})
print('concentration k0  :', {k: round(v, 2) for k, v in conc(resA[0.0]).items()})

print('\n-- 3. commission sensitivity ($1 per order) --')
for k in (0.5, 1.0):
    S, _, _ = cellA(TKmin[k]); print('A k %.1f min-comm: %s' % (k, fmt(st(S))))

print('\n-- 4. per instrument (cell A on one symbol) --')
for s in SYMS:
    for k in (0.0, 0.5, 1.0):
        S, _, _ = cellA(TK[k], [s]); print('%s k %.1f: %s' % (s, k, fmt(st(S))))
    d, U = DA(TK[0.0], syms=[s]); S5, _, _ = cellA(TK[0.5], [s])
    print('%s D %+.2f [%+.2f, %+.2f] | uncond k0 %.2f | k0.5 %s | %s' % (s, d['D_mean'], d['D_lo'], d['D_hi'], U.mean() * 1e4, {k: round(v, 2) for k, v in halves_years(S5).items()},
                                                                 {k: round(v, 2) for k, v in conc(S5).items() if k in ('drop_best5', 'drop_best10', 'win', 'median')}))

print('\n-- 5. long leg / short leg (k0; LONG return of the triggered members, vs unconditional) --')
for lab, syms in (('BASKET', SYMS), ('TQQQ', ['TQQQ']), ('SOXL', ['SOXL'])):
    t = TK[0.0][TK[0.0]['sym'].isin(syms)]
    U = t.groupby('day')['L'].mean()
    up = t[t['act'] & (t['d'] > 0)].groupby('day')['L'].mean(); dn = t[t['act'] & (t['d'] < 0)].groupby('day')['L'].mean()
    xl = ci(up.mean() - U.mean(), bm(up) - bm(U)); xs = ci(U.mean() - dn.mean(), bm(U) - bm(dn))
    print('%s: uncond %+.2f | after up n %d long %+.2f, X_long %+.2f [%+.2f, %+.2f] p1 %.3f | after down n %d long %+.2f, X_short %+.2f [%+.2f, %+.2f] p1 %.3f' % (
        lab, U.mean() * 1e4, up.notna().sum(), up.mean() * 1e4, xl['mean'], xl['lo'], xl['hi'], xl['p1'], dn.notna().sum(), dn.mean() * 1e4, xs['mean'], xs['lo'], xs['hi'], xs['p1']))
for k in (0.5,):
    t = TK[k]
    up = t[t['act'] & (t['d'] > 0)].groupby('day')['L'].mean(); dn = t[t['act'] & (t['d'] < 0)].groupby('day')['S'].mean()
    print('basket k0.5 strategy legs: long leg %s | short leg %s' % (fmt(st(up)), fmt(st(dn))))
    print('  long leg by year/half', {a: round(b, 2) for a, b in halves_years(up).items()}); print('  short leg by year/half', {a: round(b, 2) for a, b in halves_years(dn).items()})

print('\n-- 2. CELL B (buy-only: up -> buy TQQQ/SOXL; SOXL down -> buy SOXS; TQQQ down -> flat) --')
resB = {}
for k in (0.0, 0.5, 1.0):
    S, w, Uj, lg, unfill = cellB(TK[k]); resB[k] = S
    print('k %.1f: %s | unfillable legs %d' % (k, fmt(st(S)), unfill))
    if k == 0.5:
        d = DB(S, w, Uj)
        print('  D_B (k0.5) %+.2f [%+.2f, %+.2f] (Bonf [%+.2f, %+.2f]) P(D<=0) %.4f | weights %s | uncond long k0.5 %s' % (
            d['D_mean'], d['D_lo'], d['D_hi'], d['D_loB'], d['D_hiB'], d['D_p1'], w.mean().round(3).to_dict(), {j: round(Uj[j].mean() * 1e4, 2) for j in Uj}))
        print('  halves/years', {a: round(b, 2) for a, b in halves_years(S).items()}); print('  concentration', {a: round(b, 2) for a, b in conc(S).items()})
        for inst in ('TQQQ', 'SOXL', 'SOXS'):
            v = lg[lg['inst'] == inst].set_index('day')['r']; x = ci(v.mean() - Uj[inst].mean(), bm(v) - bm(Uj[inst]))
            print('  leg %s: %s | excess vs buy-every-day %+.2f [%+.2f, %+.2f]' % (inst, fmt(st(v)), x['mean'], x['lo'], x['hi']))
        lu = lg[lg['inst'] != 'SOXS'].groupby('day')['r'].mean(); wu = lg[lg['inst'] != 'SOXS'].assign(one=1.0).pivot_table(index='day', columns='inst', values='one', aggfunc='sum').reindex(columns=['TQQQ', 'SOXL']).fillna(0)
        wu = wu.div(wu.sum(axis=1), axis=0); xu = lu.mean() - sum(wu[j].mean() * Uj[j].mean() for j in ('TQQQ', 'SOXL'))
        print('  up legs (TQQQ/SOXL) basket %+.2f, excess %+.2f (n %d)' % (lu.mean() * 1e4, xu * 1e4, len(lu)))
for k in (0.5, 1.0):
    S, w, Uj, lg, unfill = cellB(TKmin[k]); print('B k %.1f min-comm: %s' % (k, fmt(st(S))))

print('\n-- 7. largest days, cell A k0.5 (bp) --')
t5 = TK[0.5][TK[0.5]['act']].copy()
desc = t5.groupby('day').apply(lambda g: ' '.join('%s %s m%+.1f%% r%+.0f%s' % (r.sym, 'L' if r.d > 0 else 'S', r.m * 100, r.rA * 1e4, '*' if (r.ssr and r.d < 0) else '') for r in g.itertuples()))
v = resA[0.5].dropna().sort_values()
top = pd.DataFrame({'bp': (v * 1e4).round(0), 'legs': desc.reindex(v.index)})
print('best 10'); print(top.tail(10).iloc[::-1].to_string()); print('worst 5'); print(top.head(5).to_string())
top.to_csv(os.path.join(OUT, 'days_A_k05.csv'))
qtr = pd.Series(v.index.to_period('Q'), index=v.index); print((v.groupby(qtr.astype(str).values).agg(['size', 'mean']) * [1, 1e4]).round(1).to_string())

print('\n-- 8. Rule 201 flags (* above = flagged short leg) --')
t = TK[0.5]; fl = t['act'] & (t['d'] < 0) & t['ssr']; sh = t['act'] & (t['d'] < 0)
print('short legs %d, flagged %d on %d days (by sym %s) | flagged short legs mean k0.5 %+.2f, unflagged %+.2f' % (sh.sum(), fl.sum(), t[fl]['day'].nunique(), t[fl].groupby('sym').size().to_dict(),
      t[fl]['rA'].mean() * 1e4, t[sh & ~t['ssr']]['rA'].mean() * 1e4))
print(t[fl][['day', 'sym', 'm', 'rA']].assign(m=lambda x: (x.m * 100).round(2), rA=lambda x: (x.rA * 1e4).round(0)).to_string(index=False))
for k in (0.0, 0.5, 1.0):
    S, _, _ = cellA(TK[k], drop_ssr_shorts=True); print('A with flagged shorts flat, k %.1f: %s' % (k, fmt(st(S))))
S, _, _ = cellA(TK[0.5], drop_ssr_shorts=True); print('  drop best 5: %.2f' % conc(S)['drop_best5'])
d, _ = DA(TK[0.0], drop_ssr_shorts=True); print('  D %+.2f [%+.2f, %+.2f]' % (d['D_mean'], d['D_lo'], d['D_hi']))

print('\n-- 9. report items --')
for lab, kw in (('exit 15:55', dict(x='15:55')), ('true previous regular close', dict(true_prev=True))):
    a0 = trades(0.0, **kw); a5 = trades(0.5, **kw); S0_, _, _ = cellA(a0); S5_, _, _ = cellA(a5); d, _ = DA(a0)
    print('%s: k0 %s | k0.5 %s | D %+.2f [%+.2f, %+.2f]' % (lab, fmt(st(S0_)), fmt(st(S5_)), d['D_mean'], d['D_lo'], d['D_hi']))
tb = trades(0.0, thr='below'); Sb, _, _ = cellA(tb); print('dose: below threshold, follow m, k0: %s' % fmt(st(Sb)))
ta = trades(0.0, thr='all'); Sa, _, _ = cellA(ta); print('dose: every day, follow m, k0: %s' % fmt(st(Sa)))
t = TK[0.0].copy(); med = t.groupby('sym')['ratio'].transform('median')
for lab, msk in (('|m|/q low half', t['ratio'] < med), ('|m|/q high half', t['ratio'] >= med)):
    tt = t.copy(); tt['rA'] = tt['rA'].where(msk); S_, _, _ = cellA(tt); print('dose: triggered, %s, k0: %s' % (lab, fmt(st(S_))))

pd.DataFrame({'A_k0': resA[0.0], 'A_k05': resA[0.5], 'A_k1': resA[1.0], 'B_k05': resB[0.5], 'dbar': dbar0, 'U_k0': U0}).to_csv(os.path.join(OUT, 'daily.csv'))
TK[0.5].to_csv(os.path.join(OUT, 'legs_k05.csv'), index=False)
print('\nsd of triggered-day basket return (k0.5) %.1f bp; test-year SE at n 70: %.1f bp' % (resA[0.5].std() * 1e4, resA[0.5].std() * 1e4 / np.sqrt(70)))
