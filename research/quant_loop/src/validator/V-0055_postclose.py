"""V-0055: independent re-implementation of P-0055 cell CL (TQQQ + SOXL; prior close -> 15:55 return >= own rolling
80th pct of |r| over the prior 60 eligible cycles -> buy the 16:05 bar (BID_ASK), sell the 19:55 bar; equal weight).
Written from PROTOCOL.md (L-etf), levetf_validator_brief.md and proposals/P-0055.md sections 2-4 only.
Does NOT import levetf_common or any proposer code.

usage:  python V-0055_postclose.py train
        python V-0055_postclose.py test I_AM_RUNNING_THE_TEST_ONCE

Test mode: TRADES (signal only) is read through END so the rolling threshold on the first test days uses the
end of the training signal history (allowed: signal history, not returns). BID_ASK (returns) is read only >= WALL.
"""
import os, sys, glob, json
import numpy as np
import pandas as pd

ROOT = os.path.expanduser('~/Data/tws_etf')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
END = pd.Timestamp('2026-11-07 00:00', tz=NY)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'V-0055_tables')
os.makedirs(OUT, exist_ok=True)
CARR = ['TQQQ', 'SOXL']
KS = (0.0, 0.5, 1.0)
NB, MEANBLK, SEED = 10000, 4.0, 20261110
NPERM = 1000
# NYSE 13:00 early closes (official calendar). 2026-07-03 is a full holiday; 2026-11-27 is after END.
HALF_DAYS = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24',
                                       '2025-07-03', '2025-11-28', '2025-12-24']}
WIN, MINP = 60, 40


def load(sym, what, mode):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(NY)
    # TIME WALL, first step after reading
    if mode == 'train':
        d = d[d['ts'] < WALL]
    elif what == 'TRADES':                       # test: signal history may cross the wall (signal, not returns)
        d = d[d['ts'] < END]
    else:                                        # test returns: only bars >= WALL
        d = d[(d['ts'] >= WALL) & (d['ts'] < END)]
    d = d.drop_duplicates('ts').sort_values('ts').set_index('ts')
    mins = d.index.hour * 60 + d.index.minute
    d = d[(mins >= 240) & (mins < 1200)]         # SMART only 04:00-20:00
    return d


def at(d, days, hh, mm, col):
    idx = pd.DatetimeIndex([x + pd.Timedelta(hours=hh, minutes=mm) for x in days]).tz_localize(NY)
    return pd.Series(d[col].reindex(idx).values, index=days)


def build(mode, syms=CARR, underl=('QQQ', 'SOXX')):
    tq = load('TQQQ', 'TRADES', mode)
    rth = tq[(tq.index.hour * 60 + tq.index.minute >= 570) & (tq.index.hour * 60 + tq.index.minute < 960)]
    days = pd.DatetimeIndex(sorted(set(rth.index.tz_localize(None).normalize())))
    half = pd.Series([d in HALF_DAYS for d in days], index=days)
    legs = []
    for s in syms:
        tr = load(s, 'TRADES', mode)
        ba = load(s, 'BID_ASK', mode)
        c55 = at(tr, days, 15, 55, 'close'); c1255 = at(tr, days, 12, 55, 'close'); o930 = at(tr, days, 9, 30, 'open')
        c50 = at(tr, days, 15, 50, 'close')
        last = pd.Series(np.where(half.values, c1255.values, c55.values), index=days)
        prev = last.shift(1)
        df = pd.DataFrame(index=days)
        df['sym'] = s; df['half'] = half; df['c55'] = c55
        df['r'] = c55 / prev - 1; df['ro'] = c55 / o930 - 1; df['r5'] = c55 / c50 - 1
        for nm, (hh, mm) in {'e00': (16, 0), 'e05': (16, 5), 'e15': (16, 15), 'x': (19, 55)}.items():
            df[f'{nm}_bid'] = at(ba, days, hh, mm, 'open'); df[f'{nm}_ask'] = at(ba, days, hh, mm, 'close')
        for sg in ('r', 'ro'):
            bad = df[sg].abs() > 0.40
            df[f'bad_{sg}'] = bad
            for incl in (False, True):
                el = (~df['half']) & df[sg].notna() & (incl | ~bad)
                a = df.loc[el, sg].abs().values
                for q in (80, 90):
                    thr = np.full(len(a), np.nan)
                    for i in range(len(a)):
                        h = a[max(0, i - WIN):i]          # strictly prior eligible cycles
                        if len(h) >= MINP:
                            thr[i] = np.percentile(h, q)
                    col = f'thr_{sg}_{q}' + ('_incl' if incl else '')
                    df[col] = np.nan
                    df.loc[el, col] = thr
        legs.append(df.reset_index(names='day'))
    L = pd.concat(legs, ignore_index=True)
    U = {}
    for u in underl:
        tr = load(u, 'TRADES', mode)
        U[u] = pd.DataFrame({'u05': at(tr, days, 16, 5, 'close'), 'u55': at(tr, days, 19, 55, 'close')})
    return L, U


