"""P-0047 training evidence (spec proposals/P-0047.md sections 2-7, written before this ran).
Intraday periodicity, time-series version: sign of yesterday's same half-hour mid return -> today's direction.
Data only through levetf_common.load_bars (train only; wall applied inside as first step after reading, re-asserted here).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0047_tables'); os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 47
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
SLOT13 = ['09:30', '10:00', '10:30', '11:00', '11:30', '12:00', '12:30', '13:00', '13:30', '14:00', '14:30', '15:00', '15:30']
WIN = {s: (s, SLOT13[i + 1] if i < 12 else '15:55') for i, s in enumerate(SLOT13)}
OPEN, CLOSE = '09:30', '15:30'
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def build(sym):
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL].copy()                       # time wall: first step after reading (also inside load_bars)
    ba = ba[ba['sess'] == 'RTH']
    cnt = ba.groupby('cycle').size()
    allc = cnt.index
    full = cnt[(cnt >= 70) & ~cnt.index.isin(HALF_DAYS)].index
    info = dict(cycles=len(allc), half=int(allc.isin(HALF_DAYS).sum()), short=int(((cnt < 70) & ~cnt.index.isin(HALF_DAYS)).sum()), full=len(full))
    ba['slot'] = ba.index.strftime('%H:%M')
    ba = ba[ba['slot'].isin(SLOT13 + ['15:55'])]
    ba['hs'] = ba['half'] / ba['mid']
    ba['ok'] = ba['mid'].notna() & ba['half'].notna() & (ba['bid'] > 0) & (ba['half'] >= 0) & (ba['hs'] <= 0.02)
    P = {c: ba.pivot_table(index='cycle', columns='slot', values=c, aggfunc='first').reindex(full) for c in ('mid', 'half', 'ok', 'hs')}
    P['ok'] = P['ok'].fillna(False).astype(bool)
    return P, info


def comm(px, mode):
    if mode == 'min':
        return 1.0 / 10000.0
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def legs(P, w, k, mode='main'):
    """long and short net returns for window w on every full day (NaN where unfillable)."""
    e, x = WIN[w]
    good = P['ok'][e] & P['ok'][x]
    be = P['mid'][e] + k * P['half'][e]; se = P['mid'][e] - k * P['half'][e]
    bx = P['mid'][x] + k * P['half'][x]; sx = P['mid'][x] - k * P['half'][x]
    c = (comm(be, mode) + comm(sx, mode)) if k > 0 else 0.0
    cs = (comm(se, mode) + comm(bx, mode)) if k > 0 else 0.0
    return (sx / be - 1 - c).where(good), (se / bx - 1 - cs).where(good)


def signal(P, w, lag=1):
    g = legs(P, w, 0.0)[0]                         # mid-to-mid, on the full-day sequence
    if lag == 1:
        src = g.shift(1)
    else:
        src = g.rolling(lag, min_periods=lag).mean().shift(1)
    return np.sign(src)                            # NaN where no signal; 0 where g == 0


DATA = {}; INFO = {}
for s in SYMS:
    DATA[s], INFO[s] = build(s)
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
A_B = 100 * 0.05 / M / 2


def wsum(s):
    """weekly sum and count arrays of a per-day series (NaN dropped)."""
    s = s.dropna(); A = np.zeros(W); N = np.zeros(W)
    if len(s):
        pos = [WPOS[w] for w in wk(s.index)]
        np.add.at(A, pos, s.values); np.add.at(N, pos, 1.0)
    return A, N


def bmean(s):
    A, N = wsum(s); Nb = N[IDX].sum(1)
    return A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)


def summ(point, bm):
    return dict(mean=point * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, A_B) * 1e4, hiB=np.nanpercentile(bm, 100 - A_B) * 1e4, p1=float(np.nanmean(bm <= 0)))


def boot(s):
    s = s.dropna()
    if len(s) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan)
    d = summ(s.mean(), bmean(s)); d['n'] = len(s); return d


def cov_ls(sig, u0):
    """D_LS = mean(s*u0) - mean(s)*mean(u0) on days with signal != 0 and fillable; with bootstrap."""
    j = pd.concat([sig.rename('s'), u0.rename('u')], axis=1).dropna(); j = j[j['s'] != 0]
    bs, bu, bsu = bmean(j['s']), bmean(j['u']), bmean(j['s'] * j['u'])
    pt = (j['s'] * j['u']).mean() - j['s'].mean() * j['u'].mean()
    d = summ(pt, bsu - bs * bu); d['n'] = len(j); return d


def diff_lo(strat, u):
    """D_LO = mean(strategy | long days) - mean(u | all fillable days), same k; with bootstrap."""
    pt = strat.dropna().mean() - u.dropna().mean()
    d = summ(pt, bmean(strat) - bmean(u)); d['n'] = int(strat.notna().sum()); return d


def cell(P, w, mode, lag=1, comm_mode='main'):
    """mode 'LS' or 'LO'. returns dict of per-day series for k 0 / 0.5 / 1 plus pieces."""
    sig = signal(P, w, lag)
    out = {'sig': sig}
    for k in (0.0, 0.5, 1.0):
        L, S = legs(P, w, k, comm_mode)
        r = L.where(sig > 0)
        if mode == 'LS':
            r = r.where(sig > 0, S.where(sig < 0))
        out[k] = r; out[('u', k)] = L
        out[('long', k)] = L.where(sig > 0); out[('short', k)] = S.where(sig < 0)
    return out


def evaluate(sym, w, mode):
    P = DATA[sym]; c = cell(P, w, mode)
    b0, b05, b1 = boot(c[0.0]), boot(c[0.5]), boot(c[1.0])
    D = cov_ls(c['sig'], c[('u', 0.0)]) if mode == 'LS' else diff_lo(c[0.5], c[('u', 0.5)])
    v = c[0.5].dropna(); h1 = v[v.index < SPLIT]; h2 = v[v.index >= SPLIT]
    cm = cell(P, w, mode, comm_mode='min'); m05, m1 = boot(cm[0.5]), boot(cm[1.0])
    sig = c['sig']; days = len(P['mid']); fillable = int(c[('u', 0.0)].notna().sum())
    nosig = int((sig.isna() | (sig == 0)).sum())
    G = dict(G1=(b05['mean'] > 0) and (b05['lo'] > 0), G2=(D['mean'] > 0) and (D['lo'] > 0), G3=b1['mean'] > 0, G4=(h1.mean() > 0) and (h2.mean() > 0))
    row = dict(sym=sym, win=w, mode=mode, days=days, fillable=fillable, nosig=nosig, n=b05['n'], trig=100 * b05['n'] / days,
               pos_share=100 * float((sig > 0).sum()) / max(1, int((sig != 0).sum() - sig.isna().sum() + sig.isna().sum() * 0 + 0) if False else int(((sig > 0) | (sig < 0)).sum())),
               sd=v.std() * 1e4, win_pct=(v > 0).mean() * 100,
               k0=b0['mean'], k0_lo=b0['lo'], k0_hi=b0['hi'], k05=b05['mean'], lo95=b05['lo'], hi95=b05['hi'], loB=b05['loB'], hiB=b05['hiB'], p1=b05['p1'],
               k1=b1['mean'], k1_lo=b1['lo'], k1_hi=b1['hi'],
               D=D['mean'], D_lo=D['lo'], D_hi=D['hi'], D_loB=D['loB'], D_hiB=D['hiB'], D_p1=D['p1'],
               u_k0=c[('u', 0.0)].mean() * 1e4, u_k05=c[('u', 0.5)].mean() * 1e4,
               minus_u=(c[0.5].mean() - c[('u', 0.5)].mean()) * 1e4,
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2), drop5=v.sort_values().iloc[:-5].mean() * 1e4,
               min_k05=m05['mean'], min_lo=m05['lo'], min_hi=m05['hi'], min_k1=m1['mean'],
               long_n=int(c[('long', 0.0)].notna().sum()), long_k0=c[('long', 0.0)].mean() * 1e4,
               short_n=int(c[('short', 0.0)].notna().sum()), short_k0=c[('short', 0.0)].mean() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}_k0'] = c[0.0][c[0.0].index.year == y].mean() * 1e4; row[f'y{y}_k05'] = v[v.index.year == y].mean() * 1e4
    row.update(G); row['GATE'] = all(G.values())
    row['G1_min'] = (m05['mean'] > 0) and (m05['lo'] > 0); row['G3_min'] = m1['mean'] > 0
    return row


print('=== P-0047 training evidence ===')
for s in SYMS:
    print(s, INFO[s], DATA[s]['mid'].index.min().date(), '->', DATA[s]['mid'].index.max().date())

print('\n-- half-spread (bp) at the slots used by the main cells --')
rows = []
for s in SYMS:
    P = DATA[s]
    for sl in ('09:30', '10:00', '15:30', '15:55'):
        o = P['ok'][sl]; hs = P['hs'][sl][o] * 1e4
        rows.append(dict(sym=s, slot=sl, days=len(o), fillable=int(o.sum()), missing=int(P['mid'][sl].isna().sum()), half_med=hs.median(), half_mean=hs.mean(), half_p90=hs.quantile(.9),
                         px_med=P['mid'][sl].median()))
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'slots.csv'), index=False)

res = [evaluate(s, w, m) for s in SYMS for w in (OPEN, CLOSE) for m in ('LS', 'LO')]
R = pd.DataFrame(res); R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\n-- CELLS (TQQQ = main, SOXL = report); bp per trade day --')
print(R[['sym', 'win', 'mode', 'days', 'fillable', 'nosig', 'n', 'trig', 'pos_share', 'sd', 'win_pct', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional: D (LS = cov(sign, r) gross; LO = k0.5 long days - every day) ; minus_u = strategy k0.5 - always-long k0.5 --')
print(R[['sym', 'win', 'mode', 'u_k0', 'u_k05', 'D', 'D_lo', 'D_hi', 'D_loB', 'D_hiB', 'D_p1', 'minus_u', 'long_n', 'long_k0', 'short_n', 'short_k0']].round(2).to_string(index=False))
print('\n-- gates / halves / years / drop best 5 / min-commission sensitivity --')
print(R[['sym', 'win', 'mode', 'h1', 'n_h1', 'h2', 'n_h2', 'G1', 'G2', 'G3', 'G4', 'GATE', 'drop5', 'min_k05', 'min_lo', 'min_hi', 'min_k1', 'G1_min', 'G3_min']].round(2).to_string(index=False))
print(R[['sym', 'win', 'mode', 'y2023_k0', 'y2024_k0', 'y2025_k0', 'y2023_k05', 'y2024_k05', 'y2025_k05']].round(2).to_string(index=False))
print('GATE passed:', R[R['GATE']][['sym', 'win', 'mode']].values.tolist())

print('\n-- report 3: 13 half-hour composite, LS each window by its own lag-1 sign; daily sum (bp/day) --')
rows = []
for s in SYMS:
    P = DATA[s]; tot = {0.0: 0, 0.5: 0, 1.0: 0}; cnt = 0; Dsum = 0.0; per = []
    for w in SLOT13:
        c = cell(P, w, 'LS')
        for k in tot:
            tot[k] = tot[k] + c[k].fillna(0)
        cnt = cnt + c[0.0].notna().astype(int)
        d = cov_ls(c['sig'], c[('u', 0.0)]); Dsum += d['mean']
        per.append(dict(sym=s, win=w, n=d['n'], k0=c[0.0].mean() * 1e4, k05=c[0.5].mean() * 1e4, D=d['mean'], D_lo=d['lo'], D_hi=d['hi'], u_k0=c[('u', 0.0)].mean() * 1e4, sd=c[0.0].std() * 1e4))
    keep = cnt >= 10
    b0, b05, b1 = boot(tot[0.0][keep]), boot(tot[0.5][keep]), boot(tot[1.0][keep])
    print('%s composite: days %d (>=10 of 13 windows traded) orders/day %.1f | k0 %.2f [%.2f, %.2f] | k0.5 %.2f [%.2f, %.2f] | k1 %.2f | sum of window D %.2f' % (
        s, b0['n'], 2 * cnt[keep].mean(), b0['mean'], b0['lo'], b0['hi'], b05['mean'], b05['lo'], b05['hi'], b1['mean'], Dsum))
    rows += per
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'windows13.csv'), index=False)

print('\n-- report 4: lag = mean of previous 5 full days, TQQQ LS, k0 and D --')
for w in (OPEN, CLOSE):
    c = cell(DATA['TQQQ'], w, 'LS', lag=5); b = boot(c[0.0]); d = cov_ls(c['sig'], c[('u', 0.0)])
    print('%s: n %d k0 %.2f [%.2f, %.2f] | D %.2f [%.2f, %.2f]' % (w, b['n'], b['mean'], b['lo'], b['hi'], d['mean'], d['lo'], d['hi']))
