"""V-0035: independent re-implementation of P-0035 cell C1 (5-min ORB, breakout entry, long+short, TQQQ+SOXL).
Written from PROTOCOL.md (L-etf) + proposals/P-0035.md sections 2-5 + levetf_validator_brief.md only.
Does NOT import levetf_common or any proposer code.

usage:  python V-0035_orb.py train          # training period only
        python V-0035_orb.py test I_AM_RUNNING_THE_TEST_ONCE
"""
import os, sys, glob, json
import numpy as np
import pandas as pd

ROOT = os.path.expanduser('~/Data/tws_etf')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)       # entry < WALL = train
END = pd.Timestamp('2026-11-07 00:00', tz=NY)        # test through 2026-11-06
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'V-0035_tables')
os.makedirs(OUT, exist_ok=True)
KS = (0.0, 0.5, 1.0)
M5 = pd.Timedelta(minutes=5)
NB, MEANBLK, SEED = 10000, 4.0, 20261110
# NYSE 13:00 early closes (official calendar). 2026: Jul-03 is a full holiday (no early close Jul-02); Nov-27 is after END.
HALF_DAYS = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24',
                                       '2025-07-03', '2025-11-28', '2025-12-24']}


def load(sym, what, split):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(NY)
    # time wall: FIRST step after reading. Bars are only used on their own RTH day; the whole day is on one side.
    if split == 'train':
        d = d[d['ts'] < WALL]
    else:
        d = d[(d['ts'] >= WALL) & (d['ts'] < END)]
    d = d.drop_duplicates('ts').sort_values('ts').set_index('ts')
    mins = d.index.hour * 60 + d.index.minute
    d = d[(mins >= 240) & (mins < 1200)]          # SMART only in 04:00-20:00
    mins = d.index.hour * 60 + d.index.minute
    d = d[(mins >= 570) & (mins < 960)]           # RTH bars 09:30..15:55
    if what == 'BID_ASK':
        d = pd.DataFrame({'bid': d['open'], 'ask': d['close']}, index=d.index)
        d['mid'] = (d['bid'] + d['ask']) / 2
        d['half'] = (d['ask'] - d['bid']) / 2
    d['day'] = d.index.tz_localize(None).normalize()
    return d


def q(ba, ts):
    """(mid, half) at bar starting ts or None (untradable)."""
    r = ba.get(ts)
    if r is None:
        return None
    bid, mid, half = r
    if not (bid > 0) or not (half >= 0) or half / mid > 0.02:
        return None
    return mid, half


def net(side, qe, qx, k):
    if side > 0:
        pin, pout = qe[0] + k * qe[1], qx[0] - k * qx[1]
        g = pout / pin - 1
    else:
        pin, pout = qe[0] - k * qe[1], qx[0] + k * qx[1]
        g = 1 - pout / pin
    comm = (max(1.0, 0.005 * 1e4 / pin) + max(1.0, 0.005 * 1e4 / pout)) / 1e4
    return g - comm


def run_trade(bars, ba, day, ets, side, stop, use_stop=True):
    """bars: one day's TRADES rows as list of (ts, high, low). Stop checked from entry bar (incl) to 15:50 bar;
    exit = bar after trigger (capped at 15:55); else 15:55 bar."""
    close_ts = day + pd.Timedelta(hours=15, minutes=55)
    qe = q(ba, ets)
    if qe is None:
        return 'entry_untradable'
    xts, why, trig_low = close_ts, 'close', np.nan
    if use_stop:
        last = day + pd.Timedelta(hours=15, minutes=50)
        for ts, hi, lo in bars:
            if ts < ets or ts > last:
                continue
            if (side > 0 and lo <= stop) or (side < 0 and hi >= stop):
                xts, why = min(ts + M5, close_ts), 'stop'
                break
    qx = q(ba, xts)
    if qx is None:
        return 'exit_untradable'
    out = dict(entry_ts=ets, exit_ts=xts, why=why, side=side, stop=stop, e_mid=qe[0], e_half=qe[1],
               x_mid=qx[0], x_half=qx[1])
    for k in KS:
        out[f'r{k}'] = net(side, qe, qx, k)
    # report item: "resting stop" fill at the stop level (or bar open if gapped through), +-k*half of exit bar
    if why == 'stop':
        out['stop_lvl_fill'] = stop
    return out


