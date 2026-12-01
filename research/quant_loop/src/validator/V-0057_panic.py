"""V-0057: independent re-implementation of P-0057 C1 (and C2 as report).
LD = member gap (prev RTH close -> 09:25 PRE close) <= -median of its prior 60 valid |gap|, and pre-market volume
(04:00-09:25 incl. the 09:25 bar) >= 1.5 x median of its prior 20 V>0 days. Buy the 09:30 BID_ASK bar, sell the
10:00 bar (C1) / 15:55 bar (C2). Equal-weight basket per cycle.
Written from PROTOCOL.md (L-etf), levetf_validator_brief.md and proposals/P-0057.md sections 2-4.
Does NOT import levetf_common or any proposer code.

usage:  python V-0057_panic.py train
        python V-0057_panic.py test I_AM_RUNNING_THE_TEST_ONCE
"""
import os, sys, glob
import numpy as np
import pandas as pd

ROOT = os.path.expanduser('~/Data/tws_etf')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
END = pd.Timestamp('2026-11-07 00:00', tz=NY)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'V-0057_tables'); os.makedirs(OUT, exist_ok=True)
MEM = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
KS = (0.0, 0.5, 1.0)
NB, SEED = 10000, 20261110
# NYSE 13:00 early closes, verified in V-0057_calendar.py (RTH volume after 13:00 < 5 % of before).
# 2026-07-02 is NOT an early close (full volume profile; 07-03 is the full holiday).
HALF = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24',
                                  '2025-07-03', '2025-11-28', '2025-12-24']}
# NYSE full holidays (weekdays) in the data span; any other weekday without RTH bars is a data hole.
HOL = {pd.Timestamp(x) for x in ['2023-09-04', '2023-11-23', '2023-12-25', '2024-01-01', '2024-01-15', '2024-02-19',
                                 '2024-03-29', '2024-05-27', '2024-06-19', '2024-07-04', '2024-09-02', '2024-11-28',
                                 '2024-12-25', '2025-01-01', '2025-01-09', '2025-01-20', '2025-02-17', '2025-04-18',
                                 '2025-05-26', '2025-06-19', '2025-07-04', '2025-09-01', '2025-11-27', '2025-12-25',
                                 '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19',
                                 '2026-07-03', '2026-09-07']}
TEST_SPLIT = pd.Timestamp('2026-05-06')


def load(sym, what, mode):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(NY)
    # TIME WALL, first step after reading
    if mode == 'train':
        d = d[d['ts'] < WALL]
    elif what == 'TRADES':                     # test: signal history may cross the wall (rule-defined lookback)
        d = d[d['ts'] < END]
    else:                                      # test returns: only bars >= WALL
        d = d[(d['ts'] >= WALL) & (d['ts'] < END)]
    d = d.drop_duplicates('ts').sort_values('ts').set_index('ts')
    m = d.index.hour * 60 + d.index.minute
    return d[(m >= 240) & (m < 1200)]           # SMART 04:00-20:00 only


def bar(d, days, hh, mm, col):
    idx = pd.DatetimeIndex([x + pd.Timedelta(hours=hh, minutes=mm) for x in days]).tz_localize(NY)
    return d[col].reindex(idx).values


def roll_med(vals, keep, n):
    out = np.full(len(vals), np.nan); h = []
    for i in range(len(vals)):
        if len(h) >= n:
            out[i] = np.median(h[-n:])           # strictly prior kept values
        if keep[i]:
            h.append(vals[i])
    return out


