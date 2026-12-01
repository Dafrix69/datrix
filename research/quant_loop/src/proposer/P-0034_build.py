"""P-0034 build: per member x signal day D the RTH signal, trigger flag, and quotes at entry (D 20:00 ET) and
exits (D+1 04:00, D+1 09:30). Reads ONLY through levetf_common.load_bars (time wall inside the loader, first
step after reading); train() repeats the wall so the reviewer sees the line.
Prints trigger rates only (no returns). Output: P-0034_tables/legs.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0034_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
EXTRA = ['SOXS']          # report-only long-only expression
LOOK, Q = 60, 0.90


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def roll_q(a):
    """q90 of the previous LOOK values of |r| (strictly past)"""
    return a.abs().rolling(LOOK).quantile(Q, interpolation='linear').shift(1)


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    tdays = at(tq[tq['sess'] == 'RTH'], 'open', 9, 30).index
    tset = set(tdays)
    legs = []
    for sym in MEMBERS + EXTRA:
        tr = train(load_bars(sym, 'TRADES')); ba = train(load_bars(sym, 'BID_ASK'))
        rth = tr[tr['sess'] == 'RTH']
        o = at(rth, 'open', 9, 30); c = at(rth, 'close', 15, 55); o60 = at(rth, 'open', 15, 0)
        d = pd.DataFrame({'o': o, 'c': c, 'o60': o60}).dropna(subset=['o', 'c'])
        d['r'] = d['c'] / d['o'] - 1
        d['thr'] = roll_q(d['r'])
        d['r60'] = d['c'] / d['o60'] - 1
        d['thr60'] = roll_q(d['r60'].dropna()).reindex(d.index)
        d['sym'] = sym; d['D'] = d.index
        d['next_is_td'] = [(x + pd.Timedelta(days=1)) in tset for x in d.index]
        d['warm'] = d['thr'].notna()
        d['trig'] = d['warm'] & (d['r'].abs() >= d['thr'])
        d['trig60'] = d['thr60'].notna() & (d['r60'].abs() >= d['thr60'])
        pts = {'E': ('%Y-%m-%d 20:00', 0), 'X1': ('%Y-%m-%d 04:00', 1), 'X2': ('%Y-%m-%d 09:30', 1)}
        for p, (fmt, add) in pts.items():
            ts = pd.DatetimeIndex([pd.Timestamp((x + pd.Timedelta(days=add)).strftime(fmt), tz=NY) for x in d.index])
            q = ba.reindex(ts)
            d[p + '_mid'] = q['mid'].values; d[p + '_half'] = q['half'].values; d[p + '_bid'] = q['bid'].values
            d[p + '_exch'] = q['exch'].values
            if p == 'E':
                d['entry_ts'] = ts
        legs.append(d.reset_index(drop=True))
    legs = pd.concat(legs, ignore_index=True)
    legs = legs[legs['entry_ts'] < WALL]
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))

    # ---- signal-only printout (no returns) ----
    m = legs[legs['sym'].isin(MEMBERS)]
    print('trading days', len(tdays), tdays.min().date(), tdays.max().date())
    el = m[m['warm'] & m['next_is_td']]
    print('\nper member: signal days / warm / eligible (warm & next day trading) / triggers (all warm) / triggers eligible / up / down / rate')
    for s, g in m.groupby('sym'):
        e = g[g['warm'] & g['next_is_td']]
        print(f"{s:5s} {len(g):4d} {int(g['warm'].sum()):4d} {len(e):4d} {int(g['trig'].sum()):4d} {int(e['trig'].sum()):4d} "
              f"{int((e['trig'] & (e['r'] > 0)).sum()):4d} {int((e['trig'] & (e['r'] < 0)).sum()):4d} {e['trig'].mean():.3f} "
              f"thr med {e['thr'].median()*100:.2f}% |r| at trigger med {e.loc[e['trig'], 'r'].abs().median()*100:.2f}%")
    cyc = el.groupby('D')['trig'].sum()
    print('\neligible signal days (>=1 member warm):', len(cyc), ' with >=1 trigger:', int((cyc > 0).sum()),
          ' rate %.3f' % (cyc > 0).mean(), ' members triggered per triggered day:', cyc[cyc > 0].value_counts().sort_index().to_dict())
    mixed = el[el['trig']].groupby('D')['r'].apply(lambda x: (x > 0).any() and (x < 0).any())
    print('triggered days with mixed directions:', int(mixed.sum()))
    print('weekday of non-eligible warm days:', m[m['warm'] & ~m['next_is_td']].drop_duplicates('D')['D'].dt.dayofweek.value_counts().sort_index().to_dict())
    print('alt signal (last 60 min) triggers on eligible days:', int((el['trig60']).sum()))


if __name__ == '__main__':
    main()
