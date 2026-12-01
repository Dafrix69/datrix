"""V-0058: independent validation of P-0058 (pre-noon momentum, TQQQ + SOXL; 12:00 -> 14:00 in the direction of
m = close(11:55) / previous full day's close(15:55) - 1, when |m| >= own trailing-60 80th pct).

Written from the data dictionary only (no import of levetf_common or any proposer code).
Usage:  python -I V-0058_premomentum.py train      (training reproduction)
        python -I V-0058_premomentum.py test       (test period, ONE run only; guarded by TEST_ALREADY_RUN)

Data: ~/Data/tws_etf/<SYM>/SMART_{TRADES,BID_ASK}/*.parquet, 5-min bars, ts = UTC bar start.
BID_ASK: open = time-weighted bid, close = time-weighted ask.
Wall: entry < 2025-11-03 20:00 ET = train; test to 2026-11-06.
"""
import os, sys, glob, json
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')

MODE = sys.argv[1] if len(sys.argv) > 1 else 'train'
assert MODE in ('train', 'test', 'dryrun')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'V-0058_tables'); os.makedirs(OUT, exist_ok=True)
GUARD = os.path.join(OUT, 'TEST_ALREADY_RUN')
if MODE == 'test':
    if os.path.exists(GUARD):
        sys.exit('test period already run once; refusing')
    open(GUARD, 'w').write(pd.Timestamp.now().isoformat())

ROOT = os.path.expanduser('~/Data/tws_etf')
TZ = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=TZ)
END = pd.Timestamp('2026-11-07 00:00', tz=TZ)
SYMS = ['TQQQ', 'SOXL']; INV = {'SOXL': 'SOXS'}
LOOK, PCT, NB, SEED = 60, 0.80, 10000, 20261110
# exchange-calendar 13:00 closes (verified 2026-07-02 is a full day from volume after 13:00; spec listed it -> sensitivity)
HALF = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03',
                       '2025-11-28', '2025-12-24'])
HALF_SPEC_EXTRA = pd.to_datetime(['2026-07-02'])
FOMC = pd.to_datetime(['2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01',
                       '2024-06-12', '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19',
                       '2025-05-07', '2025-06-18', '2025-07-30', '2025-09-17', '2025-10-29',
                       '2025-12-10', '2026-01-28', '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16',
                       '2026-10-28'])
if MODE == 'dryrun':   # test-mode code paths on a pseudo-test window inside training (wall unchanged)
    P0, P1, SPLIT = pd.Timestamp('2025-01-01'), pd.Timestamp('2025-11-03'), pd.Timestamp('2025-06-01')
elif MODE == 'train':
    P0, P1, SPLIT = pd.Timestamp('2000-01-01'), pd.Timestamp('2025-11-03'), pd.Timestamp('2024-09-01')
else:
    P0, P1, SPLIT = pd.Timestamp('2025-11-04'), pd.Timestamp('2026-11-06'), pd.Timestamp('2026-05-06')
LOG = open(os.path.join(OUT, f'{MODE}_summary.txt'), 'w')


def out(*a):
    s = ' '.join(str(x) for x in a); print(s); LOG.write(s + '\n'); LOG.flush()


def load(sym, what):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(TZ)
    lim = END if MODE == 'test' else WALL
    d = d[d['ts'] < lim]                                                       # time wall, first step after reading
    d = d.drop_duplicates('ts').sort_values('ts')
    mins = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    d = d[(mins >= 570) & (mins < 960)].copy()                                  # RTH bars only (09:30..15:55 starts)
    d['day'] = d['ts'].dt.tz_localize(None).dt.normalize()
    d['hm'] = d['ts'].dt.strftime('%H:%M')
    return d