def build(mode):
    tq = load('TQQQ', 'TRADES', mode)
    tm = tq.index.hour * 60 + tq.index.minute
    tdays = set(tq.index[tm == 570].tz_localize(None).normalize()) & set(tq.index[tm == 955].tz_localize(None).normalize())
    legs = []
    for s in MEM:
        tr = load(s, 'TRADES', mode); ba = load(s, 'BID_ASK', mode)
        m = tr.index.hour * 60 + tr.index.minute
        rth = tr[(m >= 570) & (m < 960)]; pre = tr[(m >= 240) & (m < 570)]
        days = pd.DatetimeIndex(sorted(set(rth.index.tz_localize(None).normalize())))
        last = rth['close'].groupby(rth.index.tz_localize(None).normalize()).last().reindex(days)
        c1255 = pd.Series(bar(tr, days, 12, 55, 'close'), index=days)
        hd = days.isin(list(HALF))
        last[hd] = c1255[hd]
        V = pre['volume'].groupby(pre.index.tz_localize(None).normalize()).sum().reindex(days)
        p925 = pd.Series(bar(tr, days, 9, 25, 'close'), index=days)
        prev = last.shift(1)
        # previous NYSE trading day per calendar; if its data is missing (data hole), the spec-literal gap is undefined
        prevday = pd.Series(days, index=days).shift(1)
        cal_prev = [pd.NaT] * len(days)
        for i, dd in enumerate(days):
            x = dd - pd.tseries.offsets.BDay(1)
            while x in HOL:
                x = x - pd.tseries.offsets.BDay(1)
            cal_prev[i] = x
        hole = (pd.Series(cal_prev, index=days) != prevday).values
        g = p925 / prev - 1
        f = pd.DataFrame({'day': days, 'sym': s, 'g': g.values, 'V': V.values, 'hole': hole, 'half': hd})
        f['valid'] = f['g'].notna() & (f['g'].abs() <= 0.35)
        f['G'] = roll_med(f['g'].abs().values, f['valid'].values, 60)
        f['B20'] = roll_med(f['V'].values, (f['V'] > 0).fillna(False).values, 20)
        # spec-literal variant: gap over a data hole is invalid (not counted in history either)
        f['valid_s'] = f['valid'] & ~f['hole']
        f['G_s'] = roll_med(f['g'].abs().values, f['valid_s'].values, 60)
        f['A'] = f['V'] / f['B20']
        for tag, (hh, mm) in {'E': (9, 30), 'X10': (10, 0), 'X16': (15, 55)}.items():
            f[tag + '_b'] = bar(ba, days, hh, mm, 'open'); f[tag + '_a'] = bar(ba, days, hh, mm, 'close')
        f['elig'] = f['day'].isin(list(tdays)) & ~f['half']
        legs.append(f)
    return pd.concat(legs, ignore_index=True)


def ret(d, k, X, comm='main'):
    be, ae, bx, ax = d['E_b'], d['E_a'], d[X + '_b'], d[X + '_a']
    me, he, mx, hx = (be + ae) / 2, (ae - be) / 2, (bx + ax) / 2, (ax - bx) / 2
    ok = (be > 0) & (bx > 0) & (he >= 0) & (hx >= 0) & (he / me <= 0.02) & (hx / mx <= 0.02)
    pin, pout = me + k * he, mx - k * hx
    r = pout / pin - 1
    if k > 0:
        r = r - ((np.maximum(1.0, 50.0 / pin) + np.maximum(1.0, 50.0 / pout)) / 1e4 if comm == 'main' else 2.0 / 1e4)
    return r.where(ok)


