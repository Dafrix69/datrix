"""P-0059 training evidence (spec proposals/P-0059.md sections 0-7, written before this ran).
U: reopen nights (closure >= 48 h before the 20:00 overnight bar) buy / short 20:00, exit 09:30; criterion D = mean(R nights) - mean(other nights).
G: weekend gap g = mid(20:00 bar) / mid(last 19:55 bar before closure) - 1, |g| >= training median -> enter 20:05 against (REV) / with (CONT), exit 09:30.
Data only through levetf_common.load_bars (train only; wall applied inside as first step after reading; re-asserted here).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0059_tables'); os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']; UND = {'TQQQ': 'QQQ', 'SOXL': 'SOXX'}
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 59
SLOTS = ['20:00', '20:05', '04:00', '09:30', '15:55']
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def build(sym):
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL].copy()                       # time wall: first step after reading (also inside load_bars)
    ba['slot'] = ba.index.strftime('%H:%M')
    ba['hs'] = ba['half'] / ba['mid']
    ba['ok'] = ba['mid'].notna() & ba['half'].notna() & (ba['bid'] > 0) & (ba['half'] >= 0) & (ba['hs'] <= 0.02)
    smart = ba[ba['exch'] == 'SMART']
    n20 = ba[(ba['slot'] == '20:00') & (ba['exch'] == 'OVERNIGHT')]
    rows = []
    for t0, r in n20.iterrows():
        i = smart.index.searchsorted(t0) - 1
        if i < 0:
            continue
        p = smart.iloc[i]; pt = smart.index[i]
        h = (t0 - (pt + pd.Timedelta(minutes=5))).total_seconds() / 3600.0
        rows.append(dict(cycle=r['cycle'], t0=t0, h=h, prev_slot=p['slot'], prev_mid=p['mid'], prev_ok=bool(p['ok']), prev_cycle=p['cycle'],
                         sunday=t0.dayofweek == 6, dst=bool(t0.dst() != pd.Timedelta(0))))
    N = pd.DataFrame(rows).set_index('cycle')
    b = ba[ba['slot'].isin(SLOTS)]
    P = {c: b.pivot_table(index='cycle', columns='slot', values=c, aggfunc='first').reindex(N.index).reindex(columns=SLOTS) for c in ('mid', 'half', 'ok', 'hs')}
    P['ok'] = P['ok'].fillna(False).astype(bool)
    N['has0930'] = P['mid']['09:30'].notna()
    N['cls'] = np.where(~N['has0930'], 'X', np.where(N['h'] >= 48, 'R', np.where(N['h'] < 12, 'O', 'H')))
    P['N'] = N
    return P


def comm(px, mode):
    if mode == 'min':
        return 1.0 / 10000.0
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(P, e, x, k, side=1, mode='main'):
    good = P['ok'][e] & P['ok'][x]
    if side == 1:
        b = P['mid'][e] + k * P['half'][e]; s = P['mid'][x] - k * P['half'][x]
        r = s / b - 1
    else:
        s = P['mid'][e] - k * P['half'][e]; b = P['mid'][x] + k * P['half'][x]
        r = (s - b) / s
    c = comm(P['mid'][e], mode) + comm(P['mid'][x], mode) if k > 0 else 0.0
    return (r - c).where(good)


ALLS = SYMS + ['SOXS']
DATA = {s: build(s) for s in ALLS}
allc = pd.DatetimeIndex(sorted(set().union(*[set(DATA[s]['mid'].index) for s in ALLS])))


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
    S = np.zeros((W, df.shape[1])); pos = [WPOS[w] for w in wk(df.index)]
    np.add.at(S, pos, df.fillna(0.0).values)
    return S[IDX].sum(1)


def ci(bm, mean):
    a = 100 * 0.05 / M / 2
    return dict(mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=float(np.nanmean(bm <= 0)), se=float(np.nanstd(bm)) * 1e4)


def boot(s):
    s = s.dropna()
    if len(s) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan, se=np.nan)
    B = wsum(pd.DataFrame({'a': s, 'n': 1.0}))
    d = ci(B[:, 0] / np.where(B[:, 1] > 0, B[:, 1], np.nan), s.mean()); d['n'] = len(s)
    return d


def bootD(a, b):
    """difference of means mean(a) - mean(b), weeks resampled jointly."""
    a = a.dropna(); b = b.dropna()
    if len(a) == 0 or len(b) == 0:
        return dict(n=0, mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan, se=np.nan)
    F = pd.DataFrame({'a': a.reindex(allc), 'na': a.reindex(allc).notna().astype(float), 'b': b.reindex(allc), 'nb': b.reindex(allc).notna().astype(float)})
    B = wsum(F)
    dm = B[:, 0] / np.where(B[:, 1] > 0, B[:, 1], np.nan) - B[:, 2] / np.where(B[:, 3] > 0, B[:, 3], np.nan)
    d = ci(dm, a.mean() - b.mean()); d['n'] = len(a)
    return d


def f(b):
    return '%+.1f [%+.1f, %+.1f]' % (b['mean'], b['lo'], b['hi'])


def basket(series):
    L = pd.DataFrame(series).reindex(allc)
    return L.mean(axis=1).where(L.notna().sum(axis=1) > 0).dropna()


print('=== P-0059 training evidence ===')
print('\n-- night classification (per carrier) --')
for s in ALLS:
    N = DATA[s]['N']
    R = N[N['cls'] == 'R']
    print('%s: nights with 20:00 bar %d (%s -> %s); R %d (pure Sunday %d, long weekend %d; DST %d / winter %d), O %d, midweek-closure H %d, no-09:30 X %d' % (
        s, len(N), N.index.min().date(), N.index.max().date(), len(R), int(R['sunday'].sum()), int((~R['sunday']).sum()), int(R['dst'].sum()), int((~R['dst']).sum()),
        (N['cls'] == 'O').sum(), (N['cls'] == 'H').sum(), (N['cls'] == 'X').sum()))
    print('   R prev-bar slot counts:', R['prev_slot'].value_counts().to_dict(), '| R h quantiles', R['h'].quantile([0, .5, 1]).round(1).tolist())

print('\n-- fillability and half-spread (bp): R nights vs O nights --')
rows = []
for s in ALLS:
    P = DATA[s]; N = P['N']
    for cl in ('R', 'O'):
        m = N['cls'] == cl
        for sl in SLOTS:
            o = P['ok'][sl][m]; miss = P['mid'][sl][m].isna(); hs = P['hs'][sl][m][o] * 1e4
            rows.append(dict(sym=s, cls=cl, slot=sl, nights=int(m.sum()), fillable=int(o.sum()), missing=int(miss.sum()), bad=int((~o & ~miss).sum()),
                             half_med=hs.median(), half_mean=hs.mean(), half_p90=hs.quantile(.9)))
T = pd.DataFrame(rows); print(T.round(2).to_string(index=False)); T.to_csv(os.path.join(OUT, 'slots.csv'), index=False)

# ---------------------------------------------------------------- signal distribution for G (before any return)
print('\n-- G signal: weekend gap g = mid(20:00) / mid(prev 19:55) - 1 on R nights (no returns computed yet) --')
SIG = {}
for s in SYMS:
    P = DATA[s]; N = P['N']; isR = N['cls'] == 'R'
    valid = isR & (N['prev_slot'] == '19:55') & N['prev_ok'] & P['ok']['20:00']
    g = (P['mid']['20:00'] / N['prev_mid'] - 1).where(valid)
    a = g.abs().dropna(); thr = float(a.median())
    trig = (g.abs() >= thr) & valid
    SIG[s] = pd.DataFrame({'m': g, 'trig': trig, 'isR': isR})
    print('%s: R %d, valid %d (prev not 19:55: %d, prev bad: %d, 20:00 bad/missing: %d); |g| bp p10 %.0f p25 %.0f median %.0f p75 %.0f p90 %.0f max %.0f; theta = %.2f bp; triggered %d (up %d / down %d); g mean %.1f bp' % (
        s, isR.sum(), valid.sum(), (isR & (N['prev_slot'] != '19:55')).sum(), (isR & (N['prev_slot'] == '19:55') & ~N['prev_ok']).sum(), (isR & ~P['ok']['20:00']).sum(),
        *(a.quantile(q) * 1e4 for q in (.1, .25, .5, .75, .9, 1)), thr * 1e4, trig.sum(), (trig & (g > 0)).sum(), (trig & (g < 0)).sum(), g.mean() * 1e4))
    SIG[s].attrs['thr'] = thr; SIG[s].attrs['q75'] = float(a.quantile(.75))
pd.DataFrame({s: {'theta_bp': SIG[s].attrs['thr'] * 1e4} for s in SYMS}).to_csv(os.path.join(OUT, 'theta.csv'))

# =====================================================================  U
print('\n================ U: reopen night vs other nights, 20:00 -> 09:30 ================')


def U_series(e, x, k, side, mode='main', syms=SYMS, pure=False):
    R, O = {}, {}
    for s in syms:
        P = DATA[s]; N = P['N']; r = ret(P, e, x, k, side, mode)
        mR = (N['cls'] == 'R') & (N['sunday'] if pure else True)
        R[s] = r.where(mR); O[s] = r.where(N['cls'] == 'O')
    return basket(R), basket(O), R, O


def half(s, first):
    return s[s.index < SPLIT] if first else s[s.index >= SPLIT]


resU = []
for side, name in ((1, 'U+ long R night'), (-1, 'U- short R night')):
    o = {k: U_series('20:00', '09:30', k, side) for k in (0.0, 0.5, 1.0)}
    bR = {k: boot(o[k][0]) for k in o}; bO = {k: boot(o[k][1]) for k in o}; bD = {k: bootD(o[k][0], o[k][1]) for k in o}
    R05, O05, Rs, Os = o[0.5]
    dH = [half(R05, h).mean() - half(O05, h).mean() for h in (True, False)]; rH = [half(R05, h).mean() for h in (True, False)]
    dS = {s: Rs[s].mean() - Os[s].mean() for s in SYMS}
    G = dict(G1=(bR[0.5]['mean'] > 0) and (bR[0.5]['lo'] > 0), G2=(bD[0.5]['mean'] > 0) and (bD[0.5]['lo'] > 0),
             G3=(bR[1.0]['mean'] > 0) and (bD[1.0]['mean'] > 0), G4=all(x > 0 for x in dH + rH), G5=all(v > 0 for v in dS.values()))
    unf = sum(int(((DATA[s]['N']['cls'] == 'R') & ret(DATA[s], '20:00', '09:30', 0.5, side).isna()).sum()) for s in SYMS)
    print('\n-- %s: R basket nights %d, O basket nights %d; unfillable R legs %d --' % (name, bR[0.5]['n'], bO[0.5]['n'], unf))
    for k in (0.0, 0.5, 1.0):
        print('   k%.1f  R %s | O %s | D %s Bonf [%+.1f, %+.1f] p1 %.3f se %.1f' % (k, f(bR[k]), f(bO[k]), f(bD[k]), bD[k]['loB'], bD[k]['hiB'], bD[k]['p1'], bD[k]['se']))
    print('   sd R %.0f bp, sd O %.0f bp; R win %.1f %%; R k0.5 Bonf [%+.1f, %+.1f]' % (R05.std() * 1e4, O05.std() * 1e4, 100 * (R05 > 0).mean(), bR[0.5]['loB'], bR[0.5]['hiB']))
    print('   halves k0.5: D %.1f / %.1f ; R mean %.1f (n %d) / %.1f (n %d)' % (dH[0] * 1e4, dH[1] * 1e4, rH[0] * 1e4, len(half(R05, True)), rH[1] * 1e4, len(half(R05, False))))
    print('   per carrier k0.5: ' + ' ; '.join('%s R %.1f (n %d) O %.1f D %s' % (s, Rs[s].mean() * 1e4, Rs[s].notna().sum(), Os[s].mean() * 1e4, f(bootD(Rs[s], Os[s]))) for s in SYMS))
    print('   by year k0.5 (R / O / D): ' + ', '.join('%d %.1f / %.1f / %.1f (nR %d)' % (y, R05[R05.index.year == y].mean() * 1e4, O05[O05.index.year == y].mean() * 1e4,
          (R05[R05.index.year == y].mean() - O05[O05.index.year == y].mean()) * 1e4, (R05.index.year == y).sum()) for y in (2023, 2024, 2025)))
    Rd = R05.sort_values().iloc[:-5]
    print('   drop best 5 R nights: R %.1f, D %.1f' % (Rd.mean() * 1e4, (Rd.mean() - O05.mean()) * 1e4))
    Rm, Om, _, _ = U_series('20:00', '09:30', 0.5, side, 'min'); Rm1, Om1, _, _ = U_series('20:00', '09:30', 1.0, side, 'min')
    print('   commission-min: k0.5 R %s D %s | k1 R %.1f D %.1f' % (f(boot(Rm)), f(bootD(Rm, Om)), Rm1.mean() * 1e4, (Rm1.mean() - Om1.mean()) * 1e4))
    for lab, e, x in (('exit 04:00 (semi-seen)', '20:00', '04:00'), ('leg 04:00->09:30', '04:00', '09:30'), ('entry 20:05', '20:05', '09:30')):
        for k in (0.0, 0.5):
            a, b, _, _ = U_series(e, x, k, side)
            print('   report %s k%.1f: R %s | O %.1f | D %s' % (lab, k, f(boot(a)), b.mean() * 1e4, f(bootD(a, b))))
    a, b, _, _ = U_series('20:00', '09:30', 0.5, side, pure=True)
    print('   report pure Sunday only k0.5: n %d R %s | D %s' % (len(a), f(boot(a)), f(bootD(a, b))))
    print('   gates:', G, 'PASS' if all(G.values()) else 'FAIL')
    resU.append(dict(cell=name, nR=bR[0.5]['n'], nO=bO[0.5]['n'], R_k0=bR[0.0]['mean'], R_k05=bR[0.5]['mean'], R_lo=bR[0.5]['lo'], R_hi=bR[0.5]['hi'], R_k1=bR[1.0]['mean'],
                     D_k0=bD[0.0]['mean'], D_k05=bD[0.5]['mean'], D_lo=bD[0.5]['lo'], D_hi=bD[0.5]['hi'], D_loB=bD[0.5]['loB'], D_hiB=bD[0.5]['hiB'], D_p1=bD[0.5]['p1'], D_se=bD[0.5]['se'],
                     D_k1=bD[1.0]['mean'], D_h1=dH[0] * 1e4, D_h2=dH[1] * 1e4, **G, GATE=all(G.values())))
    if side == 1:
        pd.DataFrame({'R_k05': R05, 'O_k05': O05}).to_csv(os.path.join(OUT, 'nights_U.csv'))

print('\n-- report: SOXS long on R nights (long-only expression of U- for the SOXL side), 20:00 -> 09:30 --')
for k in (0.0, 0.5, 1.0):
    a, b, _, _ = U_series('20:00', '09:30', k, 1, syms=['SOXS'])
    print('   k%.1f: R n %d %s | O %.1f | D %s' % (k, len(a), f(boot(a)), b.mean() * 1e4, f(bootD(a, b))))

print('\n-- report: D (long, k0, 20:00->09:30) split by sign of the underlying RTH return on the last trading day before the R night --')
for s in SYMS:
    px = load_bars(UND[s], 'TRADES')
    px = px[px.index < WALL]                                  # time wall: first step after reading
    rth = px[px['sess'] == 'RTH']
    dr = rth.groupby('cycle')['close'].last() / rth.groupby('cycle')['open'].first() - 1
    P = DATA[s]; N = P['N']; r = ret(P, '20:00', '09:30', 0.0)
    prevr = pd.Series(dr.reindex(N['prev_cycle']).values, index=N.index)
    O = r.where(N['cls'] == 'O')
    for lab, m in (('prev day down', prevr < 0), ('prev day up', prevr >= 0)):
        a = r.where((N['cls'] == 'R') & m); print('   %s %s: n %d R %.1f D %s' % (s, lab, a.notna().sum(), a.mean() * 1e4, f(bootD(a, O))))

# =====================================================================  G
print('\n================ G: weekend gap, enter 20:05, exit 09:30 ================')


def cell_g(cell, k, mode='main', exit_slot='09:30', only=None, syms=SYMS, thr_mode='median'):
    """cell +1 = continuation, -1 = reversal."""
    legs = []
    for s in syms:
        P = DATA[s]; d = SIG[s]
        rl = ret(P, '20:05', exit_slot, k, 1, mode).where(d['isR']); rs = ret(P, '20:05', exit_slot, k, -1, mode).where(d['isR'])
        if thr_mode == 'median': tg = d['trig']
        elif thr_mode == 'none': tg = d['m'].notna() & (d['m'] != 0)
        else: tg = d['m'].abs() >= d.attrs['q75']
        side = np.sign(d['m']) * cell
        for sd, r, nm in ((1, rl, 'L'), (-1, rs, 'S')):
            if only == 'long' and sd == -1: continue
            if only == 'short' and sd == 1: continue
            t = tg & (side == sd)
            legs.append((s + nm, r.where(t), r, int(t.sum()), int((t & r.isna()).sum())))
    L = pd.DataFrame({nm: x for nm, x, _, _, _ in legs}).reindex(allc)
    cnt = L.notna().sum(axis=1)
    F = pd.DataFrame(index=allc); F['c'] = L.mean(axis=1).where(cnt > 0); F['w'] = (cnt > 0).astype(float)
    for nm, x, r, _, _ in legs:
        F['wt_' + nm] = (x.reindex(allc).notna() / cnt.where(cnt > 0)).fillna(0.0)
        F['us_' + nm] = r.reindex(allc); F['un_' + nm] = r.reindex(allc).notna().astype(float)
    return F, legs


def stat_g(F, legs):
    c = F['c'].dropna(); b = boot(c)
    B = wsum(F.assign(c=F['c'].fillna(0.0))); col = {n: i for i, n in enumerate(F.columns)}
    N = np.where(B[:, col['w']] > 0, B[:, col['w']], np.nan)
    base_b = np.zeros(NB); base = 0.0
    for nm, _, r, _, _ in legs:
        un = np.where(B[:, col['un_' + nm]] > 0, B[:, col['un_' + nm]], np.nan)
        base_b += B[:, col['wt_' + nm]] / N * B[:, col['us_' + nm]] / un
        base += F['wt_' + nm].sum() / F['w'].sum() * r.mean()
    return b, ci(B[:, col['c']] / N - base_b, c.mean() - base), base * 1e4


for s in SYMS:
    P = DATA[s]; isR = SIG[s]['isR']
    print('   unconditional long 20:05->09:30 on R nights %s: ' % s + ', '.join('k%.1f %.1f' % (k, ret(P, '20:05', '09:30', k).where(isR).mean() * 1e4) for k in (0.0, 0.5, 1.0)) + ' (n %d, sd %.0f)' % (
        ret(P, '20:05', '09:30', 0.0).where(isR).notna().sum(), ret(P, '20:05', '09:30', 0.0).where(isR).std() * 1e4))

resG = []
for cell, name in ((-1, 'G-REV'), (1, 'G-CONT')):
    out = {k: stat_g(*cell_g(cell, k)) + cell_g(cell, k) for k in (0.0, 0.5, 1.0)}
    b0, d0, u0 = out[0.0][:3]; b05, d05, u05, F05, legs05 = out[0.5]; b1, d1, u1 = out[1.0][:3]
    c = F05['c'].dropna(); h1 = half(c, True); h2 = half(c, False)
    per = {s: cell_g(cell, 0.5, syms=[s])[0]['c'].dropna() for s in SYMS}
    G = dict(G1=(b05['mean'] > 0) and (b05['lo'] > 0), G2=(d05['mean'] > 0) and (d05['lo'] > 0), G3=b1['mean'] > 0,
             G4=(h1.mean() > 0) and (h2.mean() > 0), G5=all(per[s].mean() > 0 for s in SYMS))
    nR = int(pd.concat([SIG[s]['isR'].reindex(allc).fillna(False) for s in SYMS], axis=1).any(axis=1).sum())
    print('\n-- %s: basket trigger nights n %d of %d R nights (%.1f %%); legs triggered %d, unfillable %d --' % (name, b05['n'], nR, 100 * b05['n'] / nR,
          sum(n for _, _, _, n, _ in legs05), sum(u for _, _, _, _, u in legs05)))
    print('   k0   %s | k0.5 %s Bonf [%+.1f, %+.1f] p1 %.3f se %.1f | k1 %s' % (f(b0), f(b05), b05['loB'], b05['hiB'], b05['p1'], b05['se'], f(b1)))
    print('   cond-uncond: k0 %s se %.1f | k0.5 %s p1 %.3f | k1 %s   (uncond baseline k0 %.1f, k0.5 %.1f)' % (f(d0), d0['se'], f(d05), d05['p1'], f(d1), u0, u05))
    print('   halves k0.5: %.1f (n %d) / %.1f (n %d); sd %.0f; win %.1f %%; drop best5 %.1f' % (h1.mean() * 1e4, len(h1), h2.mean() * 1e4, len(h2), c.std() * 1e4, 100 * (c > 0).mean(), c.sort_values().iloc[:-5].mean() * 1e4))
    print('   per carrier k0.5: ' + ', '.join('%s %.1f (n %d)' % (s, per[s].mean() * 1e4, len(per[s])) for s in SYMS))
    print('   by year k0.5: ' + ', '.join('%d %.1f (n %d)' % (y, c[c.index.year == y].mean() * 1e4, (c.index.year == y).sum()) for y in (2023, 2024, 2025)))
    bm, dm, _ = stat_g(*cell_g(cell, 0.5, mode='min')); Fm1, _ = cell_g(cell, 1.0, mode='min')
    print('   commission-min: k0.5 %s, cond-uncond %s, k1 %.1f' % (f(bm), f(dm), Fm1['c'].mean() * 1e4))
    for k in (0.0, 0.5):
        bo, do, uo = stat_g(*cell_g(cell, k, only='long'))
        print('   long-only half k%.1f: n %d %s ; cond-uncond %s (uncond %.1f)' % (k, bo['n'], f(bo), f(do), uo))
    for ex in ('04:00', '15:55'):
        for k in (0.0, 0.5):
            bx, dx, ux = stat_g(*cell_g(cell, k, exit_slot=ex))
            print('   report exit %s k%.1f: n %d %s ; cond-uncond %s' % (ex, k, bx['n'], f(bx), f(dx)))
    for tm in ('none', 'q75'):
        for k in (0.0, 0.5):
            bx, dx, ux = stat_g(*cell_g(cell, k, thr_mode=tm))
            print('   report threshold %s k%.1f: n %d %s ; cond-uncond %s' % (tm, k, bx['n'], f(bx), f(dx)))
    print('   gates:', G, 'PASS' if all(G.values()) else 'FAIL')
    resG.append(dict(cell=name, n=b05['n'], k0=b0['mean'], k05=b05['mean'], lo=b05['lo'], hi=b05['hi'], loB=b05['loB'], hiB=b05['hiB'], p1=b05['p1'], se=b05['se'], k1=b1['mean'],
                     D0=d0['mean'], D0_lo=d0['lo'], D0_hi=d0['hi'], D0_se=d0['se'], D05=d05['mean'], D_lo=d05['lo'], D_hi=d05['hi'], h1=h1.mean() * 1e4, h2=h2.mean() * 1e4, **G, GATE=all(G.values())))
    F05[['c']].dropna().to_csv(os.path.join(OUT, 'nights_%s.csv' % name))

pd.DataFrame(resU).to_csv(os.path.join(OUT, 'main_U.csv'), index=False)
pd.DataFrame(resG).to_csv(os.path.join(OUT, 'main_G.csv'), index=False)
print('\nGATE U:', [(r['cell'], r['GATE']) for r in resU]); print('GATE G:', [(r['cell'], r['GATE']) for r in resG])