def build(split):
    loc = lambda tz_day, h, m: tz_day + pd.Timedelta(hours=h, minutes=m)
    T, U, C = [], [], []
    soxs_ba = load('SOXS', 'BID_ASK', split)
    soxs_q = {ts: (b, m, h) for ts, b, m, h in zip(soxs_ba.index, soxs_ba['bid'], soxs_ba['mid'], soxs_ba['half'])}
    for sym in ('TQQQ', 'SOXL'):
        px = load(sym, 'TRADES', split)
        ba = load(sym, 'BID_ASK', split)
        baq = {ts: (b, m, h) for ts, b, m, h in zip(ba.index, ba['bid'], ba['mid'], ba['half'])}
        cnt = dict(sym=sym, days=0, half=0, detected_short=[], no_open=0, doji=0, no_sig=0, untr_entry=0, untr_exit=0)
        for day, g in px.groupby('day'):
            cnt['days'] += 1
            lastbar = g.index.max()
            if day in HALF_DAYS:
                cnt['half'] += 1
                continue
            if lastbar.hour * 60 + lastbar.minute < 15 * 60 + 55:
                cnt['detected_short'].append(str(day.date()))   # data-detected short day not on the list
            tzday = g.index[0].normalize()
            t0 = loc(tzday, 9, 30)
            if t0 not in g.index:
                cnt['no_open'] += 1
                continue
            O1, H1, L1, C1 = g.loc[t0, ['open', 'high', 'low', 'close']]
            bars = list(zip(g.index, g['high'].values, g['low'].values))
            # unconditional (E-brk earliest entry = 09:40), both sides, no stop
            for side in (1, -1):
                u = run_trade(bars, baq, tzday, loc(tzday, 9, 40), side, np.nan, use_stop=False)
                if isinstance(u, dict):
                    U.append(dict(cycle=day, sym=sym, side=side, **{f'r{k}': u[f'r{k}'] for k in KS}))
            # both directions' breakout trades (for the random-direction null); d = actual first-bar direction
            d = int(np.sign(C1 - O1))
            win = g[(g.index >= loc(tzday, 9, 35)) & (g.index <= loc(tzday, 15, 45))]
            for side in (1, -1):
                sig = win[win['close'] > H1] if side > 0 else win[win['close'] < L1]
                if not len(sig):
                    continue
                ets = sig.index[0] + M5
                stop = L1 if side > 0 else H1
                for rule, us in (('brk', True), ('brk_nostop', False)):
                    t = run_trade(bars, baq, tzday, ets, side, stop, use_stop=us)
                    actual = (side == d)
                    if isinstance(t, dict):
                        T.append(dict(cycle=day, sym=sym, rule=rule, actual=actual, d=d, **t))
                        if rule == 'brk' and actual and sym == 'SOXL' and side < 0:
                            qe, qx = q(soxs_q, t['entry_ts']), q(soxs_q, t['exit_ts'])
                            if qe and qx:
                                T.append(dict(cycle=day, sym='SOXS', rule='brk_soxs', actual=True, d=d, side=1,
                                              why=t['why'], entry_ts=t['entry_ts'], exit_ts=t['exit_ts'],
                                              e_mid=qe[0], e_half=qe[1], x_mid=qx[0], x_half=qx[1],
                                              **{f'r{k}': net(1, qe, qx, k) for k in KS}))
                            else:
                                cnt['soxs_untr'] = cnt.get('soxs_untr', 0) + 1
                    elif actual and rule == 'brk':
                        cnt['untr_entry' if t == 'entry_untradable' else 'untr_exit'] += 1
            if d == 0:
                cnt['doji'] += 1
            elif not ((win['close'] > H1).any() if d > 0 else (win['close'] < L1).any()):
                cnt['no_sig'] += 1
        C.append(cnt)
    T, U = pd.DataFrame(T), pd.DataFrame(U)
    # resting-stop variant price: exit at stop level (adverse k*half of exit bar); gap-through handled by min/max with
    # the exit bar mid is NOT done (would be lookahead-free but optimistic); this is a report item only.
    T.to_parquet(os.path.join(OUT, f'{split}_trades.parquet'))
    U.to_parquet(os.path.join(OUT, f'{split}_uncond.parquet'))
    json.dump(C, open(os.path.join(OUT, f'{split}_counts.json'), 'w'), indent=1, default=str)
    return T, U, C


