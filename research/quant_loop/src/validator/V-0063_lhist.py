"""V-0063 / V-0064: one code path for two frozen rules, scored on any data root.

  P-0063 = P-0058 rule (TQQQ + SOXL; m = close(11:55) / previous FULL day's close(15:55) - 1; |m| >= own trailing-60
           80th pct (rolling over full days incl. FOMC days, shift 1); 12:00 BID_ASK bar in the direction of m, 14:00 bar out;
           A = long/short (main), B = long-only expression (SOXL down -> buy SOXS, TQQQ down -> flat)).
  P-0064 = P-0055 cell CL (TQQQ + SOXL; r = close(15:55) / previous session's last RTH close - 1 (12:55 bar on a half day);
           half days and |r| > 40 % not eligible; thr = 80th pct of |r| over up to 60 prior eligible cycles, min 40;
           r >= thr -> buy 16:05 BID_ASK bar, sell 19:55 BID_ASK bar).

Written from the data dictionary (no import of levetf_common, proposer, reviewer or earlier validator code).
BID_ASK bars: open = time-weighted bid, close = time-weighted ask. ts = UTC bar start. SMART 04:00-20:00 ET only.
Fill: mid +/- k * half-spread of the fill bar; missing bar / bid <= 0 / half/mid > 2 % = unfillable (counted, never
substituted). Short return = 1 - buyback / sell - commission.

Usage (python -I):
  V-0063_lhist.py repro [--nogap]   ~/Data/tws_etf, L-etf test year 2025-11-04 .. 2026-11-06, protocol commission main
  V-0063_lhist.py dry               ~/Data/tws_etf, whole 2023-07 .. 2026-11 range, exercises the H1 code path
  V-0063_lhist.py h1                ~/Data/tws_etf_hist, 2018-01-02 .. 2023-06-30, ONE run only (marker written first;
                                    leg tables persisted before any statistic)
  V-0063_lhist.py h1 --stats-only   recompute statistics from the persisted H1 leg tables (no bar re-read)
"""
import os, sys, glob, re, math
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')

ARGS = sys.argv[1:]
MODE = ARGS[0] if ARGS else 'repro'
assert MODE in ('repro', 'dry', 'h1')
NOGAP = '--nogap' in ARGS
STATS_ONLY = '--stats-only' in ARGS
HERE = os.path.dirname(os.path.abspath(__file__))
QL = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, 'V-0063_tables'); os.makedirs(OUT, exist_ok=True)
TAG = MODE + ('_nogap' if NOGAP else '')
TZ = 'America/New_York'
SYMS = ['TQQQ', 'SOXL']; INV = {'SOXL': 'SOXS'}
NB, MEANBLK, SEED = 10000, 4.0, 20261116

# ---------------- calendars ----------------
ETF_HALF = ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03', '2025-11-28', '2025-12-24']
ETF_FOMC = ['2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13', '2024-01-31', '2024-03-20', '2024-05-01',
            '2024-06-12', '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18', '2025-01-29', '2025-03-19',
            '2025-05-07', '2025-06-18', '2025-07-30', '2025-09-17', '2025-10-29', '2025-12-10', '2026-01-28',
            '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28']


def lhist_calendar():
    txt = open(os.path.join(QL, 'data', 'lhist_calendar.md'), encoding='utf-8').read()
    blk = txt.split('## §4')[1]
    code = re.search(r'```python\n(.*?)```', blk, re.S).group(1)
    ns = {}
    exec(code, {}, ns)
    assert len(ns['FOMC']) == 44 and len(ns['HALF']) == 10 and len(ns['HOLI']) == 52, 'calendar counts'
    assert ns['FOMC_EMERGENCY_NEXT'] == ['2020-03-16'] and len(ns['FOMC_ALL_STATEMENT_DAYS']) == 46
    return ns


if MODE == 'h1':
    ROOT = os.path.expanduser('~/Data/tws_etf_hist')
    T_LO, T_HI = pd.Timestamp('2018-01-02', tz=TZ), pd.Timestamp('2023-07-01', tz=TZ)
    P0, P1 = pd.Timestamp('2018-01-02'), pd.Timestamp('2023-06-30')
    CAL = lhist_calendar()
    HALF = pd.to_datetime(CAL['HALF']); HOLI = pd.to_datetime(CAL['HOLI'])
    EXCL63 = pd.to_datetime(CAL['FOMC'] + CAL['FOMC_EMERGENCY_NEXT'])
    EXCL63_SENS = pd.to_datetime(CAL['FOMC_ALL_STATEMENT_DAYS'] + CAL['FOMC_EMERGENCY_NEXT'])
    EXCL64_SENS = EXCL63_SENS
    COVID = (pd.Timestamp('2020-02-20'), pd.Timestamp('2020-06-30'))
    MAINCOMM = '1bp'
else:
    ROOT = os.path.expanduser('~/Data/tws_etf')
    T_LO, T_HI = None, pd.Timestamp('2026-11-07', tz=TZ)
    HALF = pd.to_datetime(ETF_HALF); HOLI = pd.DatetimeIndex([])
    EXCL63 = pd.to_datetime(ETF_FOMC)
    EXCL63_SENS = pd.to_datetime(ETF_FOMC + ['2024-08-05'])        # dry stand-in only
    EXCL64_SENS = EXCL63_SENS
    if MODE == 'repro':
        P0, P1 = pd.Timestamp('2025-11-04'), pd.Timestamp('2026-11-06')
        MAINCOMM = 'proto'
    else:
        P0, P1 = pd.Timestamp('2023-07-03'), pd.Timestamp('2026-11-06')
        MAINCOMM = '1bp'
    COVID = (pd.Timestamp('2024-07-15'), pd.Timestamp('2024-09-30'))  # stand-in window (dry/repro only)