def day_table(sym, half=HALF, true_prev=False):
    tr, ba = load(sym, 'TRADES'), load(sym, 'BID_ASK')
    nba = ba.groupby('day').size()
    full = nba.index[(nba >= 70) & ~nba.index.isin(half)]
    trp = tr.pivot_table(index='day', columns='hm', values='close', aggfunc='first')
    c1155 = trp['11:55'].reindex(full); c1555 = trp['15:55'].reindex(full)
    last_close = tr.groupby('day')['close'].last()                              # last RTH trade incl. half days
    prev_true = last_close.shift(1)
    prev = prev_true.reindex(full) if true_prev else c1555.shift(1)
    m = c1155 / prev - 1
    a = m.abs().dropna()
    q = a.rolling(LOOK, min_periods=LOOK).quantile(PCT).shift(1).reindex(full)
    ok = m.notna() & q.notna() & ~full.isin(FOMC)
    # Rule 201 flag (approx.): 09:30-11:55 low <= 0.9 x previous regular close, or previous session hit it
    low_am = tr[tr['hm'] < '12:00'].groupby('day')['low'].min()
    low_day = tr.groupby('day')['low'].min()
    hit = (low_day <= 0.9 * prev_true)
    ssr_today = (low_am <= 0.9 * prev_true.reindex(low_am.index))
    ssr = (ssr_today | hit.shift(1).reindex(low_am.index).fillna(False).astype(bool)).reindex(full).fillna(False)
    g = pd.DataFrame(dict(m=m, q=q, ok=ok, ssr=ssr.astype(bool)), index=full)
    g['trig'] = g['ok'] & (g['m'].abs() >= g['q'])
    g['d'] = np.sign(g['m'])
    for hm in ('12:00', '14:00', '15:55'):
        b = ba[ba['hm'] == hm].drop_duplicates('day').set_index('day').reindex(full)
        mid = (b['open'] + b['close']) / 2; hf = (b['close'] - b['open']) / 2
        g['mid' + hm] = mid; g['half' + hm] = hf
        g['fill' + hm] = mid.notna() & (b['open'] > 0) & (hf >= 0) & (hf / mid <= 0.02)
    g['nba'] = nba.reindex(full)
    return g


def leg_returns(g, k, x='14:00', comm='main'):
    me, he = g['mid12:00'], g['half12:00']; mx, hx = g['mid' + x], g['half' + x]
    good = g['fill12:00'] & g['fill' + x]
    be, se = me + k * he, me - k * he; bx, sx = mx + k * hx, mx - k * hx
    if k == 0:
        cl = cs = 0.0
    elif comm == 'min':
        cl = cs = 2e-4
    else:
        f = lambda px: np.maximum(1.0, 0.005 * 1e4 / px) / 1e4                # shares fixed at entry
        cl = 2 * f(be); cs = 2 * f(se)
    L = (sx / be - 1 - cl).where(good)
    S = (1 - bx / se - cs).where(good)                                        # short: 1 - buyback/sell - comm
    return L, S


def in_period(idx):
    return (idx >= P0) & (idx <= P1)


def legs(G, k, x='14:00', comm='main', act='trig'):
    rows = []
    for s in SYMS:
        g = G[s]; L, S = leg_returns(g, k, x, comm)
        t = g[g['ok'] & in_period(g.index)].copy()
        t['sym'] = s; t['L'] = L.reindex(t.index); t['S'] = S.reindex(t.index)
        if s in INV:
            gi = G[INV[s]].reindex(g.index)
            Li, _ = leg_returns(gi, k, x, comm); t['Linv'] = Li.reindex(t.index)
        else:
            t['Linv'] = np.nan
        if act == 'trig':
            t['act'] = t['trig']
        elif act == 'below':
            t['act'] = ~t['trig'] & (t['m'] != 0)
        elif act == 'all':
            t['act'] = t['m'] != 0
        t['rA'] = np.where(t['d'] > 0, t['L'], t['S']); t['rA'] = t['rA'].where(t['act'])
        t['ratio'] = (t['m'].abs() / t['q']).where(t['trig'])
        rows.append(t.rename_axis('day').reset_index())
    return pd.concat(rows, ignore_index=True)


