"""Minute log-return matrix: rows=days (same filter as panel_clean), cols = 09:31..15:59 + 'AUC' (15:59 last -> official close).
Missing minutes forward-filled (variance moves to next observed minute)."""
import numpy as np, pandas as pd, os
R = os.path.expanduser('~/Data/thetadata')
d = pd.read_parquet('panel_clean.parquet')
idx = pd.date_range('09:30', '15:59', freq='1min').strftime('%H:%M')
M, P = {}, {}
for day, settle in zip(d.date, d.settle):
    u = pd.read_csv(f'{R}/SPXW/underlying_1m/{day.year}/{day:%Y%m%d}.csv.gz', usecols=['timestamp', 'underlying_price'])
    u = u[u.underlying_price > 0]
    s = pd.Series(u.underlying_price.values, index=u.timestamp.str[11:16]).groupby(level=0).last().reindex(idx).ffill().bfill()
    P[day] = s.values
    r = np.log(s).diff().iloc[1:]
    M[day] = np.append(r.values, np.log(settle / s.iloc[-1]))
cols = list(idx[1:]) + ['AUC']
pd.DataFrame(M, index=cols).T.to_parquet('minret.parquet')
pd.DataFrame(P, index=list(idx)).T.to_parquet('minpx.parquet')
print(len(M))
