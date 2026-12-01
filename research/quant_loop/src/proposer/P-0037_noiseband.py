"""P-0037 noise-band intraday trend (Zarattini-Aziz-Barbon 2024 basic rule) on TQQQ / SOXL (own TRADES as signal).
Spec: proposals/P-0037.md sections 1-7 (written before this script computed any return).
Train only: levetf_common.load_bars applies the wall; first line after each read filters again.
Run: research/spx_fly/.venv/bin/python src/proposer/P-0037_noiseband.py
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0037_tables')
os.makedirs(OUT, exist_ok=True)
N = 14
CHECKS = list(range(600, 931, 30))            # 10:00 ... 15:30 (minutes since midnight)
CLOSE_BAR = 960                               # 16:00 bar (first POST bar)
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
BA_COLS = list(range(570, 1000, 5))
SEED, NB, MEANBLOCK = 37, 10000, 4
lines = []


def P(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    lines.append(s)


def load(sym):
    tr = load_bars(sym, 'TRADES')
    tr = tr[tr.index < WALL]                                   # time wall (train only)
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL]                                   # time wall (train only)
    out = {}
    for name, d in (('tr', tr), ('ba', ba)):
        d = d.copy()
        d['date'] = d.index.tz_localize(None).normalize()
        d['m'] = d.index.hour * 60 + d.index.minute
        out[name] = d[(d['m'] >= 570) & (d['m'] < 1000)]
    tr, ba = out['tr'], out['ba']
    close = tr.pivot(index='date', columns='m', values='close')
    opn = tr.pivot(index='date', columns='m', values='open')
    mid = ba.pivot(index='date', columns='m', values='mid').reindex(columns=BA_COLS)
    half = ba.pivot(index='date', columns='m', values='half').reindex(columns=BA_COLS)
    bid = ba.pivot(index='date', columns='m', values='bid').reindex(columns=BA_COLS)
    return close, opn, mid, half, bid


def build_state(close, opn):
    days = close.index[close[570].notna() if 570 in close else slice(None)]
    close, opn = close.loc[days], opn.loc[days]
    is_half = days.isin(HALF_DAYS)
    last = pd.Series(np.where(is_half, close.get(775), close.get(955)), index=days)   # 12:55 / 15:55 bar close
    prev_close = last.shift(1)
    O = opn[570]
    full = days[~is_half]
    Pm = pd.DataFrame({t: close[t - 5] for t in CHECKS}).loc[full]
    move = (Pm.div(O.loc[full], axis=0) - 1).abs()
    sigma = move.shift(1).rolling(N, min_periods=N).mean()                           # previous 14 full days only
    hi = np.maximum(O, prev_close).loc[full]
    lo = np.minimum(O, prev_close).loc[full]
    UB = (1 + sigma).mul(hi, axis=0)
    LB = (1 - sigma).mul(lo, axis=0)
    st = pd.DataFrame(0.0, index=full, columns=CHECKS)
    st[Pm > UB] = 1.0
    st[Pm < LB] = -1.0
    st[Pm.isna() | UB.isna() | LB.isna()] = np.nan
    elig = sigma.notna().all(axis=1) & prev_close.loc[full].notna()
    return st[elig], sigma[elig], last, O


def tradable(d, sym, day, m):
    mid, half, bid = d[sym]['mid'], d[sym]['half'], d[sym]['bid']
    if day not in mid.index or m not in mid.columns:
        return False
    x, h, b = mid.at[day, m], half.at[day, m], bid.at[day, m]
    return bool(np.isfinite(x) and np.isfinite(h) and b > 0 and h / x <= 0.02 and h >= 0)


def simulate(d, state, exec_sym, mode, exec_dir=None, close_bar=CLOSE_BAR):
    """mode 'L': long when state +1; 'S': position when state -1; 'LS': both. Returns trades + counters."""
    trades, cnt = [], dict(entry_skip=0, exit_defer=0, exit_lost=0)

    def close_at(day, m, pos, a):
        mm = m
        while mm < 1000 and not tradable(d, exec_sym, day, mm):
            mm += 5
        if mm >= 1000:
            cnt['exit_lost'] += 1
            return
        if mm != m:
            cnt['exit_defer'] += 1
        trades.append((day, exec_sym, pos if exec_dir is None else exec_dir, a, mm, pos))

    for day, row in state.iterrows():
        pos, a = 0, None
        for m in CHECKS:
            s = row[m]
            if np.isnan(s):
                continue
            tgt = {'L': 1 if s == 1 else 0, 'S': -1 if s == -1 else 0, 'LS': int(s)}[mode]
            if tgt == pos:
                continue
            if pos != 0:
                close_at(day, m, pos, a)
                pos = 0
            if tgt != 0:
                if tradable(d, exec_sym, day, m):
                    pos, a = tgt, m
                else:
                    cnt['entry_skip'] += 1
        if pos != 0:
            close_at(day, close_bar, pos, a)
    t = pd.DataFrame(trades, columns=['date', 'sym', 'dir', 'a', 'b', 'sigdir'])
    return t, cnt


def window_ret(d, sym, direc, a, b, k, days):
    """return of doing (dir, a, b) on each day in `days` (NaN where untradable)."""
    mid, half, bid = d[sym]['mid'].reindex(days), d[sym]['half'].reindex(days), d[sym]['bid'].reindex(days)
    ok = (bid[a] > 0) & (bid[b] > 0) & (half[a] / mid[a] <= 0.02) & (half[b] / mid[b] <= 0.02)
    if direc == 1:
        pin, pout = mid[a] + k * half[a], mid[b] - k * half[b]
        r = pout / pin - 1
    else:
        pin, pout = mid[a] - k * half[a], mid[b] + k * half[b]
        r = 1 - pout / pin
    comm = (np.maximum(1.0, 0.005 * 10000 / pin) + np.maximum(1.0, 0.005 * 10000 / pout)) / 10000
    return (r - comm).where(ok)


def boot_counts(nw, rng):
    C = np.zeros((NB, nw), dtype=np.float32)
    for i in range(NB):
        idx = np.empty(nw, dtype=np.int64)
        idx[0] = rng.integers(nw)
        new = rng.random(nw) < 1.0 / MEANBLOCK
        jump = rng.integers(nw, size=nw)
        for j in range(1, nw):
            idx[j] = jump[j] if new[j] else (idx[j - 1] + 1) % nw
        C[i] = np.bincount(idx, minlength=nw)
    return C


def evaluate(d, trades, elig_days, k, counts, weeks_of, label, want_diff=True):
    """per-cycle basket returns, bootstrap; cond - uncond with u-bar recomputed inside the bootstrap."""
    if trades.empty:
        return None
    t = trades.copy()
    combos = t[['sym', 'dir', 'a', 'b']].drop_duplicates().reset_index(drop=True)
    combos['cid'] = combos.index
    t = t.merge(combos, on=['sym', 'dir', 'a', 'b'])
    U = np.full((len(elig_days), len(combos)), np.nan)
    for _, c in combos.iterrows():
        U[:, c.cid] = window_ret(d, c.sym, c.dir, c.a, c.b, k, elig_days).values
    dpos = pd.Series(np.arange(len(elig_days)), index=elig_days)
    t['r'] = U[dpos.loc[t['date']].values, t['cid'].values]
    t = t.dropna(subset=['r'])
    ubar = np.nanmean(U, axis=0)
    t['u'] = ubar[t['cid'].values]
    t['member'] = t['sigmember'] if 'sigmember' in t else t['sym']
    mem = t.groupby(['date', 'member'])[['r', 'u']].sum()
    nmem = mem.groupby('date').size()
    cyc = mem.groupby('date').mean()
    cyc['diff'] = cyc['r'] - cyc['u']
    wk = weeks_of.loc[elig_days]
    wlist = pd.Index(sorted(wk.unique()))
    wpos = pd.Series(np.arange(len(wlist)), index=wlist)
    nw = len(wlist)
    R = np.zeros(nw); Nn = np.zeros(nw)
    wi = wpos.loc[wk.loc[cyc.index].values].values
    np.add.at(R, wi, cyc['r'].values); np.add.at(Nn, wi, 1)
    den = counts @ Nn
    bm = (counts @ R) / np.where(den > 0, den, np.nan)
    res = dict(label=label, k=k, n=len(cyc), trig=len(cyc) / len(elig_days), mean=cyc['r'].mean() * 1e4,
               lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
               blo=np.nanpercentile(bm, 100 * 0.05 / 6) * 1e4, bhi=np.nanpercentile(bm, 100 * (1 - 0.05 / 6)) * 1e4,
               p=float(np.nanmean(bm <= 0)), sd=np.nanstd(bm) * 1e4, win=(cyc['r'] > 0).mean(),
               diff=cyc['diff'].mean() * 1e4, ubar=cyc['u'].mean() * 1e4)
    if want_diff:
        # weights per (week, combo): sum over trades of 1/nmem(cycle)
        t['w'] = 1.0 / nmem.loc[t['date']].values
        Wm = np.zeros((nw, len(combos)))
        np.add.at(Wm, (wpos.loc[wk.loc[t['date']].values].values, t['cid'].values), t['w'].values)
        ewi = wpos.loc[wk.values].values
        US = np.zeros((nw, len(combos))); UN = np.zeros((nw, len(combos)))
        np.add.at(US, ewi, np.nan_to_num(U)); np.add.at(UN, ewi, np.isfinite(U).astype(float))
        cs, cn, cw = counts @ US, counts @ UN, counts @ Wm
        ub = cs / np.where(cn > 0, cn, np.nan)
        bd = ((counts @ R) - np.nansum(cw * ub, axis=1)) / np.where(den > 0, den, np.nan)
        res.update(dlo=np.nanpercentile(bd, 2.5) * 1e4, dhi=np.nanpercentile(bd, 97.5) * 1e4, dp=float(np.nanmean(bd <= 0)))
    res['cyc'] = cyc
    res['trades'] = t
    return res


def fmt(r):
    s = (f"{r['label']:<26} k{r['k']:<3} n {r['n']:>3} trig {r['trig']*100:5.1f}%  mean {r['mean']:+7.1f} "
         f"[{r['lo']:+6.1f},{r['hi']:+6.1f}] bonf [{r['blo']:+6.1f},{r['bhi']:+6.1f}] p {r['p']:.3f} win {r['win']*100:4.1f}%  "
         f"ubar {r['ubar']:+6.1f} diff {r['diff']:+6.1f}")
    if 'dlo' in r:
        s += f" [{r['dlo']:+6.1f},{r['dhi']:+6.1f}] dp {r['dp']:.3f}"
    return s


def main():
    d, st, sg, last, O = {}, {}, {}, {}, {}
    for sym in ('TQQQ', 'SOXL', 'SOXS'):
        close, opn, mid, half, bid = load(sym)
        d[sym] = dict(mid=mid, half=half, bid=bid, close=close)
        if sym != 'SOXS':
            st[sym], sg[sym], last[sym], O[sym] = build_state(close, opn)
    elig = st['TQQQ'].index.intersection(st['SOXL'].index)
    for s in st:
        st[s], sg[s] = st[s].loc[elig], sg[s].loc[elig]
    P(f'eligible cycles {len(elig)}  {elig.min().date()} -> {elig.max().date()}')
    assert elig.max() < WALL.tz_localize(None)

    # ---- self checks
    for sym in d:
        c, m = d[sym]['close'], d[sym]['mid']
        common = [x for x in range(570, 960, 5) if x in c.columns]
        ratio = (c[common] / m[common]).median(axis=1)
        bad = ratio[(ratio - 1).abs() > 0.02]
        gap = (c[570] / c[955].shift(1) - 1) if 955 in c else pd.Series(dtype=float)
        big = gap[gap.abs() > 0.35]
        P(f'selfcheck {sym}: days {len(c)}  trade/mid ratio off>2%: {len(bad)}  overnight |r|>35%: {[(str(i.date()), round(v, 3)) for i, v in big.items()]}')
    for sym in st:
        s = st[sym]
        P(f'state share {sym}: +1 {np.mean(s.values == 1):.3f}  -1 {np.mean(s.values == -1):.3f}  0 {np.mean(s.values == 0):.3f}  nan {np.isnan(s.values).mean():.4f}; '
          f'days with any +1 {(s == 1).any(axis=1).mean():.3f}, any -1 {(s == -1).any(axis=1).mean():.3f}; sigma10:00 median {sg[sym][600].median()*1e4:.0f} bp, 15:30 {sg[sym][930].median()*1e4:.0f} bp')
    hs = pd.concat([(d[s]['half'] / d[s]['mid']).loc[elig, CHECKS + [955, 960]].stack().rename(s) for s in d], axis=1) * 1e4
    P('half-spread bp at check bars (median / mean / p90):', {s: (round(hs[s].median(), 2), round(hs[s].mean(), 2), round(hs[s].quantile(.9), 2)) for s in hs})
    P('half-spread bp at 16:00 bar (median / mean):', {s: (round((d[s]['half'] / d[s]['mid']).loc[elig, 960].median() * 1e4, 2), round((d[s]['half'] / d[s]['mid']).loc[elig, 960].mean() * 1e4, 2)) for s in d})

    weeks_of = pd.Series([f'{x.isocalendar()[0]}-{x.isocalendar()[1]:02d}' for x in elig], index=elig)
    rng = np.random.default_rng(SEED)
    counts = boot_counts(weeks_of.nunique(), rng)

    def cell_trades(cell, close_bar=CLOSE_BAR):
        parts, cnts = [], {}
        if cell in ('C1', 'C2', 'SHORT'):
            mode = {'C1': 'L', 'C2': 'LS', 'SHORT': 'S'}[cell]
            for sym in ('TQQQ', 'SOXL'):
                t, c = simulate(d, st[sym], sym, mode, close_bar=close_bar)
                t['sigmember'] = sym
                parts.append(t); cnts[sym] = c
        elif cell == 'C3':
            t, c = simulate(d, st['SOXL'], 'SOXL', 'L', close_bar=close_bar); t['sigmember'] = 'SOXL_long'; parts.append(t); cnts['SOXL'] = c
            t, c = simulate(d, st['SOXL'], 'SOXS', 'S', exec_dir=1, close_bar=close_bar); t['sigmember'] = 'SOXS_long'; parts.append(t); cnts['SOXS'] = c
        return pd.concat(parts, ignore_index=True), cnts

    def cell_eval(cell, trades, k, label=None, days=None, want_diff=True, single_member=False):
        t = trades.copy()
        if single_member:
            t['sigmember'] = 'one'
        return evaluate(d, t, elig, k, counts, weeks_of, label or cell, want_diff)

    mid_date = elig[len(elig) // 2]
    P(f'half split date: {mid_date.date()}')
    summary = []
    store = {}
    for cell in ('C1', 'C2', 'C3'):
        tr, cnts = cell_trades(cell)
        single = cell == 'C3'      # C3: one position stream (SOXL or SOXS), per-cycle = sum of the day's trades
        store[cell] = tr
        P(f'\n===== {cell} =====  trades {len(tr)}  counters {cnts}')
        res = {}
        for k in (0.0, 0.5, 1.0):
            res[k] = cell_eval(cell, tr, k, single_member=single)
            P(fmt(res[k]))
        r = res[0.5]
        cyc = r['cyc']
        tt = r['trades']
        P(f"  trades/trigger-day per member {len(tt) / tt.groupby(['date', 'sigmember']).ngroups:.2f}; hold minutes median {(tt['b'] - tt['a']).median():.0f} mean {(tt['b'] - tt['a']).mean():.0f}; "
          f"entry-time share: {tt['a'].value_counts(normalize=True).sort_index().round(3).to_dict()}")
        h1, h2 = cyc.loc[cyc.index < mid_date], cyc.loc[cyc.index >= mid_date]
        P(f"  halves k0.5: H1 {h1['r'].mean()*1e4:+.1f} (n {len(h1)}, diff {h1['diff'].mean()*1e4:+.1f})  H2 {h2['r'].mean()*1e4:+.1f} (n {len(h2)}, diff {h2['diff'].mean()*1e4:+.1f})")
        P('  by year k0.5: ' + '  '.join(f"{y} {g['r'].mean()*1e4:+.1f} (n {len(g)}, diff {g['diff'].mean()*1e4:+.1f})" for y, g in cyc.groupby(cyc.index.year)))
        P(f"  drop best 5 cycles k0.5: {cyc['r'].sort_values().iloc[:-5].mean()*1e4:+.1f}; worst day {cyc['r'].min()*1e4:+.0f}, best {cyc['r'].max()*1e4:+.0f}; sd {cyc['r'].std()*1e4:.0f}")
        mems = {}
        for mname, g in tt.groupby('sigmember'):
            md = g.groupby('date')[['r', 'u']].sum()
            mems[mname] = md['r'].mean() * 1e4
            k1m = res[1.0]['trades']; k1m = k1m[k1m['sigmember'] == mname].groupby('date')['r'].sum().mean() * 1e4
            P(f"  member {mname}: n {len(md)} k0.5 {md['r'].mean()*1e4:+.1f} diff {(md['r'] - md['u']).mean()*1e4:+.1f}  k1 {k1m:+.1f}")
        # sigma split (10:00 sigma of the signal symbol vs training median)
        ss = sg['SOXL' if cell == 'C3' else 'TQQQ'][600]
        hi = cyc.index.isin(ss.index[ss > ss.median()])
        P(f"  sigma10:00 high half k0.5 {cyc.loc[hi, 'r'].mean()*1e4:+.1f} (n {hi.sum()}, diff {cyc.loc[hi, 'diff'].mean()*1e4:+.1f}); low half {cyc.loc[~hi, 'r'].mean()*1e4:+.1f} (n {(~hi).sum()}, diff {cyc.loc[~hi, 'diff'].mean()*1e4:+.1f})")
        G1 = r['mean'] > 0 and r['lo'] > 0
        G2 = r['diff'] > 0
        G3 = res[1.0]['mean'] > 0
        G4 = h1['r'].mean() > 0 and h2['r'].mean() > 0
        G5 = all(v > 0 for v in mems.values())
        P(f'  GATES {cell}: G1 {G1}  G2 {G2}  G3 {G3}  G4 {G4}  G5 {G5}  => pass {all([G1, G2, G3, G4, G5])}  (mean/sd {r["mean"] / r["sd"]:.2f})')
        summary.append(dict(cell=cell, **{f'k{k}_{f}': res[k][f] for k in res for f in ('n', 'trig', 'mean', 'lo', 'hi', 'blo', 'bhi', 'p', 'diff', 'dlo', 'dhi', 'dp', 'win')},
                            H1=h1['r'].mean() * 1e4, H2=h2['r'].mean() * 1e4, G1=G1, G2=G2, G3=G3, G4=G4, G5=G5))
        cyc.to_csv(os.path.join(OUT, f'{cell}_cycles_k05.csv'))
        tt.drop(columns=['cid']).to_csv(os.path.join(OUT, f'{cell}_trades_k05.csv'), index=False)
        # report: first trade only; 15:55 exit
        first = tr.sort_values(['date', 'sigmember' if not single else 'date', 'a'])
        first = first.groupby(['date'] if single else ['date', 'sigmember'], as_index=False).head(1)
        P('  report first-trade-only: ' + fmt(cell_eval(cell, first, 0.5, f'{cell} first', single_member=single)))
        tr55, _ = cell_trades(cell, close_bar=955)
        P('  report 15:55 exit:      ' + fmt(cell_eval(cell, tr55, 0.5, f'{cell} x1555', single_member=single)))

    P('\n===== report: short leg only (TQQQ, SOXL short when below band) =====')
    trs, cnts = cell_trades('SHORT')
    for k in (0.0, 0.5, 1.0):
        P(fmt(cell_eval('SHORT', trs, k)))
    pd.DataFrame(summary).to_csv(os.path.join(OUT, 'summary.csv'), index=False)
    open(os.path.join(OUT, 'train_main.txt'), 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