# ---------------- load ----------------
G = {s: day_table(s) for s in SYMS + ['SOXS']}
for s in SYMS + ['SOXS']:
    g = G[s]; p = g[in_period(g.index)]
    out(s, 'full days in table', len(g), g.index.min().date(), '->', g.index.max().date(), '| in period', len(p),
        '| ok', int(p['ok'].sum()), '| trig', int(p['trig'].sum()))


# data consistency (no returns): TRADES 11:55 close vs BID_ASK 11:55 mid; largest |m|
for s in SYMS + ['SOXS']:
    tr, ba = load(s, 'TRADES'), load(s, 'BID_ASK')
    a = tr[tr['hm'] == '11:55'].set_index('day')['close']; b = ba[ba['hm'] == '11:55'].set_index('day')
    r = (a / ((b['open'] + b['close']) / 2)).dropna(); r = r[in_period(r.index)]
    out('%s 11:55 TRADES/mid ratio: min %.4f max %.4f n %d | max |m| in period %.1f%%' % (s, r.min(), r.max(), len(r), 100 * G[s]['m'][in_period(G[s].index)].abs().max()))

# weeks for bootstrap: ISO weeks of every cycle in the period
alld = sorted(set().union(*[set(G[s].index[in_period(G[s].index)]) for s in SYMS]))
ALLD = pd.DatetimeIndex(alld)


def wkey(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


WEEKS = np.array(sorted(set(wkey(ALLD)))); NW = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, NW), dtype=np.int64); IDX[:, 0] = rng.integers(0, NW, NB)
rs = rng.random((NB, NW)) < 0.25; rw = rng.integers(0, NW, (NB, NW))
for j in range(1, NW):
    IDX[:, j] = np.where(rs[:, j], rw[:, j], (IDX[:, j - 1] + 1) % NW)


def bm(s):
    s = s.dropna(); num = np.zeros(NW); den = np.zeros(NW)
    if len(s):
        pos = np.array([WPOS[w] for w in wkey(s.index)])
        np.add.at(num, pos, s.values); np.add.at(den, pos, 1.0)
    d = den[IDX].sum(1)
    return num[IDX].sum(1) / np.where(d > 0, d, np.nan)


def ci(pt, b):
    return dict(mean=pt * 1e4, lo=np.nanpercentile(b, 2.5) * 1e4, hi=np.nanpercentile(b, 97.5) * 1e4,
                loB=np.nanpercentile(b, 1.25) * 1e4, hiB=np.nanpercentile(b, 98.75) * 1e4, p1=float(np.nanmean(b <= 0)))


def st(s):
    s = s.dropna()
    if not len(s):
        return dict(mean=np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan, n=0)
    d = ci(s.mean(), bm(s)); d['n'] = len(s); return d


def f(d):
    return '%+.2f [%+.2f, %+.2f] (Bonf97.5 [%+.2f, %+.2f]) p1 %.4f n %d' % (d['mean'], d['lo'], d['hi'], d['loB'], d['hiB'], d['p1'], d['n'])


def cellA(T, syms=SYMS, drop_ssr=False):
    t = T[T['sym'].isin(syms)].copy()
    if drop_ssr:
        t.loc[(t['d'] < 0) & t['ssr'], 'rA'] = np.nan
    S = t.groupby('day')['rA'].mean()
    dbar = t[t['rA'].notna()].groupby('day')['d'].mean().reindex(S.index)
    U = t.groupby('day')['L'].mean()
    S.index = pd.DatetimeIndex(S.index); dbar.index = S.index; U.index = pd.DatetimeIndex(U.index)
    return S, dbar, U


def DA(T0, **kw):
    S, dbar, U = cellA(T0, **kw)
    return ci(S.mean() - dbar.mean() * U.mean(), bm(S) - bm(dbar) * bm(U))


