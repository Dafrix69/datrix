"""P-0042 build: per member x signal day D the after-hours signal r_AH (15:55 TRADES close -> 19:55 BID_ASK mid),
rolling-q90 trigger, news-night flag from underlying POST volume, and quotes at entry (D 20:00 ET) and exits
(D+1 04:00, D+1 09:30). Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step
after reading); train() repeats the wall so the reviewer sees the line.
Prints signal / trigger / news counts only (no returns). Output: P-0042_tables/legs.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0042_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
EXTRA = ['SOXS']          # report-only long-only expression
SRC = {'TSLL': ['TSLA'], 'NVDL': ['NVDA'], 'CONL': ['COIN'], 'SOXL': ['SOXX', 'NVDA'],
       'TQQQ': ['QQQ', 'NVDA', 'TSLA'], 'BITX': ['IBIT'], 'SOXS': ['SOXX', 'NVDA']}
LOOK, Q, VMULT = 60, 0.90, 5.0


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def news_flags():
    """underlying POST (16:00-19:55) volume vs median of previous 60 days with data"""
    out = {}
    for u in sorted({x for v in SRC.values() for x in v}):
        tr = train(load_bars(u, 'TRADES'))
        p = tr[tr['sess'] == 'POST']
        v = p.groupby(p.index.tz_localize(None).normalize())['volume'].sum()
        med = v.rolling(LOOK).median().shift(1)
        ratio = v / med
        out[u] = pd.DataFrame({'v': v, 'ratio': ratio, 'known': med.notna(), 'flag': ratio >= VMULT})
    return out


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    tdays = at(tq[tq['sess'] == 'RTH'], 'open', 9, 30).index
    tset = set(tdays)
    nf = news_flags()
    print('trading days', len(tdays), tdays.min().date(), tdays.max().date())
    print('\n-- news-night flags per underlying (POST volume >= %.0fx prior-60d median) --' % VMULT)
    for u, f in nf.items():
        fl = f[f['flag']]
        print(f"{u:5s} days {len(f):4d} known {int(f['known'].sum()):4d} flagged {len(fl):3d} ratio p50 {f['ratio'].median():.2f} p90 {f['ratio'].quantile(.9):.2f} p99 {f['ratio'].quantile(.99):.2f}")
        print('      ', ' '.join(f"{d.date()}({r:.0f}x)" for d, r in fl['ratio'].items()))
    legs = []
    for sym in MEMBERS + EXTRA:
        tr = train(load_bars(sym, 'TRADES')); ba = train(load_bars(sym, 'BID_ASK'))
        rth = tr[tr['sess'] == 'RTH']
        c = at(rth, 'close', 15, 55)
        d = pd.DataFrame({'c': c}).dropna()
        ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d 19:55'), tz=NY) for x in d.index])
        q = ba.reindex(ts)
        sig_ok = (q['mid'].notna() & (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)).values
        d['s_mid'] = q['mid'].values; d['s_half'] = q['half'].values
        d['r'] = np.where(sig_ok, d['s_mid'] / d['c'] - 1, np.nan)
        d['has_sig'] = sig_ok
        v = d['r'].dropna().abs()
        d['thr'] = v.rolling(LOOK).quantile(Q, interpolation='linear').shift(1).reindex(d.index)
        d['sym'] = sym; d['D'] = d.index
        d['next_is_td'] = [(x + pd.Timedelta(days=1)) in tset for x in d.index]
        d['warm'] = d['thr'].notna() & d['has_sig']
        d['trig_all'] = d['warm'] & (d['r'].abs() >= d['thr'])
        news = pd.Series(False, index=d.index); undet = pd.Series(False, index=d.index)
        for u in SRC[sym]:
            f = nf[u].reindex(d.index)
            news |= f['flag'].fillna(False).astype(bool)
            undet |= ~f['known'].fillna(False).astype(bool)
        d['news'] = news; d['news_undet'] = undet
        d['trig'] = d['trig_all'] & ~d['news']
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
    print('\nper member: days / has signal / warm / eligible (warm & next day trading) / trig_all elig / news among trig / trig (non-news) / up / down / rate / news nights elig / undetermined')
    for s, g in m.groupby('sym'):
        e = g[g['warm'] & g['next_is_td']]
        print(f"{s:5s} {len(g):4d} {int(g['has_sig'].sum()):4d} {int(g['warm'].sum()):4d} {len(e):4d} {int(e['trig_all'].sum()):4d} "
              f"{int((e['trig_all'] & e['news']).sum()):3d} {int(e['trig'].sum()):4d} "
              f"{int((e['trig'] & (e['r'] > 0)).sum()):4d} {int((e['trig'] & (e['r'] < 0)).sum()):4d} {e['trig_all'].mean():.3f} "
              f"{int(e['news'].sum()):3d} {int(e['news_undet'].sum()):4d} "
              f"thr med {e['thr'].median()*100:.2f}% |r| at trig med {e.loc[e['trig'], 'r'].abs().median()*100:.2f}% sig half-spread med {e['s_half'].div(e['s_mid']).median()*1e4:.1f}bp")
    el = m[m['warm'] & m['next_is_td']]
    cyc = el.groupby('D')['trig'].sum()
    print('\neligible signal days (>=1 member warm):', len(cyc), ' with >=1 non-news trigger:', int((cyc > 0).sum()),
          ' rate %.3f' % (cyc > 0).mean(), ' members triggered per triggered day:', cyc[cyc > 0].value_counts().sort_index().to_dict())
    mixed = el[el['trig']].groupby('D')['r'].apply(lambda x: (x > 0).any() and (x < 0).any())
    print('triggered days with mixed directions:', int(mixed.sum()))
    print('weekday of non-eligible warm days:', m[m['warm'] & ~m['next_is_td']].drop_duplicates('D')['D'].dt.dayofweek.value_counts().sort_index().to_dict())
    print('news-night triggers (member, date, r_AH %):')
    for _, x in el[el['trig_all'] & el['news']].sort_values(['sym', 'D']).iterrows():
        print('   ', x['sym'], x['D'].date(), round(x['r'] * 100, 2))


if __name__ == '__main__':
    main()
