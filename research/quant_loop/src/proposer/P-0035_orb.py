"""P-0035: 5-minute opening range breakout on TQQQ + SOXL, L-etf fills. Spec: proposals/P-0035.md (sections 1-8
written before this script was run). TRAIN ONLY: load_bars applies the L-etf wall, and the first line after every
read below filters `index < WALL` again.
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0035_tables')
os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL']
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
KS = [0.0, 0.5, 1.0]
M5 = pd.Timedelta(minutes=5)
SEED, NB, MEANBLK = 35, 10000, 4.0


def hm(h, m):
    return pd.Timedelta(hours=h, minutes=m)


def load(sym):
    px = load_bars(sym, 'TRADES')
    px = px[px.index < WALL]                       # time wall (train only) - first step after reading
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL]                       # time wall (train only) - first step after reading
    return px[px['sess'] == 'RTH'], ba[ba['sess'] == 'RTH']


def quote(bad, ts):
    """(mid, half) of the BID_ASK bar starting at ts, or None if untradable."""
    if ts not in bad.index:
        return None
    r = bad.loc[ts]
    if not (r['bid'] > 0) or not np.isfinite(r['mid']) or r['half'] < 0 or r['half'] / r['mid'] > 0.02:
        return None
    return float(r['mid']), float(r['half'])


def ret(side, qe, qx, k):
    """net return of one trade on 10k notional; qe/qx = (mid, half) at entry/exit."""
    if side > 0:
        pin, pout = qe[0] + k * qe[1], qx[0] - k * qx[1]
        g = pout / pin - 1
    else:
        pin, pout = qe[0] - k * qe[1], qx[0] + k * qx[1]   # sell first, buy back
        g = 1 - pout / pin
    comm = sum(max(1.0, 0.005 * 10000 / p) for p in (pin, pout)) / 10000
    return g - comm


def simulate(pxd, bad, day, entry_ts, side, stop, use_stop=True, target_R=None):
    """returns dict or a string reason. pxd/bad = one day's RTH bars."""
    close_ts = day + hm(15, 55)
    qe = quote(bad, entry_ts)
    if qe is None:
        return 'entry_untradable'
    exit_ts, why = close_ts, 'close'
    tgt = None
    if target_R is not None:
        R = abs(qe[0] - stop)
        tgt = qe[0] + side * target_R * R
    bars = pxd[(pxd.index >= entry_ts) & (pxd.index <= day + hm(15, 50))]
    for ts, b in bars.iterrows():
        hit_stop = use_stop and ((b['low'] <= stop) if side > 0 else (b['high'] >= stop))
        hit_tgt = tgt is not None and ((b['high'] >= tgt) if side > 0 else (b['low'] <= tgt))
        if hit_stop or hit_tgt:
            exit_ts, why = min(ts + M5, close_ts), ('stop' if hit_stop else 'target')
            break
    qx = quote(bad, exit_ts)
    if qx is None:
        return 'exit_untradable'
    out = dict(entry_ts=entry_ts, exit_ts=exit_ts, why=why, side=side, stop=stop,
               e_mid=qe[0], e_half=qe[1], x_mid=qx[0], x_half=qx[1])
    for k in KS:
        out[f'r{k}'] = ret(side, qe, qx, k)
    return out