LOGF = open(os.path.join(OUT, f'{TAG}_summary.txt'), 'a' if (MODE == 'h1' and STATS_ONLY) else 'w')


def out(*a):
    s = ' '.join(str(x) for x in a); print(s); LOGF.write(s + '\n'); LOGF.flush()


# ---------------- loading ----------------
def load(sym, what):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    if NOGAP:
        fs = [f for f in fs if not os.path.basename(f).startswith('gap_')]
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(TZ)
    # time wall: first step after reading
    if T_LO is not None:
        d = d[d['ts'] >= T_LO]
    d = d[d['ts'] < T_HI]
    ndup = int(d.duplicated('ts').sum())
    conf = int((d.groupby('ts')[['open', 'high', 'low', 'close']].nunique() > 1).any(axis=1).sum())
    d = d.drop_duplicates('ts', keep='last').sort_values('ts')
    mins = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    d = d[(mins >= 240) & (mins < 1200)].copy()
    d['day'] = d['ts'].dt.tz_localize(None).dt.normalize()
    d['hm'] = d['ts'].dt.strftime('%H:%M')
    d['mins'] = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    return d, ndup, conf


def piv(d, col, days):
    return d.pivot_table(index='day', columns='hm', values=col, aggfunc='first').reindex(days)


DATA = {}


def get(sym):
    if sym not in DATA:
        tr, n1, c1 = load(sym, 'TRADES'); ba, n2, c2 = load(sym, 'BID_ASK')
        out(f'load {sym}: TRADES bars {len(tr)} dup ts {n1} conflicting {c1} | BID_ASK bars {len(ba)} dup ts {n2} conflicting {c2}')
        DATA[sym] = (tr, ba)
    return DATA[sym]


def quotes(ba, days, hms):
    bid = piv(ba, 'open', days); ask = piv(ba, 'close', days)
    res = {}
    for hm in hms:
        b = bid[hm] if hm in bid else pd.Series(np.nan, index=days)
        a = ask[hm] if hm in ask else pd.Series(np.nan, index=days)
        res['bid' + hm] = b; res['ask' + hm] = a
    return res


# ---------------- P-0063 (P-0058 rule) day tables ----------------
def table63(sym):
    tr, ba = get(sym)
    rth_tr = tr[(tr['mins'] >= 570) & (tr['mins'] < 960)]
    rth_ba = ba[(ba['mins'] >= 570) & (ba['mins'] < 960)]
    nba = rth_ba.groupby('day').size()
    full = nba.index[(nba >= 70) & ~nba.index.isin(HALF)]
    cl = piv(rth_tr, 'close', full)
    c1155, c1555 = cl['11:55'], cl['15:55']
    prev = c1555.shift(1)                               # previous FULL day's 15:55 (frozen flaw (2))
    m = c1155 / prev - 1
    a = m.abs().dropna()
    q = a.rolling(60, min_periods=60).quantile(0.80).shift(1).reindex(full)
    # Rule 201 flag
    last_close = rth_tr.groupby('day')['close'].last()  # all sessions incl. half days
    prev_true = last_close.shift(1)
    low_am = rth_tr[rth_tr['mins'] < 720].groupby('day')['low'].min()
    low_day = rth_tr.groupby('day')['low'].min()
    hit = low_day <= 0.9 * prev_true
    ssr_t = low_am <= 0.9 * prev_true.reindex(low_am.index)
    ssr = (ssr_t | hit.shift(1).reindex(low_am.index).fillna(False).astype(bool)).reindex(full).fillna(False).astype(bool)
    g = pd.DataFrame(dict(sym=sym, m=m, q=q, ssr=ssr, prev=prev, c1155=c1155), index=full)
    qs = quotes(ba, full, ['12:00', '14:00', '15:55'])
    for k_, v in qs.items():
        g[k_] = v
    g.index.name = 'day'
    return g.reset_index()


# ---------------- P-0064 (P-0055 CL rule) day tables ----------------
def table64(sym):
    tr, ba = get(sym)
    rth_tr = tr[(tr['mins'] >= 570) & (tr['mins'] < 960)]
    days = pd.DatetimeIndex(sorted(rth_tr['day'].unique()))
    cl = piv(rth_tr, 'close', days)
    half = pd.Series(days.isin(HALF), index=days)
    last = pd.Series(np.where(half.values, cl['12:55'].values, cl['15:55'].values), index=days)
    prev = last.shift(1)
    r = cl['15:55'] / prev - 1
    bad = r.abs() > 0.40
    el = (~half) & r.notna() & ~bad
    a = r[el].abs().values
    thr = np.full(len(a), np.nan)
    for i in range(len(a)):
        h = a[max(0, i - 60):i]
        if len(h) >= 40:
            thr[i] = np.percentile(h, 80)
    g = pd.DataFrame(dict(sym=sym, r=r, half=half, bad=bad, el=el), index=days)
    g['thr'] = np.nan; g.loc[el, 'thr'] = thr
    qs = quotes(ba, days, ['16:00', '16:05', '19:55'])
    for k_, v in qs.items():
        g[k_] = v
    g.index.name = 'day'
    return g.reset_index()


def build():
    t63 = pd.concat([table63(s) for s in SYMS + ['SOXS']], ignore_index=True)
    t64 = pd.concat([table64(s) for s in SYMS], ignore_index=True)
    return t63, t64


# ---------------- returns ----------------
def fillok(b, a):
    mid = (b + a) / 2; hf = (a - b) / 2
    return mid.notna() & (b > 0) & (hf >= 0) & (hf / mid <= 0.02)