class Boot:
    def __init__(self, days):
        iso = pd.DatetimeIndex(days).isocalendar()
        self.wk = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=pd.DatetimeIndex(days))
        self.weeks = np.array(sorted(self.wk.unique())); nw = len(self.weeks)
        self.wi = {w: i for i, w in enumerate(self.weeks)}
        rng = np.random.default_rng(SEED)
        idx = np.empty((NB, nw), dtype=np.int64); idx[:, 0] = rng.integers(0, nw, NB)
        for j in range(1, nw):
            jump = rng.random(NB) < 0.25
            idx[:, j] = np.where(jump, rng.integers(0, nw, NB), (idx[:, j - 1] + 1) % nw)
        self.idx = idx

    def wsum(self, days, vals):
        o = np.zeros(len(self.weeks)); np.add.at(o, [self.wi[w] for w in self.wk.reindex(days).values], vals); return o

    def mean_dist(self, s):              # s: Series indexed by day
        s = s.dropna(); S = self.wsum(s.index, s.values); C = self.wsum(s.index, np.ones(len(s)))
        Cb = C[self.idx].sum(1); return s.mean(), S[self.idx].sum(1) / np.where(Cb > 0, Cb, np.nan)

    def bench_dist(self, T, U, col):
        """composition-weighted unconditional benchmark. T: triggered legs (with weight w=1/k per day), U: universe legs."""
        n = T['day'].nunique(); Cn = self.wsum(T.groupby('day').size().index, np.ones(n)); Cb = Cn[self.idx].sum(1)
        pt, bd = 0.0, np.zeros(NB)
        for s, gs in T.groupby('sym'):
            u = U[(U.sym == s)][['day', col]].dropna()
            Su = self.wsum(u['day'], u[col].values); Nu = self.wsum(u['day'], np.ones(len(u)))
            W = self.wsum(gs['day'], gs['w'].values)
            pt += gs['w'].sum() / n * u[col].mean()
            Nub = Nu[self.idx].sum(1)
            bd += W[self.idx].sum(1) / np.where(Cb > 0, Cb, np.nan) * (Su[self.idx].sum(1) / np.where(Nub > 0, Nub, np.nan))
        return pt, bd


def pc(x):
    return np.nanpercentile(x, [2.5, 97.5, 1.25, 98.75]) * 1e4


