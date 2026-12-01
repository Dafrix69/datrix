"""P-0038 build: per member x signal day D the weak-close signal (A: C<O, B: C<15:30 open, C: close in bottom 20 %
of the RTH range) and quotes at entry (D 20:00 ET) and exits (D+1 04:00, D+1 09:30).
Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step after reading); train()
repeats the wall so the reviewer sees the line. Prints trigger rates only (no returns).
Output: P-0038_tables/legs.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0038_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL']
REPORT = ['TSLL', 'NVDL', 'BITX', 'CONL']
LOWFRAC = 0.20


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    tdays = at(tq[tq['sess'] == 'RTH'], 'open', 9, 30).index
    tset = set(tdays)
    legs = []
    for sym in MEMBERS + REPORT:
        tr = train(load_bars(sym, 'TRADES')); ba = train(load_bars(sym, 'BID_ASK'))
        rth = tr[tr['sess'] == 'RTH']
        day = rth.index.tz_localize(None).normalize()
        d = pd.DataFrame({'O': at(rth, 'open', 9, 30), 'C': at(rth, 'close', 15, 55), 'P': at(rth, 'open', 15, 30),
                          'H': rth.groupby(day)['high'].max(), 'L': rth.groupby(day)['low'].min()}).dropna(subset=['O', 'C', 'P'])
        d['r'] = d['C'] / d['O'] - 1
        d['r30'] = d['C'] / d['P'] - 1
        d['pos'] = np.where(d['H'] > d['L'], (d['C'] - d['L']) / (d['H'] - d['L']), np.nan)
        d['A'] = d['C'] < d['O']
        d['B'] = d['C'] < d['P']
        d['Cc'] = d['pos'] <= LOWFRAC
        d['trig'] = d['A'] & d['B'] & d['Cc']
        d['sym'] = sym; d['D'] = d.index
        d['next_is_td'] = [(x + pd.Timedelta(days=1)) in tset for x in d.index]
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
    print('trading days', len(tdays), tdays.min().date(), tdays.max().date())
    print('\nper member: signal days / eligible (next calendar day trading) / A / A&C / A&B&C (=trigger) on eligible / rate / |r| median at trigger')
    for s in MEMBERS + REPORT:
        g = legs[legs['sym'] == s]; e = g[g['next_is_td']]
        print(f"{s:5s} {len(g):4d} {len(e):4d} {int(e['A'].sum()):4d} {int((e['A'] & e['Cc']).sum()):4d} {int(e['trig'].sum()):4d} "
              f"{e['trig'].mean():.3f}  r med at trigger {e.loc[e['trig'], 'r'].median()*100:.2f}%  pos med all {e['pos'].median():.2f}")
    el = legs[legs['sym'].isin(MEMBERS) & legs['next_is_td']]
    cyc = el.groupby('D')['trig'].sum()
    print('\nmain basket eligible signal days:', len(cyc), ' with >=1 trigger:', int((cyc > 0).sum()), ' rate %.3f' % (cyc > 0).mean(),
          ' members per triggered day:', cyc[cyc > 0].value_counts().sort_index().to_dict())
    t = el[el['trig']].drop_duplicates('D')
    print('triggered days by year:', t['D'].dt.year.value_counts().sort_index().to_dict(),
          ' before/after 2024-09-01:', int((t['D'] < '2024-09-01').sum()), int((t['D'] >= '2024-09-01').sum()))
    ne = legs[legs['sym'].isin(MEMBERS) & ~legs['next_is_td']].drop_duplicates('D')
    print('non-eligible days by weekday:', ne['D'].dt.dayofweek.value_counts().sort_index().to_dict())


if __name__ == '__main__':
    main()