def comm(px, kind):
    if kind == '1bp':
        return 1e-4
    return np.maximum(1.0, 0.005 * 1e4 / px) / 1e4      # protocol: $0.005/share, min $1, $10k notional at bar price


def rets(df, e, x, k, kind):
    be, ae, bx, ax = df['bid' + e], df['ask' + e], df['bid' + x], df['ask' + x]
    ok = fillok(be, ae) & fillok(bx, ax)
    me, he, mx, hx = (be + ae) / 2, (ae - be) / 2, (bx + ax) / 2, (ax - bx) / 2
    pin_l, pout_l = me + k * he, mx - k * hx
    pin_s, pout_s = me - k * he, mx + k * hx
    if k == 0:
        cl = cs = 0.0
    else:                                             # shares fixed at entry, both orders
        cl = 2 * comm(pin_l, kind); cs = 2 * comm(pin_s, kind)
    L = (pout_l / pin_l - 1 - cl).where(ok)
    S = (1 - pout_s / pin_s - cs).where(ok)
    return L, S


# ---------------- bootstrap ----------------
class Boot:
    def __init__(self, cycles):
        cycles = pd.DatetimeIndex(sorted(set(cycles)))
        iso = cycles.isocalendar()
        wk = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
        self.weeks = np.array(sorted(set(wk))); nw = len(self.weeks)
        self.pos = {w: i for i, w in enumerate(self.weeks)}
        rng = np.random.default_rng(SEED)
        idx = np.empty((NB, nw), dtype=np.int64); idx[:, 0] = rng.integers(0, nw, NB)
        jump = rng.random((NB, nw)) < 1.0 / MEANBLK; rw = rng.integers(0, nw, (NB, nw))
        for j in range(1, nw):
            idx[:, j] = np.where(jump[:, j], rw[:, j], (idx[:, j - 1] + 1) % nw)
        self.idx = idx; self.nw = nw

    def b(self, s):
        s = s.dropna(); num = np.zeros(self.nw); den = np.zeros(self.nw)
        if len(s):
            iso = pd.DatetimeIndex(s.index).isocalendar()
            w = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
            p = np.array([self.pos[x] for x in w])
            np.add.at(num, p, s.values); np.add.at(den, p, 1.0)
        d = den[self.idx].sum(1)
        return num[self.idx].sum(1) / np.where(d > 0, d, np.nan)


def ci(pt, b):
    b = b[~np.isnan(b)]
    return dict(mean=pt * 1e4, lo=np.percentile(b, 2.5) * 1e4, hi=np.percentile(b, 97.5) * 1e4,
                loB=np.percentile(b, 1.25) * 1e4, hiB=np.percentile(b, 98.75) * 1e4, p1=float(np.mean(b <= 0)),
                se=float(np.std(b) * 1e4))


def st(B, s):
    s = s.dropna(); d = ci(s.mean(), B.b(s)); d['n'] = len(s); return d


def fmt(d, bonf=True):
    o = '%+.2f [%+.2f, %+.2f]' % (d['mean'], d['lo'], d['hi'])
    if bonf:
        o += ' Bonf97.5 [%+.2f, %+.2f]' % (d['loB'], d['hiB'])
    o += ' p1 %s' % ('%.4f' % d['p1'] if d['p1'] > 0 else '<1e-4')
    if 'n' in d:
        o += ' n %d' % d['n']
    return o


def diff(B, s1, s0):
    return ci(s1.mean() - s0.mean(), B.b(s1) - B.b(s0))


def daymean(t, col):
    v = t.groupby('day')[col].mean(); v.index = pd.DatetimeIndex(v.index); return v.dropna()


def years(v):
    v = v.dropna(); return {int(y): (round(float(g.mean()) * 1e4, 2), len(g)) for y, g in v.groupby(v.index.year)}


YEARS = list(range(P0.year, P1.year + 1))   # H1: 2018 .. 2023 (2023 = first half); a year with no trigger = not positive


def npos_years(yr):
    return sum(1 for y in YEARS if y in yr and yr[y][0] > 0)


def dropbest(v):
    v = v.dropna().sort_values(); nd = max(5, math.ceil(0.01 * len(v))); return v.iloc[:-nd].mean() * 1e4, nd


def excovid(v):
    v = v.dropna(); return v[(v.index < COVID[0]) | (v.index > COVID[1])].mean() * 1e4


def conc(v):
    v = v.dropna().sort_values()
    s = 'median %+.2f win %.1f%% sd %.1f' % (v.median() * 1e4, 100 * (v > 0).mean(), v.std() * 1e4)
    for nd in (1, 5, 10):
        s += ' | drop best %d %+.2f' % (nd, v.iloc[:-nd].mean() * 1e4)
    c = (v.sort_index() * 1e4).cumsum(); s += ' | maxDD %.0f total %.0f' % ((c - c.cummax()).min(), c.iloc[-1])
    return s


def bf_post(p, prior):
    pf = max(p, 1.0 / NB)
    bf = 1.0 if pf >= 1 / math.e else 1.0 / (-math.e * pf * math.log(pf))
    o = prior / (1 - prior) * bf
    return bf, o / (1 + o), p == 0


def inper(idx):
    idx = pd.DatetimeIndex(idx); return (idx >= P0) & (idx <= P1)


