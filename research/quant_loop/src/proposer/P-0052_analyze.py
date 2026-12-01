"""P-0052 training evidence (spec proposals/P-0052.md sections 2-7, written before this ran).
Midday reversal / continuation: morning move (09:30 open -> 11:55 close) beyond own 60-day 80th pct of |move|,
enter the 12:00 bar, exit the 14:00 bar. Data only through levetf_common.load_bars (train only; wall re-asserted).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0052_tables'); os.makedirs(OUT, exist_ok=True)
MAIN = ['TQQQ', 'SOXL']; OTHERS = ['TSLL', 'NVDL', 'BITX', 'CONL']
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 52
LOOK = 60; PCT = 0.80
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
FOMC = pd.to_datetime(['2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01', '2024-06-12',
                       '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19', '2025-05-07', '2025-06-18',
                       '2025-07-30', '2025-09-17', '2025-10-29'])
BA_SLOTS = ['12:00', '14:00', '15:55']
CELLS = ['R-LS', 'C-LS', 'R-LO', 'C-LO']
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 70)


def build(sym):
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL].copy()                       # time wall: first step after reading (also inside load_bars)
    tr = load_bars(sym, 'TRADES')
    tr = tr[tr.index < WALL].copy()                       # time wall
    ba = ba[ba['sess'] == 'RTH']; tr = tr[tr['sess'] == 'RTH']
    cnt = ba.groupby('cycle').size()
    full = cnt[(cnt >= 70) & ~cnt.index.isin(HALF_DAYS)].index
    info = dict(cycles=len(cnt), half=int(cnt.index.isin(HALF_DAYS).sum()), short=int(((cnt < 70) & ~cnt.index.isin(HALF_DAYS)).sum()), full=len(full))
    ba['slot'] = ba.index.strftime('%H:%M'); tr['slot'] = tr.index.strftime('%H:%M')
    ba = ba[ba['slot'].isin(BA_SLOTS)]
    ba['hs'] = ba['half'] / ba['mid']
    ba['ok'] = ba['mid'].notna() & ba['half'].notna() & (ba['bid'] > 0) & (ba['half'] >= 0) & (ba['hs'] <= 0.02)
    P = {c: ba.pivot_table(index='cycle', columns='slot', values=c, aggfunc='first').reindex(full) for c in ('mid', 'half', 'ok', 'hs')}
    P['ok'] = P['ok'].fillna(False).astype(bool)
    o930 = tr[tr['slot'] == '09:30'].set_index('cycle')['open'].reindex(full)
    c1155 = tr[tr['slot'] == '11:55'].set_index('cycle')['close'].reindex(full)
    c1555 = tr[tr['slot'] == '15:55'].set_index('cycle')['close'].reindex(full)
    P['m_open'] = c1155 / o930 - 1                       # main signal
    P['m_prev'] = c1155 / c1555.shift(1) - 1             # report: previous full day's close -> 11:55
    P['info'] = info
    return P


def comm(px, mode):
    if mode == 'min':
        return 1.0 / 10000.0
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def legs(P, k, x='14:00', mode='main', e='12:00'):
    good = P['ok'][e] & P['ok'][x]
    be = P['mid'][e] + k * P['half'][e]; se = P['mid'][e] - k * P['half'][e]
    bx = P['mid'][x] + k * P['half'][x]; sx = P['mid'][x] - k * P['half'][x]
    c = (comm(be, mode) + comm(sx, mode)) if k > 0 else 0.0
    cs = (comm(se, mode) + comm(bx, mode)) if k > 0 else 0.0
    # short P&L per dollar of entry notional = 1 - cover/entry (first run used entry/cover - 1, which overstates shorts by ~r^2; fixed, see spec section 8)
    return (sx / be - 1 - c).where(good), (1 - bx / se - cs).where(good)


def signal(P, key='m_open', fomc_in=False):
    """returns m (on tradeable days), trig flag, threshold q. Tradeable = full day, warmed up, m known, not FOMC."""
    m = P[key]
    a = m.abs().dropna()
    q = a.rolling(LOOK, min_periods=LOOK).quantile(PCT).shift(1).reindex(m.index)
    ok = m.notna() & q.notna()
    if not fomc_in:
        ok &= ~m.index.isin(FOMC)
    return m.where(ok), (m.abs() >= q) & ok, q.where(ok)


def member(P, cell, k, x='14:00', mode='main', key='m_open', fomc_in=False, thr=True, strat_ls=None):
    """per-day series for one member: strategy return r (NaN = no trade), direction d, and long-every-day u."""
    m, trig, q = signal(P, key, fomc_in)
    L, S = legs(P, k, x, mode)
    act = trig if thr else (m.notna() & (m != 0))
    up = act & (m > 0); dn = act & (m < 0)
    if cell == 'R-LS':
        r = S.where(up).where(up, L.where(dn)); d = pd.Series(np.where(up, -1.0, np.where(dn, 1.0, np.nan)), index=m.index)
    elif cell == 'C-LS':
        r = L.where(up).where(up, S.where(dn)); d = pd.Series(np.where(up, 1.0, np.where(dn, -1.0, np.nan)), index=m.index)
    elif cell == 'R-LO':
        r = L.where(dn); d = pd.Series(np.where(dn, 1.0, np.nan), index=m.index)
    else:
        r = L.where(up); d = pd.Series(np.where(up, 1.0, np.nan), index=m.index)
    d = d.where(r.notna())
    u = L.where(m.notna())
    return r, d, u


def basket(syms, cell, k, **kw):
    R, D, U = {}, {}, {}
    for s in syms:
        R[s], D[s], U[s] = member(DATA[s], cell, k, **kw)
    R = pd.DataFrame(R); D = pd.DataFrame(D); U = pd.DataFrame(U)
    return R.mean(axis=1), D.mean(axis=1), U.mean(axis=1)


DATA = {s: build(s) for s in MAIN + OTHERS + ['SOXS']}
allc = sorted(set().union(*[set(DATA[s]['mid'].index) for s in DATA]))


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


def bmean(s):
    s = s.dropna(); A = np.zeros(W); N = np.zeros(W)
    if len(s):
        pos = [WPOS[w] for w in wk(s.index)]
        np.add.at(A, pos, s.values); np.add.at(N, pos, 1.0)
    Nb = N[IDX].sum(1)
    return A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)


def summ(point, bm):
    return dict(mean=point * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, A_B) * 1e4, hiB=np.nanpercentile(bm, 100 - A_B) * 1e4, p1=float(np.nanmean(bm <= 0)))


def boot(s):
    s = s.dropna()
    if len(s) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan)
    d = summ(s.mean(), bmean(s)); d['n'] = len(s); return d


def evaluate(syms, cell, label, **kw):
    r0, d, u0 = basket(syms, cell, 0.0, **kw)
    r05, _, u05 = basket(syms, cell, 0.5, **kw)
    r1, _, _ = basket(syms, cell, 1.0, **kw)
    kwm = dict(kw); kwm['mode'] = 'min'
    q05, _, _ = basket(syms, cell, 0.5, **kwm); q1, _, _ = basket(syms, cell, 1.0, **kwm)
    e0, _, _ = basket(syms, cell, 0.0, thr=False, **kw); e05, _, _ = basket(syms, cell, 0.5, thr=False, **kw)
    b0, b05, b1 = boot(r0), boot(r05), boot(r1)
    days = int(u0.notna().sum())
    if cell.endswith('LS'):
        dd = d[r0.notna()]
        pt = r0.mean() - dd.mean() * u0.mean()
        D = summ(pt, bmean(r0) - bmean(dd) * bmean(u0))
        j = pd.concat([dd.rename('d'), (r0 / dd).rename('u')], axis=1).dropna()   # r0 = d*u per member; basket approx ok for report
        cov_in = ((j['d'] * j['u']).mean() - j['d'].mean() * j['u'].mean()) * 1e4
    else:
        pt = r05.mean() - u05.mean()
        D = summ(pt, bmean(r05) - bmean(u05)); cov_in = np.nan
    T = summ(r05.mean() - e05.mean(), bmean(r05) - bmean(e05))
    v = r05.dropna(); h1 = v[v.index < SPLIT]; h2 = v[v.index >= SPLIT]
    mq05, mq1 = boot(q05), boot(q1)
    row = dict(label=label, cell=cell, days=days, n=b05['n'], trig=100 * b05['n'] / max(days, 1), sd=v.std() * 1e4, sd_all=u0.std() * 1e4, win=(v > 0).mean() * 100,
               k0=b0['mean'], k0_lo=b0['lo'], k0_hi=b0['hi'], k0_p1=b0['p1'],
               k05=b05['mean'], lo95=b05['lo'], hi95=b05['hi'], loB=b05['loB'], hiB=b05['hiB'], p1=b05['p1'], k1=b1['mean'],
               D=D['mean'], D_lo=D['lo'], D_hi=D['hi'], D_loB=D['loB'], D_hiB=D['hiB'], D_p1=D['p1'], cov_in=cov_in,
               u_k0=u0.mean() * 1e4, u_k05=u05.mean() * 1e4,
               E_k0=e0.mean() * 1e4, E_k05=e05.mean() * 1e4, E_n=int(e05.notna().sum()), T=T['mean'], T_lo=T['lo'], T_hi=T['hi'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
               drop5=v.sort_values().iloc[:-5].mean() * 1e4 if len(v) > 5 else np.nan,
               min_k05=mq05['mean'], min_lo=mq05['lo'], min_hi=mq05['hi'], min_k1=mq1['mean'])
    for y in (2023, 2024, 2025):
        row[f'y{y}_k0'] = r0[r0.index.year == y].mean() * 1e4; row[f'y{y}_k05'] = v[v.index.year == y].mean() * 1e4; row[f'y{y}_n'] = int((v.index.year == y).sum())
    return row


C1 = ['label', 'cell', 'days', 'n', 'trig', 'sd', 'sd_all', 'win', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1']
C2 = ['label', 'cell', 'u_k0', 'u_k05', 'D', 'D_lo', 'D_hi', 'D_loB', 'D_hiB', 'D_p1', 'cov_in', 'E_n', 'E_k0', 'E_k05', 'T', 'T_lo', 'T_hi']
C3 = ['label', 'cell', 'h1', 'n_h1', 'h2', 'n_h2', 'drop5', 'min_k05', 'min_lo', 'min_hi', 'min_k1', 'y2023_k0', 'y2024_k0', 'y2025_k0', 'y2023_k05', 'y2024_k05', 'y2025_k05', 'y2023_n', 'y2024_n', 'y2025_n']


def show(R, title):
    print('\n-- ' + title + ' --')
    print(R[C1].round(2).to_string(index=False)); print(R[C2].round(2).to_string(index=False)); print(R[C3].round(2).to_string(index=False))


print('=== P-0052 training evidence ===')
for s in DATA:
    P = DATA[s]; print(s, P['info'], P['mid'].index.min().date(), '->', P['mid'].index.max().date())

print('\n-- report 10: signal distribution and spreads --')
rows = []
for s in MAIN + OTHERS:
    P = DATA[s]; m, trig, q = signal(P)
    L0, _ = legs(P, 0.0)
    r = dict(sym=s, tradeable=int(m.notna().sum()), fomc_removed=int((P['m_open'].notna() & P['m_open'].index.isin(FOMC)).sum()), no_m=int(P['m_open'].isna().sum()),
             trig=int(trig.sum()), trig_pct=100 * trig.sum() / max(1, m.notna().sum()), up_share=100 * float((trig & (m > 0)).sum()) / max(1, trig.sum()),
             q_med=q.median() * 1e4, absm_med=m.abs().median() * 1e4, unfill=int((m.notna() & L0.isna()).sum()),
             sd_all=L0[m.notna()].std() * 1e4, sd_trig=L0[trig].std() * 1e4)
    for sl in ('12:00', '14:00'):
        hs = P['hs'][sl][P['ok'][sl]] * 1e4; r[f'half_mean_{sl}'] = hs.mean(); r[f'half_med_{sl}'] = hs.median()
    r['px_med'] = P['mid']['12:00'].median()
    rows.append(r)
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'signal.csv'), index=False)

res = [evaluate(MAIN, c, 'BASKET') for c in CELLS]
R = pd.DataFrame(res); R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
show(R, 'MAIN CELLS: basket TQQQ+SOXL, bp per triggered cycle')

per = pd.DataFrame([evaluate([s], c, s) for s in MAIN for c in CELLS])
show(per, 'report 2: TQQQ, SOXL each')
G = []
for i, row in R.iterrows():
    c = row['cell']; pm = per[per['cell'] == c].set_index('label')['k05']
    g = dict(cell=c, G1=(row['k05'] > 0) and (row['lo95'] > 0), G2=(row['D'] > 0) and (row['D_lo'] > 0), G3=row['k1'] > 0, G4=(row['h1'] > 0) and (row['h2'] > 0),
             G5=bool((pm > 0).all()), G6=row['T'] > 0, G1_min=(row['min_k05'] > 0) and (row['min_lo'] > 0), G3_min=row['min_k1'] > 0)
    g['GATE'] = all(g[x] for x in ('G1', 'G2', 'G3', 'G4', 'G5', 'G6')); G.append(g)
G = pd.DataFrame(G); print('\n-- GATES --'); print(G.to_string(index=False)); G.to_csv(os.path.join(OUT, 'gates.csv'), index=False)
print('GATE passed:', G[G['GATE']]['cell'].tolist())

print('\n-- report 1: legs, long 12:00->14:00 k0 after big-up / big-down mornings vs unconditional --')
for s in MAIN + ['BASKET']:
    syms = MAIN if s == 'BASKET' else [s]
    up, _, u = basket(syms, 'C-LO', 0.0); dn, _, _ = basket(syms, 'R-LO', 0.0)
    bu, bd = boot(up), boot(dn)
    du = summ(up.mean() - u.mean(), bmean(up) - bmean(u)); ddn = summ(dn.mean() - u.mean(), bmean(dn) - bmean(u))
    print('%s: uncond %.2f (n %d) | after up n %d long %.2f [%.2f, %.2f] dev %.2f [%.2f, %.2f] | after down n %d long %.2f [%.2f, %.2f] dev %.2f [%.2f, %.2f]' % (
        s, u.mean() * 1e4, u.notna().sum(), bu['n'], bu['mean'], bu['lo'], bu['hi'], du['mean'], du['lo'], du['hi'], bd['n'], bd['mean'], bd['lo'], bd['hi'], ddn['mean'], ddn['lo'], ddn['hi']))

oth = pd.DataFrame([evaluate([s], c, s) for s in OTHERS for c in CELLS]); oth.to_csv(os.path.join(OUT, 'others.csv'), index=False)
show(oth, 'report 3: TSLL, NVDL, BITX, CONL each')
pd.concat([per, oth]).to_csv(os.path.join(OUT, 'members.csv'), index=False)

print('\n-- report 4: SOXS expression (SOXL big-up morning -> buy SOXS 12:00, sell 14:00) --')
m, trig, q = signal(DATA['SOXL']); up = trig & (m > 0); dn = trig & (m < 0)
for k in (0.0, 0.5, 1.0):
    Ls, _ = legs(DATA['SOXS'], k); Ll, _ = legs(DATA['SOXL'], k)
    a = Ls.reindex(m.index).where(up); b = boot(a)
    comb = a.where(up, Ll.where(dn)); bc = boot(comb)
    us = Ls.reindex(m.index).where(m.notna())
    print('k %.1f: SOXS leg n %d mean %.2f [%.2f, %.2f] (SOXS long every day %.2f) | buy-only reversal (SOXS after up + SOXL after down) n %d mean %.2f [%.2f, %.2f]' % (
        k, b['n'], b['mean'], b['lo'], b['hi'], us.mean() * 1e4, bc['n'], bc['mean'], bc['lo'], bc['hi']))

alt = pd.DataFrame([evaluate(MAIN, 'R-LS', 'prevclose_signal', key='m_prev'), evaluate(MAIN, 'R-LS', 'exit_1555', x='15:55')] +
                   [evaluate(MAIN, c, 'FOMC_in', fomc_in=True) for c in CELLS])
alt.to_csv(os.path.join(OUT, 'alt.csv'), index=False)
show(alt, 'reports 5, 6, 8: prev-close signal; 15:55 exit; FOMC days included')

print('\n-- report 7: dose (basket, fade direction, k0 unless noted) --')
e0, _, _ = basket(MAIN, 'R-LS', 0.0, thr=False); e05, _, _ = basket(MAIN, 'R-LS', 0.5, thr=False)
b = boot(e0); b5 = boot(e05)
print('fade every day: n %d k0 %.2f [%.2f, %.2f] | k0.5 %.2f [%.2f, %.2f]' % (b['n'], b['mean'], b['lo'], b['hi'], b5['mean'], b5['lo'], b5['hi']))
below, hi_half, lo_half = {}, {}, {}
for s in MAIN:
    P = DATA[s]; m, trig, q = signal(P); L, S = legs(P, 0.0)
    fade = S.where(m > 0, L.where(m < 0)).where(m.notna() & (m != 0))
    below[s] = fade.where(~trig)
    ratio = (m.abs() / q).where(trig); med = ratio.median()
    hi_half[s] = fade.where(trig & (ratio >= med)); lo_half[s] = fade.where(trig & (ratio < med))
for nm, dct in (('below threshold', below), ('triggered, |m|/q low half', lo_half), ('triggered, |m|/q high half', hi_half)):
    b = boot(pd.DataFrame(dct).mean(axis=1)); print('%s: n %d k0 %.2f [%.2f, %.2f]' % (nm, b['n'], b['mean'], b['lo'], b['hi']))