def ret(g, k, e='e05', side=1, comm='main'):
    bid_e, ask_e, bid_x, ask_x = g[f'{e}_bid'], g[f'{e}_ask'], g['x_bid'], g['x_ask']
    me, he = (bid_e + ask_e) / 2, (ask_e - bid_e) / 2
    mx, hx = (bid_x + ask_x) / 2, (ask_x - bid_x) / 2
    ok = (bid_e > 0) & (bid_x > 0) & (he >= 0) & (hx >= 0) & (he / me <= 0.02) & (hx / mx <= 0.02)
    if side == 1:
        pin, pout = me + k * he, mx - k * hx
        r = pout / pin - 1
    else:
        pin, pout = me - k * he, mx + k * hx
        r = 1 - pout / pin
    if k == 0:
        c = 0.0
    elif comm == 'main':
        c = (np.maximum(1.0, 50.0 / pin) + np.maximum(1.0, 50.0 / pout)) / 1e4
    else:
        c = 2.0 / 1e4
    return (r - c).where(ok)


class Boot:
    def __init__(self, cycles):
        iso = cycles.isocalendar()
        self.wk = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=cycles)
        self.weeks = np.array(sorted(self.wk.unique()))
        nw = len(self.weeks)
        rng = np.random.default_rng(SEED)
        idx = np.empty((NB, nw), dtype=np.int64)
        idx[:, 0] = rng.integers(0, nw, NB)
        for j in range(1, nw):
            jump = rng.random(NB) < 1.0 / MEANBLK
            idx[:, j] = np.where(jump, rng.integers(0, nw, NB), (idx[:, j - 1] + 1) % nw)
        self.idx = idx

    def agg(self, s):
        s = s.dropna()
        w = self.wk.reindex(s.index).values
        sm = pd.Series(s.values).groupby(w).sum().reindex(self.weeks, fill_value=0).values
        ct = pd.Series(s.values).groupby(w).count().reindex(self.weeks, fill_value=0).values
        return sm, ct

    def dist(self, s):
        sm, ct = self.agg(s)
        return sm.sum() / max(ct.sum(), 1), sm[self.idx].sum(1) / np.maximum(ct[self.idx].sum(1), 1)

    def summ(self, s):
        m, b = self.dist(s)
        return dict(n=int(s.notna().sum()), mean=m * 1e4, lo95=np.percentile(b, 2.5) * 1e4, hi95=np.percentile(b, 97.5) * 1e4,
                    lo9875=np.percentile(b, 0.625) * 1e4, hi9875=np.percentile(b, 99.375) * 1e4, p=float((b <= 0).mean()))

    def diff(self, s, base):
        m1, b1 = self.dist(s); m0, b0 = self.dist(base); d = b1 - b0
        return dict(uncond=m0 * 1e4, diff=(m1 - m0) * 1e4, lo95=np.percentile(d, 2.5) * 1e4, hi95=np.percentile(d, 97.5) * 1e4,
                    p=float((d <= 0).mean()))


def f(x):
    return 'nan' if x is None or (isinstance(x, float) and np.isnan(x)) else f'{x:+.1f}'


