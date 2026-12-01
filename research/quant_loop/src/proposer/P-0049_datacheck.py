"""P-0049 data availability check, run BEFORE the spec was frozen. No deviation s, no returns.
Reports: joint BID_ASK coverage of SOXL & SOXS per session, half-spread stats, TRADES-vs-BID_ASK scale consistency at 15:55,
number of cycles, half-day detection."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from levetf_common import load_bars, WALL
pd.set_option('display.width', 250)
D = {}
for s in ('SOXL', 'SOXS'):
    ba = load_bars(s, 'BID_ASK'); ba = ba[ba.index < WALL]          # time wall (also inside load_bars)
    tr = load_bars(s, 'TRADES'); tr = tr[tr.index < WALL]           # time wall
    D[s] = (ba, tr)
    ba = ba.assign(hbp=ba['half'] / ba['mid'] * 1e4, ok=(ba['bid'] > 0) & (ba['half'] / ba['mid'] <= 0.02) & (ba['ask'] >= ba['bid']))
    print(s, 'BID_ASK bars', len(ba), ba.index.min(), ba.index.max(), 'cycles', ba['cycle'].nunique())
    print(ba.groupby('sess').agg(bars=('ok', 'size'), ok=('ok', 'mean'), h_med=('hbp', 'median'), h_mean=('hbp', 'mean'), h_p90=('hbp', lambda x: x.quantile(.9))).round(2).to_string())
    a = tr[(tr.index.hour == 15) & (tr.index.minute == 55)]['close']; b = ba[(ba.index.hour == 15) & (ba.index.minute == 55)]['mid']
    j = pd.concat([a, b], axis=1, join='inner'); rr = (j['close'] / j['mid'] - 1) * 1e4
    print(' 15:55 TRADES close vs BID_ASK mid (bp): n', len(rr), 'median', round(rr.median(), 2), 'p1', round(rr.quantile(.01), 1), 'p99', round(rr.quantile(.99), 1), 'max|.|', round(rr.abs().max(), 1))
    v = tr[(tr.index.hour == 15) & (tr.index.minute == 55)]['volume']; v13 = tr[(tr.index.hour == 12) & (tr.index.minute == 55)]['volume']
    jj = pd.concat([v, v13], axis=1, keys=['v1555', 'v1255'], join='inner'); jj['ratio'] = jj['v1555'] / jj['v1255']
    print(' lowest 15:55/12:55 volume ratios (half-day candidates):'); print(jj.sort_values('ratio').head(8).round(3).to_string())
jb = D['SOXL'][0].join(D['SOXS'][0], lsuffix='_L', rsuffix='_S', how='outer')
jb['both'] = jb['mid_L'].notna() & jb['mid_S'].notna()
jb['sess'] = jb['sess_L'].fillna(jb['sess_S'])
print('joint coverage by session:'); print(jb.groupby('sess')['both'].agg(['size', 'mean']).round(4).to_string())
jb['sumspread_bp'] = (2 * jb['half_L'] / jb['mid_L'] + 2 * jb['half_S'] / jb['mid_S']) * 1e4
print('sum of the two full spreads (bp) by session:'); print(jb[jb['both']].groupby('sess')['sumspread_bp'].describe(percentiles=[.25, .5, .75, .9, .99]).round(1).to_string())
