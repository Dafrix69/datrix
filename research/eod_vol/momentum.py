"""Gao-Han-Li-Zhou spec: first 30 min return (prev close->10:00) predicts last 30 min (15:30->close)? by VIX bucket."""
import numpy as np, pandas as pd, glob, os
R = os.path.expanduser('~/Data/thetadata')
d = pd.read_parquet('panel_clean.parquet').set_index('date')
d['prev_settle'] = pd.read_parquet('panel.parquet').set_index('date').settle.shift(1).reindex(d.index)
p10, p1530 = {}, {}
for day in d.index:
    u = pd.read_csv(f'{R}/SPXW/underlying_1m/{day.year}/{day:%Y%m%d}.csv.gz', usecols=['timestamp', 'underlying_price'])
    u = u[u.underlying_price > 0]; hm = u.timestamp.str[11:16]
    a = u[hm <= '10:00'].underlying_price; b = u[hm <= '15:30'].underlying_price
    p10[day] = a.iloc[-1] if len(a) else np.nan; p1530[day] = b.iloc[-1] if len(b) else np.nan
d['r1'] = np.log(pd.Series(p10) / d.prev_settle); d['rL'] = np.log(d.settle / pd.Series(p1530))
d = d.dropna(subset=['r1', 'rL'])
for b, g in d.groupby('bucket', observed=True):
    x, y = g.r1, g.rL; beta, a = np.polyfit(x, y, 1)
    res = y - (a + beta * x); se = np.sqrt((res**2).sum() / (len(g) - 2) / ((x - x.mean())**2).sum())
    print(f'{b:>6}  n={len(g):4d}  β={beta:+.3f}  t={beta/se:+.2f}  同向率={(np.sign(x)==np.sign(y)).mean():.0%}  R²={np.corrcoef(x,y)[0,1]**2:.3f}')
for per, g in [('2020', d[d.index.year == 2020]), ('2021-26', d[d.index.year > 2020])]:
    g = g[g.bucket == '>25']; x, y = g.r1, g.rL
    print(f'>25 {per}: n={len(g)} β={np.polyfit(x,y,1)[0]:+.3f} 同向率={(np.sign(x)==np.sign(y)).mean():.0%}')