def build():
    trades, uncond, counts, checks = [], [], [], []
    data = {s: load(s) for s in SYMS}
    sx_px, sx_ba = load('SOXS')
    for sym in SYMS:
        px, ba = data[sym]
        c = dict(sym=sym, days=0, half_day=0, no_open_bar=0, doji=0)
        # self-check: TRADES close vs BID_ASK mid on the same bar
        j = px[['close']].join(ba[['mid']], how='inner')
        ratio = (j['close'] / j['mid']).groupby(j.index.normalize()).median()
        checks.append(dict(sym=sym, bars_joined=len(j), ratio_min=ratio.min(), ratio_max=ratio.max(),
                           days_ratio_off_2pct=int(((ratio - 1).abs() > 0.02).sum())))
        ba_by = {d: g for d, g in ba.groupby(ba.index.normalize())}
        for day, pxd in px.groupby(px.index.normalize()):
            cyc = day.tz_localize(None)
            c['days'] += 1
            if cyc in HALF_DAYS:
                c['half_day'] += 1
                continue
            t0 = day + hm(9, 30)
            if t0 not in pxd.index:
                c['no_open_bar'] += 1
                continue
            bad = ba_by.get(day, ba.iloc[0:0])
            b1 = pxd.loc[t0]
            O1, H1, L1, C1 = b1['open'], b1['high'], b1['low'], b1['close']
            d = int(np.sign(C1 - O1))
            # unconditional windows (eligible cycle, no stop), both sides, both entry bars
            for e0, lab in ((day + hm(9, 35), '0935'), (day + hm(9, 40), 'brk')):
                for side in (1, -1):
                    u = simulate(pxd, bad, day, e0, side, np.nan, use_stop=False)
                    if isinstance(u, dict):
                        uncond.append(dict(cycle=cyc, sym=sym, entry=lab, side=side, **{f'r{k}': u[f'r{k}'] for k in KS}))
            # control: long every day with stop at L1, 09:35 entry
            u = simulate(pxd, bad, day, day + hm(9, 35), 1, L1)
            if isinstance(u, dict):
                trades.append(dict(cycle=cyc, sym=sym, rule='ctl_long_stop', d=d, **u))
            if d == 0:
                c['doji'] += 1
                continue
            stop = L1 if d > 0 else H1
            # E-0935
            ent = {'0935': day + hm(9, 35)}
            # E-brk: first bar from 09:35 .. 15:45 whose CLOSE is beyond the range end in direction d
            later = pxd[(pxd.index >= day + hm(9, 35)) & (pxd.index <= day + hm(15, 45))]
            sig = later[later['close'] > H1] if d > 0 else later[later['close'] < L1]
            if len(sig):
                ent['brk'] = sig.index[0] + M5
            else:
                c['brk_no_signal'] = c.get('brk_no_signal', 0) + 1
            for lab, ets in ent.items():
                for rule, kw in ((lab, {}), (lab + '_nostop', dict(use_stop=False))) + \
                                ((('0935_10R', dict(target_R=10)),) if lab == '0935' else ()):
                    t = simulate(pxd, bad, day, ets, d, stop, **kw)
                    if isinstance(t, dict):
                        trades.append(dict(cycle=cyc, sym=sym, rule=rule, d=d, **t))
                    else:
                        c[f'{rule}_{t}'] = c.get(f'{rule}_{t}', 0) + 1
                    # SOXS substitute for the SOXL short leg (report item): same timestamps, long SOXS
                    if sym == 'SOXL' and d < 0 and rule == lab and isinstance(t, dict):
                        sd = sx_ba[sx_ba.index.normalize() == day]
                        qe, qx = quote(sd, t['entry_ts']), quote(sd, t['exit_ts'])
                        if qe and qx:
                            trades.append(dict(cycle=cyc, sym='SOXS', rule=lab + '_soxs', d=d, side=1, why=t['why'],
                                               entry_ts=t['entry_ts'], exit_ts=t['exit_ts'], stop=np.nan,
                                               e_mid=qe[0], e_half=qe[1], x_mid=qx[0], x_half=qx[1],
                                               **{f'r{k}': ret(1, qe, qx, k) for k in KS}))
                        else:
                            c[f'{lab}_soxs_untradable'] = c.get(f'{lab}_soxs_untradable', 0) + 1
        counts.append(c)
    T, U = pd.DataFrame(trades), pd.DataFrame(uncond)
    T.to_parquet(os.path.join(OUT, 'trades.parquet')); U.to_parquet(os.path.join(OUT, 'uncond.parquet'))
    pd.DataFrame(counts).fillna(0).to_csv(os.path.join(OUT, 'counts.csv'), index=False)
    pd.DataFrame(checks).to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    return T, U, pd.DataFrame(counts).fillna(0)


# ---------- statistics ----------
def week_id(cycles):
    iso = pd.DatetimeIndex(cycles).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def boot_idx(nw, rng):
    idx = np.empty((NB, nw), dtype=np.int64)
    start = rng.integers(0, nw, size=(NB, nw))
    newblk = rng.random((NB, nw)) < 1.0 / MEANBLK
    idx[:, 0] = start[:, 0]
    for j in range(1, nw):
        idx[:, j] = np.where(newblk[:, j], start[:, j], (idx[:, j - 1] + 1) % nw)
    return idx


def boot(series_list, weights, all_cycles):
    """stat = sum_i weights[i] * mean(series_i) ; each series = per-cycle values (index cycle, NaN/missing = not counted).
    Joint weekly stationary block bootstrap. Returns point, ci95, ci9875, p_one_sided(<=0)."""
    weeks = np.unique(week_id(all_cycles))
    pos = {w: i for i, w in enumerate(weeks)}
    S, N = [], []
    for s in series_list:
        s = s.dropna()
        wi = np.array([pos[w] for w in week_id(s.index)])
        S.append(np.bincount(wi, weights=s.values, minlength=len(weeks)))
        N.append(np.bincount(wi, minlength=len(weeks)).astype(float))
    point = sum(w * S[i].sum() / N[i].sum() for i, w in enumerate(weights))
    idx = boot_idx(len(weeks), np.random.default_rng(SEED))
    st = np.zeros(NB)
    for i, w in enumerate(weights):
        st += w * S[i][idx].sum(1) / np.maximum(N[i][idx].sum(1), 1)
    q = np.percentile(st, [2.5, 97.5, 0.625, 99.375])
    return point, (q[0], q[1]), (q[2], q[3]), float((st <= 0).mean())