# ---------------- P-0063 analysis ----------------
def legs63(t63, k, kind, excl, x='14:00', act='trig'):
    rows = []
    for s in SYMS:
        g = t63[t63['sym'] == s].set_index('day')
        L, S = rets(g, '12:00', x, k, kind)
        t = g.copy(); t['L'] = L; t['S'] = S
        if s in INV:
            gi = t63[t63['sym'] == INV[s]].set_index('day').reindex(g.index)
            Li, _ = rets(gi, '12:00', x, k, kind); t['Linv'] = Li
        else:
            t['Linv'] = np.nan
        t['ok'] = t['m'].notna() & t['q'].notna() & ~t.index.isin(excl)
        t = t[t['ok'] & inper(t.index)]
        t['trig'] = t['m'].abs() >= t['q']
        t['d'] = np.sign(t['m'])
        t['act'] = {'trig': t['trig'], 'below': ~t['trig'] & (t['m'] != 0), 'all': t['m'] != 0}[act]
        t['rA'] = np.where(t['d'] > 0, t['L'], t['S']); t['rA'] = t['rA'].where(t['act'])
        rows.append(t.reset_index())
    return pd.concat(rows, ignore_index=True)


def cellA(T, syms=SYMS, drop_ssr=False):
    t = T[T['sym'].isin(syms)].copy()
    if drop_ssr:
        t.loc[(t['d'] < 0) & t['ssr'], 'rA'] = np.nan
    S = daymean(t, 'rA')
    dbar = daymean(t[t['rA'].notna()], 'd').reindex(S.index)
    U = daymean(t, 'L')
    return S, dbar, U


def cellB(T, syms=SYMS):
    t = T[T['sym'].isin(syms)]
    up = t[t['act'] & (t['d'] > 0)]; dn = t[t['act'] & (t['d'] < 0) & t['sym'].isin(INV)]
    lg = pd.concat([pd.DataFrame(dict(day=up['day'], sig=up['sym'], inst=up['sym'], r=up['L'])),
                    pd.DataFrame(dict(day=dn['day'], sig=dn['sym'], inst=dn['sym'].map(INV), r=dn['Linv']))], ignore_index=True)
    unf = int(lg['r'].isna().sum()); lg = lg.dropna(subset=['r'])
    S = daymean(lg, 'r')
    w = lg.assign(one=1.0).pivot_table(index='day', columns='inst', values='one', aggfunc='sum').reindex(
        columns=['TQQQ', 'SOXL', 'SOXS']).fillna(0.0)
    w = w.div(w.sum(1), axis=0); w.index = pd.DatetimeIndex(w.index)
    Tall = T
    Uj = {'TQQQ': Tall[Tall['sym'] == 'TQQQ'].set_index('day')['L'], 'SOXL': Tall[Tall['sym'] == 'SOXL'].set_index('day')['L'],
          'SOXS': Tall[Tall['sym'] == 'SOXL'].set_index('day')['Linv']}
    for j in Uj:
        Uj[j].index = pd.DatetimeIndex(Uj[j].index); Uj[j] = Uj[j].dropna()
    return S, w, Uj, lg, unf


