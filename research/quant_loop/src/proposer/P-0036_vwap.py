"""P-0036 VWAP trend (5-min faithful version), TQQQ + SOXL, train only.
Spec: proposals/P-0036.md sections 1-7 (written before this script computed any return).
Output: src/proposer/P-0036_tables/{train_main.txt, daily.csv}
"""
import os, sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0036_tables')
os.makedirs(OUT, exist_ok=True)
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
NOTIONAL = 10000.0
KS = (0.0, 0.5, 1.0)
SEED = 36


def train(sym, what):
    d = load_bars(sym, what)
    d = d[d.index < WALL]          # time wall: first line after reading (entry < 2025-11-03 20:00 ET)
    return d


def comm(price, real_mult=1.0):
    sh = NOTIONAL / (price * real_mult)
    return max(1.0, 0.005 * sh) / NOTIONAL


def sim_day(cl, wap, vol, bid, ask, mode, alt=None, exit_ba=None, real_mult=1.0):
    """cl/wap/vol: 78 RTH TRADES bars. bid/ask: 78 RTH BID_ASK bars. mode 'L' or 'LS'.
    alt = (bid, ask) of substitute carrier bought when signal is below (SOXS report item; mode must be 'LS').
    exit_ba = (bid, ask) of an alternative final-exit bar (16:00 sensitivity).
    Returns dict or None if unfillable."""
    n = len(cl)
    cv = np.cumsum(np.where(vol > 0, wap * vol, 0.0)); cq = np.cumsum(np.where(vol > 0, vol, 0.0))
    s = np.zeros(n, dtype=int); prev = 0
    for i in range(n):
        if vol[i] > 0 and cq[i] > 0:
            V = cv[i] / cq[i]
            if cl[i] > V: prev = 1
            elif cl[i] < V: prev = 0 if mode == 'L' else -1
        s[i] = prev
    mid = (bid + ask) / 2; half = (ask - bid) / 2
    res = {k: 0.0 for k in KS}; res_long = {k: 0.0 for k in KS}; res_short = {k: 0.0 for k in KS}
    fee = 0.0; orders = 0; switches = 0; held_long = 0; held_short = 0
    cur = 0; entry = None   # entry = dict k -> price, plus carrier
    need = []

    def ok(j, b=bid, a=ask):
        m = (b[j] + a[j]) / 2
        return np.isfinite(b[j]) and np.isfinite(a[j]) and b[j] > 0 and a[j] >= b[j] and (a[j] - b[j]) / 2 / m <= 0.02

    def px(j, side, k, b=bid, a=ask):   # side +1 buy, -1 sell
        m = (b[j] + a[j]) / 2; h = (a[j] - b[j]) / 2
        return m + side * k * h

    def close_pos(j, b=bid, a=ask):
        nonlocal fee, orders, cur, entry
        if cur == 0: return True
        cb, ca = (alt if entry['alt'] else (b, a))
        if entry['alt'] and (b is not bid): cb, ca = alt_exit
        if not ok(j, cb, ca): return False
        for k in KS:
            if cur == 1 or entry['alt']:
                r = px(j, -1, k, cb, ca) / entry[k] - 1
            else:
                r = 1 - px(j, +1, k, cb, ca) / entry[k]
            res[k] += r
            (res_long if cur == 1 else res_short)[k] += r
        fee += comm(entry[0.0], 1.0 if entry['alt'] else real_mult); orders += 1
        cur = 0; entry = None
        return True

    def open_pos(j, tgt):
        nonlocal fee, orders, cur, entry
        use_alt = (tgt == -1 and alt is not None)
        cb, ca = alt if use_alt else (bid, ask)
        if not ok(j, cb, ca): return False
        side = +1 if (tgt == 1 or use_alt) else -1
        entry = {k: px(j, side, k, cb, ca) for k in KS}; entry['alt'] = use_alt
        fee += comm(entry[0.0], 1.0 if use_alt else real_mult); orders += 1
        cur = tgt
        return True

    alt_exit = None
    for i in range(n - 2):           # signal bars 0..75 (09:30..15:45), exec bar i+1 (09:35..15:50)
        tgt = s[i]
        if tgt != cur:
            switches += 1
            if not close_pos(i + 1): return None
            if tgt != 0 and not open_pos(i + 1, tgt): return None
        if cur == 1: held_long += 1
        elif cur == -1: held_short += 1
    # forced flat
    if cur != 0:
        if exit_ba is None:
            if not close_pos(n - 1): return None
        else:
            if entry['alt']:
                alt_exit = exit_ba[1]
            if not close_pos(0, exit_ba[0][0], exit_ba[0][1]): return None
    out = {'orders': orders, 'switches': switches, 'fee': fee,
           'e_long': held_long / (n - 2), 'e_short': held_short / (n - 2)}
    for k in KS:
        out[f'g{k}'] = res[k]; out[f'gl{k}'] = res_long[k]; out[f'gs{k}'] = res_short[k]
    return out


