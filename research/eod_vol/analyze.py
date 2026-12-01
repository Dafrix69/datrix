"""Tail (15:45->official close) variance share and direction by VIX bucket.
Bucket on prior-day VIX close (known before the session). Month-block bootstrap CIs (high VIX clusters)."""
import numpy as np, pandas as pd
rng = np.random.default_rng(0)
d = pd.read_parquet('panel.parquet')
t = pd.read_parquet('../spx_fly/data/tws/vix_1d.parquet'); t['date'] = pd.to_datetime(t.date)
d = d.merge(t, on='date', how='left'); d['vix'] = d.vix_close.fillna(d.vix)  # TWS where it exists
d['vix_prev'] = d.vix.shift(1)
d = d[d.rv_1500_1530 > 0].dropna(subset=['vix_prev']).copy()   # drop 12 half days
d['bucket'] = pd.cut(d.vix_prev, [0, 15, 20, 25, 100], labels=['<15', '15-20', '20-25', '>25'])
d['month'] = d.date.dt.to_period('M')
NAIVE = 15 / 390
ann = lambda v: np.sqrt(v * 252) * 100

def share(g, col): return g[col].sum() / g.rv_day.sum()   # ratio of sums (variance-weighted)
def boot(g, f, n=2000):
    months = g.month.unique(); idx = {m: g[g.month == m] for m in months}
    v = [f(pd.concat([idx[m] for m in rng.choice(months, len(months))])) for _ in range(n)]
    return np.percentile(v, [2.5, 97.5])

print(f'days {len(d)}  {d.date.min().date()}..{d.date.max().date()}  naive 15-min share {NAIVE:.1%}\n')
rows = []
for b, g in d.groupby('bucket', observed=True):
    lo, hi = boot(g, lambda x: share(x, 'rv_tail'))
    same = np.sign(g.ret_tail) == np.sign(g.ret_day_to1545)
    beta = np.polyfit(g.ret_day_to1545, g.ret_tail, 1)[0]
    rows.append({'VIX前收': b, '天数': len(g),
        '全天年化波动%': round(ann(g.rv_day.mean()), 1),
        '尾盘15分钟年化%': round(ann(g.rv_tail.mean() * 390 / 15), 1),
        '尾盘占全天方差': f'{share(g,"rv_tail"):.1%} [{lo:.1%},{hi:.1%}]',
        '倍数(vs 1/26)': round(share(g, 'rv_tail') / NAIVE, 2),
        '15:30-45占比': f'{share(g,"rv_1530_1545"):.1%}',
        '15:50-收盘占比': f'{share(g,"rv_1550_close"):.1%}',
        '开盘30分钟占比': f'{share(g,"rv_first30"):.1%}',
        '尾盘同向率': f'{same.mean():.0%}',
        '尾盘β(对开盘→15:45)': round(beta, 3)})
print(pd.DataFrame(rows).to_string(index=False))

# difference >25 vs 15-25 in tail share, bootstrap
hi_ = d[d.bucket == '>25']; mid = d[d.bucket.isin(['15-20', '20-25'])]
diff = lambda: None
ms_h, ms_m = hi_.month.unique(), mid.month.unique()
v = []
for _ in range(2000):
    a = pd.concat([hi_[hi_.month == m] for m in rng.choice(ms_h, len(ms_h))])
    c = pd.concat([mid[mid.month == m] for m in rng.choice(ms_m, len(ms_m))])
    v.append(share(a, 'rv_tail') - share(c, 'rv_tail'))
print(f'\n尾盘占比差 (>25 减 15-25): {share(hi_,"rv_tail")-share(mid,"rv_tail"):+.2%}  95%CI {np.percentile(v,2.5):+.2%}..{np.percentile(v,97.5):+.2%}')

# per-day median share (robust to single huge days)
print('\n逐日尾盘占比中位数:', d.groupby('bucket', observed=True).apply(lambda g: (g.rv_tail / g.rv_day).median()).round(4).to_dict())

# control for the day's move: does VIX still matter given |open->15:45|?
import numpy.linalg as la
d['ls'] = np.log(d.rv_tail / d.rv_day); d = d[np.isfinite(d.ls)]
X = np.column_stack([np.ones(len(d)), (d.vix_prev > 25).astype(float), np.abs(d.ret_day_to1545) * 100])
coef = la.lstsq(X, d.ls, rcond=None)[0]
print(f'\nlog(尾盘占比) ~ VIX>25 + |开盘→15:45|%: 系数 VIX>25 {coef[1]:+.3f}, |move| {coef[2]:+.3f}')

# by year for >25 (is it all 2020?)
print('\n>25 按年:'); print(hi_.groupby(hi_.date.dt.year).apply(lambda g: pd.Series({'天数': len(g), '尾盘占比': round(share(g, 'rv_tail'), 4), '同向率': round((np.sign(g.ret_tail) == np.sign(g.ret_day_to1545)).mean(), 2)})).to_string())
d.to_parquet('panel_clean.parquet')
