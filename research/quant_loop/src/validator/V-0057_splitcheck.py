"""V-0057 data check (no returns): does TWS TRADES volume step at split / reverse-split dates?
Uses only volume, count, wap (no price changes, no BID_ASK). Reads through 2026-11-06."""
import os, glob, sys
import numpy as np, pandas as pd
ROOT = os.path.expanduser('~/Data/tws_etf'); NY = 'America/New_York'
END = pd.Timestamp('2026-11-07 00:00', tz=NY)
for sym in ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']:
    fs = sorted(glob.glob(os.path.join(ROOT, sym, 'SMART_TRADES', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0]).drop_duplicates('ts')
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(NY); d = d[d.ts < END].set_index('ts').sort_index()
    m = d.index.hour * 60 + d.index.minute
    day = d.index.tz_localize(None).normalize()
    rth = (m >= 570) & (m < 960); pre = (m >= 240) & (m < 570)
    g = pd.DataFrame({'vol': d.volume[rth].groupby(day[rth]).sum(), 'cnt': d['count'][rth].groupby(day[rth]).sum(),
                      'dol': (d.volume * d.wap)[rth].groupby(day[rth]).sum(), 'pre': d.volume[pre].groupby(day[pre]).sum(),
                      'precnt': d['count'][pre].groupby(day[pre]).sum(), 'px': d.wap[rth].groupby(day[rth]).median()})
    g['vpc'] = g.vol / g.cnt; g['ppc'] = g.pre / g.precnt
    lv = np.log(g['vpc'])
    # step statistic: log median of next 10 days minus prev 10 days
    step = lv.rolling(10).median().shift(-10) - lv.rolling(10).median()
    top = step.abs().sort_values(ascending=False).head(4)
    print(sym, 'largest steps in log(vol/count) RTH:', ', '.join(f'{i.date()} x{np.exp(step[i]):.2f}' for i in top.index))
    for i in top.index[:2]:
        w = g.loc[i - pd.Timedelta(days=10): i + pd.Timedelta(days=14), ['vol', 'cnt', 'vpc', 'pre', 'precnt', 'ppc', 'px']]
        print(w.round(1).to_string())
