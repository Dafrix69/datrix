"""P-0039 training evidence (spec proposals/P-0039.md sections 2-7, written before this ran).
Buy at the 02:00 ET overnight bar, sell at the 03:00 ET bar; timing control = other six on-the-hour 1 h windows that night.
Data only through levetf_common.load_bars (train only, wall applied inside as first step after reading; re-asserted here).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0039_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
SYMS = ['TQQQ', 'QLD', 'SOXL']
M = 3; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 39
# window name -> (entry slot, exit slot); slot = 'HH:MM' ET
WIN = {'20': ('20:00', '21:00'), '21': ('21:00', '22:00'), '22': ('22:00', '23:00'), '23': ('23:00', '00:00'),
       '00': ('00:00', '01:00'), '01': ('01:00', '02:00'), '02': ('02:00', '03:00'),
       '03': ('03:00', '04:00'), '04': ('04:00', '05:00'), 'EXT': ('01:30', '03:30')}
MAIN = '02'; CTRL = ['20', '21', '22', '23', '00', '01']
SLOTS = sorted({s for w in WIN.values() for s in w})
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def build(sym):
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL].copy()                       # time wall: first step after reading (also inside load_bars)
    ba['slot'] = ba.index.strftime('%H:%M')
    ba = ba[ba['slot'].isin(SLOTS)]
    ba['hs'] = ba['half'] / ba['mid']
    ba['ok'] = ba['mid'].notna() & ba['half'].notna() & (ba['bid'] > 0) & (ba['half'] >= 0) & (ba['hs'] <= 0.02)
    night = ba[ba['sess'] == 'ON'].groupby('cycle').size().index      # cycles that have any overnight bar among the slots
    P = {c: ba.pivot_table(index='cycle', columns='slot', values=c, aggfunc='first').reindex(night) for c in ('mid', 'half', 'ok', 'hs')}
    P['ok'] = P['ok'].fillna(False).astype(bool)
    return P


def comm(px):
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(P, w, k):
    e, x = WIN[w]
    if e not in P['mid'] or x not in P['mid']:
        return pd.Series(np.nan, index=P['mid'].index)
    good = P['ok'][e] & P['ok'][x]
    b = P['mid'][e] + k * P['half'][e]; s = P['mid'][x] - k * P['half'][x]
    c = comm(b) + comm(s) if k > 0 else 0.0
    return (s / b - 1 - c).where(good)


DATA = {s: build(s) for s in SYMS}
allc = sorted(set().union(*[set(DATA[s]['mid'].index) for s in SYMS]))


def wk(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


WEEKS = np.array(sorted(set(wk(allc)))); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = rng.integers(0, W, NB)
_new = rng.random((NB, W)) < 0.25; _jump = rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)


def boot(s):
    """s: per-night series (NaN dropped). mean (bp), 95 % and Bonferroni CI, one-sided p."""
    s = s.dropna()
    if len(s) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan)
    A = np.zeros(W); N = np.zeros(W); pos = [WPOS[w] for w in wk(s.index)]
    np.add.at(A, pos, s.values); np.add.at(N, pos, 1.0)
    Nb = N[IDX].sum(1); bm = A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)
    a = 100 * 0.05 / M / 2
    return dict(n=len(s), mean=s.mean() * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=float(np.nanmean(bm <= 0)))


def timing(P, k):
    r = ret(P, MAIN, k)
    C = pd.concat([ret(P, w, k) for w in CTRL], axis=1)
    cm = C.mean(axis=1).where(C.notna().sum(axis=1) >= 4)
    return (r - cm), cm


def mismatch(cycles):
    """True when US is on DST and Europe is not (NY-Berlin offset gap 5 h) at 02:00 ET of that cycle date."""
    t = pd.DatetimeIndex(cycles) + pd.Timedelta(hours=12)
    ny = t.tz_localize(NY); be = t.tz_localize('Europe/Berlin')
    gap = np.array([(b.utcoffset() - n.utcoffset()).total_seconds() / 3600 for n, b in zip(ny, be)])
    return pd.Series(gap == 5, index=cycles)


print('=== P-0039 training evidence ===')
for s in SYMS:
    P = DATA[s]; print(s, 'nights', len(P['mid']), P['mid'].index.min().date(), '->', P['mid'].index.max().date())

print('\n-- fillability and half-spread (bp) at the slots --')
rows = []
for s in SYMS:
    P = DATA[s]
    for sl in SLOTS:
        if sl not in P['mid']:
            continue
        o = P['ok'][sl]; miss = P['mid'][sl].isna(); hs = P['hs'][sl][o] * 1e4
        rows.append(dict(sym=s, slot=sl, nights=len(o), fillable=int(o.sum()), missing=int(miss.sum()), bad=int((~o & ~miss).sum()),
                         half_med=hs.median(), half_mean=hs.mean(), half_p90=hs.quantile(.9)))
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'slots.csv'), index=False)

print('\n-- MAIN CELLS: buy 02:00, sell 03:00 (bp per night) --')
res = []; keep = {}
for s in SYMS:
    P = DATA[s]
    r0, r05, r1 = ret(P, MAIN, 0.0), ret(P, MAIN, 0.5), ret(P, MAIN, 1.0)
    b0, b05, b1 = boot(r0), boot(r05), boot(r1)
    d05, c05 = timing(P, 0.5); d0, c0 = timing(P, 0.0)
    bd05, bd0 = boot(d05), boot(d0)
    v = r05.dropna(); h1 = v[v.index < SPLIT]; h2 = v[v.index >= SPLIT]
    nights = len(P['mid']); e, x = WIN[MAIN]
    G = dict(G1=(b05['mean'] > 0) and (b05['lo'] > 0), G2=(bd05['mean'] > 0) and (bd05['lo'] > 0) and (bd0['mean'] > 0),
             G3=b1['mean'] > 0, G4=(h1.mean() > 0) and (h2.mean() > 0))
    row = dict(sym=s, nights=nights, n=b05['n'], unfill=nights - b05['n'], sd=v.std() * 1e4, win=(v > 0).mean() * 100,
               k0=b0['mean'], k0_lo=b0['lo'], k0_hi=b0['hi'], k05=b05['mean'], lo95=b05['lo'], hi95=b05['hi'], loB=b05['loB'], hiB=b05['hiB'],
               p1=b05['p1'], k1=b1['mean'], k1_lo=b1['lo'], k1_hi=b1['hi'],
               D05=bd05['mean'], D05_lo=bd05['lo'], D05_hi=bd05['hi'], D05_p1=bd05['p1'], nD=bd05['n'],
               D0=bd0['mean'], D0_lo=bd0['lo'], D0_hi=bd0['hi'], ctrl_k0=c0.mean() * 1e4, ctrl_k05=c05.mean() * 1e4,
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2), drop5=v.sort_values().iloc[:-5].mean() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}_k0'] = r0[r0.index.year == y].mean() * 1e4; row[f'y{y}_k05'] = v[v.index.year == y].mean() * 1e4
    row.update(G); row['GATE'] = all(G.values()); res.append(row); keep[s] = (r0, r05, r1)
R = pd.DataFrame(res); R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print(R[['sym', 'nights', 'n', 'unfill', 'sd', 'win', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi']].round(2).to_string(index=False))
print('\n-- timing difference D = r(02) - mean(other six windows that night) --')
print(R[['sym', 'nD', 'ctrl_k0', 'D0', 'D0_lo', 'D0_hi', 'ctrl_k05', 'D05', 'D05_lo', 'D05_hi', 'D05_p1']].round(2).to_string(index=False))
print('\n-- gates / halves / years / drop best 5 --')
print(R[['sym', 'h1', 'n_h1', 'h2', 'n_h2', 'G1', 'G2', 'G3', 'G4', 'GATE', 'y2023_k0', 'y2024_k0', 'y2025_k0', 'y2023_k05', 'y2024_k05', 'y2025_k05', 'drop5']].round(2).to_string(index=False))
print('GATE passed:', R[R['GATE']]['sym'].tolist())

print('\n-- report 1: every window (bp) --')
rows = []
for s in SYMS:
    for w in WIN:
        r0, r05, r1 = ret(DATA[s], w, 0.0), ret(DATA[s], w, 0.5), ret(DATA[s], w, 1.0)
        b = boot(r0)
        rows.append(dict(sym=s, win=w, n=b['n'], k0=b['mean'], k0_lo=b['lo'], k0_hi=b['hi'], k05=r05.mean() * 1e4, k1=r1.mean() * 1e4, sd=r0.std() * 1e4))
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'windows.csv'), index=False)

print('\n-- report 2/3: US-Europe DST mismatch nights (k0 unless noted) --')
for s in SYMS:
    P = DATA[s]; mm = mismatch(P['mid'].index)
    out = [s, 'mismatch nights %d' % int(mm.sum())]
    for w in ('02', '03', '04'):
        r = ret(P, w, 0.0)
        out.append('%s: mis n %d %.1f | rest n %d %.1f' % (w, r[mm].notna().sum(), r[mm].mean() * 1e4, r[~mm].notna().sum(), r[~mm].mean() * 1e4))
    print(' ; '.join(out))
    for k in (0.0, 0.5, 1.0):
        a = ret(P, '02', k).where(~mm, ret(P, '03', k)); b = boot(a)
        print('   Europe-anchored k %.1f: n %d mean %.2f [%.2f, %.2f]' % (k, b['n'], b['mean'], b['lo'], b['hi']))

print('\n-- report 4: TQQQ vs QLD 02 window k0, paired nights --')
j = pd.concat([keep['TQQQ'][0].rename('T'), keep['QLD'][0].rename('Q')], axis=1).dropna()
print('n %d TQQQ %.2f QLD %.2f ratio of means %.2f ; OLS slope T on Q %.2f corr %.3f' % (
    len(j), j['T'].mean() * 1e4, j['Q'].mean() * 1e4, j['T'].mean() / j['Q'].mean(), np.polyfit(j['Q'], j['T'], 1)[0], j.corr().iloc[0, 1]))

print('\n-- report 5: TQQQ by weekday of the 02:00 bar (k0, k0.5) --')
r0, r05, _ = keep['TQQQ']
g = pd.DataFrame({'k0': r0 * 1e4, 'k05': r05 * 1e4}).dropna(); g['dow'] = g.index.dayofweek
print(g.groupby('dow').agg(n=('k0', 'count'), k0=('k0', 'mean'), k05=('k05', 'mean')).round(2).to_string())