def daily(df, col):
    return df.groupby('cycle')[col].mean()


def bp(x):
    return 1e4 * x


def analyze(T, U, counts):
    lines = []
    P = lambda *a: (print(*a), lines.append(' '.join(str(x) for x in a)))
    elig = sorted(set(U['cycle']))
    n_elig = len(elig)
    half_cut = elig[n_elig // 2]
    P(f'eligible cycles (>=1 member with tradable unconditional window): {n_elig}  {elig[0].date()} .. {elig[-1].date()}  half split at {half_cut.date()}')
    P(counts.to_string(index=False))
    cells = {'C1 brk L+S': ('brk', None), 'C2 brk long': ('brk', 1), 'C3 0935 L+S': ('0935', None), 'C4 0935 long': ('0935', 1)}
    rows = []
    for name, (rule, side) in cells.items():
        t = T[T['rule'] == rule]
        if side:
            t = t[t['side'] == side]
        u = U[U['entry'] == rule]
        wL = float((t['side'] > 0).mean()); wS = 1 - wL
        row = dict(cell=name, n_cycles=t['cycle'].nunique(), n_trades=len(t), trig_rate=t['cycle'].nunique() / n_elig,
                   wL=wL, stop_share=float((t['why'] == 'stop').mean()))
        for k in KS:
            m, ci, cib, p = boot([daily(t, f'r{k}')], [1.0], elig)
            row[f'k{k}'] = bp(m)
            if k == 0.5:
                row.update(ci_lo=bp(ci[0]), ci_hi=bp(ci[1]), bon_lo=bp(cib[0]), bon_hi=bp(cib[1]), p_one=p)
                d = daily(t, 'r0.5'); row['t'] = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
        uL, uS = daily(u[u['side'] > 0], 'r0.5'), daily(u[u['side'] < 0], 'r0.5')
        D, ci, cib, p = boot([daily(t, 'r0.5'), uL, uS], [1.0, -wL, -wS], elig)
        row.update(uncond=bp(wL * uL.mean() + wS * uS.mean()), D=bp(D), D_lo=bp(ci[0]), D_hi=bp(ci[1]), D_p=p)
        d0 = daily(t, 'r0.0')
        uL0, uS0 = daily(u[u['side'] > 0], 'r0.0'), daily(u[u['side'] < 0], 'r0.0')
        row['D_k0'] = bp(d0.mean() - wL * uL0.mean() - wS * uS0.mean())
        d = daily(t, 'r0.5')
        row['half1'], row['half2'] = bp(d[d.index < half_cut].mean()), bp(d[d.index >= half_cut].mean())
        for s in SYMS:
            ts_ = t[t['sym'] == s]
            row[s] = bp(ts_['r0.5'].mean()); row[s + '_n'] = len(ts_)
        row['long_leg'] = bp(daily(t[t['side'] > 0], 'r0.5').mean())
        row['short_leg'] = bp(daily(t[t['side'] < 0], 'r0.5').mean()) if side is None else np.nan
        for y, g in t.groupby(t['cycle'].dt.year):
            row[f'y{y}'] = bp(daily(g, 'r0.5').mean())
        # stop slippage: realised exit (k0 mid) vs stop level, in bp of stop level, signed against the trader
        st = t[t['why'] == 'stop']
        row['stop_slip_bp'] = bp((((st['stop'] - st['x_mid']) * st['side']) / st['stop']).mean()) if len(st) else np.nan
        row['e_half_mean_bp'] = bp((t['e_half'] / t['e_mid']).mean()); row['e_half_med_bp'] = bp((t['e_half'] / t['e_mid']).median())
        row['x_half_mean_bp'] = bp((t['x_half'] / t['x_mid']).mean())
        row['win'] = float((t['r0.5'] > 0).mean())
        g = dict(G1=row['k0.5'] > 0 and row['ci_lo'] > 0, G2=row['D'] > 0, G3=row['k1.0'] > 0,
                 G4=row['half1'] > 0 and row['half2'] > 0, G5=all(row[s] > 0 for s in SYMS))
        if side is None:
            g['G6'] = row['long_leg'] >= 0 and row['short_leg'] >= 0
        row['gates'] = ' '.join(f"{a}{'+' if b else '-'}" for a, b in g.items()); row['pass'] = all(g.values())
        rows.append(row)
    R = pd.DataFrame(rows)
    R.to_csv(os.path.join(OUT, 'cells.csv'), index=False)
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)
    P('\n== primary cells (bp per cycle, basket mean) ==')
    P(R.set_index('cell').T.to_string(float_format=lambda x: f'{x:.2f}'))

    P('\n== report items (k0 / k0.5 / k1 bp, n cycles) ==')
    rep = []
    def add(name, t):
        if not len(t):
            return
        m, ci, _, p = boot([daily(t, 'r0.5')], [1.0], elig)
        rep.append(dict(item=name, n_cycles=t['cycle'].nunique(), n_trades=len(t), k0=bp(daily(t, 'r0.0').mean()), k05=bp(m),
                        lo=bp(ci[0]), hi=bp(ci[1]), k1=bp(daily(t, 'r1.0').mean()), exits=t['why'].value_counts().to_dict()))
    add('1. C3 + 10R target', T[T['rule'] == '0935_10R'])
    add('3a. C1 no stop (pure direction)', T[T['rule'] == 'brk_nostop'])
    add('3b. C3 no stop (pure direction)', T[T['rule'] == '0935_nostop'])
    add('4. control: long every day + stop L1', T[T['rule'] == 'ctl_long_stop'])
    add('5a. SOXS long for SOXL short leg (brk)', T[T['rule'] == 'brk_soxs'])
    add('5b. SOXS long for SOXL short leg (0935)', T[T['rule'] == '0935_soxs'])
    add('   (ref) SOXL short leg brk', T[(T['rule'] == 'brk') & (T['sym'] == 'SOXL') & (T['side'] < 0)])
    add('   (ref) SOXL short leg 0935', T[(T['rule'] == '0935') & (T['sym'] == 'SOXL') & (T['side'] < 0)])
    for lab in ('brk', '0935'):
        for s in SYMS:
            for sd, nm in ((1, 'long'), (-1, 'short')):
                add(f'   split {lab} {s} {nm}', T[(T['rule'] == lab) & (T['sym'] == s) & (T['side'] == sd)])
    u = U[U['entry'] == '0935']
    for sd, nm in ((1, 'long'), (-1, 'short')):
        x = u[u['side'] == sd]
        rep.append(dict(item=f'   uncond 09:35->15:55 {nm}', n_cycles=x['cycle'].nunique(), n_trades=len(x),
                        k0=bp(daily(x, 'r0.0').mean()), k05=bp(daily(x, 'r0.5').mean()), k1=bp(daily(x, 'r1.0').mean())))
    # 2. C3 in R units / paper sizing (1% risk, 4x cap) -> bp of equity
    t = T[T['rule'] == '0935'].copy()
    rf = (t['e_mid'] - t['stop']) * t['side'] / t['e_mid']
    ok = rf > 0
    t = t[ok]; rf = rf[ok]
    t['eq'] = np.minimum(4.0, 0.01 / rf) * t['r0.5']; t['R'] = t['r0.5'] / rf
    m, ci, _, p = boot([daily(t, 'eq')], [1.0], elig)
    rep.append(dict(item='2. C3 paper sizing (1% risk, 4x cap), bp of equity k0.5', n_cycles=t['cycle'].nunique(), n_trades=len(t),
                    k05=bp(m), lo=bp(ci[0]), hi=bp(ci[1]),
                    exits=dict(meanR=round(float(t['R'].mean()), 3), skipped_nonpos_R=int((~ok).sum()),
                               median_stop_dist_bp=round(float(bp(rf.median())), 1), lev_cap_share=round(float((0.01 / rf >= 4).mean()), 2))))
    RP = pd.DataFrame(rep)
    RP.to_csv(os.path.join(OUT, 'report_items.csv'), index=False)
    P(RP.to_string(index=False, float_format=lambda x: f'{x:.2f}'))
    # entry time distribution for brk
    t = T[T['rule'] == 'brk']
    em = (t['entry_ts'].dt.hour * 60 + t['entry_ts'].dt.minute)
    P('\nE-brk entry time: share at 09:40 = %.2f, by 10:00 = %.2f, by 11:00 = %.2f, median = %02d:%02d' % (
        (em == 580).mean(), (em <= 600).mean(), (em <= 660).mean(), em.median() // 60, em.median() % 60))
    open(os.path.join(OUT, 'summary.txt'), 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    T, U, counts = build()
    analyze(T, U, counts)
