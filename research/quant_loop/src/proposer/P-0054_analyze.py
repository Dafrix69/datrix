"""P-0054 training evidence (spec proposals/P-0054.md sections 0-7, written before this ran).
(a) signal m = mid(01:55)/mid(20:00)-1, |m| >= own trailing-60-night 80th pct -> enter 02:00 bar with (A1) / against (A2), exit 09:30 bar.
(b) buy 20:00 bar, sell 04:00 bar every eligible night (B1 TQQQ, B2 SOXL); beyond-beta checks X1-X4.
Data only through levetf_common.load_bars (train only; wall applied inside as first step after reading; re-asserted here).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0054_tables'); os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']; UND = {'TQQQ': 'QQQ', 'SOXL': 'SOXX'}
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 54
SLOTS = ['20:00', '20:05', '01:55', '02:00', '04:00', '09:30', '19:55']
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def build(sym):
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL].copy()                       # time wall: first step after reading (also inside load_bars)
    ba['slot'] = ba.index.strftime('%H:%M')
    ba = ba[ba['slot'].isin(SLOTS)]
    ba['hs'] = ba['half'] / ba['mid']
    ba['ok'] = ba['mid'].notna() & ba['half'].notna() & (ba['bid'] > 0) & (ba['half'] >= 0) & (ba['hs'] <= 0.02)
    night = ba[(ba['slot'] == '20:00') & (ba['exch'] == 'OVERNIGHT')]['cycle'].unique()   # eligible nights: a 20:00 overnight bar exists
    night = pd.DatetimeIndex(sorted(night))
    P = {c: ba.pivot_table(index='cycle', columns='slot', values=c, aggfunc='first').reindex(night).reindex(columns=SLOTS) for c in ('mid', 'half', 'ok', 'hs')}
    P['ok'] = P['ok'].fillna(False).astype(bool)
    return P


def comm(px, mode):
    if mode == 'min':
        return 1.0 / 10000.0
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(P, e, x, k, side=1, mode='main'):
    """side +1 long (buy e, sell x), -1 short (sell e, buy x). NaN when either bar is not fillable."""
    good = P['ok'][e] & P['ok'][x]
    if side == 1:
        b = P['mid'][e] + k * P['half'][e]; s = P['mid'][x] - k * P['half'][x]
        r = s / b - 1
    else:
        s = P['mid'][e] - k * P['half'][e]; b = P['mid'][x] + k * P['half'][x]
        r = (s - b) / s
    c = comm(P['mid'][e], mode) + comm(P['mid'][x], mode) if k > 0 else 0.0
    return (r - c).where(good)


DATA = {s: build(s) for s in SYMS}
allc = pd.DatetimeIndex(sorted(set().union(*[set(DATA[s]['mid'].index) for s in SYMS])))


def wk(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


WEEKS = np.array(sorted(set(wk(allc)))); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = rng.integers(0, W, NB)
_new = rng.random((NB, W)) < 0.25; _jump = rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)


def wsum(df):
    """per-night frame -> (W x cols) week sums, then (NB x cols) resampled sums."""
    S = np.zeros((W, df.shape[1])); pos = [WPOS[w] for w in wk(df.index)]
    np.add.at(S, pos, df.fillna(0.0).values)
    return S[IDX].sum(1)


def ci(bm, mean):
    a = 100 * 0.05 / M / 2
    return dict(mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=float(np.nanmean(bm <= 0)))


def boot(s):
    s = s.dropna()
    if len(s) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan)
    B = wsum(pd.DataFrame({'a': s, 'n': 1.0}))
    d = ci(B[:, 0] / np.where(B[:, 1] > 0, B[:, 1], np.nan), s.mean()); d['n'] = len(s)
    return d


def f(b):
    return '%+.1f [%+.1f, %+.1f]' % (b['mean'], b['lo'], b['hi'])


print('=== P-0054 training evidence ===')
for s in SYMS:
    P = DATA[s]; print(s, 'eligible nights', len(P['mid']), P['mid'].index.min().date(), '->', P['mid'].index.max().date())

print('\n-- fillability and half-spread (bp) at the slots --')
rows = []
for s in SYMS:
    P = DATA[s]
    for sl in SLOTS:
        o = P['ok'][sl]; miss = P['mid'][sl].isna(); hs = P['hs'][sl][o] * 1e4
        rows.append(dict(sym=s, slot=sl, nights=len(o), fillable=int(o.sum()), missing=int(miss.sum()), bad=int((~o & ~miss).sum()),
                         half_med=hs.median(), half_mean=hs.mean(), half_p90=hs.quantile(.9)))
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'slots.csv'), index=False)

# =====================================================================  (a)
print('\n================ (a) 20:00->01:55 move, enter 02:00, exit 09:30 ================')
SIG = {}
for s in SYMS:
    P = DATA[s]
    m = (P['mid']['01:55'] / P['mid']['20:00'] - 1).where(P['ok']['01:55'] & P['ok']['20:00'])
    v = m.dropna().abs()
    thr = v.shift(1).rolling(60, min_periods=40).quantile(0.8)        # prior 60 signal nights, current excluded
    pct = pd.Series(np.nan, index=v.index)
    va = v.values
    for i in range(len(va)):
        w = va[max(0, i - 60):i]
        if len(w) >= 40:
            pct.iloc[i] = (w < va[i]).mean()
    trig = (v >= thr) & thr.notna()
    SIG[s] = pd.DataFrame({'m': m, 'thr': thr.reindex(m.index), 'trig': trig.reindex(m.index).fillna(False).astype(bool), 'pct': pct.reindex(m.index)})
    d = SIG[s]
    print('%s: nights %d, signal available %d, with threshold %d, triggered %d (%.1f %% of thresholded); m sd %.0f bp, |m| median %.0f, p80 %.0f, p90 %.0f; up/down triggers %d/%d' % (
        s, len(d), d['m'].notna().sum(), d['thr'].notna().sum(), d['trig'].sum(), 100 * d['trig'].sum() / max(1, d['thr'].notna().sum()),
        d['m'].std() * 1e4, d['m'].abs().median() * 1e4, d['m'].abs().quantile(.8) * 1e4, d['m'].abs().quantile(.9) * 1e4,
        (d['trig'] & (d['m'] > 0)).sum(), (d['trig'] & (d['m'] < 0)).sum()))


def cell_a(cell, k, mode='main', exit_slot='09:30', only=None, syms=SYMS):
    """cell +1 = continuation, -1 = reversal. only: None | 'long' | 'short'. Returns per-night frame for bootstrapping."""
    F = pd.DataFrame(index=allc); F['c'] = 0.0; F['w'] = 0.0
    legs = []
    for s in syms:
        P = DATA[s]; d = SIG[s]
        rl = ret(P, '02:00', exit_slot, k, 1, mode); rs = ret(P, '02:00', exit_slot, k, -1, mode)
        side = (np.sign(d['m']) * cell)
        for sd, r, nm in ((1, rl, 'L'), (-1, rs, 'S')):
            if only == 'long' and sd == -1: continue
            if only == 'short' and sd == 1: continue
            t = d['trig'] & (side == sd)
            legs.append((s + nm, r.where(t), r, int(t.sum()), int((t & r.isna()).sum())))
    L = pd.DataFrame({nm: x for nm, x, _, _, _ in legs}).reindex(allc)
    cnt = L.notna().sum(axis=1)
    F['c'] = L.mean(axis=1).where(cnt > 0); F['w'] = (cnt > 0).astype(float)
    for nm, x, r, _, _ in legs:
        F['wt_' + nm] = (x.reindex(allc).notna() / cnt.where(cnt > 0)).fillna(0.0)     # night-weight share of this (sym, side)
        F['us_' + nm] = r.reindex(allc); F['un_' + nm] = r.reindex(allc).notna().astype(float)
    return F, legs


def stat_a(F, legs):
    c = F['c'].dropna()
    b = boot(c)
    B = wsum(F.assign(c=F['c'].fillna(0.0)))
    col = {n: i for i, n in enumerate(F.columns)}
    N = np.where(B[:, col['w']] > 0, B[:, col['w']], np.nan)
    base_b = np.zeros(NB); base = 0.0
    for nm, _, r, _, _ in legs:
        un = np.where(B[:, col['un_' + nm]] > 0, B[:, col['un_' + nm]], np.nan)
        base_b += B[:, col['wt_' + nm]] / N * B[:, col['us_' + nm]] / un
        base += F['wt_' + nm].sum() / F['w'].sum() * r.mean()
    d = ci(B[:, col['c']] / N - base_b, c.mean() - base)
    return b, d, base * 1e4


resA = []
for cell, name in ((1, 'A1 continuation'), (-1, 'A2 reversal')):
    out = {}
    for k in (0.0, 0.5, 1.0):
        F, legs = cell_a(cell, k); out[k] = stat_a(F, legs) + (F, legs)
    b0, d0, u0 = out[0.0][:3]; b05, d05, u05, F05, legs05 = out[0.5]; b1, d1, u1 = out[1.0][:3]
    c = F05['c'].dropna(); h1 = c[c.index < SPLIT]; h2 = c[c.index >= SPLIT]
    per = {}
    for s in SYMS:
        Fs, ls = cell_a(cell, 0.5, syms=[s]); per[s] = Fs['c'].dropna()
    Fm, lm = cell_a(cell, 0.5, mode='min'); bm, dm, _ = stat_a(Fm, lm)
    Fm1, lm1 = cell_a(cell, 1.0, mode='min')
    G = dict(G1=(b05['mean'] > 0) and (b05['lo'] > 0), G2=(d05['mean'] > 0) and (d05['lo'] > 0), G3=b1['mean'] > 0,
             G4=(h1.mean() > 0) and (h2.mean() > 0), G5=all(per[s].mean() > 0 for s in SYMS))
    trig_n = sum(n for _, _, _, n, _ in legs05); unf = sum(u for _, _, _, _, u in legs05)
    print('\n-- %s: basket nights n %d of %d eligible (%.1f %%); legs triggered %d, unfillable %d --' % (name, b05['n'], len(allc), 100 * b05['n'] / len(allc), trig_n, unf))
    print('   k0   %s | k0.5 %s Bonf [%+.1f, %+.1f] p1 %.3f | k1 %s' % (f(b0), f(b05), b05['loB'], b05['hiB'], b05['p1'], f(b1)))
    print('   cond-uncond: k0 %s | k0.5 %s p1 %.3f | k1 %s   (uncond baseline k0 %.1f, k0.5 %.1f)' % (f(d0), f(d05), d05['p1'], f(d1), u0, u05))
    print('   halves k0.5: %.1f (n %d) / %.1f (n %d); sd %.0f; win %.1f %%; drop best5 %.1f' % (h1.mean() * 1e4, len(h1), h2.mean() * 1e4, len(h2), c.std() * 1e4, 100 * (c > 0).mean(), c.sort_values().iloc[:-5].mean() * 1e4))
    print('   per member k0.5: ' + ', '.join('%s %.1f (n %d)' % (s, per[s].mean() * 1e4, len(per[s])) for s in SYMS))
    print('   by year k0.5: ' + ', '.join('%d %.1f (n %d)' % (y, c[c.index.year == y].mean() * 1e4, (c.index.year == y).sum()) for y in (2023, 2024, 2025)))
    print('   commission-min sensitivity: k0.5 %s, cond-uncond %s, k1 %.1f' % (f(bm), f(dm), Fm1['c'].mean() * 1e4))
    for only in ('long', 'short'):
        for k in (0.0, 0.5):
            Fo, lo = cell_a(cell, k, only=only); bo, do, uo = stat_a(Fo, lo)
            print('   %s-only k%.1f: n %d %s ; cond-uncond %s (uncond %.1f)' % (only, k, bo['n'], f(bo), f(do), uo))
    for k in (0.0, 0.5):
        Fx, lx = cell_a(cell, k, exit_slot='04:00'); bx, dx, ux = stat_a(Fx, lx)
        print('   report exit 04:00 k%.1f: n %d %s ; cond-uncond %s' % (k, bx['n'], f(bx), f(dx)))
    print('   gates:', G, 'PASS' if all(G.values()) else 'FAIL')
    resA.append(dict(cell=name, n=b05['n'], k0=b0['mean'], k05=b05['mean'], lo=b05['lo'], hi=b05['hi'], loB=b05['loB'], hiB=b05['hiB'], p1=b05['p1'], k1=b1['mean'],
                     D05=d05['mean'], D_lo=d05['lo'], D_hi=d05['hi'], h1=h1.mean() * 1e4, h2=h2.mean() * 1e4, **G, GATE=all(G.values())))

print('\n-- (a) dose: continuation-direction k0 return by trailing percentile of |m| (per member) --')
for s in SYMS:
    P = DATA[s]; d = SIG[s]
    g = np.sign(d['m']) * ret(P, '02:00', '09:30', 0.0)
    for lo, hi in ((0, .6), (.6, .8), (.8, .9), (.9, 1.01)):
        x = g[(d['pct'] >= lo) & (d['pct'] < hi)].dropna()
        print('   %s pct [%.1f, %.1f): n %d mean %.1f bp se %.1f' % (s, lo, hi, len(x), x.mean() * 1e4, x.std() / np.sqrt(max(1, len(x))) * 1e4))
    u = ret(P, '02:00', '09:30', 0.0)
    print('   %s unconditional long 02:00->09:30 k0 %.1f, k0.5 %.1f, sd %.0f, n %d' % (s, u.mean() * 1e4, ret(P, '02:00', '09:30', 0.5).mean() * 1e4, u.std() * 1e4, u.notna().sum()))

# =====================================================================  (b)
print('\n================ (b) buy 20:00, sell 04:00, every eligible night ================')


def month_ret(u):
    px = load_bars(u, 'TRADES')
    px = px[px.index < WALL]                                  # time wall: first step after reading
    rth = px[px['sess'] == 'RTH']
    mon = rth['cycle'].dt.to_period('M')
    last = rth.groupby(mon)['close'].last(); first = rth.groupby(mon)['open'].first()
    r = last / last.shift(1) - 1
    r.iloc[0] = last.iloc[0] / first.iloc[0] - 1
    return r


resB = []; KEEP = {}
for s, name in (('TQQQ', 'B1 TQQQ'), ('SOXL', 'B2 SOXL')):
    P = DATA[s]; nights = len(P['mid'])
    r0, r05, r1 = ret(P, '20:00', '04:00', 0.0), ret(P, '20:00', '04:00', 0.5), ret(P, '20:00', '04:00', 1.0)
    rR0 = ret(P, '04:00', '19:55', 0.0); r24_0 = ret(P, '20:00', '19:55', 0.0); r24_05 = ret(P, '20:00', '19:55', 0.5)
    E0 = r0 - r24_0 / 3.0; E05 = r05 - r24_05 / 3.0; Drest = r0 - rR0
    b0, b05, b1 = boot(r0), boot(r05), boot(r1); bE0, bE05, bDr = boot(E0), boot(E05), boot(Drest)
    v = r05.dropna(); h1 = v[v.index < SPLIT]; h2 = v[v.index >= SPLIT]
    yrs = {y: v[v.index.year == y] for y in (2023, 2024, 2025)}
    mr = month_ret(UND[s])
    per = pd.PeriodIndex(P['mid'].index, freq='M'); last_m = pd.Period('2025-11', 'M')
    mret = pd.Series(mr.reindex(per).values, index=P['mid'].index)
    part = (per == last_m)
    down = (mret < 0) & ~part; up = (mret >= 0) & ~part
    bd0, bd05, bdE = boot(r0[down]), boot(r05[down]), boot(E0[down])
    bu0, bu05, buE = boot(r0[up]), boot(r05[up]), boot(E0[up])
    G = dict(H1=(b05['mean'] > 0) and (b05['lo'] > 0), H2=b1['mean'] > 0,
             H3=(h1.mean() > 0) and (h2.mean() > 0) and all(yrs[y].mean() > 0 for y in yrs),
             H4=(bE0['mean'] > 0) and (bE0['lo'] > 0) and (bDr['mean'] > 0) and (bE05['mean'] > 0),
             H5=(bd05['mean'] > 0) and (bdE['mean'] > 0))
    abandon = (bd0['mean'] <= 0) or (bE0['mean'] <= 0)
    print('\n-- %s: eligible nights %d, fillable n %d (unfillable %d) --' % (name, nights, b05['n'], nights - b05['n']))
    print('   k0   %s | k0.5 %s Bonf [%+.1f, %+.1f] p1 %.4f | k1 %s' % (f(b0), f(b05), b05['loB'], b05['hiB'], b05['p1'], f(b1)))
    print('   sd rN %.0f bp; win %.1f %%; drop best5 k0.5 %.1f' % (r0.std() * 1e4, 100 * (v > 0).mean(), v.sort_values().iloc[:-5].mean() * 1e4))
    for mode in ('min',):
        x05 = ret(P, '20:00', '04:00', 0.5, 1, mode); x1 = ret(P, '20:00', '04:00', 1.0, 1, mode)
        print('   commission-min sensitivity: k0.5 %s | k1 %s' % (f(boot(x05)), f(boot(x1))))
    print('   X1: rest 04:00->19:55 k0 %s (sd %.0f); 24h 20:00->19:55 k0 %s, k0.5 %.1f' % (f(boot(rR0)), rR0.std() * 1e4, f(boot(r24_0)), r24_05.mean() * 1e4))
    print('   X1: E(k0) n %d %s Bonf [%+.1f, %+.1f] p1 %.4f (sd %.0f) | E(k0.5) %s | D_rest %s' % (bE0['n'], f(bE0), bE0['loB'], bE0['hiB'], bE0['p1'], E0.std() * 1e4, f(bE05), f(bDr)))
    j = pd.concat([r0, rR0], axis=1).dropna(); vs = j.iloc[:, 0].var() / (j.iloc[:, 0].var() + j.iloc[:, 1].var())
    Ev = r0 - vs * r24_0
    print('   report: variance share of night %.3f (corr rN,rR %.3f); variance-prorated excess k0 %s' % (vs, j.corr().iloc[0, 1], f(boot(Ev))))
    print('   X2 halves k0.5: %.1f (n %d) / %.1f (n %d); years: ' % (h1.mean() * 1e4, len(h1), h2.mean() * 1e4, len(h2)) +
          ', '.join('%d k0.5 %.1f k0 %.1f (n %d)' % (y, yrs[y].mean() * 1e4, r0[r0.index.year == y].mean() * 1e4, len(yrs[y])) for y in yrs))
    print('   X2 detail: ' + ' ; '.join('%s %s' % (lab, f(boot(x))) for lab, x in (('H1', h1), ('H2', h2), ('2023', yrs[2023]), ('2024', yrs[2024]), ('2025', yrs[2025]))))
    nm_down = int((mr[mr.index != last_m] < 0).sum()); nm_all = int((mr.index != last_m).sum())
    print('   X3 %s months: %d down of %d (excluded partial 2025-11: %d nights)' % (UND[s], nm_down, nm_all, int(part.sum())))
    print('   X3 down months: n %d rN k0 %s | k0.5 %s | E(k0) %s | rest k0 %.1f' % (bd0['n'], f(bd0), f(bd05), f(bdE), rR0[down].mean() * 1e4))
    print('   X3 up months:   n %d rN k0 %s | k0.5 %s | E(k0) %s | rest k0 %.1f' % (bu0['n'], f(bu0), f(bu05), f(buE), rR0[up].mean() * 1e4))
    mm = pd.DataFrame({'rn': r0.groupby(per).sum(), 'n': r0.groupby(per).count(), 'rr': rR0.groupby(per).sum()}).join(mr.rename('u'))
    mm = mm[mm.index != last_m].dropna()
    X = np.column_stack([np.ones(len(mm)), mm['u'].values]); beta, res, _, _ = np.linalg.lstsq(X, mm['rn'].values, rcond=None)
    e = mm['rn'].values - X @ beta; cov = np.linalg.inv(X.T @ X) * (e @ e) / (len(mm) - 2); se = np.sqrt(np.diag(cov))
    print('   X4 monthly: sum rN(k0) = %.2f %% (se %.2f, t %.2f) + %.3f (se %.3f, t %.2f) x %s month ret ; months %d ; months with sum rN > 0: %d ; down months with sum rN > 0: %d of %d' % (
        beta[0] * 100, se[0] * 100, beta[0] / se[0], beta[1], se[1], beta[1] / se[1], UND[s], len(mm), (mm['rn'] > 0).sum(), ((mm['rn'] > 0) & (mm['u'] < 0)).sum(), (mm['u'] < 0).sum()))
    mm.to_csv(os.path.join(OUT, f'monthly_{s}.csv'))
    print('   down months detail: ' + ', '.join('%s u %.1f%% rN %.1f%% rR %.1f%%' % (i, r.u * 100, r.rn * 100, r.rr * 100) for i, r in mm[mm['u'] < 0].iterrows()))
    # reports
    for k in (0.0, 0.5, 1.0):
        print('   report entry 20:05 k%.1f: %s' % (k, f(boot(ret(P, '20:05', '04:00', k)))))
    g = pd.DataFrame({'k0': r0 * 1e4, 'k05': r05 * 1e4}).dropna(); g['dow'] = g.index.dayofweek
    print('   by weekday of cycle (k0 / k0.5 / n): ' + ', '.join('%d: %.1f / %.1f / %d' % (d, x['k0'].mean(), x['k05'].mean(), len(x)) for d, x in g.groupby('dow')))
    kon = v[v.index < pd.Timestamp('2024-08-05')]; koff = v[v.index >= pd.Timestamp('2024-08-16')]
    print('   Korea daytime trading on (<2024-08-05) k0.5 %s n %d | off (>=2024-08-16) %s n %d' % (f(boot(kon)), len(kon), f(boot(koff)), len(koff)))
    sd = v.std() * 1e4; se190 = sd / np.sqrt(190)
    print('   power @190 nights: sd(k0.5) %.0f -> se %.1f bp; E sd %.0f -> se %.1f bp' % (sd, se190, E0.std() * 1e4, E0.std() * 1e4 / np.sqrt(190)))
    print('   gates:', G, 'PASS' if all(G.values()) else 'FAIL', '| abandon line hit:', abandon)
    resB.append(dict(cell=name, n=b05['n'], k0=b0['mean'], k05=b05['mean'], lo=b05['lo'], hi=b05['hi'], loB=b05['loB'], hiB=b05['hiB'], p1=b05['p1'], k1=b1['mean'],
                     E0=bE0['mean'], E0_lo=bE0['lo'], E0_hi=bE0['hi'], E05=bE05['mean'], Drest=bDr['mean'], h1=h1.mean() * 1e4, h2=h2.mean() * 1e4,
                     down_k0=bd0['mean'], down_k05=bd05['mean'], down_E0=bdE['mean'], up_k05=bu05['mean'], **G, GATE=all(G.values()), abandon=abandon))
    KEEP[s] = pd.DataFrame({'rN_k0': r0, 'rN_k05': r05, 'rN_k1': r1, 'rR_k0': rR0, 'r24_k0': r24_0, 'E_k0': E0, 'und_month_ret': mret})
    KEEP[s].to_csv(os.path.join(OUT, f'nights_{s}.csv'))

pd.DataFrame(resA).to_csv(os.path.join(OUT, 'main_a.csv'), index=False)
pd.DataFrame(resB).to_csv(os.path.join(OUT, 'main_b.csv'), index=False)
print('\nGATE (a):', [(r['cell'], r['GATE']) for r in resA]); print('GATE (b):', [(r['cell'], r['GATE'], 'abandon' if r['abandon'] else '') for r in resB])