def cellB(T):
    t = T
    up = t[t['act'] & (t['d'] > 0)]; dn = t[t['act'] & (t['d'] < 0) & t['sym'].isin(INV)]
    lg = pd.concat([pd.DataFrame(dict(day=up['day'], inst=up['sym'], r=up['L'])),
                    pd.DataFrame(dict(day=dn['day'], inst=dn['sym'].map(INV), r=dn['Linv']))], ignore_index=True)
    unf = int(lg['r'].isna().sum()); lg = lg.dropna(subset=['r'])
    S = lg.groupby('day')['r'].mean(); S.index = pd.DatetimeIndex(S.index)
    w = lg.assign(one=1.0).pivot_table(index='day', columns='inst', values='one', aggfunc='sum').reindex(columns=['TQQQ', 'SOXL', 'SOXS']).fillna(0.0)
    w = w.div(w.sum(1), axis=0); w.index = pd.DatetimeIndex(w.index)
    Uj = {'TQQQ': t[t['sym'] == 'TQQQ'].set_index('day')['L'], 'SOXL': t[t['sym'] == 'SOXL'].set_index('day')['L'],
          'SOXS': t[t['sym'] == 'SOXL'].set_index('day')['Linv']}
    for j in Uj:
        Uj[j].index = pd.DatetimeIndex(Uj[j].index)
    return S, w, Uj, lg, unf


def halves(v):
    v = v.dropna()
    a, b = v[v.index < SPLIT], v[v.index >= SPLIT]
    return '%+.2f (n %d) / %+.2f (n %d)' % (a.mean() * 1e4, len(a), b.mean() * 1e4, len(b))


def years(v):
    v = v.dropna(); return ' '.join('%d %+.2f (n %d)' % (y, g.mean() * 1e4, len(g)) for y, g in v.groupby(v.index.year))


def conc(v):
    v = v.dropna().sort_values()
    o = 'median %+.2f win %.1f%% sd %.1f' % (v.median() * 1e4, 100 * (v > 0).mean(), v.std() * 1e4)
    for nd in (1, 3, 5, 10):
        o += ' | drop best %d %+.2f' % (nd, v.iloc[:-nd].mean() * 1e4)
    for nd in (5, 10):
        o += ' | trim both %d %+.2f' % (nd, v.iloc[nd:-nd].mean() * 1e4)
    return o


def mdd(v):
    c = (v.dropna().sort_index() * 1e4).cumsum(); return float((c - c.cummax()).min())


# ---------------- core ----------------
TK = {k: legs(G, k) for k in (0.0, 0.5, 1.0)}
TKmin = {k: legs(G, k, comm='min') for k in (0.5, 1.0)}
T0 = TK[0.0]
out('\n== period', MODE, P0.date(), '->', P1.date(), '| weeks', NW, '| seed', SEED)
out('-- signal distribution / counts --')
for s in SYMS:
    t = T0[T0['sym'] == s]; g = G[s]; gp = g[in_period(g.index)]
    out('%s: full days %d, FOMC removed %d, no signal %d, tradeable %d, triggered %d (%.1f%%; up %d dn %d), q median %.0f bp, |m| median %.0f bp, '
        'unfillable (trig, entry or exit) %d, unfillable (all tradeable) %d, SSR-flag days %d, SSR short legs %d, half-spread 12:00 %.2f bp 14:00 %.2f bp' % (
        s, len(gp), int(gp.index.isin(FOMC).sum()), int(gp['m'].isna().sum()), len(t), t['trig'].sum(), 100 * t['trig'].mean(),
        (t['trig'] & (t['d'] > 0)).sum(), (t['trig'] & (t['d'] < 0)).sum(), t['q'].median() * 1e4, t['m'].abs().median() * 1e4,
        (t['trig'] & t['L'].isna()).sum(), t['L'].isna().sum(), t['ssr'].sum(), (t['trig'] & (t['d'] < 0) & t['ssr']).sum(),
        (t['half12:00'] / t['mid12:00']).mean() * 1e4, (t['half14:00'] / t['mid14:00']).mean() * 1e4))