def bh_day(bid, ask, real_mult=1.0):
    def ok(j):
        m = (bid[j] + ask[j]) / 2
        return bid[j] > 0 and (ask[j] - bid[j]) / 2 / m <= 0.02
    if not (ok(1) and ok(len(bid) - 1)): return None
    out = {}
    m1 = (bid[1] + ask[1]) / 2; h1 = (ask[1] - bid[1]) / 2
    m2 = (bid[-1] + ask[-1]) / 2; h2 = (ask[-1] - bid[-1]) / 2
    for k in KS:
        out[f'g{k}'] = (m2 - k * h2) / (m1 + k * h1) - 1
    out['fee'] = 2 * comm(m1, real_mult)
    return out


def build():
    rows = []
    data = {s: (train(s, 'TRADES'), train(s, 'BID_ASK')) for s in ('TQQQ', 'SOXL', 'SOXS')}
    for sym in ('TQQQ', 'SOXL'):
        t, b = data[sym]
        tr = t[t.sess == 'RTH']; br = b[b.sess == 'RTH']
        bpost = b[(b.sess == 'POST')]
        sx = data['SOXS'][1]; sxr = sx[sx.sess == 'RTH']
        for cyc, g in tr.groupby('cycle'):
            if cyc in HALF_DAYS:
                rows.append(dict(sym=sym, cycle=cyc, status='half_day')); continue
            if len(g) != 78:
                rows.append(dict(sym=sym, cycle=cyc, status='bars!=78')); continue
            q = br.reindex(g.index)
            cl, wap, vol = g.close.values, g.wap.values, g.volume.values
            bid, ask = q.bid.values, q.ask.values
            rng = g.high.max() / g.low.min() - 1
            rec = dict(sym=sym, cycle=cyc, status='ok', range=rng)
            u = bh_day(bid, ask)
            if u is None or np.isnan(bid).any():
                # only bars needed matter; handled inside sim; U needs bars 1 and 77
                pass
            for mode in ('L', 'LS'):
                r = sim_day(cl, wap, vol, bid, ask, mode)
                if r is None or u is None:
                    rec['status'] = 'unfillable'; continue
                for k, v in r.items(): rec[f'{mode}_{k}'] = v
                if sym == 'TQQQ':
                    r2 = sim_day(cl, wap, vol, bid, ask, mode, real_mult=2.0)
                    rec[f'{mode}_fee_real'] = r2['fee']
                # 16:00 exit sensitivity
                t16 = g.index[0].normalize() + pd.Timedelta(hours=16)
                if t16 in bpost.index:
                    e = bpost.loc[t16]
                    r3 = sim_day(cl, wap, vol, bid, ask, mode, exit_ba=((np.array([e.bid]), np.array([e.ask])), None))
                    if r3 is not None:
                        rec[f'{mode}_x16_g0.5'] = r3['g0.5']; rec[f'{mode}_x16_fee'] = r3['fee']
            if sym == 'SOXL' and rec['status'] == 'ok':
                qs = sxr.reindex(g.index)
                r4 = sim_day(cl, wap, vol, bid, ask, 'LS', alt=(qs.bid.values, qs.ask.values))
                if r4 is not None:
                    for k in KS: rec[f'SX_g{k}'] = r4[f'g{k}']; rec[f'SX_gs{k}'] = r4[f'gs{k}']
                    rec['SX_fee'] = r4['fee']
            if u is not None:
                for k in KS: rec[f'U_g{k}'] = u[f'g{k}']
                rec['U_fee'] = u['fee']
            rows.append(rec)
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(OUT, 'daily.csv'), index=False)
    return d


def boot(x, cycles, level=(95, 97.5), nb=10000, seed=SEED):
    """stationary block bootstrap over ISO weeks, mean block 4 weeks; stat = sum / n days."""
    x = np.asarray(x, float); c = pd.DatetimeIndex(cycles)
    iso = c.isocalendar()
    wk = (iso.year.values * 100 + iso.week.values)
    df = pd.DataFrame({'x': x, 'wk': wk}).groupby('wk', sort=True).agg(s=('x', 'sum'), n=('x', 'size'))
    S, N = df.s.values, df.n.values; W = len(S)
    rng = np.random.default_rng(seed)
    start = rng.integers(0, W, size=(nb, W)); newb = rng.random((nb, W)) < 0.25; newb[:, 0] = True
    idx = np.empty((nb, W), dtype=np.int64)
    idx[:, 0] = start[:, 0]
    for j in range(1, W):
        idx[:, j] = np.where(newb[:, j], start[:, j], (idx[:, j - 1] + 1) % W)
    m = S[idx].sum(1) / N[idx].sum(1)
    out = {'mean': x.mean()}
    for L in level:
        a = (100 - L) / 2
        out[L] = (np.percentile(m, a), np.percentile(m, 100 - a))
    out['p'] = float((m <= 0).mean())
    return out