def analyse63(t63, excl, label, full=True):
    kind = MAINCOMM
    T = {k: legs63(t63, k, kind, excl) for k in (0.0, 0.5, 1.0)}
    T0 = T[0.0]
    cyc = pd.DatetimeIndex(sorted(T0['day'].unique()))
    B = Boot(cyc)
    out(f'\n==================== P-0063 [{label}] commission main = {kind} ====================')
    out(f'tradeable cycles {len(cyc)} ({cyc.min().date()} .. {cyc.max().date()}), ISO weeks {B.nw}')
    for s in SYMS:
        t = T0[T0['sym'] == s]
        g = t63[(t63['sym'] == s)]; gp = g[inper(g['day'])]
        out('  %s: full days in period %d | excluded (FOMC list) %d | no signal/warm-up %d | tradeable %d | triggered %d (%.1f%%; up %d dn %d) | '
            'q median %.0f bp | unfillable trig legs %d / all tradeable %d | SSR-flagged short legs %d | half-spread 12:00 %.2f 14:00 %.2f bp' % (
                s, len(gp), int(gp['day'].isin(excl).sum()), int((gp['m'].isna() | gp['q'].isna()).sum()), len(t), t['trig'].sum(),
                100 * t['trig'].mean(), (t['trig'] & (t['d'] > 0)).sum(), (t['trig'] & (t['d'] < 0)).sum(), t['q'].median() * 1e4,
                (t['trig'] & t['L'].isna()).sum(), t['L'].isna().sum(), (t['trig'] & (t['d'] < 0) & t['ssr']).sum(),
                ((t['ask12:00'] - t['bid12:00']) / (t['ask12:00'] + t['bid12:00'])).mean() * 1e4,
                ((t['ask14:00'] - t['bid14:00']) / (t['ask14:00'] + t['bid14:00'])).mean() * 1e4))
    sx = T0[(T0['sym'] == 'SOXL') & T0['trig'] & (T0['d'] < 0)]
    out('  SOXS legs needed %d, unfillable %d' % (len(sx), sx['Linv'].isna().sum()))
    R = {}
    for k in (0.0, 0.5, 1.0):
        S, _, _ = cellA(T[k]); R[k] = S
        out('A k %.1f: %s' % (k, fmt(st(B, S))))
    A5 = st(B, R[0.5])
    S0, dbar0, U0 = cellA(T0)
    out('  triggered days %d of %d (%.1f%%); up-only %d down-only %d mixed %d | U (every day long, k0) %+.2f' % (
        S0.notna().sum(), U0.notna().sum(), 100 * S0.notna().sum() / U0.notna().sum(), (dbar0 == 1).sum(), (dbar0 == -1).sum(),
        ((dbar0.abs() < 1) & dbar0.notna()).sum(), U0.mean() * 1e4))
    # C3: D_A (k0) = mean(S|trig) - mean(dbar|trig) * mean(U)
    DA = ci(S0.mean() - dbar0.mean() * U0.mean(), B.b(S0) - B.b(dbar0) * B.b(U0))
    lit = diff(B, S0, U0)
    t0 = T0.copy(); t0['rnd'] = (0.5 * (t0['L'] + t0['S']))
    RND = daymean(t0, 'rnd')
    rnd = diff(B, S0, RND)
    out('C3 D_A (k0) %s' % fmt(DA, False))
    out('   report: literal mean(S|trig) - mean(U) (k0) %s | random-direction baseline (k0) mean %+.2f, S - random %s' % (
        fmt(lit, False), RND.mean() * 1e4, fmt(rnd, False)))
    # C4: trigger - non-trigger (member-level non-trigger legs in rule direction, averaged per day)
    Tb5 = legs63(t63, 0.5, kind, excl, act='below'); Tb0 = legs63(t63, 0.0, kind, excl, act='below')
    Sb5, _, _ = cellA(Tb5); Sb0, _, _ = cellA(Tb0)
    C4 = diff(B, R[0.5], Sb5); C4k0 = diff(B, R[0.0], Sb0)
    out('C4 trig - non-trig (k0.5) %s | non-trig k0.5 %s' % (fmt(C4, False), fmt(st(B, Sb5), False)))
    out('   report k0: trig - non-trig %s | non-trig k0 %+.2f' % (fmt(C4k0, False), Sb0.mean() * 1e4))
    Ta5 = legs63(t63, 0.5, kind, excl, act='all'); Ta0 = legs63(t63, 0.0, kind, excl, act='all')
    Sa5, _, _ = cellA(Ta5); Sa0, _, _ = cellA(Ta0)
    EVERY = st(B, Sa5)
    out('reading (b): every day follow morning direction (no threshold) k0.5 %s | k0 %+.2f' % (fmt(EVERY), Sa0.mean() * 1e4))
    yr = years(R[0.5]); npos = npos_years(yr)
    out('C5 years k0.5: %s -> positive %d of %d' % (yr, npos, len(yr)))
    exc = excovid(R[0.5]); out('C6 ex %s..%s k0.5 %+.2f' % (COVID[0].date(), COVID[1].date(), exc))
    db, nd = dropbest(R[0.5]); out('C7 drop best %d trigger cycles k0.5 %+.2f' % (nd, db))
    mem = {}
    for s in SYMS:
        Sm, _, _ = cellA(T[0.5], [s]); mem[s] = st(B, Sm)
        Sm1, _, _ = cellA(T[1.0], [s]); Sm0, _, _ = cellA(T0, [s])
        out('C8 %s k0.5 %s | k0 %+.2f k1 %+.2f | years %s' % (s, fmt(mem[s], False), Sm0.mean() * 1e4, Sm1.mean() * 1e4, years(Sm)))
    # C9: legs
    up = daymean(T0[T0['act'] & (T0['d'] > 0)], 'L'); dn = daymean(T0[T0['act'] & (T0['d'] < 0)], 'L')
    XL = diff(B, up, U0); XS = ci(U0.mean() - dn.mean(), B.b(U0) - B.b(dn))
    out('C9a X_long (k0) %s (n %d) | X_short (k0) %s (n %d)' % (fmt(XL, False), len(up), fmt(XS, False), len(dn)))
    for k in (0.5,):
        lu = daymean(T[k][T[k]['act'] & (T[k]['d'] > 0)], 'L'); ls = daymean(T[k][T[k]['act'] & (T[k]['d'] < 0)], 'S')
        out('   strategy k0.5: long leg %s | short leg %s' % (fmt(st(B, lu), False), fmt(st(B, ls), False)))
    t5 = T[0.5]; sh = t5['act'] & (t5['d'] < 0); fl = sh & t5['ssr']
    S8, _, _ = cellA(t5, drop_ssr=True); T8 = st(B, S8)
    out('C9b Rule 201: short legs %d, flagged %d on %d days, flagged mean k0.5 %+.2f, unflagged short %+.2f | flagged shorts flat k0.5 %s' % (
        sh.sum(), fl.sum(), t5[fl]['day'].nunique(), t5[fl]['rA'].mean() * 1e4, t5[sh & ~t5['ssr']]['rA'].mean() * 1e4, fmt(T8, False)))
    out('conc A k0.5: %s' % conc(R[0.5]))
    if not full:
        return dict(A5=A5)
    # criteria
    crit = [
        ('1 k0.5 >= +10 and Bonf97.5 excl 0', A5['mean'] >= 10 and A5['loB'] > 0, f"{A5['mean']:+.2f} Bonf [{A5['loB']:+.2f}, {A5['hiB']:+.2f}]"),
        ('2 k1 > 0', R[1.0].mean() > 0, f"{R[1.0].mean()*1e4:+.2f}"),
        ('3 D_A > 0, 95% excl 0', DA['mean'] > 0 and DA['lo'] > 0, f"{DA['mean']:+.2f} [{DA['lo']:+.2f}, {DA['hi']:+.2f}]"),
        ('4 trig - nontrig > 0, 95% excl 0', C4['mean'] > 0 and C4['lo'] > 0, f"{C4['mean']:+.2f} [{C4['lo']:+.2f}, {C4['hi']:+.2f}]"),
        ('5 >= 5 of 6 years positive', npos >= len(YEARS) - 1, f'{npos} of {len(YEARS)}'),
        ('6 ex-COVID > 0', exc > 0, f'{exc:+.2f}'),
        ('7 drop best 1% (>=5) > 0', db > 0, f'{db:+.2f} (dropped {nd})'),
        ('8 TQQQ and SOXL each > 0', all(mem[s]['mean'] > 0 for s in SYMS), ' / '.join(f"{s} {mem[s]['mean']:+.2f}" for s in SYMS)),
        ('9 X_long>0, X_short>0, T8>0', XL['mean'] > 0 and XS['mean'] > 0 and T8['mean'] > 0,
         f"X_long {XL['mean']:+.2f} X_short {XS['mean']:+.2f} T8 {T8['mean']:+.2f}"),
    ]
    out('\n--- P-0063 A criteria ---')
    for nm, ok, v in crit:
        out('  [%s] %s : %s' % ('PASS' if ok else 'FAIL', nm, v))
    # ---- B ----
    out('\n--- P-0063 B (long-only expression) ---')
    RB = {}
    for k in (0.0, 0.5, 1.0):
        S, w, Uj, lg, unf = cellB(T[k]); RB[k] = S
        out('B k %.1f: %s | unfillable legs %d' % (k, fmt(st(B, S)), unf))
    B5 = st(B, RB[0.5])
    S, w, Uj, lg, _ = cellB(T[0.5])
    pt = S.mean() - sum(w[j].mean() * Uj[j].mean() for j in Uj)
    bb = B.b(S) - sum(B.b(w[j]) * B.b(Uj[j]) for j in Uj); DB = ci(pt, bb)
    out('B3 D_B (k0.5) %s | weights %s | U^j k0.5 %s' % (fmt(DB, False), w.mean().round(3).to_dict(), {j: round(Uj[j].mean() * 1e4, 2) for j in Uj}))
    Sbb, *_ = cellB(Tb5); B4 = diff(B, RB[0.5], Sbb)
    out('B4 trig - nontrig (k0.5) %s | nontrig %+.2f' % (fmt(B4, False), Sbb.mean() * 1e4))
    Sba, *_ = cellB(Ta5); out('   B every day (no threshold) k0.5 %s' % fmt(st(B, Sba)))
    yb = years(RB[0.5]); npb = npos_years(yb)
    out('B5 years %s -> positive %d of %d' % (yb, npb, len(yb)))
    exb = excovid(RB[0.5]); dbb, ndb = dropbest(RB[0.5])
    out('B6 ex-COVID %+.2f | B7 drop best %d %+.2f' % (exb, ndb, dbb))
    memb = {}
    for s in SYMS:
        v = daymean(lg[lg['sig'] == s], 'r'); memb[s] = v.mean() * 1e4
    out('B8 by signal member k0.5: %s' % {s: round(float(v), 2) for s, v in memb.items()})
    exs = {}
    for inst in ('TQQQ', 'SOXL', 'SOXS'):
        v = daymean(lg[lg['inst'] == inst], 'r'); x = diff(B, v, Uj[inst]); exs[inst] = x['mean']
        out('B9 leg %s: %s | excess vs buy-every-day %s' % (inst, fmt(st(B, v), False), fmt(x, False)))
    out('conc B k0.5: %s' % conc(RB[0.5]))
    critB = [
        ('B1 k0.5 >= +10 and Bonf97.5 excl 0', B5['mean'] >= 10 and B5['loB'] > 0, f"{B5['mean']:+.2f} Bonf [{B5['loB']:+.2f}, {B5['hiB']:+.2f}]"),
        ('B2 k1 > 0', RB[1.0].mean() > 0, f"{RB[1.0].mean()*1e4:+.2f}"),
        ('B3 D_B > 0, 95% excl 0', DB['mean'] > 0 and DB['lo'] > 0, f"{DB['mean']:+.2f} [{DB['lo']:+.2f}, {DB['hi']:+.2f}]"),
        ('B4 trig - nontrig > 0, 95% excl 0', B4['mean'] > 0 and B4['lo'] > 0, f"{B4['mean']:+.2f} [{B4['lo']:+.2f}, {B4['hi']:+.2f}]"),
        ('B5 >= 5 of 6 years positive', npb >= len(YEARS) - 1, f'{npb} of {len(YEARS)}'),
        ('B6 ex-COVID > 0', exb > 0, f'{exb:+.2f}'),
        ('B7 drop best 1% > 0', dbb > 0, f'{dbb:+.2f}'),
        ('B8 TQQQ- and SOXL-signal legs each > 0', all(v > 0 for v in memb.values()), str({s: round(float(v), 2) for s, v in memb.items()})),
        ('B9 TQQQ / SOXL / SOXS legs excess > 0', all(v > 0 for v in exs.values()), str({s: round(float(v), 2) for s, v in exs.items()})),
    ]
    for nm, ok, v in critB:
        out('  [%s] %s : %s' % ('PASS' if ok else 'FAIL', nm, v))
    # reports
    out('\n--- P-0063 reports ---')
    for k in (0.5, 1.0):
        Tp = legs63(t63, k, 'proto' if kind == '1bp' else '1bp', excl); Sp, _, _ = cellA(Tp)
        SpB, *_ = cellB(Tp)
        out('other commission (%s) A k %.1f %s | B %+.2f' % ('proto' if kind == '1bp' else '1bp', k, fmt(st(B, Sp)), SpB.mean() * 1e4))
    for nm, x in (('exit 15:55', '15:55'),):
        Tx = legs63(t63, 0.5, kind, excl, x=x); Sx, _, _ = cellA(Tx); out('%s A k0.5 %s' % (nm, fmt(st(B, Sx), False)))
    v = R[0.5].dropna().sort_values()
    desc = T[0.5][T[0.5]['act']].groupby('day').apply(lambda g: ' '.join('%s %s m%+.1f%% r%+.0f%s' % (
        r.sym, 'L' if r.d > 0 else 'S', r.m * 100, r.rA * 1e4, '*' if (r.ssr and r.d < 0) else '') for r in g.itertuples()))
    desc.index = pd.DatetimeIndex(desc.index)
    tb = pd.DataFrame({'bp': (v * 1e4).round(0), 'legs': desc.reindex(v.index)})
    out('best 10:\n' + tb.tail(10).iloc[::-1].to_string()); out('worst 5:\n' + tb.head(5).to_string())
    pd.DataFrame({'A_k0': R[0.0], 'A_k05': R[0.5], 'A_k1': R[1.0], 'B_k05': RB[0.5]}).to_csv(os.path.join(OUT, f'{TAG}_p63_daily.csv'))
    return dict(A5=A5, crit=crit, critB=critB, EVERY=EVERY, C4=C4)