tsx = T0[(T0['sym'] == 'SOXL') & T0['trig'] & (T0['d'] < 0)]
out('SOXS legs needed %d, unfillable %d' % (len(tsx), tsx['Linv'].isna().sum()))

out('\n-- CELL A --')
RA = {}
for k in (0.0, 0.5, 1.0):
    S, dbar, U = cellA(TK[k]); RA[k] = S; out('A k %.1f: %s' % (k, f(st(S))))
S0, dbar0, U0 = cellA(T0)
out('tradeable days %d | triggered days %d (%.1f%%) | up-only %d, down-only %d, mixed %d | U k0 %+.2f | mean dbar %.3f' % (
    U0.notna().sum(), S0.notna().sum(), 100 * S0.notna().sum() / U0.notna().sum(), (dbar0 == 1).sum(), (dbar0 == -1).sum(),
    ((dbar0.abs() < 1) & dbar0.notna()).sum(), U0.mean() * 1e4, dbar0.mean()))
d = DA(T0); out('D_A %+.2f [%+.2f, %+.2f] (Bonf [%+.2f, %+.2f]) P(D<=0) %.4f' % (d['mean'], d['lo'], d['hi'], d['loB'], d['hiB'], d['p1']))
out('halves k0.5:', halves(RA[0.5]), '| years k0.5:', years(RA[0.5]))
out('conc k0.5:', conc(RA[0.5])); out('max drawdown k0.5 (bp, cumulative day series): %.0f' % mdd(RA[0.5]))
for k in (0.5, 1.0):
    S, _, _ = cellA(TKmin[k]); out('A k %.1f $1/order: %s' % (k, f(st(S))))
tR = TK[0.5].copy(); tR['rA'] = np.where(tR['d'] > 0, tR['S'], tR['L']); tR['rA'] = tR['rA'].where(tR['act'])
vR = tR.groupby('day')['rA'].mean(); vR.index = pd.DatetimeIndex(vR.index)
out('reversal direction k0.5 (reconcile -55.33, halves -77.03/-36.69 in train): %+.2f | halves %s' % (vR.mean() * 1e4, halves(vR)))

out('\n-- per member (cell A) --')
for s in SYMS:
    for k in (0.0, 0.5, 1.0):
        S, _, _ = cellA(TK[k], [s]); out('%s k %.1f: %s' % (s, k, f(st(S))))
    d = DA(T0, syms=[s]); S5, _, U = cellA(TK[0.5], [s])
    out('%s D %+.2f [%+.2f, %+.2f] | U %+.2f | halves %s | %s' % (s, d['mean'], d['lo'], d['hi'], U.mean() * 1e4, halves(S5), conc(S5)))

out('\n-- long leg / short leg --')
for lab, syms in (('BASKET', SYMS), ('TQQQ', ['TQQQ']), ('SOXL', ['SOXL'])):
    t = T0[T0['sym'].isin(syms)]
    U = t.groupby('day')['L'].mean(); U.index = pd.DatetimeIndex(U.index)
    up = t[t['act'] & (t['d'] > 0)].groupby('day')['L'].mean(); up.index = pd.DatetimeIndex(up.index)
    dn = t[t['act'] & (t['d'] < 0)].groupby('day')['L'].mean(); dn.index = pd.DatetimeIndex(dn.index)
    xl = ci(up.mean() - U.mean(), bm(up) - bm(U)); xs = ci(U.mean() - dn.mean(), bm(U) - bm(dn))
    out('%s k0: U %+.2f | after up n %d long %+.2f X_long %+.2f [%+.2f, %+.2f] p1 %.3f | after down n %d long %+.2f X_short %+.2f [%+.2f, %+.2f] p1 %.3f' % (
        lab, U.mean() * 1e4, up.notna().sum(), up.mean() * 1e4, xl['mean'], xl['lo'], xl['hi'], xl['p1'],
        dn.notna().sum(), dn.mean() * 1e4, xs['mean'], xs['lo'], xs['hi'], xs['p1']))
    for k in (0.5, 1.0):
        tk = TK[k][TK[k]['sym'].isin(syms)]
        lu = tk[tk['act'] & (tk['d'] > 0)].groupby('day')['L'].mean(); lu.index = pd.DatetimeIndex(lu.index)
        ls = tk[tk['act'] & (tk['d'] < 0)].groupby('day')['S'].mean(); ls.index = pd.DatetimeIndex(ls.index)
        out('   %s k %.1f strategy: long leg %s | halves %s' % (lab, k, f(st(lu)), halves(lu)))
        out('   %s k %.1f strategy: SHORT leg %s | halves %s' % (lab, k, f(st(ls)), halves(ls)))
        if k == 0.5:
            out('   %s short leg conc: %s' % (lab, conc(ls)))
            out('   %s long  leg conc: %s' % (lab, conc(lu)))