def fmt(b, lv=95):
    return f"{b['mean']*1e4:+.1f} [{b[lv][0]*1e4:+.1f}, {b[lv][1]*1e4:+.1f}]"


def main():
    d = build()
    lines = []
    P = lambda *a: lines.append(' '.join(str(x) for x in a))
    P('status counts by sym:'); P(d.groupby(['sym', 'status']).size().to_string())
    ok = d[d.status == 'ok'].copy()
    for mode in ('L', 'LS'):
        for k in KS:
            ok[f'{mode}_net{k}'] = ok[f'{mode}_g{k}'] - ok[f'{mode}_fee']
    for k in KS:
        ok[f'U_net{k}'] = ok[f'U_g{k}'] - ok['U_fee']
    ok['SX_net0.5'] = ok['SX_g0.5'] - ok['SX_fee']
    cols = [c for c in ok.columns if c not in ('sym', 'cycle', 'status')]
    bas = ok.groupby('cycle')[cols].mean()          # basket equal weight
    nmem = ok.groupby('cycle').size()
    P('\nbasket cycles', len(bas), 'members per cycle', nmem.value_counts().to_dict(), 'first', bas.index.min().date(), 'last', bas.index.max().date())
    half_cut = bas.index[len(bas) // 2]

    def block(name, frame):
        P(f'\n===== {name}  n={len(frame)} =====')
        for mode, lab in (('L', 'A long-only'), ('LS', 'B long/short')):
            c = frame.index
            g0 = boot(frame[f'{mode}_g0.0'], c); n0 = boot(frame[f'{mode}_net0.0'], c)
            n5 = boot(frame[f'{mode}_net0.5'], c); n1 = boot(frame[f'{mode}_net1.0'], c)
            D = boot(frame[f'{mode}_net0.5'] - frame['U_net0.5'], c)
            e = (frame[f'{mode}_e_long'] - frame[f'{mode}_e_short']).mean()
            T = boot(frame[f'{mode}_g0.0'] - e * frame['U_g0.0'], c)
            P(f'-- cell {lab}')
            P('  trigger rate (days with >=1 order):', round((frame[f'{mode}_orders'] > 0).mean(), 4),
              ' orders/day mean', round(frame[f'{mode}_orders'].mean(), 2), ' switches/day', round(frame[f'{mode}_switches'].mean(), 2),
              ' e_long', round(frame[f'{mode}_e_long'].mean(), 3), ' e_short', round(frame[f'{mode}_e_short'].mean(), 3))
            P('  k0 gross (no fee):', fmt(g0), ' k0 net of fee:', fmt(n0))
            P('  k0.5 net:', fmt(n5), ' 97.5%:', f"[{n5[97.5][0]*1e4:+.1f}, {n5[97.5][1]*1e4:+.1f}]", ' one-sided p', round(n5['p'], 4),
              ' win rate', round((frame[f'{mode}_net0.5'] > 0).mean(), 3))
            P('  k1 net:', fmt(n1))
            P('  D = rule - U (k0.5):', fmt(D), ' p', round(D['p'], 4))
            P('  timing T (gross, e=%.3f):' % e, fmt(T), ' p', round(T['p'], 4))
            P('  fee/day bp', round(frame[f'{mode}_fee'].mean() * 1e4, 2), ' spread cost k0->k0.5 bp', round((frame[f'{mode}_g0.0'] - frame[f'{mode}_g0.5']).mean() * 1e4, 2),
              ' k0.5->k1 bp', round((frame[f'{mode}_g0.5'] - frame[f'{mode}_g1.0']).mean() * 1e4, 2))
            P('  long leg gross', round(frame[f'{mode}_gl0.0'].mean() * 1e4, 1), ' short leg gross', round(frame[f'{mode}_gs0.0'].mean() * 1e4, 1))
            s = frame[f'{mode}_net0.5'].sort_values()
            P('  k0.5 drop best5:', round(s.iloc[:-5].mean() * 1e4, 1), ' drop worst5:', round(s.iloc[5:].mean() * 1e4, 1), ' sd bp', round(s.std() * 1e4, 0))
            h1 = frame[frame.index < half_cut]; h2 = frame[frame.index >= half_cut]
            P('  halves k0.5:', round(h1[f'{mode}_net0.5'].mean() * 1e4, 1), '/', round(h2[f'{mode}_net0.5'].mean() * 1e4, 1),
              ' gross:', round(h1[f'{mode}_g0.0'].mean() * 1e4, 1), '/', round(h2[f'{mode}_g0.0'].mean() * 1e4, 1),
              ' D:', round((h1[f'{mode}_net0.5'] - h1['U_net0.5']).mean() * 1e4, 1), '/', round((h2[f'{mode}_net0.5'] - h2['U_net0.5']).mean() * 1e4, 1))
            for y, gy in frame.groupby(frame.index.year):
                P(f'  {y}: n {len(gy)} gross {gy[f"{mode}_g0.0"].mean()*1e4:+.1f} k0.5 {gy[f"{mode}_net0.5"].mean()*1e4:+.1f} k1 {gy[f"{mode}_net1.0"].mean()*1e4:+.1f} D {(gy[f"{mode}_net0.5"]-gy["U_net0.5"]).mean()*1e4:+.1f} U {gy["U_net0.5"].mean()*1e4:+.1f}')
            ter = pd.qcut(frame['range'], 3, labels=['lo', 'mid', 'hi'])
            P('  gross by day-range tercile:', (frame[f'{mode}_g0.0'].groupby(ter, observed=True).mean() * 1e4).round(1).to_dict(),
              ' k0.5:', (frame[f'{mode}_net0.5'].groupby(ter, observed=True).mean() * 1e4).round(1).to_dict())
            if f'{mode}_x16_g0.5' in frame:
                x = (frame[f'{mode}_x16_g0.5'] - frame[f'{mode}_x16_fee']).dropna()
                P('  16:00-exit sensitivity k0.5:', round(x.mean() * 1e4, 1), 'n', len(x))
            if name == 'TQQQ':
                x = frame[f'{mode}_g0.5'] - frame[f'{mode}_fee_real'].fillna(frame[f'{mode}_fee'])
                P('  TQQQ real-price commission sensitivity k0.5:', round(x.mean() * 1e4, 1))
        U = boot(frame['U_net0.5'], frame.index); U0 = boot(frame['U_g0.0'], frame.index)
        P('-- U buy 09:35 sell 15:55: gross', fmt(U0), ' k0.5', fmt(U))

    block('BASKET (TQQQ+SOXL equal weight)', bas)
    # basket with TQQQ real-price commission
    for sym in ('TQQQ', 'SOXL'):
        block(sym, ok[ok.sym == sym].set_index('cycle'))
    sx = ok[(ok.sym == 'SOXL')].set_index('cycle')
    P('\n===== report: SOXL above VWAP long SOXL, below long SOXS =====')
    b5 = boot(sx['SX_net0.5'].dropna(), sx['SX_net0.5'].dropna().index)
    P('  k0 gross', round(sx['SX_g0.0'].mean() * 1e4, 1), ' SOXS leg gross', round(sx['SX_gs0.0'].mean() * 1e4, 1), ' k0.5 net', fmt(b5), 'n', sx['SX_net0.5'].notna().sum())

    # gates
    P('\n===== TRAIN GATES =====')
    h1 = bas[bas.index < half_cut]; h2 = bas[bas.index >= half_cut]
    for mode, lab in (('L', 'A'), ('LS', 'B')):
        n5 = boot(bas[f'{mode}_net0.5'], bas.index)
        g1 = n5['mean'] > 0 and n5[95][0] > 0
        g2 = (bas[f'{mode}_net0.5'] - bas['U_net0.5']).mean() > 0
        g3 = bas[f'{mode}_net1.0'].mean() > 0
        g4 = h1[f'{mode}_net0.5'].mean() > 0 and h2[f'{mode}_net0.5'].mean() > 0
        mm = ok.groupby('sym')[f'{mode}_net0.5'].mean()
        g5 = bool((mm > 0).all())
        e = (bas[f'{mode}_e_long'] - bas[f'{mode}_e_short']).mean()
        g6 = (bas[f'{mode}_g0.0'] - e * bas['U_g0.0']).mean() > 0
        P(f'cell {lab}: G1 {g1} G2 {g2} G3 {g3} G4 {g4} G5 {g5} ({(mm*1e4).round(1).to_dict()}) G6 {g6}  -> pass {all([g1,g2,g3,g4,g5,g6])}')
    txt = '\n'.join(lines)
    open(os.path.join(OUT, 'train_main.txt'), 'w').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