# ---------------- P-0064 analysis ----------------
def analyse64(t64, excl, label, full=True):
    kind = MAINCOMM
    E = t64[t64['thr'].notna() & inper(t64['day']) & ~t64['day'].isin(excl)].copy()
    cyc = pd.DatetimeIndex(sorted(E['day'].unique())); B = Boot(cyc)
    E = E.reset_index(drop=True)
    for k in (0.0, 0.5, 1.0):
        E[f'L{k}'] = rets(E, '16:05', '19:55', k, kind)[0].values
    alt = 'proto' if kind == '1bp' else '1bp'
    for k in (0.5, 1.0):
        E[f'Lc{k}'] = rets(E, '16:05', '19:55', k, alt)[0].values
    E['trig'] = E['r'] >= E['thr']
    T = E[E['trig']]; N = E[~E['trig']]
    out(f'\n==================== P-0064 [{label}] commission main = {kind} ====================')
    bad = t64[t64['bad'] & inper(t64['day'])]
    out('eligible cycles %d (%s .. %s), ISO weeks %d | |r|>40%% excluded: %s | half days in period %d' % (
        len(cyc), cyc.min().date(), cyc.max().date(), B.nw, ', '.join(f'{r.sym} {r.day.date()} {r.r:+.3f}' for r in bad.itertuples()) or 'none',
        int(t64[inper(t64['day']) & t64['half']]['day'].nunique())))
    for s in SYMS:
        e = E[E['sym'] == s]; t = e[e['trig']]
        out('  %s: eligible %d, triggered %d (%.1f%%), thr median %.0f bp, unfillable trig %d / all eligible %d (missing 16:05 %d, 19:55 %d) | half-spread 16:05 %.2f 19:55 %.2f bp' % (
            s, len(e), len(t), 100 * len(t) / len(e), e['thr'].median() * 1e4, t['L0.5'].isna().sum(), e['L0.5'].isna().sum(),
            e['bid16:05'].isna().sum(), e['bid19:55'].isna().sum(),
            ((t['ask16:05'] - t['bid16:05']) / (t['ask16:05'] + t['bid16:05'])).mean() * 1e4,
            ((t['ask19:55'] - t['bid19:55']) / (t['ask19:55'] + t['bid19:55'])).mean() * 1e4))
    R = {k: daymean(T, f'L{k}') for k in (0.0, 0.5, 1.0)}
    for k in (0.0, 0.5, 1.0):
        out('CL k %.1f: %s' % (k, fmt(st(B, R[k]))))
    A5 = st(B, R[0.5])
    U5 = daymean(E, 'L0.5'); D1 = diff(B, R[0.5], U5)
    out('C3 Delta1 (k0.5, cond - every-day long) %s | uncond k0.5 %+.2f, k0 %+.2f' % (fmt(D1, False), U5.mean() * 1e4, daymean(E, 'L0.0').mean() * 1e4))
    Nn = daymean(N, 'L0.5'); C4 = diff(B, R[0.5], Nn)
    out('C4 trig - nontrig (k0.5) %s | nontrig k0.5 %+.2f | k0 diff %+.2f' % (fmt(C4, False), Nn.mean() * 1e4,
                                                                         (R[0.0].mean() - daymean(N, 'L0.0').mean()) * 1e4))
    yr = years(R[0.5]); npos = npos_years(yr)
    out('C5 years k0.5: %s -> positive %d of %d' % (yr, npos, len(yr)))
    exc = excovid(R[0.5]); out('C6 ex-COVID k0.5 %+.2f' % exc)
    db, nd = dropbest(R[0.5]); out('C7 drop best %d k0.5 %+.2f' % (nd, db))
    mem = {}
    for s in SYMS:
        v = daymean(T[T['sym'] == s], 'L0.5'); mem[s] = st(B, v)
        out('C8 %s k0.5 %s | k0 %+.2f k1 %+.2f | years %s' % (s, fmt(mem[s], False), daymean(T[T['sym'] == s], 'L0.0').mean() * 1e4,
                                                          daymean(T[T['sym'] == s], 'L1.0').mean() * 1e4, years(v)))
    out('conc CL k0.5: %s' % conc(R[0.5]))
    if not full:
        return dict(A5=A5)
    crit = [
        ('1 k0.5 >= +10 and Bonf97.5 excl 0', A5['mean'] >= 10 and A5['loB'] > 0, f"{A5['mean']:+.2f} Bonf [{A5['loB']:+.2f}, {A5['hiB']:+.2f}]"),
        ('2 k1 > 0', R[1.0].mean() > 0, f"{R[1.0].mean()*1e4:+.2f}"),
        ('3 Delta1 > 0, 95% excl 0', D1['mean'] > 0 and D1['lo'] > 0, f"{D1['mean']:+.2f} [{D1['lo']:+.2f}, {D1['hi']:+.2f}]"),
        ('4 trig - nontrig > 0, 95% excl 0', C4['mean'] > 0 and C4['lo'] > 0, f"{C4['mean']:+.2f} [{C4['lo']:+.2f}, {C4['hi']:+.2f}]"),
        ('5 >= 5 of 6 years positive', npos >= len(YEARS) - 1, f'{npos} of {len(YEARS)}'),
        ('6 ex-COVID > 0', exc > 0, f'{exc:+.2f}'),
        ('7 drop best 1% (>=5) > 0', db > 0, f'{db:+.2f} (dropped {nd})'),
        ('8 TQQQ and SOXL each > 0', all(mem[s]['mean'] > 0 for s in SYMS), ' / '.join(f"{s} {mem[s]['mean']:+.2f}" for s in SYMS)),
    ]
    out('\n--- P-0064 criteria ---')
    for nm, ok, v in crit:
        out('  [%s] %s : %s' % ('PASS' if ok else 'FAIL', nm, v))
    out('\n--- P-0064 reports ---')
    for k in (0.5, 1.0):
        out('other commission (%s) CL k %.1f %s' % (alt, k, fmt(st(B, daymean(T, f'Lc{k}')))))
    v = R[0.5].sort_values()
    out('best 10: ' + ', '.join(f'{d.date()} {x*1e4:+.0f}' for d, x in v.iloc[::-1].iloc[:10].items()))
    out('worst 5: ' + ', '.join(f'{d.date()} {x*1e4:+.0f}' for d, x in v.iloc[:5].items()))
    pd.DataFrame({'CL_k0': R[0.0], 'CL_k05': R[0.5], 'CL_k1': R[1.0]}).to_csv(os.path.join(OUT, f'{TAG}_p64_daily.csv'))
    return dict(A5=A5, crit=crit)