out('\n-- Rule 201 (T8) --')
t = TK[0.5]; sh = t['act'] & (t['d'] < 0); fl = sh & t['ssr']
out('short legs %d, flagged %d on %d days (%s) | flagged mean k0.5 %+.2f | unflagged short mean %+.2f' % (
    sh.sum(), fl.sum(), t[fl]['day'].nunique(), t[fl].groupby('sym').size().to_dict(), t[fl]['rA'].mean() * 1e4, t[sh & ~t['ssr']]['rA'].mean() * 1e4))
out(t[fl][['day', 'sym', 'm', 'rA']].assign(m=lambda x: (x.m * 100).round(2), rA=lambda x: (x.rA * 1e4).round(0)).to_string(index=False))
for k in (0.0, 0.5, 1.0):
    S, _, _ = cellA(TK[k], drop_ssr=True); out('A flagged shorts flat, k %.1f: %s' % (k, f(st(S))))
S, _, _ = cellA(TK[0.5], drop_ssr=True); out('   conc %s' % conc(S))

out('\n-- CELL B --')
RB = {}
for k in (0.0, 0.5, 1.0):
    S, w, Uj, lg, unf = cellB(TK[k]); RB[k] = S; out('B k %.1f: %s | unfillable legs %d' % (k, f(st(S)), unf))
    if k == 0.5:
        pt = S.mean() - sum(w[j].mean() * Uj[j].mean() for j in Uj)
        b = bm(S) - sum(bm(w[j]) * bm(Uj[j]) for j in Uj); d = ci(pt, b)
        out('  D_B %+.2f [%+.2f, %+.2f] P(D<=0) %.4f | weights %s | U^j k0.5 %s' % (d['mean'], d['lo'], d['hi'], d['p1'], w.mean().round(3).to_dict(),
            {j: round(Uj[j].mean() * 1e4, 2) for j in Uj}))
        out('  halves %s | years %s' % (halves(S), years(S))); out('  conc %s' % conc(S))
        for inst in ('TQQQ', 'SOXL', 'SOXS'):
            v = lg[lg['inst'] == inst].set_index('day')['r']; v.index = pd.DatetimeIndex(v.index)
            x = ci(v.mean() - Uj[inst].mean(), bm(v) - bm(Uj[inst]))
            out('  leg %s: %s | excess vs buy-every-day %+.2f [%+.2f, %+.2f]' % (inst, f(st(v)), x['mean'], x['lo'], x['hi']))
        lu = lg[lg['inst'] != 'SOXS']; v = lu.groupby('day')['r'].mean(); v.index = pd.DatetimeIndex(v.index)
        wu = lu.assign(one=1.0).pivot_table(index='day', columns='inst', values='one', aggfunc='sum').reindex(columns=['TQQQ', 'SOXL']).fillna(0)
        wu = wu.div(wu.sum(1), axis=0)
        out('  up legs basket %+.2f excess %+.2f (n %d)' % (v.mean() * 1e4, (v.mean() - sum(wu[j].mean() * Uj[j].mean() for j in ('TQQQ', 'SOXL'))) * 1e4, len(v)))