def analyse(L, mode, pr, tag='', gcol='G', vcol='valid', mult=1.5, gscale=1.0, brief=False):
    E = L[L['elig'] & L[vcol] & L[gcol].notna() & L['B20'].notna() & L['A'].notna()].copy()
    if mode == 'test':
        E = E[E['day'] >= pd.Timestamp('2025-11-04')]
    E['dn'] = E['g'] <= -gscale * E[gcol]
    E['LD'] = E['dn'] & (E['A'] >= mult); E['LD0'] = E['dn'] & (E['A'] < mult)
    B = Boot(sorted(E['day'].unique()))
    ndays = E['day'].nunique()
    res = {}
    for X, cname in (('X10', 'C1 (10:00)'), ('X16', 'C2 (15:55)')):
        for k in KS:
            E[f'r{k}'] = ret(E, k, X)
        E['r0.5c'] = ret(E, 0.5, X, 'min'); E['r1.0c'] = ret(E, 1.0, X, 'min')
        out = {}
        for trig in ('LD', 'LD0'):
            T = E[E[trig]].copy()
            out[trig + '_unfill'] = int(T['r0.5'].isna().sum())
            T = T[T['r0.5'].notna()].copy()
            T['w'] = 1.0 / T.groupby('day')['r0.5'].transform('size')
            out[trig] = T
        T = out['LD']
        if not brief:
            pr(f'\n===== {cname} {tag} [{mode}] =====')
            pr(f'universe member-days {len(E)}, cycles {ndays} ({E.day.min().date()}..{E.day.max().date()}), weeks {len(B.weeks)}')
            pr(f'LD member-days {int(E.LD.sum())} cycles {E[E.LD].day.nunique()} (trigger rate {E[E.LD].day.nunique()/ndays:.3f}); '
               f'unfillable {out["LD_unfill"]}; LD0 member-days {int(E.LD0.sum())} cycles {E[E.LD0].day.nunique()} unfillable {out["LD0_unfill"]}')
            pr('LD by member: ' + str(E[E.LD].groupby('sym').size().reindex(MEM).fillna(0).astype(int).to_dict()))
        R = {}
        for k in KS + ('0.5c', '1.0c'):
            col = f'r{k}'
            cy = T.groupby('day')[col].mean()
            m, bd = B.mean_dist(cy)
            pt, bb = B.bench_dist(T, E, col)
            R[k] = dict(cy=cy, mean=m * 1e4, ci=pc(bd), p=float(np.nanmean(bd <= 0)), se=np.nanstd(bd) * 1e4, unc=pt * 1e4,
                        D=(m - pt) * 1e4, Dci=pc(bd - bb), Dp=float(np.nanmean((bd - bb) <= 0)), _bd=bd, _bb=bb)
        # LD0 and volume increment (k0)
        T0 = out['LD0']; cy0 = T0.groupby('day')['r0.0'].mean(); m0, bd0 = B.mean_dist(cy0); pt0, bb0 = B.bench_dist(T0, E, 'r0.0')
        inc = R[0.0]['D'] - (m0 - pt0) * 1e4; incd = (R[0.0]['_bd'] - R[0.0]['_bb']) - (bd0 - bb0)
        R['LD0'] = dict(n=len(cy0), mean=m0 * 1e4, ci=pc(bd0), D=(m0 - pt0) * 1e4, Dci=pc(bd0 - bb0))
        R['inc'] = dict(v=inc, ci=pc(incd), p=float(np.nanmean(incd <= 0)))
        cy = R[0.5]['cy']; srt = cy.sort_values(ascending=False)
        R['drop'] = {nb: cy.drop(srt.index[:nb]).mean() * 1e4 for nb in (1, 3, 5, 10)}
        R['drop_c'] = R['0.5c']['cy'].drop(R['0.5c']['cy'].sort_values(ascending=False).index[:5]).mean() * 1e4
        split = TEST_SPLIT if mode == 'test' else pd.Timestamp('2024-09-01')
        R['halves'] = (cy[cy.index < split].mean() * 1e4, int((cy.index < split).sum()), cy[cy.index >= split].mean() * 1e4, int((cy.index >= split).sum()))
        mem = T.groupby('sym')['r0.5'].agg(['mean', 'size', 'median', lambda x: (x > 0).mean()])
        R['mem'] = mem.reindex(MEM)
        cnt = mem[mem['size'] >= 5]; R['mem_pos'] = (int((cnt['mean'] > 0).sum()), len(cnt))
        res[X] = R
        if brief:
            continue
        for k in KS + ('0.5c', '1.0c'):
            r = R[k]; ci = r['ci']; dci = r['Dci']
            pr(f'  k{k}: n {len(r["cy"])} mean {r["mean"]:+.1f} 95% [{ci[0]:+.1f}, {ci[1]:+.1f}] Bonf-2 [{ci[2]:+.1f}, {ci[3]:+.1f}] p {r["p"]:.4f} se {r["se"]:.1f}'
               f' | uncond {r["unc"]:+.1f} D {r["D"]:+.1f} [{dci[0]:+.1f}, {dci[1]:+.1f}] pD {r["Dp"]:.4f}')
        r0 = R['LD0']
        pr(f'  LD0 k0: n {r0["n"]} mean {r0["mean"]:+.1f} [{r0["ci"][0]:+.1f}, {r0["ci"][1]:+.1f}] D {r0["D"]:+.1f} [{r0["Dci"][0]:+.1f}, {r0["Dci"][1]:+.1f}]')
        pr(f'  volume increment (k0): {R["inc"]["v"]:+.1f} [{R["inc"]["ci"][0]:+.1f}, {R["inc"]["ci"][1]:+.1f}] P(<=0) {R["inc"]["p"]:.4f}')
        pr('  drop best 1/3/5/10 (k0.5): ' + ' / '.join(f'{v:+.1f}' for v in R['drop'].values()) + f'; drop best 5 at $1/order {R["drop_c"]:+.1f}')
        pr(f'  k0.5 median {cy.median()*1e4:+.1f} win {(cy > 0).mean():.3f} sd {cy.std()*1e4:.0f} sum {cy.sum()*1e4:+.0f}')
        h = R['halves']; pr(f'  halves (split {split.date()}): {h[0]:+.1f} (n {h[1]}) / {h[2]:+.1f} (n {h[3]})')
        for y, gq in cy.groupby(cy.index.year):
            pr(f'  year {y}: {gq.mean()*1e4:+.1f} (n {len(gq)})')
        for q, gq in cy.groupby(cy.index.to_period('Q')):
            pr(f'  quarter {q}: {gq.mean()*1e4:+.1f} (n {len(gq)})')
        pr('  by member (k0.5 mean / n / median / win):')
        for s_, row in R['mem'].iterrows():
            pr(f'     {s_}: ' + ('none' if pd.isna(row['size']) else f'{row["mean"]*1e4:+.1f} / {int(row["size"])} / {row["median"]*1e4:+.1f} / {row.iloc[3]:.2f}'))
        pr(f'  members positive (>=5 triggers): {R["mem_pos"][0]} / {R["mem_pos"][1]}')
        cum = cy.cumsum() * 1e4; pr(f'  max drawdown (cum k0.5 per-cycle bp): {(cum - cum.cummax()).min():.0f}')
        tab = pd.DataFrame({'k0': R[0.0]['cy'] * 1e4, 'k05': cy * 1e4, 'who': T.groupby('day')['sym'].apply(' '.join),
                            'gap%': T.groupby('day')['g'].mean() * 100, 'A': T.groupby('day')['A'].median()})
        pr('  best 10 (k0.5):\n' + tab.sort_values('k05', ascending=False).head(10).round(1).to_string())
        pr('  worst 5 (k0.5):\n' + tab.sort_values('k05').head(5).round(1).to_string())
        b5 = cy.nlargest(5).sum() * 1e4; b10 = cy.nlargest(10).sum() * 1e4
        pr(f'  sum all {cy.sum()*1e4:+.0f}; best 5 {b5:+.0f}; best 10 {b10:+.0f}')
        tab.to_csv(os.path.join(OUT, f'{mode}_{X}{tag}_days.csv'))
        hs = T.assign(he=(T.E_a - T.E_b) / (T.E_a + T.E_b) * 1e4, hx=(T[X + '_a'] - T[X + '_b']) / (T[X + '_a'] + T[X + '_b']) * 1e4)
        pr(f'  half-spread on LD legs: entry {hs.he.mean():.1f} bp, exit {hs.hx.mean():.1f} bp; LD gap median {T.g.median()*100:.2f}% A median {T.A.median():.2f}')
    E.to_parquet(os.path.join(OUT, f'{mode}{tag}_legs.parquet'))
    return res, E


