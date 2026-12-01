"""V-0057 calendar check (volume only, no returns): find early-close days = RTH volume after 13:00 ~ 0."""
import os, glob
import numpy as np, pandas as pd
ROOT = os.path.expanduser('~/Data/tws_etf'); NY = 'America/New_York'
fs = sorted(glob.glob(os.path.join(ROOT, 'TQQQ', 'SMART_TRADES', '*.parquet')))
d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0]).drop_duplicates('ts')
d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(NY); d = d[d.ts < pd.Timestamp('2026-11-07', tz=NY)].set_index('ts').sort_index()
m = d.index.hour * 60 + d.index.minute; day = d.index.tz_localize(None).normalize()
rth = (m >= 570) & (m < 960)
am = d.volume[rth & (m < 780)].groupby(day[rth & (m < 780)]).sum(); pm = d.volume[rth & (m >= 780)].groupby(day[rth & (m >= 780)]).sum()
nb = d.volume[rth].groupby(day[rth]).size()
r = (pm / am).reindex(am.index).fillna(0)
print('days where RTH volume after 13:00 < 10% of before:'); print(pd.DataFrame({'ratio': r, 'bars': nb})[r < 0.1].to_string())
for x in ['2025-11-26', '2025-11-28', '2025-12-24', '2025-12-26', '2026-07-02', '2026-07-03', '2026-07-06', '2026-11-03']:
    t = pd.Timestamp(x); print(x, 'bars', nb.get(t, 0), 'pm/am', round(r.get(t, np.nan), 3))
# weekday holidays missing (business days without RTH bars)
bd = pd.bdate_range('2023-08-01', '2026-11-06'); miss = [x.date() for x in bd if x not in nb.index]
print('weekdays without RTH bars:', miss)
