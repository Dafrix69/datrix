"""P-0051: single-stock leveraged ETF closing rebalance (spec: proposals/P-0051.md, sections 1-7 frozen before this ran).
Signal = UNDERLYING stock move from prior close; carrier = its 2x ETF. Reads only through levetf_common.load_bars (train only);
the wall is repeated explicitly as the first step after reading.
Output: P-0051_tables/{legs.parquet, selfcheck.csv, main.csv, report.csv, members.csv, dose.csv}
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0051_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
PAIRS = {'TSLL': 'TSLA', 'NVDL': 'NVDA', 'CONL': 'COIN', 'MSTU': 'MSTR'}
L2_FROM = {'TSLL': pd.Timestamp('2024-04-02'), 'NVDL': pd.Timestamp('2024-02-01'), 'CONL': pd.Timestamp('2024-02-01'),
           'MSTU': pd.Timestamp('2000-01-01')}
HALF = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03']}
Q, WIN, MINP = 0.80, 60, 40
KS = (0.0, 0.5, 1.0)
WINS = {'A': dict(sig=(15, 25), ent=(15, 30), ext=(15, 55)), 'B': dict(sig=(15, 45), ent=(15, 50), ext=(16, 0))}
CELLS = {'LA': ('A', 'U', 1), 'SA': ('A', 'D', -1), 'LB': ('B', 'U', 1), 'SB': ('B', 'D', -1)}
OPP = {'LA': 'SA', 'SA': 'LA', 'LB': 'SB', 'SB': 'LB'}


def load(sym, what):
    d = load_bars(sym, what)
    d = d[d.index < WALL]          # TIME WALL (train only): first step after reading
    return d


def at(d, days, h, m, col):
    idx = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d') + f' {h:02d}:{m:02d}', tz=NY) for x in days])
    return pd.Series(d[col].reindex(idx).values, index=days)


def rets(g, w, side, k, comm_mode='proto'):
    em, eh, eb = g[f'{w}_e_mid'], g[f'{w}_e_half'], g[f'{w}_e_bid']
    xm, xh, xb = g[f'{w}_x_mid'], g[f'{w}_x_half'], g[f'{w}_x_bid']
    ok = (eb > 0) & (xb > 0) & (eh / em <= 0.02) & (xh / xm <= 0.02) & (eh >= 0) & (xh >= 0)
    if side > 0:
        pin, pout = em + k * eh, xm - k * xh
        ret = pout / pin - 1
    else:
        pin, pout = em - k * eh, xm + k * xh
        ret = (pin - pout) / pin
    if comm_mode == 'proto':
        comm = (np.maximum(1, 0.005 * 10000 / pin) + np.maximum(1, 0.005 * 10000 / pout)) / 10000
    else:
        comm = 2.0 / 10000 + 0 * pin
    if k == 0:
        comm = 0 * comm
    return (ret - comm).where(ok)


def build():
    ref = load('TSLA', 'TRADES')
    o = ref[(ref.index.hour == 9) & (ref.index.minute == 30)]
    days = pd.DatetimeIndex(sorted(set(o.index.tz_localize(None).normalize())))
    ishalf = pd.Series([d in HALF for d in days], index=days)
    rows, flags = [], []
    for sym, und in PAIRS.items():
        tu, ba = load(und, 'TRADES'), load(sym, 'BID_ASK')
        first = ba.index.min().tz_localize(None).normalize()
        rc = at(tu, days, 15, 55, 'close').where(~ishalf, at(tu, days, 12, 55, 'close'))
        pc = rc.shift(1)
        df = pd.DataFrame({'sym': sym, 'day': days, 'half_day': ishalf.values, 'live': days >= first,
                           'L': np.where(days >= L2_FROM[sym], 2.0, 1.5)})
        df['u_close'] = at(tu, days, 15, 55, 'close').values
        for w, c in WINS.items():
            sigc = at(tu, days, *c['sig'], 'close')
            r = sigc / pc - 1
            df[f'{w}_r'] = r.values
            df[f'{w}_u_ret'] = (df['u_close'].values / sigc.values) - 1     # underlying's own move, signal close -> last RTH trade
            for tag, hm in (('e', c['ent']), ('x', c['ext'])):
                for col in ('mid', 'half', 'bid'):
                    df[f'{w}_{tag}_{col}'] = at(ba, days, *hm, col).values
            bad = df[f'{w}_r'].abs() > 0.60
            for _, x in df[bad].iterrows():
                flags.append(dict(sym=sym, und=und, win=w, day=x['day'], r=x[f'{w}_r']))
            okd = (~df['half_day']) & df[f'{w}_r'].notna() & (~bad)
            e = df[okd].copy()                                              # underlying history (includes pre-listing days of the carrier)
            thr = e[f'{w}_r'].abs().shift(1).rolling(WIN, min_periods=MINP).quantile(Q)
            df[f'{w}_thr'] = thr.reindex(df.index)
            df[f'{w}_elig'] = okd & df['live'] & df[f'{w}_thr'].notna()
        rows.append(df)
    legs = pd.concat(rows, ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    pd.DataFrame(flags, columns=['sym', 'und', 'win', 'day', 'r']).to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    return legs


def boot_idx(nw, B=10000, mean_block=4, seed=51):
    rng = np.random.default_rng(seed)
    idx = np.empty((B, nw), dtype=np.int64)
    idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 1.0 / mean_block
        idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    return idx


class Boot:
    def __init__(self, alld):
        iso = alld.isocalendar()
        self.weeks = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=alld)
        self.allw = sorted(self.weeks.unique())
        self.idx = boot_idx(len(self.allw))

    def wk(self, s):
        """per-week sum and count of a day-indexed series (NaN dropped)"""
        v = s.dropna()
        w = self.weeks.reindex(v.index).values
        sm = v.groupby(w).sum().reindex(self.allw, fill_value=0.0).values
        ct = v.groupby(w).count().reindex(self.allw, fill_value=0).values
        return sm, ct

    def mean_draws(self, s):
        sm, ct = self.wk(s)
        return sm.sum() / max(ct.sum(), 1), sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1), int(ct.sum())

    def stat(self, s):
        m, bm, n = self.mean_draws(s)
        return dict(n=n, mean=m, lo95=np.percentile(bm, 2.5), hi95=np.percentile(bm, 97.5),
                    lo9875=np.percentile(bm, 0.625), hi9875=np.percentile(bm, 99.375), p1=float((bm <= 0).mean()))

    def diff(self, a, b):
        ma, ba_, na = self.mean_draws(a); mb, bb, nb = self.mean_draws(b)
        d = ba_ - bb
        return dict(n=na, mean=ma, other=mb, diff=ma - mb, dlo=np.percentile(d, 2.5), dhi=np.percentile(d, 97.5), dp1=float((d <= 0).mean()))

    def matched(self, T, E, col):
        """mean over trigger cycles of [cycle-mean over triggered members of (ret - that member's unconditional mean)];
        member means recomputed in each resample. T = triggered member-days, E = all eligible member-days."""
        Tv = T.dropna(subset=[col]).copy()
        nt = Tv.groupby('day')[col].transform('count')
        Tv['wgt'] = 1.0 / nt
        cyc = Tv.groupby('day')[col].mean()
        sm, ct = self.wk(cyc)
        num, den = sm[self.idx].sum(1), np.maximum(ct[self.idx].sum(1), 1)
        pt_num = sm.sum()
        for s, g in E.groupby('sym'):
            us, uc = self.wk(g.set_index('day')[col])
            ws, _ = self.wk(Tv[Tv['sym'] == s].set_index('day')['wgt'])
            mb = us[self.idx].sum(1) / np.maximum(uc[self.idx].sum(1), 1)
            num = num - mb * ws[self.idx].sum(1)
            pt_num -= us.sum() / max(uc.sum(), 1) * ws.sum()
        d = num / den
        return dict(diff=pt_num / max(ct.sum(), 1), dlo=np.percentile(d, 2.5), dhi=np.percentile(d, 97.5), dp1=float((d <= 0).mean()))

    def slope(self, E, y, x):
        """member fixed-effect slope of y on x, week-block bootstrap of sufficient statistics"""
        num = np.zeros(len(self.idx)); den = np.zeros(len(self.idx)); pn = pdn = 0.0
        for s, g in E.dropna(subset=[y, x]).groupby('sym'):
            g = g.set_index('day')
            n_, c = self.wk(g[y] * 0 + 1); sx, _ = self.wk(g[x]); sy, _ = self.wk(g[y])
            sxy, _ = self.wk(g[x] * g[y]); sxx, _ = self.wk(g[x] ** 2)
            f = lambda a: a[self.idx].sum(1)
            N = np.maximum(f(n_), 1)
            num += f(sxy) - f(sx) * f(sy) / N; den += f(sxx) - f(sx) ** 2 / N
            pn += sxy.sum() - sx.sum() * sy.sum() / n_.sum(); pdn += sxx.sum() - sx.sum() ** 2 / n_.sum()
        b = num / den
        return dict(b=pn / pdn, lo=np.percentile(b, 2.5), hi=np.percentile(b, 97.5), p1=float((b <= 0).mean()))


def cyc(df, col):
    return df.groupby('day')[col].mean()


def main():
    legs = build()
    bp = 1e4
    main_rows, rep, mem_rows, dose_rows = [], [], [], []
    anyel = legs[legs['A_elig'] | legs['B_elig']]
    alld = pd.DatetimeIndex(sorted(anyel['day'].unique()))
    B = Boot(alld)
    print('cycles', len(alld), alld.min().date(), alld.max().date(), 'weeks', len(B.allw))
    Ew = {}
    for w in WINS:
        E = legs[legs[f'{w}_elig']].copy()
        E['U'] = E[f'{w}_r'] >= E[f'{w}_thr']; E['D'] = E[f'{w}_r'] <= -E[f'{w}_thr']
        E['F'] = E['L'] * (E['L'] - 1) * E[f'{w}_r']
        for side, nm in ((1, 'long'), (-1, 'short')):
            for k in KS:
                E[f'{nm}_k{k}'] = rets(E, w, side, k)
            for k in (0.5, 1.0):
                E[f'{nm}_k{k}_c1'] = rets(E, w, side, k, 'min1')
        Ew[w] = E
        print(f'window {w}: member-days {len(E)} by sym {E.groupby("sym").size().to_dict()}; trigger rate U {E["U"].mean():.3f} D {E["D"].mean():.3f}')
        print('  thr median (underlying |r|)', E.groupby('sym')[f'{w}_thr'].median().round(4).to_dict())
        print('  unconditional long k0 by sym (bp)', (E.groupby('sym')['long_k0.0'].mean() * bp).round(2).to_dict())

    for cell, (w, dn, side) in CELLS.items():
        E = Ew[w]; nm = 'long' if side > 0 else 'short'
        T = E[E[dn]]
        row = dict(cell=cell, trig_memberdays=len(T), unfillable=int(T[f'{nm}_k0.5'].isna().sum()),
                   cycles_elig=E['day'].nunique(), trig_rate_cycles=T['day'].nunique() / E['day'].nunique())
        for k in KS:
            col = f'{nm}_k{k}'
            st = B.stat(cyc(T, col))
            for a, b in st.items():
                row[f'k{k}_{a}'] = b * bp if a not in ('n', 'p1') else b
            d = B.diff(cyc(T, col), cyc(E, col))
            row[f'k{k}_unc_basket'] = d['other'] * bp; row[f'k{k}_dbasket'] = d['diff'] * bp
            row[f'k{k}_dbasket_lo'] = d['dlo'] * bp; row[f'k{k}_dbasket_hi'] = d['dhi'] * bp
            m = B.matched(T, E, col)
            row[f'k{k}_dmatch'] = m['diff'] * bp; row[f'k{k}_dmatch_lo'] = m['dlo'] * bp; row[f'k{k}_dmatch_hi'] = m['dhi'] * bp; row[f'k{k}_dmatch_p1'] = m['dp1']
        for k in (0.5, 1.0):
            row[f'k{k}_c1_mean'] = cyc(T, f'{nm}_k{k}_c1').mean() * bp
        c = cyc(T, f'{nm}_k0.5').dropna()
        mid = c.index[0] + (c.index[-1] - c.index[0]) / 2
        row['half1'] = c[c.index <= mid].mean() * bp; row['half2'] = c[c.index > mid].mean() * bp
        row['n_h1'] = int((c.index <= mid).sum()); row['n_h2'] = int((c.index > mid).sum())
        row['ex_best5'] = c.sort_values().iloc[:-5].mean() * bp
        for y, g in c.groupby(c.index.year):
            row[f'y{y}'] = g.mean() * bp; row[f'n{y}'] = len(g)
        pm = T.groupby('sym')[f'{nm}_k0.5'].mean() * bp
        row['members_pos'] = int((pm > 0).sum())
        X = T[T['sym'] != 'TSLL']; EX = E[E['sym'] != 'TSLL']
        for k in (0.0, 0.5):
            st = B.stat(cyc(X, f'{nm}_k{k}'))
            row[f'exTSLL_k{k}'] = st['mean'] * bp; row[f'exTSLL_k{k}_lo'] = st['lo95'] * bp; row[f'exTSLL_k{k}_hi'] = st['hi95'] * bp; row['exTSLL_n'] = st['n']
            m = B.matched(X, EX, f'{nm}_k{k}')
            row[f'exTSLL_k{k}_dmatch'] = m['diff'] * bp; row[f'exTSLL_k{k}_dmatch_lo'] = m['dlo'] * bp; row[f'exTSLL_k{k}_dmatch_hi'] = m['dhi'] * bp
        for tag in ('e', 'x'):
            hs = T[f'{w}_{tag}_half'] / T[f'{w}_{tag}_mid']
            row[f'{tag}_half_mean_bp'] = hs.mean() * bp; row[f'{tag}_half_med_bp'] = hs.median() * bp
        for lev, g in T.groupby('L'):
            row[f'L{lev}_k0'] = cyc(g, f'{nm}_k0.0').mean() * bp; row[f'L{lev}_k0.5'] = cyc(g, f'{nm}_k0.5').mean() * bp; row[f'L{lev}_n'] = g['day'].nunique()
        # underlying's own signed move in the window (mechanism check, not tradable)
        row['und_signed_bp'] = (side * T[f'{w}_u_ret']).mean() * bp
        row['und_uncond_signed_bp'] = (side * E[f'{w}_u_ret']).mean() * bp
        main_rows.append(row)
        for s, g in T.groupby('sym'):
            u = E[E['sym'] == s]
            mem_rows.append(dict(cell=cell, sym=s, n=int(g[f'{nm}_k0.5'].notna().sum()),
                                 k0=g[f'{nm}_k0.0'].mean() * bp, k05=g[f'{nm}_k0.5'].mean() * bp, k1=g[f'{nm}_k1.0'].mean() * bp,
                                 unc_k0=u[f'{nm}_k0.0'].mean() * bp, unc_k05=u[f'{nm}_k0.5'].mean() * bp,
                                 incr_k0=(g[f'{nm}_k0.0'].mean() - u[f'{nm}_k0.0'].mean()) * bp,
                                 incr_k05=(g[f'{nm}_k0.5'].mean() - u[f'{nm}_k0.5'].mean()) * bp,
                                 und_signed=(side * g[f'{w}_u_ret']).mean() * bp))

    # report: symmetric flow statistic S, slope, dose
    for w, E in Ew.items():
        for nm_grp, grp in [('all', list(PAIRS)), ('exTSLL', [s for s in PAIRS if s != 'TSLL'])] + [(s, [s]) for s in PAIRS]:
            G = E[E['sym'].isin(grp)]
            mu, bu, nu = B.mean_draws(cyc(G[G['U']], 'long_k0.0')); md, bd, nd = B.mean_draws(cyc(G[G['D']], 'long_k0.0'))
            S = 0.5 * (bu - bd)
            rep.append(dict(item=f'S window {w} {nm_grp}', n=nu, n2=nd, mean=0.5 * (mu - md) * bp, lo=np.percentile(S, 2.5) * bp, hi=np.percentile(S, 97.5) * bp,
                            p1=float((S <= 0).mean()), a=mu * bp, b=md * bp))
        for nm_grp, G in (('all', E), ('exTSLL', E[E['sym'] != 'TSLL']), ('L2 only', E[E['L'] == 2.0])):
            sl = B.slope(G, 'long_k0.0', 'F')
            rep.append(dict(item=f'slope window {w} {nm_grp}: long k0 ret per unit F (bp per 0.10 of F)', n=len(G), mean=sl['b'] * 0.10 * bp,
                            lo=sl['lo'] * 0.10 * bp, hi=sl['hi'] * 0.10 * bp, p1=sl['p1']))
        sl = B.slope(E, f'{w}_u_ret', 'F')
        rep.append(dict(item=f'slope window {w} UNDERLYING own ret per 0.10 of F', n=len(E), mean=sl['b'] * 0.10 * bp, lo=sl['lo'] * 0.10 * bp, hi=sl['hi'] * 0.10 * bp, p1=sl['p1']))
        E = E.copy()
        E['drift'] = E.groupby('sym')['long_k0.0'].transform('mean')
        E['dirret'] = np.sign(E[f'{w}_r']) * (E['long_k0.0'] - E['drift'])
        E['x'] = E[f'{w}_r'].abs() / E[f'{w}_thr']
        E['bin'] = pd.cut(E['x'], [0, 0.5, 1.0, 1.5, np.inf], labels=['<0.5', '0.5-1', '1-1.5', '>=1.5'], right=False)
        for dname, G in (('up', E[E[f'{w}_r'] > 0]), ('down', E[E[f'{w}_r'] < 0]), ('both', E)):
            for b_, g in G.groupby('bin', observed=True):
                v = g['dirret'].dropna()
                dose_rows.append(dict(win=w, side=dname, bin=b_, n=len(v), mean_bp=v.mean() * bp, se_bp=v.std() / np.sqrt(max(len(v), 1)) * bp,
                                      raw_long_k0_bp=g['long_k0.0'].mean() * bp))
        Ew[w] = E

    M = pd.DataFrame(main_rows); M.to_csv(os.path.join(OUT, 'main.csv'), index=False)
    R = pd.DataFrame(rep); R.to_csv(os.path.join(OUT, 'report.csv'), index=False)
    MM = pd.DataFrame(mem_rows); MM.to_csv(os.path.join(OUT, 'members.csv'), index=False)
    DD = pd.DataFrame(dose_rows); DD.to_csv(os.path.join(OUT, 'dose.csv'), index=False)
    pd.set_option('display.width', 250, 'display.max_columns', 100, 'display.max_rows', 300, 'display.float_format', lambda v: f'{v:.2f}')
    print(M.set_index('cell').T.to_string())
    print(R.to_string()); print(MM.to_string()); print(DD.to_string())
    fl = pd.read_csv(os.path.join(OUT, 'selfcheck.csv'))
    print('selfcheck flags', len(fl)); print(fl.to_string() if len(fl) else '')
    Mi = M.set_index('cell'); Ri = R.set_index('item')
    for cell, r in Mi.iterrows():
        w = CELLS[cell][0]
        g1 = r['k0.5_mean'] > 0 and r['k0.5_lo95'] > 0
        g2 = r['k0.5_dmatch'] > 0 and r['k0.5_dbasket'] > 0
        g3 = r['k1.0_mean'] > 0
        g4 = r['half1'] > 0 and r['half2'] > 0
        g5 = r['members_pos'] >= 3 and r['exTSLL_k0.5'] > 0
        g6 = Mi.loc[OPP[cell], 'k0.0_mean'] > 0 and Ri.loc[f'S window {w} all', 'mean'] > 0
        print(cell, 'G1', g1, 'G2', g2, 'G3', g3, 'G4', g4, 'G5', g5, 'G6', g6, '->', 'PASS' if all([g1, g2, g3, g4, g5, g6]) else 'fail')


if __name__ == '__main__':
    main()
