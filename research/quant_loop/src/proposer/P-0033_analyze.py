"""P-0033: Chan-style threshold late-day follow on leveraged ETFs (spec: proposals/P-0033.md, sections 1-7 frozen).
Reads ONLY through levetf_common.load_bars (train only); the wall is repeated explicitly as the first step after reading.
Output: P-0033_tables/{legs.parquet, selfcheck.csv, main.csv, report.csv, members.csv}
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0033_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
SINGLE = ['TSLL', 'NVDL', 'CONL']
LSHUM = {'TQQQ': 3, 'SOXL': 3, 'TSLL': 2, 'NVDL': 2, 'BITX': 2, 'CONL': 2}
HALF = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03']}
Q, WIN, MINP = 0.80, 60, 40
KS = (0.0, 0.5, 1.0)
EXITS = {'1': (15, 55), '2': (16, 0)}


def load(sym, what):
    d = load_bars(sym, what)
    d = d[d.index < WALL]          # TIME WALL (train only): first step after reading
    return d


def at(d, days, h, m, col):
    """value of column `col` on the bar starting at h:m ET for each day (NaN if missing)"""
    idx = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d') + f' {h:02d}:{m:02d}', tz=NY) for x in days])
    return pd.Series(d[col].reindex(idx).values, index=days)


def build():
    tq = load('TQQQ', 'TRADES')
    o = tq[(tq.index.hour == 9) & (tq.index.minute == 30)]
    days = pd.DatetimeIndex(sorted(set(o.index.tz_localize(None).normalize())))
    rows, flags = [], []
    for sym in MEMBERS + ['SOXS']:
        tr, ba = load(sym, 'TRADES'), load(sym, 'BID_ASK')
        c1540 = at(tr, days, 15, 40, 'close')
        last_full, last_half = at(tr, days, 15, 55, 'close'), at(tr, days, 12, 55, 'close')
        mlast_full, mlast_half = at(ba, days, 15, 55, 'mid'), at(ba, days, 12, 55, 'mid')
        ishalf = pd.Series([d in HALF for d in days], index=days)
        rc = last_full.where(~ishalf, last_half); rcm = mlast_full.where(~ishalf, mlast_half)
        pc, pcm = rc.shift(1), rcm.shift(1)          # previous trading day's last RTH bar
        r = c1540 / pc - 1
        rm = at(ba, days, 15, 40, 'mid') / pcm - 1
        df = pd.DataFrame({'sym': sym, 'day': days, 'r': r.values, 'r_mid': rm.values, 'half_day': ishalf.values})
        for tag, (h, m) in {'e': (15, 45), 'x1': (15, 55), 'x2': (16, 0)}.items():
            for col in ('mid', 'half', 'bid'):
                df[f'{tag}_{col}'] = at(ba, days, h, m, col).values
        bad = (df['r'] - df['r_mid']).abs() > 0.02
        bad |= df['r'].abs() > 0.60
        for _, x in df[bad].iterrows():
            flags.append(dict(sym=sym, day=x['day'], r=x['r'], r_mid=x['r_mid']))
        df['elig'] = (~df['half_day']) & df['r'].notna() & (~bad)
        e = df[df['elig']].copy()
        e['thr'] = e['r'].abs().shift(1).rolling(WIN, min_periods=MINP).quantile(Q)
        df['thr'] = e['thr'].reindex(df.index)
        rows.append(df)
    legs = pd.concat(rows, ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    pd.DataFrame(flags).to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    return legs


def rets(g, side, ex, k):
    """side +1 long, -1 short; NaN where not fillable"""
    em, eh, xm, xh = g['e_mid'], g['e_half'], g[f'x{ex}_mid'], g[f'x{ex}_half']
    ok = (g['e_bid'] > 0) & (g[f'x{ex}_bid'] > 0) & (eh / em <= 0.02) & (xh / xm <= 0.02) & (eh >= 0) & (xh >= 0)
    if side > 0:
        pin, pout = em + k * eh, xm - k * xh
        ret = pout / pin - 1
    else:
        pin, pout = em - k * eh, xm + k * xh
        ret = (pin - pout) / pin
    comm = (np.maximum(1, 0.005 * 10000 / pin) + np.maximum(1, 0.005 * 10000 / pout)) / 10000
    if k == 0:
        comm = 0 * comm          # k 0 = gross, no commission
    return (ret - comm).where(ok)


def boot_idx(nw, B=10000, mean_block=4, seed=33):
    rng = np.random.default_rng(seed)
    idx = np.empty((B, nw), dtype=np.int64)
    idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 1.0 / mean_block
        idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    return idx


def wk(s, weeks, allw):
    """per-week sum and count of a per-cycle series (NaN = no trade)"""
    v = s.dropna()
    w = weeks.reindex(v.index)
    sm = v.groupby(w.values).sum().reindex(allw, fill_value=0.0).values
    ct = v.groupby(w.values).count().reindex(allw, fill_value=0).values
    return sm, ct


def stat(s, weeks, allw, idx, base=None):
    sm, ct = wk(s, weeks, allw)
    bm = sm[idx].sum(1) / np.maximum(ct[idx].sum(1), 1)
    out = dict(n=int(ct.sum()), mean=sm.sum() / max(ct.sum(), 1),
               lo95=np.percentile(bm, 2.5), hi95=np.percentile(bm, 97.5),
               lo9875=np.percentile(bm, 0.625), hi9875=np.percentile(bm, 99.375), p1=float((bm <= 0).mean()))
    if base is not None:
        s2, c2 = wk(base, weeks, allw)
        b2 = s2[idx].sum(1) / np.maximum(c2[idx].sum(1), 1)
        d = bm - b2
        out.update(unc=s2.sum() / max(c2.sum(), 1), diff=out['mean'] - s2.sum() / max(c2.sum(), 1),
                   dlo=np.percentile(d, 2.5), dhi=np.percentile(d, 97.5), dp1=float((d <= 0).mean()))
    return out


def cyc(df, col):
    return df.groupby('day')[col].mean()


def main():
    legs = build()
    L = legs[legs['sym'].isin(MEMBERS) & legs['elig'] & legs['thr'].notna()].copy()
    alld = pd.DatetimeIndex(sorted(L['day'].unique()))
    iso = alld.isocalendar()
    weeks = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=alld)
    allw = sorted(weeks.unique())
    idx = boot_idx(len(allw))
    L['U'] = L['r'] >= L['thr']; L['D'] = L['r'] <= -L['thr']
    L['u_small'] = (L['r'] > 0) & ~L['U']; L['d_small'] = (L['r'] < 0) & ~L['D']
    L['U_shum'] = L['r'] >= L['sym'].map(LSHUM) * 0.02; L['D_shum'] = L['r'] <= -L['sym'].map(LSHUM) * 0.02
    print('cycles', len(alld), alld.min().date(), alld.max().date(), 'weeks', len(allw), 'member-days', len(L))
    print('member-day trigger rate U %.3f D %.3f ; shum U %.3f D %.3f' % (L['U'].mean(), L['D'].mean(), L['U_shum'].mean(), L['D_shum'].mean()))
    print('thr median by sym', L.groupby('sym')['thr'].median().round(4).to_dict())
    for dname, side in (('U', 1), ('D', -1)):
        for ex in EXITS:
            for k in KS:
                L[f'{dname}{ex}_k{k}'] = rets(L, side, ex, k)
    main_rows, rep_rows, mem_rows = [], [], []
    for dname in ('U', 'D'):
        for ex in EXITS:
            cell = f'{dname}{ex}'
            T = L[L[dname]]
            row = dict(cell=cell, trig_memberdays=int(T[dname].sum()),
                       unfillable=int(T[f'{cell}_k0.5'].isna().sum()),
                       trig_rate_cycles=T['day'].nunique() / len(alld))
            for k in KS:
                c = cyc(T, f'{cell}_k{k}'); u = cyc(L, f'{cell}_k{k}')
                st = stat(c, weeks, allw, idx, base=u)
                for a, b in st.items():
                    row[f'k{k}_{a}'] = b * 1e4 if a not in ('n', 'p1', 'dp1') else b
            c = cyc(T, f'{cell}_k0.5').dropna()
            mid = c.index[0] + (c.index[-1] - c.index[0]) / 2
            row['half1'] = c[c.index <= mid].mean() * 1e4; row['half2'] = c[c.index > mid].mean() * 1e4
            row['n_h1'] = int((c.index <= mid).sum()); row['n_h2'] = int((c.index > mid).sum())
            row['ex_best5'] = c.sort_values().iloc[:-5].mean() * 1e4
            for y, g in c.groupby(c.index.year):
                row[f'y{y}'] = g.mean() * 1e4; row[f'n{y}'] = len(g)
            pm = T.groupby('sym')[f'{cell}_k0.5'].mean() * 1e4
            row['members_pos'] = int((pm > 0).sum())
            row['e_half_mean_bp'] = (T['e_half'] / T['e_mid']).mean() * 1e4
            row['e_half_med_bp'] = (T['e_half'] / T['e_mid']).median() * 1e4
            row['x_half_mean_bp'] = (T[f'x{ex}_half'] / T[f'x{ex}_mid']).mean() * 1e4
            row['x_half_med_bp'] = (T[f'x{ex}_half'] / T[f'x{ex}_mid']).median() * 1e4
            main_rows.append(row)
            for s, g in T.groupby('sym'):
                mem_rows.append(dict(cell=cell, sym=s, n=int(g[f'{cell}_k0.5'].notna().sum()),
                                     k0=g[f'{cell}_k0.0'].mean() * 1e4, k05=g[f'{cell}_k0.5'].mean() * 1e4, k1=g[f'{cell}_k1.0'].mean() * 1e4))
            # report items
            small = L[L['u_small' if dname == 'U' else 'd_small']]
            for k in (0.0, 0.5):
                cs = cyc(small, f'{cell}_k{k}'); ct = cyc(T, f'{cell}_k{k}')
                st = stat(ct, weeks, allw, idx, base=cs)
                rep_rows.append(dict(item=f'dose {cell} k{k}: trig - same-sign below thr', n=st['n'], mean=st['mean'] * 1e4,
                                     other=st['unc'] * 1e4, diff=st['diff'] * 1e4, dlo=st['dlo'] * 1e4, dhi=st['dhi'] * 1e4))
            for nm, grp in (('single', SINGLE), ('index/crypto', [m for m in MEMBERS if m not in SINGLE])):
                for k in (0.0, 0.5):
                    st = stat(cyc(T[T['sym'].isin(grp)], f'{cell}_k{k}'), weeks, allw, idx)
                    rep_rows.append(dict(item=f'{nm} {cell} k{k}', n=st['n'], mean=st['mean'] * 1e4, dlo=st['lo95'] * 1e4, dhi=st['hi95'] * 1e4))
            S = L[L[f'{dname}_shum']]
            for k in KS:
                st = stat(cyc(S, f'{cell}_k{k}'), weeks, allw, idx, base=cyc(L, f'{cell}_k{k}'))
                rep_rows.append(dict(item=f'shum Lx2% {cell} k{k}', n=st['n'], mean=st['mean'] * 1e4, dlo=st['lo95'] * 1e4, dhi=st['hi95'] * 1e4,
                                     other=st['unc'] * 1e4, diff=st['diff'] * 1e4))
    # SOXS long instead of SOXL short
    sx = legs[legs['sym'] == 'SOXS'].set_index('day')
    sd = L[(L['sym'] == 'SOXL') & L['D']].set_index('day')
    g = sx.reindex(sd.index)
    for ex in EXITS:
        for k in KS:
            a = rets(g, 1, ex, k); b = sd[f'D{ex}_k{k}']
            rep_rows.append(dict(item=f'SOXS long on SOXL down-trigger, exit {ex}, k{k}', n=int(a.notna().sum()), mean=a.mean() * 1e4, other=b.mean() * 1e4))
    M = pd.DataFrame(main_rows); M.to_csv(os.path.join(OUT, 'main.csv'), index=False)
    R = pd.DataFrame(rep_rows); R.to_csv(os.path.join(OUT, 'report.csv'), index=False)
    pd.DataFrame(mem_rows).to_csv(os.path.join(OUT, 'members.csv'), index=False)
    pd.set_option('display.width', 250, 'display.max_columns', 100, 'display.float_format', lambda v: f'{v:.2f}')
    print(M.set_index('cell').T.to_string())
    print(R.to_string())
    print(pd.DataFrame(mem_rows).to_string())
    fl = pd.read_csv(os.path.join(OUT, 'selfcheck.csv')) if os.path.getsize(os.path.join(OUT, 'selfcheck.csv')) > 2 else pd.DataFrame()
    print('selfcheck flags', len(fl)); print(fl.to_string() if len(fl) else '')
    # gates
    for _, r in M.iterrows():
        g1 = r['k0.5_mean'] > 0 and r['k0.5_lo95'] > 0
        g2 = r['k0.5_diff'] > 0; g3 = r['k1.0_mean'] > 0
        g4 = r['half1'] > 0 and r['half2'] > 0; g5 = r['members_pos'] >= 4
        print(r['cell'], 'G1', g1, 'G2', g2, 'G3', g3, 'G4', g4, 'G5', g5, '->', 'PASS' if all([g1, g2, g3, g4, g5]) else 'fail')


if __name__ == '__main__':
    main()
