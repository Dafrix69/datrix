"""P-0044: post-close giveback of the last-5-minute move on leveraged ETFs (spec: proposals/P-0044.md, sections 1-7 frozen).
Reads ONLY through levetf_common.load_bars (train only); the wall is repeated explicitly as the first step after reading.
Output: P-0044_tables/{legs.parquet, selfcheck.csv, main.csv, report.csv, members.csv}
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0044_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
HALF = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03']}
WIN, MINP = 60, 40
KS = (0.0, 0.5, 1.0)
EXITS = {'30': (16, 30), '235': (19, 55)}


def load(sym, what):
    d = load_bars(sym, what)
    d = d[d.index < WALL]          # TIME WALL (train only): first step after reading
    return d


def at(d, days, h, m, col):
    idx = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d') + f' {h:02d}:{m:02d}', tz=NY) for x in days])
    return pd.Series(d[col].reindex(idx).values, index=days)


def build():
    tq = load('TQQQ', 'TRADES')
    o = tq[(tq.index.hour == 9) & (tq.index.minute == 30)]
    days = pd.DatetimeIndex(sorted(set(o.index.tz_localize(None).normalize())))
    rows, flags = [], []
    for sym in MEMBERS + ['SOXS']:
        tr, ba = load(sym, 'TRADES'), load(sym, 'BID_ASK')
        c45, c50, c55 = (at(tr, days, 15, m, 'close') for m in (45, 50, 55))
        df = pd.DataFrame({'sym': sym, 'day': days, 'r5': (c55 / c50 - 1).values, 'r10': (c55 / c45 - 1).values,
                           'c55': c55.values, 'half_day': [d in HALF for d in days]})
        for tag, (h, m) in {'e': (16, 0), 'x30': (16, 30), 'x235': (19, 55)}.items():
            for col in ('mid', 'half', 'bid'):
                df[f'{tag}_{col}'] = at(ba, days, h, m, col).values
        for sg in ('r5', 'r10'):
            bad = df[sg].abs() > 0.10
            for _, x in df[bad].iterrows():
                flags.append(dict(sym=sym, day=x['day'], sig=sg, r=x[sg]))
            el = (~df['half_day']) & df[sg].notna() & (~bad)
            df[f'elig_{sg}'] = el
            e = df[el]
            for q in (90, 80):
                thr = e[sg].abs().shift(1).rolling(WIN, min_periods=MINP).quantile(q / 100)
                df[f'thr_{sg}_{q}'] = thr.reindex(df.index)
        rows.append(df)
    legs = pd.concat(rows, ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    pd.DataFrame(flags, columns=['sym', 'day', 'sig', 'r']).to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    return legs


def rets(g, side, ex, k, comm_mode='main'):
    """side: +1 long / -1 short (scalar or Series); NaN where not fillable or side == 0"""
    em, eh, xm, xh = g['e_mid'], g['e_half'], g[f'x{ex}_mid'], g[f'x{ex}_half']
    ok = (g['e_bid'] > 0) & (g[f'x{ex}_bid'] > 0) & (eh / em <= 0.02) & (xh / xm <= 0.02) & (eh >= 0) & (xh >= 0)
    side = pd.Series(side, index=g.index) if np.isscalar(side) else side
    pin_l, pout_l = em + k * eh, xm - k * xh
    pin_s, pout_s = em - k * eh, xm + k * xh
    rl = pout_l / pin_l - 1; rs = (pin_s - pout_s) / pin_s
    ret = pd.Series(np.where(side > 0, rl, rs), index=g.index)
    pin = pd.Series(np.where(side > 0, pin_l, pin_s), index=g.index); pout = pd.Series(np.where(side > 0, pout_l, pout_s), index=g.index)
    if comm_mode == 'main':
        comm = (np.maximum(1, 0.005 * 10000 / pin) + np.maximum(1, 0.005 * 10000 / pout)) / 10000
    else:
        comm = 2.0 / 10000 + 0 * pin
    if k == 0:
        comm = 0 * comm
    return (ret - comm).where(ok & (side != 0))


def boot_idx(nw, B=10000, mean_block=4, seed=44):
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
                    lo9875=np.percentile(b, 0.625), hi9875=np.percentile(b, 99.375), p1=float((b <= 0).mean()))

    def diff(self, s, base_mean, base_boot):
        m, b, n = self.bm(s)
        d = b - base_boot
        return dict(unc=base_mean, diff=m - base_mean, dlo=np.percentile(d, 2.5), dhi=np.percentile(d, 97.5), dp1=float((d <= 0).mean()))

    def mix(self, fl, ul, us):
        """unconditional with the same long/short mix as the triggered sample: p_L*UL + (1-p_L)*US; fl = per-cycle long share"""
        sm, ct = self.wk(fl)
        p = sm.sum() / max(ct.sum(), 1); pb = sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1)
        ml, bl, _ = self.bm(ul); ms, bs, _ = self.bm(us)
        return p * ml + (1 - p) * ms, pb * bl + (1 - pb) * bs


def cyc(df, col):
    return df.groupby('day')[col].mean()


def run(legs, sg, q, members=MEMBERS, tag='main', full=True):
    L = legs[legs['sym'].isin(members) & legs[f'elig_{sg}'] & legs[f'thr_{sg}_{q}'].notna()].copy()
    r, thr = L[sg], L[f'thr_{sg}_{q}']
    L['side'] = np.where(r <= -thr, 1, np.where(r >= thr, -1, 0))        # fade: buy after big drop, short after big rise
    L['fside'] = -np.sign(r).astype(int)                                 # no-threshold fade of the last-bar direction
    alld = pd.DatetimeIndex(sorted(L['day'].unique()))
    S = Stat(alld)
    for ex in EXITS:
        for k in KS:
            L[f't{ex}_k{k}'] = rets(L, L['side'], ex, k)
            L[f'ul{ex}_k{k}'] = rets(L, 1, ex, k); L[f'us{ex}_k{k}'] = rets(L, -1, ex, k)
            L[f'fd{ex}_k{k}'] = rets(L, L['fside'], ex, k)
        L[f't{ex}_c1'] = rets(L, L['side'], ex, 0.5, 'min'); L[f't{ex}_c1k1'] = rets(L, L['side'], ex, 1.0, 'min')
    if full:
        print(f'[{tag}] sig {sg} q{q}: cycles {len(alld)} {alld.min().date()}..{alld.max().date()} weeks {len(S.allw)} member-days {len(L)}')
        print('  member-day trigger rate L %.3f S %.3f ; thr median bp by sym %s' % ((L['side'] == 1).mean(), (L['side'] == -1).mean(),
              (L.groupby('sym')[f'thr_{sg}_{q}'].median() * 1e4).round(1).to_dict()))
    main_rows, mem_rows, rep = [], [], []
    for scope, cellname in (('F', 'F'), ('L', 'L')):
        T = L[L['side'] != 0] if scope == 'F' else L[L['side'] == 1]
        for ex in EXITS:
            cell = f'{cellname}{ex}'
            col = f't{ex}'
            row = dict(tag=tag, cell=cell, trig_memberdays=len(T), unfillable=int(T[f'{col}_k0.5'].isna().sum()),
                       trig_rate_cycles=T['day'].nunique() / len(alld))
            for k in KS:
                c = cyc(T, f'{col}_k{k}')
                st = S.one(c)
                # benchmark 1: same window every day, same long/short mix
                ul, us = cyc(L, f'ul{ex}_k{k}'), cyc(L, f'us{ex}_k{k}')
                if scope == 'F':
                    fl = T.assign(isl=(T['side'] == 1).astype(float))[T[f'{col}_k{k}'].notna()].groupby('day')['isl'].mean()
                    b1m, b1b = S.mix(fl, ul, us)
                else:
                    b1m, b1b, _ = S.bm(ul)
                d1 = S.diff(c, b1m, b1b)
                # benchmark 2: fade every day without threshold (L cells: buy every day with r<0)
                FD = L[L['fside'] != 0] if scope == 'F' else L[L['fside'] == 1]
                b2m, b2b, _ = S.bm(cyc(FD, f'fd{ex}_k{k}'))
                d2 = S.diff(c, b2m, b2b)
                for a, b in st.items():
                    row[f'k{k}_{a}'] = b * 1e4 if a not in ('n', 'p1') else b
                for a, b in d1.items():
                    row[f'k{k}_d1_{a}'] = b * 1e4 if a != 'dp1' else b
                for a, b in d2.items():
                    row[f'k{k}_d2_{a}'] = b * 1e4 if a != 'dp1' else b
            c = cyc(T, f'{col}_k0.5').dropna()
            mid = c.index[0] + (c.index[-1] - c.index[0]) / 2
            row['half1'] = c[c.index <= mid].mean() * 1e4; row['half2'] = c[c.index > mid].mean() * 1e4
            row['n_h1'] = int((c.index <= mid).sum()); row['n_h2'] = int((c.index > mid).sum())
            row['ex_best5'] = c.sort_values().iloc[:-5].mean() * 1e4
            c0 = cyc(T, f'{col}_k0.0').dropna()
            for y, g in c.groupby(c.index.year):
                row[f'y{y}_k05'] = g.mean() * 1e4; row[f'n{y}'] = len(g)
            for y, g in c0.groupby(c0.index.year):
                row[f'y{y}_k0'] = g.mean() * 1e4
            pm = T.groupby('sym')[f'{col}_k0.5'].mean() * 1e4
            row['members_pos'] = int((pm > 0).sum())
            row['c1_k05'] = cyc(T, f'{col}_c1').mean() * 1e4; row['c1_k1'] = cyc(T, f'{col}_c1k1').mean() * 1e4
            st = S.one(cyc(T, f'{col}_c1')); row['c1_k05_lo95'] = st['lo95'] * 1e4; row['c1_k05_hi95'] = st['hi95'] * 1e4
            row['e_half_mean_bp'] = (T['e_half'] / T['e_mid']).mean() * 1e4; row['e_half_med_bp'] = (T['e_half'] / T['e_mid']).median() * 1e4
            row['x_half_mean_bp'] = (T[f'x{ex}_half'] / T[f'x{ex}_mid']).mean() * 1e4; row['x_half_med_bp'] = (T[f'x{ex}_half'] / T[f'x{ex}_mid']).median() * 1e4
            main_rows.append(row)
            for s, g in T.groupby('sym'):
                mem_rows.append(dict(tag=tag, cell=cell, sym=s, n=int(g[f'{col}_k0.5'].notna().sum()), k0=g[f'{col}_k0.0'].mean() * 1e4,
                                     k05=g[f'{col}_k0.5'].mean() * 1e4, k1=g[f'{col}_k1.0'].mean() * 1e4,
                                     e_half_mean=(g['e_half'] / g['e_mid']).mean() * 1e4, x_half_mean=(g[f'x{ex}_half'] / g[f'x{ex}_mid']).mean() * 1e4))
    if full:
        T = L[L['side'] != 0].copy()
        # decomposition: reversal already done between the 15:55 trade close and the 16:00 bar mid (not tradable) vs after
        T['pre'] = T['side'] * (T['e_mid'] / T['c55'] - 1)
        T['sig_abs'] = T[sg].abs()
        for ex in EXITS:
            T[f'post{ex}'] = T['side'] * (T[f'x{ex}_mid'] / T['e_mid'] - 1)
        for nm, g in (('all', T), ('L leg', T[T['side'] == 1]), ('S leg', T[T['side'] == -1])):
            rep.append(dict(item=f'decomp {nm}: |signal| / c55->16:00mid / 16:00mid->16:30mid / ->19:55mid (bp, member-day mean)', n=len(g),
                            a=g['sig_abs'].mean() * 1e4, b=g['pre'].mean() * 1e4, c=g['post30'].mean() * 1e4, d=g['post235'].mean() * 1e4))
        for ex in EXITS:
            for nm, sd in (('L leg', 1), ('S leg', -1)):
                g = L[L['side'] == sd]
                for k in (0.0, 0.5):
                    st = S.one(cyc(g, f't{ex}_k{k}'))
                    rep.append(dict(item=f'{nm} exit {ex} k{k} (mean / lo95 / hi95)', n=st['n'], a=st['mean'] * 1e4, b=st['lo95'] * 1e4, c=st['hi95'] * 1e4))
            for nm, colp in (('uncond long', 'ul'), ('uncond short', 'us'), ('fade every day', 'fd')):
                for k in (0.0, 0.5):
                    st = S.one(cyc(L if nm != 'fade every day' else L[L['fside'] != 0], f'{colp}{ex}_k{k}'))
                    rep.append(dict(item=f'{nm} exit {ex} k{k} (mean / lo95 / hi95)', n=st['n'], a=st['mean'] * 1e4, b=st['lo95'] * 1e4, c=st['hi95'] * 1e4))
        # SOXS long instead of SOXL short
        sx = legs[legs['sym'] == 'SOXS'].set_index('day')
        sd = L[(L['sym'] == 'SOXL') & (L['side'] == -1)].set_index('day')
        g = sx.reindex(sd.index)
        for ex in EXITS:
            for k in KS:
                a = rets(g, 1, ex, k)
                rep.append(dict(item=f'SOXS long on SOXL up-trigger exit {ex} k{k} (SOXS mean / SOXL short mean)', n=int(a.notna().sum()),
                                a=a.mean() * 1e4, b=sd[f't{ex}_k{k}'].mean() * 1e4))
    return pd.DataFrame(main_rows), pd.DataFrame(mem_rows), pd.DataFrame(rep)


def main():
    legs = build()
    pd.set_option('display.width', 250, 'display.max_columns', 100, 'display.max_colwidth', 120, 'display.float_format', lambda v: f'{v:.2f}')
    M, mem, rep = run(legs, 'r5', 90)
    M.to_csv(os.path.join(OUT, 'main.csv'), index=False); mem.to_csv(os.path.join(OUT, 'members.csv'), index=False)
    print(M.set_index('cell').drop(columns='tag').T.to_string())
    print(rep.to_string()); print(mem.to_string())
    fl = pd.read_csv(os.path.join(OUT, 'selfcheck.csv'))
    print('selfcheck flags', len(fl)); print(fl.to_string() if len(fl) else '')
    print('\n=== GATES (main spec) ===')
    for _, r in M.iterrows():
        g1 = r['k0.5_mean'] > 0 and r['k0.5_lo95'] > 0
        g2 = r['k0.5_d1_diff'] > 0; g2b = r['k0.5_d2_diff'] > 0; g3 = r['k1.0_mean'] > 0
        g4 = r['half1'] > 0 and r['half2'] > 0; g5 = r['members_pos'] >= 4
        print(r['cell'], 'G1', g1, 'G2', g2, 'G2b', g2b, 'G3', g3, 'G4', g4, 'G5', g5, '->', 'PASS' if all([g1, g2, g2b, g3, g4, g5]) else 'fail')
    # report variants
    keep = ['tag', 'cell', 'k0.0_n', 'trig_rate_cycles', 'k0.0_mean', 'k0.5_mean', 'k0.5_lo95', 'k0.5_hi95', 'k1.0_mean', 'k0.5_d1_diff', 'k0.5_d2_diff', 'c1_k05']
    R = [run(legs, 'r5', 80, tag='q80', full=False)[0], run(legs, 'r10', 90, tag='sig10', full=False)[0],
         run(legs, 'r5', 90, members=['TQQQ'], tag='TQQQ only', full=False)[0]]
    R = pd.concat(R)[keep]
    print('\n=== report variants ==='); print(R.to_string())
    pd.concat([rep.assign(kind='report'), R.assign(kind='variant')]).to_csv(os.path.join(OUT, 'report.csv'), index=False)


if __name__ == '__main__':
    main()
