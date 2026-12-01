"""P-0041 build: per member x trading day D the pre-market gap g = (09:25 PRE TRADES close) / (previous RTH last close) - 1,
the rolling threshold (80th / 90th percentile of the PREVIOUS 60 valid |g|, D excluded) and the BID_ASK quotes at
entry (09:30 bar) and exit (15:55 bar).
Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step after reading); train()
repeats the wall so the reviewer sees the line. Prints signal distribution / trigger rates only (no returns).
Output: P-0041_tables/legs.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0041_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
LOOK = 60; BREAK = 0.35
# NYSE 13:00 early closes inside the training window (calendar, known ex ante). The SMART feed with useRTH=0 carries
# post-close prints up to 15:55 on these days, so "has a 15:55 bar" does not drop them (found in the signal printout,
# before any return was computed; spec section 8.0). Dropped as entry days; their close = the 12:55 bar.
HALF = pd.DatetimeIndex(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    rq = tq[tq['sess'] == 'RTH']
    o930 = at(rq, 'open', 9, 30); c1555 = at(rq, 'close', 15, 55)
    alldays = o930.index
    elig = alldays.intersection(c1555.index).difference(HALF)   # full sessions only
    print('TQQQ trading days', len(alldays), alldays.min().date(), alldays.max().date(), ' full sessions', len(elig),
          ' half days dropped:', [str(x.date()) for x in alldays.difference(elig)])
    legs = []
    for sym in MEMBERS:
        tr = train(load_bars(sym, 'TRADES')); ba = train(load_bars(sym, 'BID_ASK'))
        rth = tr[tr['sess'] == 'RTH']
        day = pd.DatetimeIndex(rth.index.tz_localize(None).normalize())
        last_close = rth.groupby(day)['close'].last()           # last RTH bar close of each day (15:55)
        c1255 = at(rth, 'close', 12, 55)
        for h in HALF:                                          # half days: the session's last bar is 12:55
            if h in last_close.index and h in c1255.index:
                last_close.loc[h] = c1255.loc[h]
        cprev = last_close.shift(1)                             # previous trading day with RTH bars for this member
        pre = tr[tr['sess'] == 'PRE']
        p925 = at(pre, 'close', 9, 25)
        d = pd.DataFrame({'cprev': cprev, 'p925': p925}).reindex(last_close.index)
        d['g'] = d['p925'] / d['cprev'] - 1
        d['brk'] = d['g'].abs() > BREAK
        d['valid'] = d['g'].notna() & ~d['brk']
        ag = d['g'].abs().where(d['valid'])
        thr80 = []; thr90 = []
        vals = []                                               # previous valid |g| strictly before D
        for x in ag.values:
            if len(vals) >= LOOK:
                w = vals[-LOOK:]
                thr80.append(np.percentile(w, 80)); thr90.append(np.percentile(w, 90))
            else:
                thr80.append(np.nan); thr90.append(np.nan)
            if not np.isnan(x):
                vals.append(x)
        d['thr80'] = thr80; d['thr90'] = thr90
        d['warm'] = d['thr80'].notna()
        d['U'] = d['valid'] & d['warm'] & (d['g'] >= d['thr80']); d['Dn'] = d['valid'] & d['warm'] & (d['g'] <= -d['thr80'])
        d['U90'] = d['valid'] & d['warm'] & (d['g'] >= d['thr90']); d['Dn90'] = d['valid'] & d['warm'] & (d['g'] <= -d['thr90'])
        d['sym'] = sym; d['D'] = d.index
        d['elig'] = d.index.isin(elig)
        for p, hhmm in (('E', '09:30'), ('X', '15:55')):
            ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + hhmm, tz=NY) for x in d.index])
            q = ba.reindex(ts)
            d[p + '_mid'] = q['mid'].values; d[p + '_half'] = q['half'].values; d[p + '_bid'] = q['bid'].values
            if p == 'E':
                d['entry_ts'] = ts
        legs.append(d.reset_index(drop=True))
    legs = pd.concat(legs, ignore_index=True)
    legs = legs[legs['entry_ts'] < WALL]
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))

    # ---- signal-only printout (no returns) ----
    print('\nper member: days / eligible / missing 09:25 / break>35% / warm&eligible / U / Dn / U90 / Dn90 / rate(U+Dn) / |g| median / thr80 median (pct)')
    for s in MEMBERS:
        g = legs[legs['sym'] == s]; e = g[g['elig']]; w = e[e['warm']]
        print(f"{s:5s} {len(g):4d} {len(e):4d} {int(e['p925'].isna().sum()):3d} {int(e['brk'].sum()):2d} {len(w):4d} "
              f"{int(w['U'].sum()):4d} {int(w['Dn'].sum()):4d} {int(w['U90'].sum()):4d} {int(w['Dn90'].sum()):4d} "
              f"{(w['U'] | w['Dn']).mean():.3f}  {w['g'].abs().median()*100:.2f}  {w['thr80'].median()*100:.2f}  first warm {w['D'].min().date()}")
        if e['brk'].any():
            print('   breaks:', [(str(a.date()), round(b, 3)) for a, b in zip(e.loc[e['brk'], 'D'], e.loc[e['brk'], 'g'])])
    w = legs[legs['elig'] & legs['warm']]
    for col in ('U', 'Dn', 'U90', 'Dn90'):
        c = w.groupby('D')[col].sum()
        t = c[c > 0]
        print(f"{col:5s} warm eligible days {len(c)}  days with >=1 trigger {len(t)}  rate {len(t)/len(c):.3f}  members/day {t.value_counts().sort_index().to_dict()}"
              f"  by year {t.groupby(t.index.year).size().to_dict()}  before/after 2024-09-01 {int((t.index < '2024-09-01').sum())}/{int((t.index >= '2024-09-01').sum())}")
    both = w.groupby('D').agg(u=('U', 'sum'), d=('Dn', 'sum'))
    print('days with both a U and a Dn member:', int(((both.u > 0) & (both.d > 0)).sum()))


if __name__ == '__main__':
    main()
