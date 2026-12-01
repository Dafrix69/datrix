"""P-0046 build: BITX overnight move s = mid(last valid ON bar 03:30-03:50) / mid(first valid ON bar 20:00-20:25) - 1
per cycle D, rolling thresholds (50/80/90th percentile of the PREVIOUS 60 valid |s|, D excluded), and BID_ASK quotes of
BITX / CONL / MSTU at the candidate entry bars (04:00 07:00 08:00 09:00 09:30) and the exit bar (15:55).
Reads ONLY through levetf_common.load_bars (time wall inside the loader); train() repeats the wall.
Prints signal distribution, trigger rates and the SPREAD table used by the entry-time rule (spec section 3). No returns.
Output: P-0046_tables/legs.parquet, P-0046_tables/entry_choice.txt
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0046_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
VEH = ['BITX', 'CONL', 'MSTU']
CAND = ['04:00', '07:00', '08:00', '09:00', '09:30']
LOOK = 60; BREAK = 0.35
HALF = pd.DatetimeIndex(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def valid(q):
    return (q['bid'] > 0) & (q['ask'] > q['bid']) & (q['half'] / q['mid'] <= 0.02)


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    rq = tq[tq['sess'] == 'RTH']
    t = rq.index
    d930 = pd.DatetimeIndex(rq[(t.hour == 9) & (t.minute == 30)].index.tz_localize(None).normalize())
    d1555 = pd.DatetimeIndex(rq[(t.hour == 15) & (t.minute == 55)].index.tz_localize(None).normalize())
    elig = d930.intersection(d1555).difference(HALF)
    print('TQQQ trading days', len(d930), d930.min().date(), d930.max().date(), ' full sessions', len(elig))

    # ---- signal: BITX overnight mid move ----
    bx = train(load_bars('BITX', 'BID_ASK'))
    on = bx[(bx['sess'] == 'ON') & valid(bx)].copy()
    tm = on.index.hour * 60 + on.index.minute
    st = on[(tm >= 1200) & (tm <= 1225)].groupby('cycle')['mid'].first()
    en = on[(tm >= 210) & (tm <= 230)].groupby('cycle')['mid'].last()
    sig = pd.DataFrame({'p_start': st, 'p_end': en}).reindex(elig)
    sig['s'] = sig['p_end'] / sig['p_start'] - 1
    sig['brk'] = sig['s'].abs() > BREAK
    sig['valid'] = sig['s'].notna() & ~sig['brk']
    a = sig['s'].abs().where(sig['valid'])
    th = {50: [], 80: [], 90: []}; vals = []
    for x in a.values:
        for q in th:
            th[q].append(np.percentile(vals[-LOOK:], q) if len(vals) >= LOOK else np.nan)
        if not np.isnan(x):
            vals.append(x)
    for q in th:
        sig[f'thr{q}'] = th[q]
    sig['warm'] = sig['thr80'].notna()
    for q in th:
        suf = '' if q == 80 else str(q)
        sig['U' + suf] = sig['valid'] & sig['warm'] & (sig['s'] >= sig[f'thr{q}'])
        sig['Dn' + suf] = sig['valid'] & sig['warm'] & (sig['s'] <= -sig[f'thr{q}'])
    sig.index.name = 'D'

    w = sig[sig['warm']]
    print(f"cycles eligible {len(sig)}  no signal (missing start/end) {int(sig['s'].isna().sum())}  breaks {int(sig['brk'].sum())}"
          f"  warm {len(w)} first warm {w.index.min().date()}  warm&valid {int(w['valid'].sum())}")
    print(f"|s| median {w['s'].abs().median()*100:.2f}%  mean {w['s'].abs().mean()*100:.2f}%  p80 {w['s'].abs().quantile(.8)*100:.2f}%  p90 {w['s'].abs().quantile(.9)*100:.2f}%"
          f"  thr80 median {w['thr80'].median()*100:.2f}%  s>0 share {(w['s'] > 0).mean():.3f}")
    for c in ('U', 'Dn', 'U50', 'Dn50', 'U90', 'Dn90'):
        x = w[w[c]]
        print(f"{c:5s} n {len(x):4d} rate {len(x)/len(w):.3f}  by year {x.groupby(x.index.year).size().to_dict()}"
              f"  before/after 2024-09-01 {int((x.index < '2024-09-01').sum())}/{int((x.index >= '2024-09-01').sum())}"
              f"  Mondays {int((x.index.day_of_week == 0).sum())}  mean |s| {x['s'].abs().mean()*100:.2f}%")

    # ---- quotes at candidate entry bars and exit ----
    legs = []
    for sym in VEH:
        ba = train(load_bars(sym, 'BID_ASK'))
        tr = train(load_bars(sym, 'TRADES'))
        r = tr[tr['sess'] == 'RTH']; tt = r.index
        has = pd.DatetimeIndex(r[(tt.hour == 15) & (tt.minute == 55)].index.tz_localize(None).normalize())
        first = has.min()
        d = sig.reset_index().copy(); d['sym'] = sym
        d['listed'] = d['D'] >= first                          # member has data from its first full RTH day
        for hhmm in CAND + ['15:55']:
            ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + hhmm, tz=NY) for x in d['D']])
            q = ba.reindex(ts); p = 'q' + hhmm.replace(':', '')
            d[p + '_mid'] = q['mid'].values; d[p + '_half'] = q['half'].values; d[p + '_bid'] = q['bid'].values
            if hhmm == '04:00':
                d['entry_ts_min'] = ts
        legs.append(d)
    legs = pd.concat(legs, ignore_index=True)
    legs = legs[legs['entry_ts_min'] < WALL]
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))

    # ---- spread table (no returns) and entry-time rule ----
    lines = []
    def pr(s=''):
        print(s); lines.append(s)
    pr('\nhalf-spread (bp) and fillability by candidate entry bar, warm eligible listed days (all, and triggered U|Dn)')
    choice = {}
    for sym in VEH:
        g = legs[(legs['sym'] == sym) & legs['warm'] & legs['listed']]
        ref = None; stats = {}
        for hhmm in CAND + ['15:55']:
            p = 'q' + hhmm.replace(':', '')
            m, h, b = g[p + '_mid'], g[p + '_half'], g[p + '_bid']
            ok = m.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)
            hs = (h / m * 1e4)
            tg = g['U'] | g['Dn']
            stats[hhmm] = (ok.mean(), hs[ok].mean())
            pr(f"{sym:5s} {hhmm} n {len(g):4d} fillable {ok.mean():.3f} missing {int(m.isna().sum()):3d}  half med {hs[ok].median():6.1f} mean {hs[ok].mean():6.1f} p90 {hs[ok].quantile(.9):6.1f}"
               f" | trig n {int(tg.sum()):3d} fillable {ok[tg].mean():.3f} mean {hs[ok & tg].mean():6.1f}")
        ref = stats['09:30'][1]
        pick = '09:30'
        for hhmm in CAND[:-1]:
            if stats[hhmm][0] >= 0.95 and stats[hhmm][1] <= 2 * ref:
                pick = hhmm; break
        choice[sym] = pick
        pr(f"   rule ({sym}): 09:30 mean {ref:.1f} bp, bound {2*ref:.1f} bp, earliest candidate with fillable >= 95% and mean <= bound -> {pick}")
    pr(f"\nENTRY CHOICE  T_B (BITX) = {choice['BITX']}   T_X (judged on CONL) = {choice['CONL']}   (MSTU alone would give {choice['MSTU']}, report only)")
    open(os.path.join(OUT, 'entry_choice.txt'), 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