for k in (0.5, 1.0):
    S, *_ = cellB(TKmin[k]); out('B k %.1f $1/order: %s' % (k, f(st(S))))

out('\n-- largest / worst days, A k0.5 --')
t5 = TK[0.5][TK[0.5]['act']]
desc = t5.groupby('day').apply(lambda g: ' '.join('%s %s m%+.1f%% r%+.0f%s' % (r.sym, 'L' if r.d > 0 else 'S', r.m * 100, r.rA * 1e4,
                               '*' if (r.ssr and r.d < 0) else '') for r in g.itertuples()))
desc.index = pd.DatetimeIndex(desc.index)
v = RA[0.5].dropna().sort_values()
tb = pd.DataFrame({'bp': (v * 1e4).round(0), 'legs': desc.reindex(v.index)})
out('best 10'); out(tb.tail(10).iloc[::-1].to_string()); out('worst 10'); out(tb.head(10).to_string())
qq = v.groupby(v.index.to_period('Q').astype(str)).agg(['size', 'mean']); qq['mean'] *= 1e4; out(qq.round(1).to_string())

out('\n-- report items --')
for lab, kw in (('exit 15:55', dict(x='15:55')),):
    a0 = legs(G, 0.0, **kw); a5 = legs(G, 0.5, **kw); a1 = legs(G, 1.0, **kw)
    s0, _, _ = cellA(a0); s5, _, _ = cellA(a5); s1, _, _ = cellA(a1); d = DA(a0)
    out('%s: k0 %s | k0.5 %s | k1 %+.2f | D %+.2f [%+.2f, %+.2f]' % (lab, f(st(s0)), f(st(s5)), s1.mean() * 1e4, d['mean'], d['lo'], d['hi']))
tb_ = legs(G, 0.0, act='below'); s, _, _ = cellA(tb_); out('dose: below threshold, follow m, k0: %s' % f(st(s)))
ta_ = legs(G, 0.0, act='all'); s, _, _ = cellA(ta_); out('dose: every day, follow m, k0: %s' % f(st(s)))
t = T0.copy(); med = t.groupby('sym')['ratio'].transform('median')
for lab, msk in (('|m|/q low half', t['ratio'] < med), ('|m|/q high half', t['ratio'] >= med)):
    tt = t.copy(); tt['rA'] = tt['rA'].where(msk); s, _, _ = cellA(tt); out('dose: triggered, %s, k0: %s' % (lab, f(st(s))))
# true previous regular close / spec half-day list sensitivity
Gtp = {s: day_table(s, true_prev=True) for s in SYMS + ['SOXS']}
a0 = legs(Gtp, 0.0); a5 = legs(Gtp, 0.5); s0, _, _ = cellA(a0); s5, _, _ = cellA(a5); d = DA(a0)
out('true previous regular close: k0 %s | k0.5 %s | D %+.2f' % (f(st(s0)), f(st(s5)), d['mean']))
if MODE in ('test', 'dryrun'):
    Gh = {s: day_table(s, half=HALF.append(HALF_SPEC_EXTRA)) for s in SYMS + ['SOXS']}
    a5 = legs(Gh, 0.5); s5, _, _ = cellA(a5); a0 = legs(Gh, 0.0); d = DA(a0)
    out('spec half-day list (2026-07-02 excluded): k0.5 %s | D %+.2f [%+.2f, %+.2f]' % (f(st(s5)), d['mean'], d['lo'], d['hi']))

pd.DataFrame({'A_k0': RA[0.0], 'A_k05': RA[0.5], 'A_k1': RA[1.0], 'B_k05': RB[0.5], 'dbar': dbar0, 'U_k0': U0}).to_csv(os.path.join(OUT, f'{MODE}_daily.csv'))
TK[0.5].to_csv(os.path.join(OUT, f'{MODE}_legs_k05.csv'), index=False)
out('\nsd triggered-day basket k0.5 %.1f bp' % (RA[0.5].std() * 1e4))
LOG.close()
