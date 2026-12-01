"""P-0050 data availability check, run BEFORE the spec's expectations are written.
Contains NO ETF returns: only trade counts, the signal's own |return| distribution (NVDA / TSLA), quote coverage,
half-spreads and price levels (for commission). Data via levetf_common.load_bars (train only, wall inside the loader)."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from levetf_common import load_bars, WALL
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def seg(ix):
    t = ix.hour * 60 + ix.minute
    s = np.where((t >= 240) & (t < 420), 'PRE_early', np.where((t >= 420) & (t < 570), 'PRE_late', np.where((t >= 570) & (t < 630), 'RTH_1h', 'other')))
    return s


print('== signal underlyings: 5-min TRADES bars ==')
for sym in ('NVDA', 'TSLA'):
    d = load_bars(sym, 'TRADES')
    d = d[d.index < WALL].copy()                      # time wall: first step after reading (loader already applies it)
    d['seg'] = seg(d.index)
    d = d[d['seg'] != 'other']
    prev_ts = d.index.to_series().shift(1)
    d['contig'] = (d.index.to_series() - prev_ts) == pd.Timedelta(minutes=5)
    d['r'] = d['close'] / d['close'].shift(1) - 1
    d['cprev'] = d['count'].shift(1)
    d['valid'] = d['contig'] & (d['count'] >= 50) & (d['cprev'] >= 50) & (d['seg'] == d['seg'].shift(1).where(d['contig'], d['seg']))
    for s, g in d.groupby('seg'):
        v = g[g['valid']]
        a = v['r'].abs() * 1e4
        print(f"{sym} {s}: bars {len(g)}, cycles {g['cycle'].nunique()}, count>=10 {100*(g['count']>=10).mean():.1f}%, count>=50 {100*(g['count']>=50).mean():.1f}%, "
              f"count>=200 {100*(g['count']>=200).mean():.1f}%, valid(both>=50) {100*g['valid'].mean():.1f}%, valid bars/cycle {len(v)/g['cycle'].nunique():.1f}; "
              f"|r| bp p50 {a.quantile(.5):.1f} p90 {a.quantile(.9):.1f} p95 {a.quantile(.95):.1f} p99 {a.quantile(.99):.1f} max {a.max():.0f}; |r|>10% bars {int((v['r'].abs()>0.10).sum())}")
    v = d[d['valid'] & d['seg'].str.startswith('PRE')]
    print(f"{sym} PRE all: valid bars {len(v)}, |r| bp p90 {v['r'].abs().quantile(.9)*1e4:.1f} p95 {v['r'].abs().quantile(.95)*1e4:.1f} p99 {v['r'].abs().quantile(.99)*1e4:.1f}")
    print(f"  by year p95 |r| bp (PRE valid):", (v.groupby(v.index.year)['r'].apply(lambda x: x.abs().quantile(.95)) * 1e4).round(1).to_dict())

print('\n== vehicles: BID_ASK coverage, half-spread (bp of mid), price level; TRADES counts ==')
for sym in ('SOXL', 'SOXS', 'TSLL'):
    b = load_bars(sym, 'BID_ASK')
    b = b[b.index < WALL].copy()                      # time wall
    b['seg'] = seg(b.index); b = b[b['seg'] != 'other']
    b['hb'] = b['half'] / b['mid'] * 1e4
    ok = (b['bid'] > 0) & (b['half'] / b['mid'] <= 0.02) & (b['half'] >= 0)
    t = load_bars(sym, 'TRADES'); t = t[t.index < WALL].copy(); t['seg'] = seg(t.index); t = t[t['seg'] != 'other']
    for s, g in b.groupby('seg'):
        gt = t[t['seg'] == s]
        print(f"{sym} {s}: BA bars {len(g)}, cycles {g['cycle'].nunique()}, fillable {100*ok[g.index].mean():.1f}%, half bp mean {g.loc[ok[g.index],'hb'].mean():.2f} median {g.loc[ok[g.index],'hb'].median():.2f} "
              f"p90 {g.loc[ok[g.index],'hb'].quantile(.9):.2f}; mid median {g['mid'].median():.2f} (p10 {g['mid'].quantile(.1):.2f}, p90 {g['mid'].quantile(.9):.2f}); "
              f"comm bp/side median {np.maximum(1, 0.005*10000/g['mid']).median():.2f} mean {np.maximum(1, 0.005*10000/g['mid']).mean():.2f}; TRADES count>=10 {100*(gt['count']>=10).mean():.1f}% >=50 {100*(gt['count']>=50).mean():.1f}%")
    print(f"  {sym} PRE half bp mean by year:", b[ok & b['seg'].str.startswith('PRE')].groupby(b[ok & b['seg'].str.startswith('PRE')].index.year)['hb'].mean().round(2).to_dict())