def verdict(R, pr):
    r = R['X10']; c = r[0.5]['ci']; cc = r['0.5c']['ci']
    crit = [
        ('1 k0.5 > 0, 95% & Bonf-2 exclude 0', r[0.5]['mean'] > 0 and c[0] > 0 and c[2] > 0),
        ('2 D(k0.5) > 0 and 95% excludes 0', r[0.5]['D'] > 0 and r[0.5]['Dci'][0] > 0),
        ('3 volume increment > 0', r['inc']['v'] > 0),
        ('4 k1 > 0', r[1.0]['mean'] > 0),
        ('5 members positive > half (>=5 triggers)', r['mem_pos'][0] > r['mem_pos'][1] / 2),
        ('6 both halves > 0', r['halves'][0] > 0 and r['halves'][2] > 0),
        ('7 drop best 5 > 0', r['drop'][5] > 0),
        ('8 criterion 1 same under $1/order', (r[0.5]['mean'] > 0 and c[0] > 0 and c[2] > 0) == (r['0.5c']['mean'] > 0 and cc[0] > 0 and cc[2] > 0)),
    ]
    for nm, ok in crit:
        pr(f'  [{"PASS" if ok else "FAIL"}] {nm}')
    n = len(r[0.5]['cy']); pr(f'  trigger cycles {n} ({"< 30: underpowered" if n < 30 else ">= 30"})')
    p = r[0.5]['p']; bf = 1.0 if p >= 1 / np.e or p <= 0 else 1 / (-np.e * p * np.log(p))
    if p <= 0: bf = float('inf')
    po = 0.05 / 0.95 * bf; pr(f'  one-sided p {p:.4f}; BF bound {bf:.2f}; posterior bound {po/(1+po):.3f}')


