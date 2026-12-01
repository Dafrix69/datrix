"""P-0061: long after an up-jump at the 03:45 -> 04:00 venue handoff, buy 04:05, sell 09:30 (TQQQ + SOXL).
Spec: proposals/P-0061.md sections 0-7 (frozen before this ran). Rule = P-0056 section 9 item 6 (CL04-long), no parameter touched.
TRAIN ONLY (loader wall + explicit filter). BID_ASK caliber only. Training numbers are a REPRODUCTION, not evidence.
Output: P-0061_tables/{report.txt, legs.csv, days.csv, rolling.csv}
"""
import os, sys, glob
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL, ROOT

OUT = os.path.join(HERE, 'P-0061_tables'); os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']
BP = 1e4
BARS = {'a': '03:45', 'b': '04:00', 'e': '04:05', 'x': '09:30', 'x2': '15:55', 's1': '04:30', 's2': '07:00', 's3': '08:30'}
GAPS = pd.to_datetime(['2023-08-01', '2024-05-01', '2024-07-01', '2024-10-01', '2025-07-01', '2025-10-01'])
lines = []


def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)


def at(ba, days, hhmm):
    h, m = map(int, hhmm.split(':'))
    ts = (days + pd.Timedelta(hours=h, minutes=m)).tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT')
    return ba[['bid', 'ask', 'mid', 'half']].reindex(ts).set_axis(days)


def ok(q):
    return (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)


def long_ret(E, X, k, comm='main'):
    pin, pout = E['mid'] + k * E['half'], X['mid'] - k * X['half']
    if k == 0:
        c = 0.0
    elif comm == 'main':
        c = (np.maximum(1, 50 / pin) + np.maximum(1, 50 / pout)) / 1e4
    else:
        c = 2.0 / 1e4
    return (pout / pin - 1 - c).where(ok(E) & ok(X))


# ---------------- build member-day table ----------------
gapfiles = {s: len(glob.glob(os.path.join(ROOT, s, '*', 'gap_*.parquet'))) for s in SYMS}   # file NAMES only (count), no data read
P('gap_*.parquet files present at run time (count of names):', gapfiles)
fr = []
for sym in SYMS:
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL]                                   # TIME WALL: train only (entry < 2025-11-03 20:00 ET)
    days = pd.DatetimeIndex(sorted(set(ba.index.tz_localize(None).normalize())))
    q = {n: at(ba, days, t) for n, t in BARS.items()}
    d = pd.DataFrame({'sym': sym, 'day': days}, index=days)
    d['has_a'] = q['a']['mid'].notna(); d['has_b'] = q['b']['mid'].notna()
    d['J'] = q['b']['mid'] / q['a']['mid'] - 1
    d['hsum'] = q['a']['half'] / q['a']['mid'] + q['b']['half'] / q['b']['mid']
    d['sig_ok'] = ok(q['a']) & ok(q['b'])
    d['bad'] = d['sig_ok'] & (d['J'].abs() > 0.15)
    d['elig'] = d['sig_ok'] & ~d['bad']
    d['q80'] = d.loc[d['elig'], 'J'].abs().rolling(60, min_periods=40).quantile(0.8).shift(1).reindex(d.index)
    d['thr'] = np.maximum(d['q80'], d['hsum'])
    d['has_thr'] = d['elig'] & d['q80'].notna()
    d['up'] = d['has_thr'] & (d['J'] >= d['thr'])
    d['dn'] = d['has_thr'] & (-d['J'] >= d['thr'])
    for k in (0.0, 0.5, 1.0):
        d[f'r{k}'] = long_ret(q['e'], q['x'], k)
        d[f'l{k}'] = long_ret(q['e'], q['x2'], k)
    d['r0.5c1'] = long_ret(q['e'], q['x'], 0.5, 'min'); d['r1.0c1'] = long_ret(q['e'], q['x'], 1.0, 'min')
    d['fill'] = ok(q['e']) & ok(q['x'])
    d['e_half_bp'] = q['e']['half'] / q['e']['mid'] * BP; d['x_half_bp'] = q['x']['half'] / q['x']['mid'] * BP
    seq = [('e', 's1'), ('s1', 's2'), ('s2', 's3'), ('s3', 'x')]
    for u, v in seq:
        d[f'seg_{u}_{v}'] = (q[v]['mid'] / q[u]['mid'] - 1).where(ok(q[u]) & ok(q[v]))
    # weekday trading-day proxy: day has a 09:30 bar
    d['has_rth'] = q['x']['mid'].notna()
    fr.append(d)
    P(f'{sym}: calendar days with any bar {len(d)} | days with 09:30 bar {int(d.has_rth.sum())} | signal bars: a present {int(d.has_a.sum())} b present {int(d.has_b.sum())} both ok {int(d.sig_ok.sum())} bad {int(d.bad.sum())} | '
      f'days with 09:30 bar but signal invalid {int((d.has_rth & ~d.elig).sum())} (a missing {int((d.has_rth & ~d.has_a).sum())}, b missing {int((d.has_rth & ~d.has_b).sum())}) | has threshold {int(d.has_thr.sum())} | up {int(d.up.sum())} dn {int(d.dn.sum())} | up & unfillable {int((d.up & ~d.fill).sum())}')
    P(f'   known gap days: ' + ' '.join(f"{g.date()}:{'bars' if g in d.index and d.loc[g, 'sig_ok'] else 'MISSING'}" for g in GAPS))
    inv = d[d.has_rth & ~d.elig & (d.index >= d.index[d.elig][0])]
    P(f'   invalid cycles after first eligible day (have 09:30 bar, no valid signal): {len(inv)}: ' + ' '.join(str(x.date()) for x in inv.index))
