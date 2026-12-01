"""V-0057 check (train TRADES only, volume/count): is the opening cross inside the 09:25 PRE bar?"""
import glob, os, pandas as pd
NY = 'America/New_York'; WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
for s in ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']:
    fs = sorted(glob.glob(os.path.expanduser(f'~/Data/tws_etf/{s}/SMART_TRADES/*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0]).drop_duplicates('ts')
    d['ts'] = pd.to_datetime(d.ts, utc=True).dt.tz_convert(NY); d = d[d.ts < WALL]
    hm = d.ts.dt.strftime('%H:%M'); v = d.groupby(hm).volume.median(); c = d.groupby(hm)['count'].median()
    print(s, 'median volume 09:15/09:20/09:25/09:30/09:35:', [int(v[x]) for x in ['09:15', '09:20', '09:25', '09:30', '09:35']],
          ' median count:', [int(c[x]) for x in ['09:20', '09:25', '09:30']])