# ---------------- statistics ----------------
def wk(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def boot_idx(nw, seed):
    rng = np.random.default_rng(seed)
    idx = np.empty((NB, nw), dtype=np.int64)
    start = rng.integers(0, nw, size=(NB, nw))
    new = rng.random((NB, nw)) < 1.0 / MEANBLK
    idx[:, 0] = start[:, 0]
    for j in range(1, nw):
        idx[:, j] = np.where(new[:, j], start[:, j], (idx[:, j - 1] + 1) % nw)
    return idx


class Boot:
    def __init__(self, cycles, seed=SEED):
        self.weeks = np.unique(wk(cycles))
        self.pos = {w: i for i, w in enumerate(self.weeks)}
        self.idx = boot_idx(len(self.weeks), seed)

    def __call__(self, series, weights=None):
        weights = weights or [1.0] * len(series)
        pt, st = 0.0, np.zeros(NB)
        for s, w in zip(series, weights):
            s = s.dropna()
            wi = np.array([self.pos[x] for x in wk(s.index)])
            S = np.bincount(wi, weights=s.values, minlength=len(self.weeks))
            N = np.bincount(wi, minlength=len(self.weeks)).astype(float)
            pt += w * S.sum() / N.sum()
            st += w * S[self.idx].sum(1) / np.maximum(N[self.idx].sum(1), 1)
        qs = np.percentile(st, [2.5, 97.5, 0.625, 99.375])
        return dict(m=pt * 1e4, lo=qs[0] * 1e4, hi=qs[1] * 1e4, blo=qs[2] * 1e4, bhi=qs[3] * 1e4,
                    p=float((st <= 0).mean()))


def daily(t, col='r0.5'):
    return t.groupby('cycle')[col].mean()


def maxdd(s):
    c = s.sort_index().cumsum()
    return float((c - c.cummax()).min() * 1e4)


def analyze(split, T, U, C):
    L = []
    P = lambda *a: (print(*a), L.append(' '.join(str(x) for x in a)))
    elig = sorted(set(U['cycle']))
    B = Boot(elig)
    half_cut = elig[len(elig) // 2]
    P(f'[{split}] eligible cycles {len(elig)} {elig[0].date()}..{elig[-1].date()} half split {half_cut.date()}')
    for c in C:
        P(' ', c)
    act = T[(T['rule'] == 'brk') & T['actual']]
    res = {}

    def cell(name, t, uw=True):
        r = dict(cell=name, n_cyc=t['cycle'].nunique(), n_tr=len(t), trig=t['cycle'].nunique() / len(elig))
        for k in KS:
            r[f'k{k}'] = daily(t, f'r{k}').mean() * 1e4
        b = B([daily(t)])
        r.update(ci=(round(b['lo'], 1), round(b['hi'], 1)), bon=(round(b['blo'], 1), round(b['bhi'], 1)), p=b['p'])
        dd = daily(t)
        r['t'] = dd.mean() / dd.std(ddof=1) * np.sqrt(len(dd))
        if uw:
            wL = float((t['side'] > 0).mean())
            uL, uS = daily(U[U['side'] > 0]), daily(U[U['side'] < 0])
            bd = B([dd, uL, uS], [1.0, -wL, -(1 - wL)])
            r.update(wL=wL, uncond=(wL * uL.mean() + (1 - wL) * uS.mean()) * 1e4, D=bd['m'], D_ci=(round(bd['lo'], 1), round(bd['hi'], 1)), D_p=bd['p'])
        r['half1'], r['half2'] = dd[dd.index < half_cut].mean() * 1e4, dd[dd.index >= half_cut].mean() * 1e4
        for s in ('TQQQ', 'SOXL'):
            r[s] = daily(t[t['sym'] == s]).mean() * 1e4
        r['long_leg'] = daily(t[t['side'] > 0]).mean() * 1e4
        r['short_leg'] = daily(t[t['side'] < 0]).mean() * 1e4 if (t['side'] < 0).any() else np.nan
        top = dd.sort_values(ascending=False)
        for n in (5, 10):
            r[f'drop{n}'] = dd.drop(top.index[:n]).mean() * 1e4
        r['maxdd'] = maxdd(dd)
        r['stop_share'] = float((t['why'] == 'stop').mean())
        st = t[t['why'] == 'stop']
        r['stop_slip'] = (((st['stop'] - st['x_mid']) * st['side']) / st['stop']).mean() * 1e4 if len(st) else np.nan
        r['win'] = float((t['r0.5'] > 0).mean())
        r['e_half_bp'] = (t['e_half'] / t['e_mid']).mean() * 1e4
        res[name] = r
        P(f'\n== {name} ==')
        for k_, v in r.items():
            P(f'  {k_:12s} {v:.2f}' if isinstance(v, float) else f'  {k_:12s} {v}')
        return r

    cell('C1 brk L+S', act)
    cell('C2 brk long only', act[act['side'] > 0])
    P('\n== legs / members (C1 trades, k0.5 per-cycle means with 95% CI) ==')
    for nm, t in (('long leg', act[act['side'] > 0]), ('short leg', act[act['side'] < 0]),
                  ('TQQQ long', act[(act['sym'] == 'TQQQ') & (act['side'] > 0)]), ('TQQQ short', act[(act['sym'] == 'TQQQ') & (act['side'] < 0)]),
                  ('SOXL long', act[(act['sym'] == 'SOXL') & (act['side'] > 0)]), ('SOXL short', act[(act['sym'] == 'SOXL') & (act['side'] < 0)])):
        b = B([daily(t)])
        P(f'  {nm:12s} n={len(t):4d} k0 {daily(t, "r0.0").mean()*1e4:7.1f}  k0.5 {b["m"]:7.1f} [{b["lo"]:.1f}, {b["hi"]:.1f}] p={b["p"]:.3f}  k1 {daily(t, "r1.0").mean()*1e4:7.1f}')
    # SOXS substitution: C1 with SOXL short leg replaced by long SOXS
    sx = T[T['rule'] == 'brk_soxs']
    alt = pd.concat([act[~((act['sym'] == 'SOXL') & (act['side'] < 0))], sx])
    P('\n== C1 with SOXL short leg -> long SOXS ==')
    cell('C1-SOXS', alt, uw=False)
    b = B([daily(sx)]); ref = act[(act['sym'] == 'SOXL') & (act['side'] < 0)]
    P(f'  SOXS leg alone n={len(sx)} k0.5 {b["m"]:.1f} [{b["lo"]:.1f}, {b["hi"]:.1f}] k1 {daily(sx, "r1.0").mean()*1e4:.1f} vs SOXL short (same cycles) k0.5 {daily(ref[ref["cycle"].isin(sx["cycle"])]).mean()*1e4:.1f}')
    # no-stop version
    ns = T[(T['rule'] == 'brk_nostop') & T['actual']]
    b = B([daily(ns)])
    P(f'\n== C1 without stop (pure direction): n={len(ns)} k0 {daily(ns, "r0.0").mean()*1e4:.1f} k0.5 {b["m"]:.1f} [{b["lo"]:.1f}, {b["hi"]:.1f}] k1 {daily(ns, "r1.0").mean()*1e4:.1f}')
    # random-direction null: per (cycle, sym) pick side at random among the available breakout trades
    allb = T[T['rule'] == 'brk'][['cycle', 'sym', 'side', 'r0.5']]
    piv = allb.pivot_table(index=['cycle', 'sym'], columns='side', values='r0.5')
    piv = piv.reindex(columns=[-1, 1])
    rng = np.random.default_rng(SEED + 1)
    obs = daily(act).mean()
    vals = piv.values
    cyc = piv.index.get_level_values(0)
    cyc_codes, cyc_uni = pd.factorize(cyc)
    null = np.empty(1000)
    for i in range(1000):
        pick = rng.integers(0, 2, size=len(vals))
        v = vals[np.arange(len(vals)), pick]
        ok = np.isfinite(v)
        s = np.bincount(cyc_codes[ok], weights=v[ok], minlength=len(cyc_uni))
        n = np.bincount(cyc_codes[ok], minlength=len(cyc_uni))
        null[i] = (s[n > 0] / n[n > 0]).mean()
    P(f'\n== random-direction null (same breakout + stop shape, side drawn by coin, 1000x): obs {obs*1e4:.1f} bp, '
      f'null mean {null.mean()*1e4:.1f}, null 95% [{np.percentile(null,2.5)*1e4:.1f}, {np.percentile(null,97.5)*1e4:.1f}], '
      f'perm p(null >= obs) = {(null >= obs).mean():.3f}')
    # resting-stop fill variant (report only): exit at the stop level -/+ k*half of exit bar for stopped trades
    t2 = act.copy()
    s = t2['why'] == 'stop'
    t2.loc[s, 'x_mid'] = t2.loc[s, 'stop']
    t2['r0.5'] = [net(sd, (em, eh), (xm, xh), 0.5) for sd, em, eh, xm, xh in zip(t2['side'], t2['e_mid'], t2['e_half'], t2['x_mid'], t2['x_half'])]
    P(f'== stop filled exactly at the stop level (optimistic, report): k0.5 {daily(t2).mean()*1e4:.1f}')
    # by quarter / year
    dd = daily(act)
    P('\n== C1 k0.5 by quarter ==')
    P(dd.groupby(pd.PeriodIndex(dd.index, freq='Q')).agg(['mean', 'count']).assign(mean=lambda x: x['mean'] * 1e4).round(1).to_string())
    P('\n== best 10 cycles ==')
    P((dd.sort_values(ascending=False).head(10) * 1e4).round(0).to_string())
    open(os.path.join(OUT, f'{split}_summary.txt'), 'w').write('\n'.join(L) + '\n')
    return res


if __name__ == '__main__':
    split = sys.argv[1]
    assert split in ('train', 'test')
    if split == 'test':
        assert len(sys.argv) > 2 and sys.argv[2] == 'I_AM_RUNNING_THE_TEST_ONCE'
        flag = os.path.join(OUT, 'TEST_ALREADY_RUN')
        assert not os.path.exists(flag), 'test period already run once'
        open(flag, 'w').write(pd.Timestamp.now().isoformat())
    T, U, C = build(split)
    analyze(split, T, U, C)