L = pd.concat(fr, ignore_index=True)
L = L[L['has_thr']].copy()                                     # universe: member-days with a threshold
alld = pd.DatetimeIndex(sorted(L['day'].unique()))


# ---------------- bootstrap ----------------
def make_boot(days, B=10000, seed=61):
    iso = days.isocalendar(); wk = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=days)
    allw = sorted(wk.unique()); nw = len(allw)
    rng = np.random.default_rng(seed); idx = np.empty((B, nw), dtype=np.int64); idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 0.25; idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)

    def agg(s):
        v = s.dropna(); w = wk.reindex(v.index).values
        sm = v.groupby(w).sum().reindex(allw, fill_value=0.0).values; ct = v.groupby(w).count().reindex(allw, fill_value=0).values
        return sm[idx].sum(1) / np.maximum(ct[idx].sum(1), 1)
    return agg


def ci(b):
    return np.percentile(b, 2.5) * BP, np.percentile(b, 97.5) * BP


def cyc(df, col):
    return df.groupby('day')[col].mean().dropna()


def drop_best(cy, n):
    return cy.sort_values().iloc[:-n].mean() * BP if len(cy) > n else np.nan


def summary(L, days, seed, tag, full=True):
    agg = make_boot(days, seed=seed)
    T = L[L['up']]
    P(f'\n===== {tag} | eligible cycles {len(days)} {days.min().date()}..{days.max().date()} | seed {seed} =====')
    P(f'trigger: cycles {T.day.nunique()} ({T.day.nunique() / len(days):.3f}) member-days {len(T)} ({len(T) / len(L):.3f}) | TQQQ {int((T.sym == "TQQQ").sum())} SOXL {int((T.sym == "SOXL").sum())} | unfillable member-days {int(T["r0.5"].isna().sum())}')
    res = {}
    for col, lab in (('r0.0', 'k0'), ('r0.5', 'k0.5'), ('r1.0', 'k1'), ('r0.5c1', 'k0.5 $1'), ('r1.0c1', 'k1 $1')):
        cy = cyc(T, col); b = agg(cy); lo, hi = ci(b)
        U = cyc(L, col); bu = agg(U); N = cyc(L[~L['up']], col); bn = agg(N)
        d1 = ci(b - bu); d3 = ci(b - bn)
        res[lab] = cy
        P(f'  {lab:9s}: n {len(cy)} mean {cy.mean() * BP:+.2f} [{lo:+.1f},{hi:+.1f}] p1 {(b <= 0).mean():.4f} se {b.std() * BP:.1f} | U {U.mean() * BP:+.2f} D1 {(cy.mean() - U.mean()) * BP:+.2f} [{d1[0]:+.1f},{d1[1]:+.1f}] p {((b - bu) <= 0).mean():.4f} | N {N.mean() * BP:+.2f} (n {len(N)}) D3 {(cy.mean() - N.mean()) * BP:+.2f} [{d3[0]:+.1f},{d3[1]:+.1f}] p {((b - bn) <= 0).mean():.4f}')
    cy = res['k0.5']
    mid = cy.index[len(cy) // 2]
    P(f'  halves (trigger-count midpoint {mid.date()}): {cy[cy.index < mid].mean() * BP:+.2f} (n {int((cy.index < mid).sum())}) / {cy[cy.index >= mid].mean() * BP:+.2f} (n {int((cy.index >= mid).sum())})')
    cm = days[len(days) // 2]
    P(f'  halves (calendar midpoint of eligible cycles {cm.date()}): {cy[cy.index < cm].mean() * BP:+.2f} (n {int((cy.index < cm).sum())}) / {cy[cy.index >= cm].mean() * BP:+.2f} (n {int((cy.index >= cm).sum())})')
    P('  by year k0.5: ' + ' '.join(f'{y} {g.mean() * BP:+.1f} (n {len(g)})' for y, g in cy.groupby(cy.index.year)) + ' | k0: ' + ' '.join(f'{y} {g.mean() * BP:+.1f}' for y, g in res['k0'].groupby(res['k0'].index.year)))
    for s in SYMS:
        g = T[T.sym == s]
        P(f'  {s}: n {int(g["r0.5"].notna().sum())} k0 {g["r0.0"].mean() * BP:+.2f} k0.5 {g["r0.5"].mean() * BP:+.2f} k1 {g["r1.0"].mean() * BP:+.2f} median {g["r0.5"].median() * BP:+.1f} win {(g["r0.5"] > 0).mean():.3f} | entry/exit half-spread mean bp {g.e_half_bp.mean():.2f}/{g.x_half_bp.mean():.2f}')
    P('  drop best 1/3/5/10 (k0.5): ' + ' / '.join(f'{drop_best(cy, n):+.2f}' for n in (1, 3, 5, 10)) + ' | $1 comm: ' + ' / '.join(f'{drop_best(res["k0.5 $1"], n):+.2f}' for n in (1, 3, 5, 10)) + ' | k0 drop5 ' + f'{drop_best(res["k0"], 5):+.2f}')
    tot = cy.sum() * BP
    P(f'  median {cy.median() * BP:+.1f} win {(cy > 0).mean():.3f} sd {cy.std() * BP:.1f} iid se {cy.std() / np.sqrt(len(cy)) * BP:.1f} | sum {tot:.0f} bp; best 5 {cy.nlargest(5).sum() * BP:.0f} ({cy.nlargest(5).sum() * BP / tot:.2f}); best 10 {cy.nlargest(10).sum() * BP:.0f} ({cy.nlargest(10).sum() * BP / tot:.2f}); rest after best 10: {(tot - cy.nlargest(10).sum() * BP):.0f}')
    if not full:
        return res
    tab = pd.DataFrame({'k05_bp': (cy * BP).round(1)})
    tab['who'] = T.groupby('day')['sym'].apply(' '.join)
    tab['J_bp'] = T.groupby('day').apply(lambda g: ' '.join(f'{v * BP:.0f}' for v in g['J']), include_groups=False)
    tab['legs_bp'] = T.groupby('day').apply(lambda g: ' '.join(f'{v * BP:+.0f}' for v in g['r0.5']), include_groups=False)
    P('  --- largest 10 trigger days (k0.5) ---'); P(tab.sort_values('k05_bp', ascending=False).head(10).to_string())
    P('  --- worst 5 trigger days ---'); P(tab.sort_values('k05_bp').head(5).to_string())
    top10 = tab.sort_values('k05_bp', ascending=False).head(10)
    P(f'  top-10 composition: SOXL in {int(top10.who.str.contains("SOXL").sum())}, TQQQ in {int(top10.who.str.contains("TQQQ").sum())}, both {int((top10.who == "TQQQ SOXL").sum())}; by year {top10.groupby(top10.index.year).size().to_dict()}; by month {top10.groupby(top10.index.strftime("%Y-%m")).size().to_dict()}')
    tab.to_csv(os.path.join(OUT, 'days.csv'))
    # report cell L1555
    for col, lab in (('l0.0', 'k0'), ('l0.5', 'k0.5'), ('l1.0', 'k1')):
        c2 = cyc(T, col); b = agg(c2); U = cyc(L, col); bu = agg(U); lo, hi = ci(b); d1 = ci(b - bu)
        P(f'  [report L1555] {lab}: n {len(c2)} mean {c2.mean() * BP:+.2f} [{lo:+.1f},{hi:+.1f}] | U {U.mean() * BP:+.2f} D1 {(c2.mean() - U.mean()) * BP:+.2f} [{d1[0]:+.1f},{d1[1]:+.1f}] | drop5 {drop_best(c2, 5):+.2f}')
    # segments
    segs = [c for c in L.columns if c.startswith('seg_')]
    P('  [report segments, trigger member-days, mid-to-mid gross bp] ' + ' | '.join(f'{c[4:]} {T[c].mean() * BP:+.2f} (TQQQ {T[T.sym == "TQQQ"][c].mean() * BP:+.1f} SOXL {T[T.sym == "SOXL"][c].mean() * BP:+.1f})' for c in segs))
    P('  [same segments, all threshold member-days]              ' + ' | '.join(f'{c[4:]} {L[c].mean() * BP:+.2f}' for c in segs))
    # symmetric side and dose contrast
    D = L[L['dn']]; cd = cyc(D, 'r0.5'); bd = agg(cd); U = cyc(L, 'r0.5'); bu = agg(U); dd = ci(bd - bu)
    P(f'  [report down-jump, long same window] n {len(cd)} k0.5 {cd.mean() * BP:+.2f} D1 {(cd.mean() - U.mean()) * BP:+.2f} [{dd[0]:+.1f},{dd[1]:+.1f}]')
    S = L[(L['J'] > 0) & ~L['up']]; cs = cyc(S, 'r0.5'); bs = agg(cs); b = agg(cy); ds = ci(b - bs)
    P(f'  [report dose] up-trigger minus (J>0, not triggered): base n {len(cs)} mean {cs.mean() * BP:+.2f} | diff {(cy.mean() - cs.mean()) * BP:+.2f} [{ds[0]:+.1f},{ds[1]:+.1f}] p {((b - bs) <= 0).mean():.4f}')
    Q = L[~L['up'] & ~L['dn']]; cq = cyc(Q, 'r0.5')
    P(f'  [report] neither-triggered days long: n {len(cq)} mean {cq.mean() * BP:+.2f}')
    return res


P('\n########## REPRODUCTION of P-0056 CL04-long (seed 56 = P-0056 seed; expected n 85, k0 +54.8, k0.5 +49.3 [+17.3,+81.1], D1 +53.2 [+22.5,+83.9], drop5 +17.8) ##########')
summary(L, alld, 56, 'TRAIN reproduction, seed 56', full=False)
summary(L, alld, 61, 'TRAIN, own seed 61', full=True)
L.to_csv(os.path.join(OUT, 'legs.csv'), index=False)

# ---------------- gap-day sensitivity: how much could the missing gap days move things ----------------
P('\n===== data-gap accounting =====')
for sym in SYMS:
    g = L[L.sym == sym]
    P(f'{sym}: threshold member-days {len(g)}; gap days in universe: ' + ' '.join(str(x.date()) for x in GAPS if x in set(g.day)) + ' | absent: ' + ' '.join(str(x.date()) for x in GAPS if x not in set(g.day)))

# ---------------- rolling one-year windows (power description only; overlapping; NOT evidence) ----------------
P('\n===== R6: rolling 252-eligible-cycle windows, step 21 (criteria T1-T7 as written in section 5; T6 split at window midpoint) =====')
out = []
for s in range(0, len(alld) - 252 + 1, 21):
    wd = alld[s:s + 252]; w = L[L.day.isin(wd)]; T = w[w.up]
    agg = make_boot(wd, B=4000, seed=61)
    cy = cyc(T, 'r0.5'); b = agg(cy); U = cyc(w, 'r0.5'); bu = agg(U); N = cyc(w[~w.up], 'r0.5'); bn = agg(N)
    c1 = cyc(T, 'r1.0'); mid = wd[126]
    mem = T.groupby('sym')['r0.5'].mean()
    r = dict(start=wd[0].date(), end=wd[-1].date(), n=len(cy), mean=cy.mean() * BP, se=b.std() * BP, lo=ci(b)[0], p1=(b <= 0).mean(),
             d1=(cy.mean() - U.mean()) * BP, d1lo=ci(b - bu)[0], d3=(cy.mean() - N.mean()) * BP, d3lo=ci(b - bn)[0], k1=c1.mean() * BP,
             tqqq=mem.get('TQQQ', np.nan) * BP, soxl=mem.get('SOXL', np.nan) * BP, h1=cy[cy.index < mid].mean() * BP, h2=cy[cy.index >= mid].mean() * BP,
             drop5=drop_best(cy, 5), drop5c1=drop_best(cyc(T, 'r0.5c1'), 5), median=cy.median() * BP, win=(cy > 0).mean())
    r['T1'] = (r['mean'] > 0) and (r['lo'] > 0); r['T2'] = (r['d1'] > 0) and (r['d1lo'] > 0); r['T3'] = r['d3'] > 0; r['T3ci'] = r['d3lo'] > 0
    r['T4'] = r['k1'] > 0; r['T5'] = (r['tqqq'] > 0) and (r['soxl'] > 0); r['T6'] = (r['h1'] > 0) and (r['h2'] > 0); r['T7'] = r['drop5'] > 0
    r['ALL'] = all(r[t] for t in ('T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7')); r['p0034'] = r['p1'] <= 0.0034
    out.append(r)
R = pd.DataFrame(out); R.to_csv(os.path.join(OUT, 'rolling.csv'), index=False)
P(R[['start', 'end', 'n', 'mean', 'se', 'lo', 'p1', 'd1', 'd1lo', 'd3', 'd3lo', 'k1', 'tqqq', 'soxl', 'h1', 'h2', 'drop5', 'median', 'win']].round(1).to_string(index=False))
P(f'windows {len(R)} | pass counts: ' + ' '.join(f'{t} {int(R[t].sum())}' for t in ('T1', 'T2', 'T3', 'T3ci', 'T4', 'T5', 'T6', 'T7', 'ALL', 'p0034')))
P(f'n per window: min {R.n.min()} median {R.n.median():.0f} max {R.n.max()} | bootstrap se: min {R.se.min():.1f} median {R.se.median():.1f} max {R.se.max():.1f}')
open(os.path.join(OUT, 'report.txt'), 'w').write('\n'.join(lines))