def analyse(L, U, mode, out):
    pr = out.append
    E = L[L['thr_r_80'].notna()].copy()                       # eligible member-days with a threshold
    cycles = pd.DatetimeIndex(sorted(E['day'].unique()))
    B = Boot(cycles)
    pr(f'[{mode}] eligible cycles {len(cycles)} {cycles.min().date()}..{cycles.max().date()}, weeks {len(B.weeks)}, member-days {len(E)}')
    bad = L[L['bad_r']]
    pr('  |r|>40% flagged: ' + ', '.join(f"{r.sym} {r.day.date()} {r.r:+.3f}" for r in bad.itertuples()))
    E['up'] = E['r'] >= E['thr_r_80']; E['dn'] = E['r'] <= -E['thr_r_80']
    pr(f'  member-day trigger up {E.up.mean():.3f} down {E.dn.mean():.3f}; thr median bp ' +
       str((E.groupby("sym")["thr_r_80"].median() * 1e4).round(0).to_dict()))
    for k in KS:
        E[f'L{k}'] = ret(E, k); E[f'S{k}'] = ret(E, k, side=-1)
    E['L0.5_c1'] = ret(E, 0.5, comm='min'); E['L1.0_c1'] = ret(E, 1.0, comm='min')
    E['L0.5_e00'] = ret(E, 0.5, e='e00'); E['L0.5_e15'] = ret(E, 0.5, e='e15')
    E['L0.0_e00'] = ret(E, 0.0, e='e00'); E['L1.0_e00'] = ret(E, 1.0, e='e00')
    cyc = lambda g, c: g.groupby('day')[c].mean()
    T = E[E['up']]
    uncond = {k: cyc(E, f'L{k}') for k in KS}
    res = {}
    pr(f'\n== CL (main cell) ==  trig member-days {len(T)} (TQQQ {int((T.sym=="TQQQ").sum())}, SOXL {int((T.sym=="SOXL").sum())}); '
       f'unfillable entry/exit k0.5 {int(T["L0.5"].isna().sum())}; trig cycles {T.day.nunique()} / {len(cycles)} = {T.day.nunique()/len(cycles):.3f}')
    for k in KS:
        s = B.summ(cyc(T, f'L{k}')); d = B.diff(cyc(T, f'L{k}'), uncond[k]); res[k] = (s, d)
        pr(f'  k{k}: n {s["n"]} mean {f(s["mean"])} 95% [{f(s["lo95"])}, {f(s["hi95"])}] 98.75% [{f(s["lo9875"])}, {f(s["hi9875"])}] p {s["p"]:.4f} | '
           f'uncond {f(d["uncond"])} D {f(d["diff"])} [{f(d["lo95"])}, {f(d["hi95"])}] pD {d["p"]:.4f}')
    cy = cyc(T, 'L0.5').dropna()
    pr(f'  k0.5 median {cy.median()*1e4:+.1f}, win {np.mean(cy>0):.3f}, sd {cy.std()*1e4:.1f}, daily t {cy.mean()/cy.std()*np.sqrt(len(cy)):.2f}')
    srt = cy.sort_values(ascending=False)
    for nb in (1, 3, 5, 10):
        s = B.summ(cy.drop(srt.index[:nb]))
        pr(f'  drop best {nb}: {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}]')
    pr('  best 8: ' + ', '.join(f'{d.date()} {v*1e4:+.0f}' for d, v in srt.iloc[:8].items()))
    pr('  worst 5: ' + ', '.join(f'{d.date()} {v*1e4:+.0f}' for d, v in srt.iloc[::-1].iloc[:5].items()))
    # halves by midpoint of eligible cycles (count)
    mid = cycles[len(cycles) // 2]
    h1, h2 = cy[cy.index < mid], cy[cy.index >= mid]
    pr(f'  halves (split {mid.date()} = middle eligible cycle): {h1.mean()*1e4:+.1f} (n {len(h1)}) / {h2.mean()*1e4:+.1f} (n {len(h2)})')
    tm = cy.index[0] + (cy.index[-1] - cy.index[0]) / 2
    pr(f'  halves (split at time midpoint of triggered cycles {tm.date()}): {cy[cy.index<=tm].mean()*1e4:+.1f} / {cy[cy.index>tm].mean()*1e4:+.1f}')
    for s_, g in T.groupby('sym'):
        pr(f'  member {s_}: n {int(g["L0.5"].notna().sum())} k0 {g["L0.0"].mean()*1e4:+.1f} k0.5 {g["L0.5"].mean()*1e4:+.1f} '
           f'k1 {g["L1.0"].mean()*1e4:+.1f} median {g["L0.5"].median()*1e4:+.1f} win {np.mean(g["L0.5"].dropna()>0):.2f} | uncond long k0.5 '
           f'{E[E.sym==s_]["L0.5"].mean()*1e4:+.1f}')
    cum = cy.cumsum() * 1e4
    pr(f'  max drawdown (cum k0.5 bp per cycle sum): {(cum - cum.cummax()).min():.0f}; total {cum.iloc[-1]:.0f}')
    for y, g in cy.groupby(cy.index.year):
        pr(f'  year {y}: {g.mean()*1e4:+.1f} (n {len(g)})')
    for qq, g in cy.groupby(cy.index.to_period('Q')):
        pr(f'  quarter {qq}: {g.mean()*1e4:+.1f} (n {len(g)})')
    # sensitivities
    s = B.summ(cyc(T, 'L0.5_c1')); pr(f'  commission 1bp/side: k0.5 {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] p {s["p"]:.4f}; k1 {cyc(T,"L1.0_c1").mean()*1e4:+.1f}')
    s0 = B.diff(cyc(T, 'L0.5_c1'), cyc(E, 'L0.5_c1')); pr(f'     D (1bp) {f(s0["diff"])} [{f(s0["lo95"])}, {f(s0["hi95"])}]')
    for e in ('e00', 'e15'):
        s = B.summ(cyc(T, f'L0.5_{e}')); d = B.diff(cyc(T, f'L0.5_{e}'), cyc(E, f'L0.5_{e}'))
        extra = f'; k0 {cyc(T,"L0.0_e00").mean()*1e4:+.1f} k1 {cyc(T,"L1.0_e00").mean()*1e4:+.1f}' if e == 'e00' else ''
        pr(f'  entry {e}: k0.5 {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] p {s["p"]:.4f}; D {f(d["diff"])} [{f(d["lo95"])}, {f(d["hi95"])}]{extra}')
    for nm, col in (('e00', 'e00'), ('e05', 'e05'), ('x', 'x')):
        h = (T[f'{col}_ask'] - T[f'{col}_bid']) / (T[f'{col}_ask'] + T[f'{col}_bid']) * 1e4
        pr(f'  half-spread {nm} on trigger member-days: mean {h.mean():.2f} median {h.median():.2f} bp; TQQQ {h[T.sym=="TQQQ"].mean():.2f} SOXL {h[T.sym=="SOXL"].mean():.2f}')
    # variants
    def cell_variant(thr_col, sg, tag, side_up=True):
        V = L[L[thr_col].notna()].copy()
        for k in KS:
            V[f'L{k}'] = ret(V, k)
        tv = V[V[sg] >= V[thr_col]] if side_up else V[V[sg] <= -V[thr_col]]
        cv = pd.DatetimeIndex(sorted(V.day.unique())); Bv = B if len(cv) == len(cycles) and (cv == cycles).all() else Boot(cv)
        s = Bv.summ(cyc(tv, 'L0.5')); d = Bv.diff(cyc(tv, 'L0.5'), cyc(V, 'L0.5'))
        pr(f'  variant {tag}: n {s["n"]} k0 {cyc(tv,"L0.0").mean()*1e4:+.1f} k0.5 {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] p {s["p"]:.4f} '
           f'k1 {cyc(tv,"L1.0").mean()*1e4:+.1f} D {f(d["diff"])} [{f(d["lo95"])}, {f(d["hi95"])}]')
    cell_variant('thr_r_90', 'r', 'q90')
    cell_variant('thr_ro_80', 'ro', 'open->15:55 signal q80')
    cell_variant('thr_r_80_incl', 'r', 'incl |r|>40% days')
    cell_variant('thr_r_80', 'r', 'RL (buy after down trigger)', side_up=False)
    # C cell (report): follow both sides; uncond = p_L*long + (1-p_L)*short (p_L from the sample, point estimate)
    E['C0.5'] = np.where(E['up'], E['L0.5'], np.where(E['dn'], E['S0.5'], np.nan))
    E['C0.0'] = np.where(E['up'], E['L0.0'], np.where(E['dn'], E['S0.0'], np.nan))
    E['C1.0'] = np.where(E['up'], E['L1.0'], np.where(E['dn'], E['S1.0'], np.nan))
    TC = E[E['up'] | E['dn']]
    s = B.summ(cyc(TC, 'C0.5'))
    pL = TC[TC['C0.5'].notna()]['up'].mean()
    base = pL * cyc(E, 'L0.5') + (1 - pL) * cyc(E, 'S0.5'); d = B.diff(cyc(TC, 'C0.5'), base)
    pr(f'\n== C (report; withdrawn in train) ==  n {s["n"]} k0 {cyc(TC,"C0.0").mean()*1e4:+.1f} k0.5 {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] '
       f'p {s["p"]:.4f} k1 {cyc(TC,"C1.0").mean()*1e4:+.1f} D {f(d["diff"])} [{f(d["lo95"])}, {f(d["hi95"])}]')
    Td = E[E['dn']]
    s = B.summ(cyc(Td, 'S0.5')); pr(f'  down-day follow (short) leg: {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] n {s["n"]}')
    # uncond baselines
    for k in KS:
        s = B.summ(uncond[k]); pr(f'  uncond every-day long k{k}: {f(s["mean"])} [{f(s["lo95"])}, {f(s["hi95"])}] n {s["n"]}')
    # underlying check
    for sym, u in (('TQQQ', 'QQQ'), ('SOXL', 'SOXX')):
        g = T[T.sym == sym].set_index('day')
        mid_e = (g['e05_bid'] + g['e05_ask']) / 2; mid_x = (g['x_bid'] + g['x_ask']) / 2
        etf = (mid_x / mid_e - 1) * 1e4
        uu = U[u].reindex(g.index); ur = 3 * (uu['u55'] / uu['u05'] - 1) * 1e4
        ok = etf.notna() & ur.notna()
        pr(f'  underlying {sym} mid 16:05->19:55 {etf[ok].mean():+.1f} vs 3x{u} TRADES close 16:05->19:55 {ur[ok].mean():+.1f}, corr {np.corrcoef(etf[ok], ur[ok])[0,1]:.2f}, n {ok.sum()}')
    # permutation: shuffle the trigger pattern (both members jointly) across eligible cycles, 1000x
    W = E.pivot_table(index='day', columns='sym', values='up', aggfunc='first').reindex(cycles)
    R = E.pivot_table(index='day', columns='sym', values='L0.5', aggfunc='first').reindex(cycles)
    Wv = W.fillna(False).astype(bool).values; Rv = R.values
    obs = np.nanmean(np.where(Wv, Rv, np.nan), axis=1); obs = np.nanmean(obs) * 1e4
    rng = np.random.default_rng(SEED + 1); null = []
    for _ in range(NPERM):
        Wp = Wv[rng.permutation(len(cycles))]
        with np.errstate(all='ignore'):
            v = np.nanmean(np.where(Wp & ~np.isnan(Rv), Rv, np.nan), axis=1)
        null.append(np.nanmean(v) * 1e4)
    null = np.array(null)
    pr(f'  permutation (trigger pattern shuffled over cycles, {NPERM}x): obs {obs:+.1f}, null mean {null.mean():+.1f} 95% [{np.percentile(null,2.5):+.1f}, {np.percentile(null,97.5):+.1f}], p {(np.sum(null>=obs)+1)/(NPERM+1):.4f}')
    E.to_parquet(os.path.join(OUT, f'{mode}_legs.parquet'))
    return res


def main():
    mode = sys.argv[1]
    if mode == 'test':
        flag = os.path.join(OUT, 'TEST_ALREADY_RUN')
        if len(sys.argv) < 3 or sys.argv[2] != 'I_AM_RUNNING_THE_TEST_ONCE':
            sys.exit('test needs confirmation token')
        if os.path.exists(flag):
            sys.exit('test already run once; refusing')
        open(flag, 'w').write(pd.Timestamp.now().isoformat())
    L, U = build(mode)
    L.to_parquet(os.path.join(OUT, f'{mode}_legs_raw.parquet'))            # persist before analysis (one test run only)
    for u_, d_ in U.items():
        d_.to_parquet(os.path.join(OUT, f'{mode}_under_{u_}.parquet'))
    if mode == 'test':
        L = L[pd.to_datetime(L['day']) >= pd.Timestamp('2025-11-04')]      # test cycles only (entry 16:05 >= wall)
    out = []
    analyse(L, U, mode, out)
    txt = '\n'.join(out); print(txt)
    open(os.path.join(OUT, f'{mode}_summary.txt'), 'w').write(txt + '\n')


if __name__ == '__main__':
    main()