def main():
    mode = sys.argv[1]
    if mode == 'test':
        flag = os.path.join(OUT, 'TEST_ALREADY_RUN')
        if len(sys.argv) < 3 or sys.argv[2] != 'I_AM_RUNNING_THE_TEST_ONCE':
            sys.exit('test needs confirmation token')
        if os.path.exists(flag):
            sys.exit('test already run once; refusing')
        open(flag, 'w').write(pd.Timestamp.now().isoformat())
    L = build(mode)
    lines = []; pr = lambda s: (print(s), lines.append(s))
    hol = L[L.hole & L.elig & L.g.notna()]
    pr(f'[{mode}] legs whose previous trading day is a data hole (gap spans 2 sessions): ' +
       ', '.join(sorted({str(x.date()) for x in hol.day})))
    # primary for test = spec-literal (gap over a data hole invalid); train reproduction = proposer-style (shift(1))
    if mode == 'train':
        R, E = analyse(L, mode, pr, tag='', gcol='G', vcol='valid')
        pr('\n--- verdict criteria evaluated on train (not evidence) ---'); verdict(R, pr)
        pr('\n##### sensitivity: spec-literal gap (hole -> invalid) #####')
        R2, _ = analyse(L, mode, pr, tag='_s', gcol='G_s', vcol='valid_s')
    else:
        R, E = analyse(L, mode, pr, tag='', gcol='G_s', vcol='valid_s')
        pr('\n--- VERDICT CRITERIA (C1, spec section 5) ---'); verdict(R, pr)
        pr('\n--- C2 criteria (report only) ---'); verdict({'X10': R['X16']}, pr)
        pr('\n##### sensitivity: proposer-style gap over data holes #####')
        analyse(L, mode, pr, tag='_h', gcol='G', vcol='valid')
    # neighbours (report only)
    pr('\n##### neighbours (report only; C1 k0.5 mean / D / increment / drop5 / n) #####')
    for mult, gs in ((1.25, 1.0), (1.75, 1.0), (1.5, 0.75), (1.5, 1.25)):
        Rn, _ = analyse(L, mode, pr, gcol='G_s' if mode == 'test' else 'G', vcol='valid_s' if mode == 'test' else 'valid', mult=mult, gscale=gs, brief=True)
        r = Rn['X10']; pr(f'  mult {mult} gscale {gs}: {r[0.5]["mean"]:+.1f} [{r[0.5]["ci"][0]:+.1f}, {r[0.5]["ci"][1]:+.1f}] D {r[0.5]["D"]:+.1f} inc {r["inc"]["v"]:+.1f} drop5 {r["drop"][5]:+.1f} n {len(r[0.5]["cy"])}')
    # without TSLL (report only)
    Rx, _ = analyse(L[L.sym != 'TSLL'], mode, pr, gcol='G_s' if mode == 'test' else 'G', vcol='valid_s' if mode == 'test' else 'valid', brief=True)
    r = Rx['X10']; pr(f'  without TSLL: {r[0.5]["mean"]:+.1f} [{r[0.5]["ci"][0]:+.1f}, {r[0.5]["ci"][1]:+.1f}] D {r[0.5]["D"]:+.1f} inc {r["inc"]["v"]:+.1f} drop5 {r["drop"][5]:+.1f} n {len(r[0.5]["cy"])}')
    open(os.path.join(OUT, f'{mode}_summary.txt'), 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
