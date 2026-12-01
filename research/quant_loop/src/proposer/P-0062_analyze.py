"""P-0062 stage B (returns). Spec: proposals/P-0062.md sections 0-7 frozen before this ran.
Reads P-0062_tables/events.parquet (built by P-0062_build.py from QQQ TRADES, train only); the wall is re-applied
as the first step after reading. Fills in BID_ASK caliber only (TQQQ main; SOXL/TSLL/CONL/MSTU report-only).
Output: P-0062_tables/report.txt, main.csv
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from levetf_common import load_bars, WALL

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0062_tables')
BP = 1e4
KS = (0.0, 0.5, 1.0)
M5 = pd.Timedelta(minutes=5)

E = pd.read_parquet(os.path.join(OUT, 'events.parquet'))
E = E[E['ts'] + M5 < WALL].copy()                    # time wall: entry bar start < 2025-11-03 20:00 ET (train)

lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)


def ba(sym):
    d = load_bars(sym, 'BID_ASK')
    return d[d.index < WALL]                          # time wall (train)


BA = {s: ba(s) for s in ('TQQQ', 'SOXL', 'TSLL', 'CONL', 'MSTU')}


def sess_end_exit(ent):
    """exit bar start for 'to end of session': POST 19:55, ON 03:45, PRE 09:30 (RTH open bar)."""
    ent = pd.DatetimeIndex(ent)
    m = ent.hour * 60 + ent.minute
    day = ent.normalize()
    # (bug fix after the first run: asi8 is not in ns in this pandas build; rule unchanged)
    out = pd.Series(day + pd.Timedelta(hours=19, minutes=55), index=range(len(ent)))
    m = np.asarray(m)
    out[m < 9 * 60 + 30] = (day + pd.Timedelta(hours=9, minutes=30))[m < 9 * 60 + 30]
    out[m < 4 * 60] = (day + pd.Timedelta(hours=3, minutes=45))[m < 4 * 60]
    out[m >= 20 * 60] = (day + pd.Timedelta(days=1) + pd.Timedelta(hours=3, minutes=45))[m >= 20 * 60]
    return pd.DatetimeIndex(out)


def fills(sym, ent, ext, k, comm='main'):
    """long: buy at entry bar mid + k*half, sell at exit bar mid - k*half; NaN if not fillable."""
    b = BA[sym]
    e = b.reindex(pd.DatetimeIndex(ent)); x = b.reindex(pd.DatetimeIndex(ext))
    em, eh, xm, xh = e['mid'].values, e['half'].values, x['mid'].values, x['half'].values
    ok = (e['bid'].values > 0) & (x['bid'].values > 0) & (eh / em <= 0.02) & (xh / xm <= 0.02) & (eh >= 0) & (xh >= 0)
    pin, pout = em + k * eh, xm - k * xh
    c = (np.maximum(1, 0.005 * 10000 / pin) + np.maximum(1, 0.005 * 10000 / pout)) / 10000 if comm == 'main' else 2.0 / 10000
    if k == 0:
        c = 0.0
    return np.where(ok, pout / pin - 1 - c, np.nan)


def boot_idx(nw, B=10000, mean_block=4, seed=62):
    rng = np.random.default_rng(seed)
    idx = np.empty((B, nw), dtype=np.int64)
    idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 1.0 / mean_block
        idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    return idx


allc = pd.DatetimeIndex(sorted(BA['TQQQ']['cycle'].unique()))
iso = allc.isocalendar()
WK = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=allc)
ALLW = sorted(WK.unique()); IDX = boot_idx(len(ALLW))


def wk(s):
    v = s.dropna(); w = WK.reindex(v.index).values
    sm = v.groupby(w).sum().reindex(ALLW, fill_value=0.0).values
    ct = v.groupby(w).count().reindex(ALLW, fill_value=0).values
    return sm, ct


def bm(s):
    sm, ct = wk(s)
    return sm.sum() / max(ct.sum(), 1), sm[IDX].sum(1) / np.maximum(ct[IDX].sum(1), 1), int(ct.sum())


def one(s):
    m, b, n = bm(s)
    b = b[np.isfinite(b)]
    return dict(n=n, mean=m * BP, lo=np.percentile(b, 2.5) * BP, hi=np.percentile(b, 97.5) * BP, lo_b=np.percentile(b, 0.625) * BP, hi_b=np.percentile(b, 99.375) * BP, p1=float((b <= 0).mean()))


def dif(s1, s2):
    m1, b1, n1 = bm(s1); m2, b2, n2 = bm(s2)
    d = b1 - b2
    return dict(diff=(m1 - m2) * BP, lo=np.percentile(d, 2.5) * BP, hi=np.percentile(d, 97.5) * BP, lo_b=np.percentile(d, 0.625) * BP, hi_b=np.percentile(d, 99.375) * BP, p1=float((d <= 0).mean()))


def fmt(d, key='mean'):
    return f"{d[key]:+.1f} [{d['lo']:+.1f}, {d['hi']:+.1f}]"


# ---------- unconditional baseline: TQQQ long entered at every eligible ext bar, same clock slot ----------
b = BA['TQQQ']
mins = b.index.hour * 60 + b.index.minute
slot_ok = (b['sess'] != 'RTH').values & (((mins >= 20 * 60) | (mins <= 3 * 60 + 15)) | ((mins >= 4 * 60) & (mins <= 9 * 60)) | ((mins >= 16 * 60 + 30) & (mins <= 19 * 60 + 25)))
U = pd.DataFrame(index=b.index[slot_ok]); U['mins'] = mins[slot_ok]; U['cycle'] = b['cycle'].values[slot_ok]
EXITS = {'H30': lambda ent: pd.DatetimeIndex(ent) + pd.Timedelta(minutes=30), 'HEND': sess_end_exit}
for h, fx in EXITS.items():
    for k in KS:
        U[f'{h}_k{k}'] = fills('TQQQ', U.index, fx(U.index), k)
SLOT = U.groupby('mins').mean(numeric_only=True)


def evframe(g):
    g = g.sort_values('ts').copy()
    g['ent'] = g['ts'] + M5
    g['emin'] = g['ent'].dt.hour * 60 + g['ent'].dt.minute
    for h, fx in EXITS.items():
        ext = fx(g['ent'])
        for k in KS:
            g[f'{h}_k{k}'] = fills('TQQQ', g['ent'], ext, k)
            g[f'{h}_x{k}'] = g[f'{h}_k{k}'] - SLOT[f'{h}_k{k}'].reindex(g['emin']).values      # minus same-slot unconditional mean
        g[f'{h}_c1'] = fills('TQQQ', g['ent'], ext, 0.5, 'min'); g[f'{h}_c1k1'] = fills('TQQQ', g['ent'], ext, 1.0, 'min')
    return g.set_index('cycle')


def grid(name):
    if name == 'D1':
        g = E[E.grid.isin(['off1.0', 'off2.0', 'off3.0', 'off4.0'])].sort_values('ts'); g = g[~g['cycle'].duplicated()]
    else:
        g = E[E.grid == name]
    return evframe(g)


R5, PL, D1, ALL = grid('off0.0'), grid('off2.5'), grid('D1'), grid('ALL')
P('events: R5', len(R5), 'PL', len(PL), 'D1', len(D1), 'ALL', len(ALL), ' cycles', len(allc), 'weeks', len(ALLW))
P('unconditional TQQQ same-slot mean over all slots (bp): ', {f'{h}_k{k}': round(float(U[f"{h}_k{k}"].mean() * BP), 2) for h in EXITS for k in KS})
rows = []
P('\n================ MAIN CELLS (TQQQ long, pooled sessions) ================')
for h in EXITS:
    P(f'\n--- cell {h} ---')
    for nm, G in (('R5', R5), ('PL', PL), ('D1', D1), ('ALL', ALL)):
        s = {k: one(G[f'{h}_k{k}']) for k in KS}
        x = one(G[f'{h}_x0.5'])
        unf = int(G[f'{h}_k0.5'].isna().sum())
        v = G[f'{h}_k0.5'].dropna()
        P(f"{nm}: n {s[0.5]['n']} unfillable {unf} | k0 {fmt(s[0.0])} | k0.5 {fmt(s[0.5])} bonf[{s[0.5]['lo_b']:+.1f},{s[0.5]['hi_b']:+.1f}] p1 {s[0.5]['p1']:.3f} | k1 {fmt(s[1.0])} | "
          f"minus same-slot uncond {fmt(x)} | median {v.median() * BP:+.1f} win {float((v > 0).mean()):.2f} sd {v.std() * BP:.0f} | min-comm k0.5 {G[f'{h}_c1'].mean() * BP:+.1f} k1 {G[f'{h}_c1k1'].mean() * BP:+.1f}")
        rows.append(dict(cell=h, grid=nm, n=s[0.5]['n'], k0=s[0.0]['mean'], k05=s[0.5]['mean'], k05_lo=s[0.5]['lo'], k05_hi=s[0.5]['hi'], k1=s[1.0]['mean'], xs=x['mean'], xs_lo=x['lo'], xs_hi=x['hi']))
    for a, A, bn, B_ in (('R5', R5, 'PL', PL), ('D1', D1, 'PL', PL), ('R5', R5, 'D1', D1), ('R5', R5, 'ALL', ALL)):
        for k in KS:
            d = dif(A[f'{h}_k{k}'], B_[f'{h}_k{k}'])
            P(f"  {a} - {bn} k{k}: {fmt(d, 'diff')} bonf[{d['lo_b']:+.1f},{d['hi_b']:+.1f}] p1 {d['p1']:.3f}")
            if k == 0.5:
                rows.append(dict(cell=h, grid=f'{a}-{bn}', k05=d['diff'], k05_lo=d['lo'], k05_hi=d['hi']))
    # halves (calendar midpoint of the R5 event dates), drop best 5
    v = R5[f'{h}_k0.5'].dropna(); mid = v.index[len(v) // 2]
    pv = PL[f'{h}_k0.5'].dropna()
    P(f"  halves split at {mid.date()}: R5 net k0.5 {v[v.index < mid].mean() * BP:+.1f} / {v[v.index >= mid].mean() * BP:+.1f} | "
      f"R5-PL {(v[v.index < mid].mean() - pv[pv.index < mid].mean()) * BP:+.1f} / {(v[v.index >= mid].mean() - pv[pv.index >= mid].mean()) * BP:+.1f} "
      f"(PL n {int((pv.index < mid).sum())}/{int((pv.index >= mid).sum())})")
    v5 = v.sort_values().iloc[:-5]
    P(f"  drop best 5 R5 events: net k0.5 {v5.mean() * BP:+.1f} | R5(drop5) - PL(full) {(v5.mean() - pv.mean()) * BP:+.1f} | best 5: {[(str(i.date()), round(x * BP)) for i, x in v.sort_values().iloc[-5:].items()]}")
    P(f"  drop best 5 of both: R5-PL {(v5.mean() - pv.sort_values().iloc[:-5].mean()) * BP:+.1f}")
    P('  by year (k0.5 R5 | PL | diff):', {y: (round(v[v.index.year == y].mean() * BP, 1), round(pv[pv.index.year == y].mean() * BP, 1), round((v[v.index.year == y].mean() - pv[pv.index.year == y].mean()) * BP, 1), int((v.index.year == y).sum())) for y in sorted(set(v.index.year))})
    for s_ in ('POST', 'ON', 'PRE'):
        a_, b_ = R5[R5.esess == s_], PL[PL.esess == s_]
        d = dif(a_[f'{h}_k0.5'], b_[f'{h}_k0.5'])
        P(f"  session {s_}: R5 n {len(a_)} k0 {a_[f'{h}_k0.0'].mean() * BP:+.1f} k0.5 {a_[f'{h}_k0.5'].mean() * BP:+.1f} k1 {a_[f'{h}_k1.0'].mean() * BP:+.1f} | PL n {len(b_)} k0.5 {b_[f'{h}_k0.5'].mean() * BP:+.1f} | R5-PL {fmt(d, 'diff')}")
    a_, b_ = R5[R5.esess != 'ON'], PL[PL.esess != 'ON']
    d = dif(a_[f'{h}_k0.5'], b_[f'{h}_k0.5'])
    P(f"  POST+PRE pooled (added after freeze): R5 n {len(a_)} k0.5 {a_[f'{h}_k0.5'].mean() * BP:+.1f} | PL n {len(b_)} k0.5 {b_[f'{h}_k0.5'].mean() * BP:+.1f} | R5-PL {fmt(d, 'diff')}")
    # held vs broke (known at bar close)
    for nm, G in (('R5', R5), ('PL', PL)):
        held = G['low'] >= G['L'] - 0.10
        P(f"  {nm} held(low>=L-0.10) n {int(held.sum())} k0 {G.loc[held, f'{h}_k0.0'].mean() * BP:+.1f} k0.5 {G.loc[held, f'{h}_k0.5'].mean() * BP:+.1f} | broke n {int((~held).sum())} k0 {G.loc[~held, f'{h}_k0.0'].mean() * BP:+.1f} k0.5 {G.loc[~held, f'{h}_k0.5'].mean() * BP:+.1f}")
    t10 = R5[np.isclose(np.mod(R5['L'], 10), 0)]
    P(f"  R5 at multiples of 10: n {len(t10)} k0.5 {t10[f'{h}_k0.5'].mean() * BP:+.1f}; other 5s: n {len(R5) - len(t10)} k0.5 {R5.loc[~R5.index.isin(t10.index), f'{h}_k0.5'].mean() * BP:+.1f}")
    fam = {}
    for o in [round(0.5 * i, 1) for i in range(10)]:
        G = grid(f'off{o}'); fam[o] = (len(G), round(float(G[f'{h}_k0.0'].mean() * BP), 1), round(float(G[f'{h}_x0.5'].mean() * BP), 1))
    P('  offset family (n, k0 mean, k0.5 minus-uncond):', fam)
    P('  rank of offset 0 by k0 among 10 offsets (1 = best):', 1 + sum(1 for o in fam if fam[o][1] > fam[0.0][1]))
    for tag in ('raw', 'closetouch', 'q5_tol0.25', 'q5_tol0.05', 'q2_tol0.1', 'q10_tol0.1'):
        if tag in ('closetouch', 'raw'):
            a_, b_ = grid(f'off0.0_{tag}'), grid(f'off2.5_{tag}')
        else:
            a_, b_ = grid(f'sens_{tag}_off0.0'), grid(f'sens_{tag}_off2.5')
        d = dif(a_[f'{h}_k0.5'], b_[f'{h}_k0.5'])
        P(f"  sens {tag}: R5 n {len(a_)} k0.5 {a_[f'{h}_k0.5'].mean() * BP:+.1f} | PL n {len(b_)} k0.5 {b_[f'{h}_k0.5'].mean() * BP:+.1f} | R5-PL {fmt(d, 'diff')}")
pd.DataFrame(rows).to_csv(os.path.join(OUT, 'main.csv'), index=False)

# ================= second sentence: high-beta carriers (report only) =================
P('\n================ Q2: high-beta carriers (report only; all in BID_ASK mid caliber, QQQ proxy = TQQQ mid return / 3) ================')
REG = {'SOXL': [(None, None)], 'TSLL': [(None, '2024-04-02'), ('2024-04-02', None)], 'CONL': [(None, '2024-02-01'), ('2024-02-01', None)], 'MSTU': [('2024-09-18', None)], 'TQQQ': [(None, None)]}


def midret(sym, ent, ext):
    return fills(sym, ent, ext, 0.0)


# normal beta: non-overlapping 30-min ext windows (entry minute % 30 == 0), all eligible slots
N0 = U.index[(U['mins'] % 30 == 0)]
NX = N0 + pd.Timedelta(minutes=30)
nq = pd.Series(midret('TQQQ', N0, NX) / 3, index=N0)


def beta_tab(sym):
    rc = pd.Series(midret(sym, N0, NX), index=N0)
    out = []
    for a, z in REG[sym]:
        m = rc.notna() & nq.notna()
        if a: m &= (N0 >= pd.Timestamp(a, tz='America/New_York'))
        if z: m &= (N0 < pd.Timestamp(z, tz='America/New_York'))
        x, y = nq[m].values, rc[m].values
        bta = np.cov(x, y)[0, 1] / np.var(x, ddof=1)
        out.append((a, z, bta, int(m.sum())))
    return out


def beta_for(sym, ts, tab):
    ts = pd.DatetimeIndex(ts); o = np.full(len(ts), np.nan)
    for a, z, bta, _ in tab:
        m = np.ones(len(ts), bool)
        if a: m &= ts >= pd.Timestamp(a, tz='America/New_York')
        if z: m &= ts < pd.Timestamp(z, tz='America/New_York')
        o[m] = bta
    return o


def bslope(x, y, cyc):
    """event OLS slope with weekly-block CI (resample weeks of event cycles)."""
    d = pd.DataFrame({'x': x, 'y': y}, index=cyc).dropna()
    w = WK.reindex(d.index).values
    d['xx'] = (d.x - d.x.mean()) ** 2; d['xy'] = (d.x - d.x.mean()) * (d.y - d.y.mean())
    sxx = d.groupby(w)['xx'].sum().reindex(ALLW, fill_value=0.0).values; sxy = d.groupby(w)['xy'].sum().reindex(ALLW, fill_value=0.0).values
    bb = sxy[IDX].sum(1) / np.maximum(sxx[IDX].sum(1), 1e-18)
    return sxy.sum() / sxx.sum(), np.percentile(bb, 2.5), np.percentile(bb, 97.5)


Q = load_bars('QQQ', 'TRADES'); Q = Q[Q.index < WALL]      # time wall (train); QQQ TRADES close used ONLY as the point-in-time rebound signal
for evname, G in (('ALL sharp drops', ALL), ('R5 round-level', R5)):
    P(f'\n--- event set: {evname} (n {len(G)}) ---')
    ent = G['ent']; ext = ent + pd.Timedelta(minutes=30)
    rq = pd.Series(midret('TQQQ', ent, ext) / 3, index=G.index)
    P(f"QQQ proxy same window (30 min) mean {rq.mean() * BP:+.1f} bp, share > 0 {float((rq > 0).mean()):.2f}")
    P('(i) amplitude vs normal beta')
    for sym in ('SOXL', 'TSLL', 'CONL', 'MSTU'):
        tab = beta_tab(sym)
        rc = pd.Series(midret(sym, ent, ext), index=G.index)
        bn = beta_for(sym, ent, tab)
        res = rc - bn * rq
        m = rc.notna() & rq.notna() & np.isfinite(bn)
        sl = bslope(rq[m].values, rc[m].values, G.index[m])
        up = m & (rq > 0)
        r_all, r_up = one(res[m]), one(res[up])
        P(f"  {sym}: normal beta {[(a, z, round(b_, 2), n_) for a, z, b_, n_ in tab]} | events n {int(m.sum())} carrier mean {rc[m].mean() * BP:+.1f} QQQ {rq[m].mean() * BP:+.1f} | "
          f"event slope {sl[0]:.2f} [{sl[1]:.2f}, {sl[2]:.2f}] vs normal {np.nanmean(bn[m]):.2f} | residual (carrier - beta*QQQ) {fmt(r_all)} | "
          f"QQQ>0 subset n {int(up.sum())}: carrier {rc[up].mean() * BP:+.1f} QQQ {rq[up].mean() * BP:+.1f} ratio-of-means {rc[up].mean() / rq[up].mean():.2f} residual {fmt(r_up)}")
    P('(ii) tradable lag: signal = QQQ TRADES close(t+2)/close(t) - 1 > 0 (known at end of bar t+2); carrier bought in bar t+3, sold 30 min (and 10 min) later')
    c0 = Q['close'].reindex(pd.DatetimeIndex(G['ts'])).values; c2 = Q['close'].reindex(pd.DatetimeIndex(G['ts']) + pd.Timedelta(minutes=10)).values
    sig = pd.Series(c2 / c0 - 1, index=G.index)
    e3 = G['ts'] + pd.Timedelta(minutes=15)
    P(f"  signal available n {int(sig.notna().sum())}; rebound (>0) n {int((sig > 0).sum())} mean {sig[sig > 0].mean() * BP:+.1f} bp; not rebound n {int((sig <= 0).sum())} mean {sig[sig <= 0].mean() * BP:+.1f} bp")
    for hold in (30, 10):
        x3 = e3 + pd.Timedelta(minutes=hold)
        rq3 = pd.Series(midret('TQQQ', e3, x3) / 3, index=G.index)
        for sym in ('TQQQ', 'SOXL', 'TSLL', 'CONL', 'MSTU'):
            tab = beta_tab(sym) if sym != 'TQQQ' else [(None, None, 3.0, 0)]
            bn = beta_for(sym, e3, tab)
            r = {k: pd.Series(fills(sym, e3, x3, k), index=G.index) for k in KS}
            res = r[0.0] - bn * rq3
            up, dn = sig > 0, sig <= 0
            su = {k: one(r[k][up]) for k in KS}
            d05 = dif(r[0.5][up], r[0.5][dn]); dres = dif(res[up], res[dn]) if sym != 'TQQQ' else None
            P(f"  hold {hold} {sym}: rebound n {su[0.5]['n']} k0 {fmt(su[0.0])} k0.5 {fmt(su[0.5])} k1 {fmt(su[1.0])} | not-rebound k0 {r[0.0][dn].mean() * BP:+.1f} k0.5 {r[0.5][dn].mean() * BP:+.1f} (n {int(r[0.5][dn].notna().sum())}) | "
              f"rebound - not k0.5 {fmt(d05, 'diff')}" + (f" | residual vs beta*QQQ: rebound {fmt(one(res[up]))} ; rebound - not {fmt(dres, 'diff')}" if sym != 'TQQQ' else ''))

# AXTI stock (TRADES only, not tradable): description
try:
    A = load_bars('AXTI', 'TRADES'); A = A[A.index < WALL]      # time wall (train)
    P('\n--- AXTI stock (TRADES, descriptive, not tradable) ---')
    for evname, G in (('ALL', ALL), ('R5', R5)):
        ent = pd.DatetimeIndex(G['ent']); ext = ent + pd.Timedelta(minutes=30)
        a0 = A['wap'].where(A['volume'] > 0).reindex(ent).values; a1 = A['wap'].where(A['volume'] > 0).reindex(ext).values
        ra = pd.Series(a1 / a0 - 1, index=G.index)
        rq = pd.Series(midret('TQQQ', ent, ext) / 3, index=G.index)
        m = ra.notna() & rq.notna()
        if m.sum() >= 10:
            sl = bslope(rq[m].values, ra[m].values, G.index[m])
            P(f"  {evname}: events with AXTI trades in both entry and exit bars {int(m.sum())}/{len(G)} | AXTI wap-to-wap mean {ra[m].mean() * BP:+.1f} sd {ra[m].std() * BP:.0f} | QQQ proxy {rq[m].mean() * BP:+.1f} | slope {sl[0]:.2f} [{sl[1]:.2f}, {sl[2]:.2f}] | QQQ>0 subset n {int((m & (rq > 0)).sum())} AXTI {ra[m & (rq > 0)].mean() * BP:+.1f} QQQ {rq[m & (rq > 0)].mean() * BP:+.1f}")
        else:
            P(f"  {evname}: only {int(m.sum())}/{len(G)} events have AXTI trades in both bars - no description possible")
except FileNotFoundError as ex:
    P('AXTI:', ex)
open(os.path.join(OUT, 'report.txt'), 'w').write('\n'.join(lines) + '\n')