# ---------------- main ----------------
def precheck(t63):
    """Same-bar consistency (no cross-time returns): TRADES close vs BID_ASK mid at 11:55 / 15:55."""
    for s in SYMS + ['SOXS']:
        tr, ba = get(s)
        for hm in ('11:55', '15:55'):
            a = tr[tr['hm'] == hm].set_index('day')['close']
            b = ba[ba['hm'] == hm].set_index('day'); mid = (b['open'] + b['close']) / 2
            r = (a / mid).dropna(); r = r[inper(r.index)]
            out(f'  same-bar {s} {hm} TRADES close / BID_ASK mid: min {r.min():.4f} max {r.max():.4f} n {len(r)} (>2% off: {int(((r-1).abs()>0.02).sum())})')


if MODE == 'h1':
    GUARD = os.path.join(OUT, 'H1_ALREADY_RUN')
    p63f, p64f = os.path.join(OUT, 'h1_t63.parquet'), os.path.join(OUT, 'h1_t64.parquet')
    if STATS_ONLY:
        assert os.path.exists(p63f) and os.path.exists(p64f), 'no persisted H1 tables'
        t63, t64 = pd.read_parquet(p63f), pd.read_parquet(p64f)
        out('\n##### STATS-ONLY rerun from persisted H1 tables', pd.Timestamp.now().isoformat())
    else:
        if os.path.exists(GUARD):
            sys.exit('H1 already run once; refusing (use --stats-only to recompute from persisted tables)')
        open(GUARD, 'w').write(pd.Timestamp.now().isoformat())
        out('H1 run', pd.Timestamp.now().isoformat(), 'root', ROOT)
        t63, t64 = build()
        t63.to_parquet(p63f); t64.to_parquet(p64f)
        out('persisted leg tables', p63f, p64f)
        precheck(t63)
