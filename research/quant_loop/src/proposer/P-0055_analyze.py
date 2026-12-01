"""P-0055 stage B: post-market follow / fade after large whole-day moves (spec: proposals/P-0055.md, sections 1-7 frozen,
entry bar = 16:05 fixed by P-0055_spread.py from spreads only). Reads legs.parquet built by stage A (train only; the wall is
re-applied here as the first step after reading).
Output: P-0055_tables/{main.csv, members.csv, report.csv}
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0055_tables')
WALL_DAY = pd.Timestamp('2025-11-03')          # last train cycle: entry 16:05 ET on 2025-11-03 < 2025-11-03 20:00 ET
CARRIERS = ['TQQQ', 'SOXL']
BASKET = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
KS = (0.0, 0.5, 1.0)
ENTRY = 'e05'
CELLS = ('C', 'R', 'CL', 'RL')


def rets(g, side, k, comm_mode='main', e=ENTRY, x='x'):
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


def boot_idx(nw, B=10000, mean_block=4, seed=55):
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
        return dict(n=n, mean=m, lo95=np.percentile(b, 2.5), hi95=np.percentile(b, 97.5),
                    lo9875=np.percentile(b, 0.625), hi9875=np.percentile(b, 99.375), p1=float((b <= 0).mean()), sd=float(b.std()))

    def diff(self, s, base_mean, base_boot):
        m, b, n = self.bm(s)
        d = b - base_boot
        return dict(unc=base_mean, diff=m - base_mean, dlo=np.percentile(d, 2.5), dhi=np.percentile(d, 97.5), dp1=float((d <= 0).mean()))

    def mix(self, fl, ul, us):
        sm, ct = self.wk(fl)
        p = sm.sum() / max(ct.sum(), 1); pb = sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1)
        ml, bl, _ = self.bm(ul); ms, bs, _ = self.bm(us)
        return p * ml + (1 - p) * ms, pb * bl + (1 - pb) * bs


def cyc(df, col):
    return df.groupby('day')[col].mean()


def cell_side(L, cell):
    """position side per member-day for a cell (0 = no trade); 's' = +1 up-trigger, -1 down-trigger, 0 none"""
    s = L['s']
    if cell == 'C':
        return s
    if cell == 'R':
        return -s
    if cell == 'CL':
        return (s == 1).astype(int)
    return (s == -1).astype(int)          # RL: buy after down-trigger


def run(legs, sg='rcc', q=80, members=CARRIERS, tag='main', full=True, include_bad=False):
    if include_bad:
        g = legs[legs['sym'].isin(members) & (~legs['half_day']) & legs[sg].notna()].copy()
        g[f'thr_{sg}_{q}'] = g.groupby('sym')[f'thr_{sg}_{q}'].ffill()
        L = g[g[f'thr_{sg}_{q}'].notna()].copy()
    else:
        L = legs[legs['sym'].isin(members) & legs[f'elig_{sg}'] & legs[f'thr_{sg}_{q}'].notna()].copy()
    r, thr = L[sg], L[f'thr_{sg}_{q}']
    L['s'] = np.where(r >= thr, 1, np.where(r <= -thr, -1, 0))
    L['sgn'] = np.sign(r).astype(int)
    L['p44'] = (L['r5'].abs() >= L['thr_r5_90']) & L['elig_r5']          # P-0044's signal fired on this member-day (NaN thr -> False)
    alld = pd.DatetimeIndex(sorted(L['day'].unique()))
    S = Stat(alld)
    for k in KS:
        L[f'ul_k{k}'] = rets(L, 1, k); L[f'us_k{k}'] = rets(L, -1, k)
        for c in CELLS:
            L[f'{c}_k{k}'] = rets(L, cell_side(L, c), k)
        L[f'fol_k{k}'] = rets(L, L['sgn'], k); L[f'fad_k{k}'] = rets(L, -L['sgn'], k)
    for c in CELLS:
        L[f'{c}_c1'] = rets(L, cell_side(L, c), 0.5, 'min'); L[f'{c}_c1k1'] = rets(L, cell_side(L, c), 1.0, 'min')
    if full:
        print(f'[{tag}] sig {sg} q{q} members {members}: cycles {len(alld)} {alld.min().date()}..{alld.max().date()} weeks {len(S.allw)} member-days {len(L)}')
        print('  member-day trigger up %.3f down %.3f' % ((L['s'] == 1).mean(), (L['s'] == -1).mean()))
    main_rows, mem_rows, rep = [], [], []
    for c in CELLS:
        sd = cell_side(L, c)
        T = L[sd != 0]
        row = dict(tag=tag, cell=c, trig_memberdays=len(T), unfillable=int(T[f'{c}_k0.5'].isna().sum()), trig_rate_cycles=T['day'].nunique() / len(alld))
        for k in KS:
            cy = cyc(T, f'{c}_k{k}')
            st = S.one(cy)
            ul, us = cyc(L, f'ul_k{k}'), cyc(L, f'us_k{k}')
            if c in ('C', 'R'):
                fl = T.assign(isl=(sd[T.index] == 1).astype(float))[T[f'{c}_k{k}'].notna()].groupby('day')['isl'].mean()
                b1m, b1b = S.mix(fl, ul, us)
            else:
                b1m, b1b, _ = S.bm(ul)
            d1 = S.diff(cy, b1m, b1b)
            # dose benchmark: no threshold, follow / fade the day's sign every day (long-only cells: buy every up / down day)
            if c == 'C':
                base = cyc(L[L['sgn'] != 0], f'fol_k{k}')
            elif c == 'R':
                base = cyc(L[L['sgn'] != 0], f'fad_k{k}')
            elif c == 'CL':
                base = cyc(L[L['sgn'] == 1], f'ul_k{k}')
            else:
                base = cyc(L[L['sgn'] == -1], f'ul_k{k}')
            b2m, b2b, _ = S.bm(base)
            d2 = S.diff(cy, b2m, b2b)
            for a, b in st.items():
                row[f'k{k}_{a}'] = b * 1e4 if a not in ('n', 'p1') else b
            for a, b in d1.items():
                row[f'k{k}_d1_{a}'] = b * 1e4 if a != 'dp1' else b
            for a, b in d2.items():
                row[f'k{k}_d2_{a}'] = b * 1e4 if a != 'dp1' else b
        cy = cyc(T, f'{c}_k0.5').dropna()
        mid = cy.index[0] + (cy.index[-1] - cy.index[0]) / 2
        row['half1'] = cy[cy.index <= mid].mean() * 1e4; row['half2'] = cy[cy.index > mid].mean() * 1e4
        row['n_h1'] = int((cy.index <= mid).sum()); row['n_h2'] = int((cy.index > mid).sum())
        row['ex_best5'] = cy.sort_values().iloc[:-5].mean() * 1e4
        cy0 = cyc(T, f'{c}_k0.0').dropna()
        for y, g in cy.groupby(cy.index.year):
            row[f'y{y}_k05'] = g.mean() * 1e4; row[f'n{y}'] = len(g)
        for y, g in cy0.groupby(cy0.index.year):
            row[f'y{y}_k0'] = g.mean() * 1e4
        pm = T.groupby('sym')[f'{c}_k0.5'].mean() * 1e4
        row['members_pos'] = int((pm > 0).sum()); row['members_n'] = len(pm)
        st = S.one(cyc(T, f'{c}_c1'))
        row['c1_k05'] = st['mean'] * 1e4; row['c1_k05_lo95'] = st['lo95'] * 1e4; row['c1_k05_hi95'] = st['hi95'] * 1e4
        row['c1_k1'] = cyc(T, f'{c}_c1k1').mean() * 1e4
        # G6: drop member-days where P-0044's last-5-minute signal fired
        T6 = T[~T['p44']]
        st6 = S.one(cyc(T6, f'{c}_k0.5')); row['g6_n'] = st6['n']; row['g6_k05'] = st6['mean'] * 1e4
        row['g6_lo95'] = st6['lo95'] * 1e4; row['g6_hi95'] = st6['hi95'] * 1e4
        row['g6_k0'] = cyc(T6, f'{c}_k0.0').mean() * 1e4
        row['e_half_mean_bp'] = (T[f'{ENTRY}_half'] / T[f'{ENTRY}_mid']).mean() * 1e4
        row['x_half_mean_bp'] = (T['x_half'] / T['x_mid']).mean() * 1e4
        main_rows.append(row)
        for s_, g in T.groupby('sym'):
            mem_rows.append(dict(tag=tag, cell=c, sym=s_, n=int(g[f'{c}_k0.5'].notna().sum()), k0=g[f'{c}_k0.0'].mean() * 1e4,
                                 k05=g[f'{c}_k0.5'].mean() * 1e4, k1=g[f'{c}_k1.0'].mean() * 1e4))
    if full:
        T = L[L['s'] != 0].copy()
        # up / down days separately, in the FOLLOW direction, with their own cond - uncond
        for nm, sd_, base in (('up-day follow (long)', 1, 'ul'), ('down-day follow (short)', -1, 'us')):
            g = T[T['s'] == sd_]
            for k in (0.0, 0.5, 1.0):
                cy = cyc(g, f'C_k{k}'); st = S.one(cy)
                bmn, bb, _ = S.bm(cyc(L, f'{base}_k{k}')); d = S.diff(cy, bmn, bb)
                rep.append(dict(item=f'{nm} k{k}: mean / lo95 / hi95 / d1 / d1lo / d1hi', n=st['n'], a=st['mean'] * 1e4, b=st['lo95'] * 1e4, c=st['hi95'] * 1e4,
                                d=d['diff'] * 1e4, e=d['dlo'] * 1e4, f=d['dhi'] * 1e4))
        # increment over P-0044's signal
        T['same5'] = np.sign(T['r5']) == T['s']
        for nm, g in (('P-0044 signal fired', T[T['p44']]), ('P-0044 signal not fired', T[~T['p44']]),
                      ('P-0044 fired, same direction as day', T[T['p44'] & T['same5']]), ('P-0044 fired, opposite direction', T[T['p44'] & ~T['same5']])):
            st0 = S.one(cyc(g, 'C_k0.0')); st5 = S.one(cyc(g, 'C_k0.5'))
            rep.append(dict(item=f'C on trigger days where {nm}: k0 mean / lo95 / hi95 / k0.5 mean / lo / hi', n=st0['n'], a=st0['mean'] * 1e4, b=st0['lo95'] * 1e4,
                            c=st0['hi95'] * 1e4, d=st5['mean'] * 1e4, e=st5['lo95'] * 1e4, f=st5['hi95'] * 1e4, memberdays=len(g)))
        rep.append(dict(item='share of trigger member-days: p44 fired / last-5-min same sign as day', n=len(T), a=T['p44'].mean(), b=T['same5'].mean()))
        # decomposition in the follow direction (member-day means)
        T['pre'] = T['s'] * (T[f'{ENTRY}_mid'] / T['c55'] - 1)
        T['pre00'] = T['s'] * (T['e00_mid'] / T['c55'] - 1)
        T['a'] = T['s'] * (T['m30_mid'] / T[f'{ENTRY}_mid'] - 1); T['b'] = T['s'] * (T['x_mid'] / T['m30_mid'] - 1)
        for nm, g in (('all', T), ('up days', T[T['s'] == 1]), ('down days', T[T['s'] == -1])):
            rep.append(dict(item=f'decomp {nm} (follow dir, bp): |signal| / c55->16:00mid / c55->16:05mid / 16:05->16:30 / 16:30->19:55', n=len(g),
                            a=g[sg].abs().mean() * 1e4, b=g['pre00'].mean() * 1e4, c=g['pre'].mean() * 1e4, d=g['a'].mean() * 1e4, e=g['b'].mean() * 1e4))
        for nm, colp, sub in (('uncond long', 'ul', L), ('uncond short', 'us', L), ('follow every day', 'fol', L[L['sgn'] != 0])):
            for k in (0.0, 0.5):
                st = S.one(cyc(sub, f'{colp}_k{k}'))
                rep.append(dict(item=f'{nm} k{k} (mean / lo95 / hi95)', n=st['n'], a=st['mean'] * 1e4, b=st['lo95'] * 1e4, c=st['hi95'] * 1e4))
        # SOXS long instead of SOXL short (both C's down leg and R's up leg)
        sx = legs[legs['sym'] == 'SOXS'].set_index('day')
        for nm, sd_, c in (('C down leg', -1, 'C'), ('R up leg', 1, 'R')):
            sl = L[(L['sym'] == 'SOXL') & (L['s'] == sd_)].set_index('day')
            g = sx.reindex(sl.index)
            for k in KS:
                a = rets(g, 1, k)
                rep.append(dict(item=f'SOXS long replacing SOXL short, {nm} k{k} (SOXS mean / SOXL short mean)', n=int(a.notna().sum()),
                                a=a.mean() * 1e4, b=sl[f'{c}_k{k}'].mean() * 1e4))
    return pd.DataFrame(main_rows), pd.DataFrame(mem_rows), pd.DataFrame(rep)


def main():
    legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
    legs = legs[legs['day'] <= WALL_DAY]          # TIME WALL (train only): first step after reading
    pd.set_option('display.width', 250, 'display.max_columns', 100, 'display.max_colwidth', 130, 'display.float_format', lambda v: f'{v:.2f}')
    M, mem, rep = run(legs)
    M.to_csv(os.path.join(OUT, 'main.csv'), index=False); mem.to_csv(os.path.join(OUT, 'members.csv'), index=False)
    print(M.set_index('cell').drop(columns='tag').T.to_string())
    print(rep.to_string()); print(mem.to_string())
    print('\n=== GATES (main spec) ===')
    for _, r in M.iterrows():
        g = dict(G1=r['k0.5_mean'] > 0 and r['k0.5_lo95'] > 0, G2=r['k0.5_d1_diff'] > 0, G3=r['k1.0_mean'] > 0,
                 G4=r['half1'] > 0 and r['half2'] > 0, G5=r['members_pos'] == r['members_n'], G6=r['g6_k05'] > 0)
        print(r['cell'], g, '->', 'PASS' if all(g.values()) else 'fail')
    keep = ['tag', 'cell', 'k0.0_n', 'trig_rate_cycles', 'k0.0_mean', 'k0.5_mean', 'k0.5_lo95', 'k0.5_hi95', 'k1.0_mean', 'k0.5_d1_diff', 'k0.5_d1_dlo', 'k0.5_d1_dhi', 'k0.5_d2_diff', 'c1_k05', 'g6_k05']
    R = [run(legs, 'rcc', 90, tag='q90', full=False)[0], run(legs, 'roc', 80, tag='open->15:55', full=False)[0],
         run(legs, 'rcc', 80, members=BASKET, tag='basket6', full=False)[0], run(legs, 'rcc', 80, tag='incl >40% days', full=False, include_bad=True)[0]]
    R = pd.concat(R)[keep]
    print('\n=== report variants ==='); print(R.to_string())
    pd.concat([rep.assign(kind='report'), R.assign(kind='variant')]).to_csv(os.path.join(OUT, 'report.csv'), index=False)


if __name__ == '__main__':
    main()
