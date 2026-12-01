"""P-0056 stage B: venue-handoff jump fade / follow (spec: proposals/P-0056.md, sections 1-7 frozen before this ran).
Reads legs.parquet built by P-0056_datacheck.py (train only; the wall is re-applied here as the first step after reading).
BID_ASK caliber only. Output: P-0056_tables/{main.csv, report.txt}
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0056_tables')
WALL = pd.Timestamp('2025-11-03 20:00')
ENTRY_T = {'H04': '04:05', 'P04a': '03:05', 'P04b': '05:05', 'H20': '20:05', 'P20a': '19:05', 'P20b': '21:05'}
CARRIERS = ['TQQQ', 'SOXL']
BASKET = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
KS = (0.0, 0.5, 1.0)
BP = 1e4

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs = legs[legs['day'] + pd.to_timedelta(legs['grp'].map(ENTRY_T) + ':00') < WALL].copy()      # time wall: entry < 2025-11-03 20:00 ET

lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)


def rets(g, side, k, comm_mode='main', e='e', x='x'):
    em, eh, xm, xh = g[f'{e}_mid'], g[f'{e}_half'], g[f'{x}_mid'], g[f'{x}_half']
    ok = (g[f'{e}_bid'] > 0) & (g[f'{x}_bid'] > 0) & (eh / em <= 0.02) & (xh / xm <= 0.02) & (eh >= 0) & (xh >= 0)
    side = pd.Series(side, index=g.index) if np.isscalar(side) else side
    pin_l, pout_l = em + k * eh, xm - k * xh
    pin_s, pout_s = em - k * eh, xm + k * xh
    rl = pout_l / pin_l - 1; rs = (pin_s - pout_s) / pin_s
    ret = pd.Series(np.where(side > 0, rl, rs), index=g.index)
    pin = pd.Series(np.where(side > 0, pin_l, pin_s), index=g.index); pout = pd.Series(np.where(side > 0, pout_l, pout_s), index=g.index)
    comm = (np.maximum(1, 0.005 * 10000 / pin) + np.maximum(1, 0.005 * 10000 / pout)) / 10000 if comm_mode == 'main' else 2.0 / 10000 + 0 * pin
    if k == 0:
        comm = 0 * comm
    return (ret - comm).where(ok & (side != 0))


def boot_idx(nw, B=10000, mean_block=4, seed=56):
    rng = np.random.default_rng(seed)
    idx = np.empty((B, nw), dtype=np.int64)
    idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 1.0 / mean_block
        idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    return idx


class Stat:
    def __init__(self, alld):
        iso = alld.isocalendar()
        self.weeks = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=alld)
        self.allw = sorted(self.weeks.unique())
        self.idx = boot_idx(len(self.allw))

    def wk(self, s):
        v = s.dropna()
        w = self.weeks.reindex(v.index)
        sm = v.groupby(w.values).sum().reindex(self.allw, fill_value=0.0).values
        ct = v.groupby(w.values).count().reindex(self.allw, fill_value=0).values
        return sm, ct

    def bm(self, s):
        sm, ct = self.wk(s)
        return sm.sum() / max(ct.sum(), 1), sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1), int(ct.sum())

    def one(self, s):
        m, b, n = self.bm(s)
        return dict(n=n, mean=m * BP, lo95=np.percentile(b, 2.5) * BP, hi95=np.percentile(b, 97.5) * BP,
                    lo9875=np.percentile(b, 0.625) * BP, hi9875=np.percentile(b, 99.375) * BP, p1=float((b <= 0).mean()), sd=float(b.std()) * BP)

    def diff(self, s, base_mean, base_boot):
        m, b, n = self.bm(s)
        d = b - base_boot
        return dict(unc=base_mean * BP, diff=(m - base_mean) * BP, dlo=np.percentile(d, 2.5) * BP, dhi=np.percentile(d, 97.5) * BP, dp1=float((d <= 0).mean()))

    def mix(self, fl, ul, us):
        sm, ct = self.wk(fl)
        p = sm.sum() / max(ct.sum(), 1); pb = sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1)
        ml, bl, _ = self.bm(ul); ms, bs, _ = self.bm(us)
        return p * ml + (1 - p) * ms, pb * bl + (1 - pb) * bs


def cyc(df, col):
    return df.groupby('day')[col].mean()


def side_of(L, cell):
    s = L['s']
    return {'F': -s, 'C': s, 'FL': (s == -1).astype(int), 'CL': (s == 1).astype(int)}[cell]


def prep(grp, members, q=80, x='x'):
    L = legs[(legs.grp == grp) & legs.sym.isin(members) & legs.elig & legs[f'q{q}'].notna()].copy()
    thr = np.maximum(L[f'q{q}'], L['hsum'])
    L['sgn'] = np.sign(L['J']).astype(int)
    L['s'] = np.where(L['J'].abs() >= thr, L['sgn'], 0)
    for k in KS:
        L[f'ul_k{k}'] = rets(L, 1, k, x=x); L[f'us_k{k}'] = rets(L, -1, k, x=x)
        for c in ('F', 'C', 'FL', 'CL'):
            L[f'{c}_k{k}'] = rets(L, side_of(L, c), k, x=x)
        L[f'fol_k{k}'] = rets(L, L['sgn'], k, x=x); L[f'fad_k{k}'] = rets(L, -L['sgn'], k, x=x)
    for c in ('F', 'C'):
        L[f'{c}_c1'] = rets(L, side_of(L, c), 0.5, 'min', x=x); L[f'{c}_c1k1'] = rets(L, side_of(L, c), 1.0, 'min', x=x)
    return L


def cell_stats(L, S, c, k):
    sd = side_of(L, c)
    T = L[sd != 0]
    cy = cyc(T, f'{c}_k{k}')
    st = S.one(cy)
    ul, us = cyc(L, f'ul_k{k}'), cyc(L, f'us_k{k}')
    if c in ('F', 'C'):
        fl = T.assign(isl=(sd[T.index] == 1).astype(float))[T[f'{c}_k{k}'].notna()].groupby('day')['isl'].mean()
        b1m, b1b = S.mix(fl, ul, us)
        base = cyc(L[L['sgn'] != 0], f'fad_k{k}' if c == 'F' else f'fol_k{k}')
    else:
        b1m, b1b, _ = S.bm(ul)
        base = cyc(L[L['sgn'] == (-1 if c == 'FL' else 1)], f'ul_k{k}')
    d1 = S.diff(cy, b1m, b1b)
    b2m, b2b, _ = S.bm(base)
    d2 = S.diff(cy, b2m, b2b)
    return T, cy, st, d1, d2


def run(grp, members=CARRIERS, q=80, x='x', tag='main', cells=('F', 'C'), detail=True):
    L = prep(grp, members, q, x)
    alld = pd.DatetimeIndex(sorted(L['day'].unique()))
    S = Stat(alld)
    out = []
    P(f'\n[{tag}] {grp} members {members} q{q} exit {x}: cycles {len(alld)} {alld.min().date()}..{alld.max().date()} weeks {len(S.allw)} member-days {len(L)} trig up {(L.s == 1).sum()} dn {(L.s == -1).sum()}')
    for c in cells:
        row = dict(tag=tag, grp=grp, cell=c, q=q, exit=x)
        for k in KS:
            T, cy, st, d1, d2 = cell_stats(L, S, c, k)
            row.update(trig_memberdays=len(T), unfillable=int(T[f'{c}_k0.5'].isna().sum()), trig_rate=T['day'].nunique() / len(alld))
            for a, b in st.items(): row[f'k{k}_{a}'] = b
            for a, b in d1.items(): row[f'k{k}_d1_{a}'] = b
            for a, b in d2.items(): row[f'k{k}_d2_{a}'] = b
        T = L[side_of(L, c) != 0]
        cy = cyc(T, f'{c}_k0.5').dropna()
        mid = cy.index[len(cy) // 2] if len(cy) else None
        row['h1'] = cy[cy.index < mid].mean() * BP if len(cy) else np.nan; row['h2'] = cy[cy.index >= mid].mean() * BP if len(cy) else np.nan
        row['drop5'] = cy.sort_values().iloc[:-5].mean() * BP if len(cy) > 5 else np.nan
        for m in members:
            row[f'mem_{m}'] = T.loc[T.sym == m, f'{c}_k0.5'].mean() * BP
            row[f'mem_{m}_k0'] = T.loc[T.sym == m, f'{c}_k0.0'].mean() * BP
        if c in ('F', 'C'):
            row['comm1_k05'] = cyc(T, f'{c}_c1').mean() * BP; row['comm1_k1'] = cyc(T, f'{c}_c1k1').mean() * BP
        for y, g in cy.groupby(cy.index.year): row[f'y{y}'] = g.mean() * BP
        out.append(row)
        P(f"  {c}: n {row['k0.5_n']} trig_rate {row['trig_rate']:.3f} unfill {row['unfillable']} | k0 {row['k0.0_mean']:+.2f} [{row['k0.0_lo95']:+.2f},{row['k0.0_hi95']:+.2f}] | k0.5 {row['k0.5_mean']:+.2f} [{row['k0.5_lo95']:+.2f},{row['k0.5_hi95']:+.2f}] 98.75 [{row['k0.5_lo9875']:+.2f},{row['k0.5_hi9875']:+.2f}] p1 {row['k0.5_p1']:.4f} | k1 {row['k1.0_mean']:+.2f}")
        P(f"     D1(k0.5) unc {row['k0.5_d1_unc']:+.2f} diff {row['k0.5_d1_diff']:+.2f} [{row['k0.5_d1_dlo']:+.2f},{row['k0.5_d1_dhi']:+.2f}] p {row['k0.5_d1_dp1']:.4f} | D1(k0) {row['k0.0_d1_diff']:+.2f} [{row['k0.0_d1_dlo']:+.2f},{row['k0.0_d1_dhi']:+.2f}] | D2(k0.5) {row['k0.5_d2_diff']:+.2f} [{row['k0.5_d2_dlo']:+.2f},{row['k0.5_d2_dhi']:+.2f}] | halves {row['h1']:+.2f} / {row['h2']:+.2f} | drop5 {row['drop5']:+.2f} | " + ' '.join(f"{m} {row[f'mem_{m}']:+.2f} (k0 {row[f'mem_{m}_k0']:+.2f})" for m in members) + (f" | comm1 k0.5 {row['comm1_k05']:+.2f} k1 {row['comm1_k1']:+.2f}" if c in ('F', 'C') else '') + ' | ' + ' '.join(f"{y[1:]} {row[y]:+.1f}" for y in row if y.startswith('y2')))
    return L, S, out


allrows = []
main = {}
P('=========== MAIN CELLS (TQQQ + SOXL, q80, 25-min exit) ===========')
for grp in ('H04', 'H20'):
    L, S, rows = run(grp, tag='main', cells=('F', 'C', 'FL', 'CL'))
    main[grp] = (L, S); allrows += rows

P('\n=========== REPORT 1/2: spread tertiles, one-sided vs two-sided quote moves (F direction; C k0 = -F k0) ===========')
for grp in ('H04', 'H20'):
    L, S = main[grp]
    T = L[L.s != 0].copy()
    P(f'\n{grp}: half-spread sum at the two signal bars, bp mean: trig {T.hsum.mean() * BP:.1f} rest {L[L.s == 0].hsum.mean() * BP:.1f}')
    T['hs3'] = T.groupby('sym')['hsum'].transform(lambda v: pd.qcut(v.rank(method='first'), 3, labels=['lo', 'mid', 'hi']))
    for lab, g in T.groupby('hs3', observed=True):
        P(f'  spread tertile {lab}: n {len(g)} hsum {g.hsum.mean() * BP:.1f} |J| {g.J.abs().mean() * BP:.1f} | F k0 {g["F_k0.0"].mean() * BP:+.2f} k0.5 {g["F_k0.5"].mean() * BP:+.2f} | by sym k0: ' + ' '.join(f'{s} {v * BP:+.1f}' for s, v in g.groupby('sym')['F_k0.0'].mean().items()))
    db, da = T.b_bid - T.a_bid, T.b_ask - T.a_ask
    T['both'] = (np.sign(db) == T.s) & (np.sign(da) == T.s)
    T['cross'] = np.where(T.s > 0, T.b_bid > T.a_ask, T.b_ask < T.a_bid)
    for col in ('both', 'cross'):
        for v, g in T.groupby(col):
            cyv = cyc(g, 'F_k0.5'); st = S.one(cyv)
            P(f'  {col}={v}: n {len(g)} ({len(g) / len(T):.2f}) hsum {g.hsum.mean() * BP:.1f} |J| {g.J.abs().mean() * BP:.1f} | F k0 {g["F_k0.0"].mean() * BP:+.2f} | F k0.5 cyc mean {st["mean"]:+.2f} [{st["lo95"]:+.2f},{st["hi95"]:+.2f}] | C k0.5 {cyc(g, "C_k0.5").mean() * BP:+.2f}')
    # decomposition in fade direction (positive = reverts)
    f = -T.s
    seg = {'b->e (not tradable)': f * (T.e_mid / T.b_mid - 1), 'e->x': f * (T.x_mid / T.e_mid - 1)}
    if grp == 'H04':
        seg['x->09:30'] = f * (T.xl_mid / T.x_mid - 1)
    else:
        seg['x->next 03:45'] = f * (T.x3_mid / T.x_mid - 1); seg['x->next 04:00'] = f * (T.xl_mid / T.x_mid - 1)
    P('  decomposition (fade direction, mid-to-mid bp; member-day mean, by sym): ' + ' | '.join(f'{k} {v.mean() * BP:+.2f} (' + ' '.join(f'{s} {v[T.sym == s].mean() * BP:+.1f}' for s in CARRIERS) + ')' for k, v in seg.items()))
    P(f'  mean |J| of triggers bp: ' + ' '.join(f'{s} {T[T.sym == s].J.abs().mean() * BP:.1f}' for s in CARRIERS))
    for sg, lab in ((1, 'up-jump'), (-1, 'down-jump')):
        g = T[T.s == sg]
        P(f'  {lab}: n {len(g)} F k0 {g["F_k0.0"].mean() * BP:+.2f} F k0.5 {g["F_k0.5"].mean() * BP:+.2f} C k0.5 {g["C_k0.5"].mean() * BP:+.2f}')
    # SOXS substitution for SOXL short legs
    sx = legs[(legs.grp == grp) & (legs.sym == 'SOXS')].set_index('day')
    for c in ('F', 'C'):
        sd = side_of(L, c)
        TT = L[sd != 0].copy(); sdd = sd[TT.index]
        r = TT[f'{c}_k0.5'].copy()
        m = (TT.sym == 'SOXL') & (sdd < 0)
        sub = sx.reindex(TT.loc[m, 'day'])
        r[m] = rets(sub, 1, 0.5).values
        TT['r'] = r
        P(f'  {c} with SOXS replacing SOXL shorts: n short legs replaced {int(m.sum())} | cyc k0.5 {cyc(TT, "r").mean() * BP:+.2f} (orig {cyc(TT, f"{c}_k0.5").mean() * BP:+.2f}) | SOXS legs alone k0.5 {r[m].mean() * BP:+.2f} vs SOXL short {TT.loc[m, f"{c}_k0.5"].mean() * BP:+.2f}')

P('\n=========== REPORT 3: placebo windows (same rule inside one venue) ===========')
plc = {}
for grp in ('P04a', 'P04b', 'P20a', 'P20b'):
    L, S, rows = run(grp, tag='placebo', cells=('F', 'C'))
    plc[grp] = rows; allrows += rows
for h, (pa, pb) in (('H04', ('P04a', 'P04b')), ('H20', ('P20a', 'P20b'))):
    for i, c in enumerate(('F', 'C')):
        hm = [r for r in allrows if r['tag'] == 'main' and r['grp'] == h and r['cell'] == c][0]['k0.0_mean']
        pm = (plc[pa][i]['k0.0_mean'] + plc[pb][i]['k0.0_mean']) / 2
        P(f'  G6 {h} {c}: handoff k0 {hm:+.2f} vs placebo avg k0 {pm:+.2f} -> diff {hm - pm:+.2f}')

P('\n=========== REPORT 5: long exits (04:05->09:30, 20:05->next 04:00) ===========')
for grp in ('H04', 'H20'):
    _, _, rows = run(grp, x='xl', tag='longexit', cells=('F', 'C', 'FL', 'CL')); allrows += rows
P('\n=========== REPORT 7: q90 threshold; six-name basket ===========')
for grp in ('H04', 'H20'):
    _, _, rows = run(grp, q=90, tag='q90', cells=('F', 'C')); allrows += rows
    _, _, rows = run(grp, members=BASKET, tag='basket', cells=('F', 'C')); allrows += rows

pd.DataFrame(allrows).to_csv(os.path.join(OUT, 'main.csv'), index=False)
open(os.path.join(OUT, 'report.txt'), 'w').write('\n'.join(lines))