else:
    out(TAG, pd.Timestamp.now().isoformat(), 'root', ROOT, 'period', P0.date(), P1.date(), 'nogap' if NOGAP else '')
    t63, t64 = build()
    precheck(t63)

r63 = analyse63(t63, EXCL63, 'main')
r64 = analyse64(t64, pd.DatetimeIndex([]), 'main')
out('\n==================== sensitivity: FOMC_ALL_STATEMENT_DAYS (+ EMERGENCY_NEXT) ====================')
s63 = analyse63(t63, EXCL63_SENS, 'FOMC_ALL', full=False)
s64 = analyse64(t64, EXCL64_SENS, 'FOMC_ALL excluded', full=False)

out('\n==================== summary ====================')
for nm, r, prior in (('P-0063 A', r63, 0.30), ('P-0064 CL', r64, 0.15)):
    p = r['A5']['p1']; bf, post, floor = bf_post(p, prior)
    z = r['A5']['mean'] / r['A5']['se'] if r['A5']['se'] > 0 else np.nan
    from math import erf, sqrt
    pn = 0.5 * (1 - erf(z / sqrt(2)))
    out('%s: k0.5 %+.2f, bootstrap p1 %s, normal-approx p1 %.2e, BF bound %.2f, posterior bound %.1f%% (prior %.0f%%)%s' % (
        nm, r['A5']['mean'], ('%.4f' % p) if p > 0 else '<1e-4', pn, bf, 100 * post, 100 * prior, ' [p floored at 1e-4]' if floor else ''))
    if 'crit' in r:
        out('   all criteria pass: %s' % all(c[1] for c in r['crit']))
if 'critB' in r63:
    out('P-0063 B (long-only) all pass: %s' % all(c[1] for c in r63['critB']))
ps = sorted([('P-0063', max(r63['A5']['p1'], 1e-4)), ('P-0064', max(r64['A5']['p1'], 1e-4))], key=lambda x: x[1])
out('Holm m=2: %s' % ', '.join(f'{n} {min(1, p*(2-i)):.4f}' for i, (n, p) in enumerate(ps)))
LOGF.close()
