"""Direction of tail moves.
A) LETF/momentum: piece return vs day move 09:31->15:45 (β, month-block bootstrap CI), by era.
B) Month-end rebalancing: month-end tail vs month-to-date SPX return (pension rebalance predicts negative).
C) Pinning: does 15:45->close move toward the max-OI 0DTE strike within ±0.75% of the 15:45 price?"""
import numpy as np, pandas as pd, os
rng = np.random.default_rng(2); R = os.path.expanduser('~/Data/thetadata')
m = pd.read_parquet('minret.parquet'); px = pd.read_parquet('minpx.parquet'); d = pd.read_parquet('drivers_panel.parquet')
day = np.log(px['15:45'] / px['09:31'])
cs = lambda a, b: m[[c for c in m.columns if a < c <= b]].sum(axis=1)
pieces = {'15:45→15:50': cs('15:45', '15:50'), '15:50→15:51 失衡公布': m['15:51'],
          '15:51→15:59': cs('15:51', '15:59'), '15:59→收盘 竞价': m['AUC'], '15:45→收盘 合计': cs('15:45', '15:59') + m['AUC']}
def beta(x, y):
    df = pd.DataFrame({'x': x, 'y': y}).dropna(); mo = df.index.to_period('M'); ms = mo.unique()
    g = {k: np.where(mo == k)[0] for k in ms}; b0 = np.polyfit(df.x, df.y, 1)[0]
    B = [np.polyfit(df.x.values[ix], df.y.values[ix], 1)[0] for ix in
         (np.concatenate([g[k] for k in rng.choice(ms, len(ms))]) for _ in range(1000))]
    lo, hi = np.percentile(B, [2.5, 97.5])
    return f'{b0:+.4f} [{lo:+.4f},{hi:+.4f}]{"*" if lo > 0 or hi < 0 else ""}  同向{(np.sign(df.x)==np.sign(df.y)).mean():.0%}'
print('A) β(片段收益 ~ 09:31→15:45 收益)')
for era, msk in [('2020-21', m.index.year <= 2021), ('2022-26', m.index.year >= 2022), ('全部', m.index.year > 0)]:
    print(f'  [{era}] n={msk.sum()}')
    for k, v in pieces.items(): print(f'    {k:<16} {beta(day[msk], v[msk])}')
# B) month-end
me = d.index[d.month_end == 1]
first = px['09:31'].groupby(px.index.to_period('M')).first()
mtd = np.log(px.loc[me, '15:45'].values / first.loc[me.to_period('M')].values)
tail = pieces['15:45→收盘 合计'].loc[me]
print(f'\nB) 月末尾盘 ~ 当月至15:45收益: n={len(me)}  {beta(pd.Series(mtd, index=me), tail)}')
# C) pinning
rows = []
for dt in m.index[m.index >= '2022-05-02']:
    f = f'{R}/SPXW/oi/{dt.year}/{dt:%Y%m%d}.csv.gz'
    if not os.path.exists(f): continue
    o = pd.read_csv(f, usecols=['expiration', 'strike', 'open_interest'])
    o = o[o.expiration == dt.strftime('%Y-%m-%d')].groupby('strike').open_interest.sum()
    p0 = px.loc[dt, '15:45']; o = o[np.abs(o.index.values - p0) <= p0 * .0075]
    if o.empty or o.max() == 0: continue
    K = o.idxmax(); dist = K - p0
    if abs(dist) < 1: continue
    close = p0 * np.exp(pieces['15:45→收盘 合计'].loc[dt])
    rows.append(dict(date=dt, dist=dist, move=close - p0, toward=np.sign(dist) * (close - p0), frac=(close - p0) / dist))
c = pd.DataFrame(rows).set_index('date')
def ci(s):
    mo = s.index.to_period('M'); ms = mo.unique(); g = {k: s.values[mo == k] for k in ms}
    B = [np.mean(np.concatenate([g[k] for k in rng.choice(ms, len(ms))])) for _ in range(2000)]
    return f'{s.mean():+.2f} [{np.percentile(B,2.5):+.2f},{np.percentile(B,97.5):+.2f}]'
print(f'\nC) 向 0DTE 最大 OI 行权价(±0.75%内)移动的点数: n={len(c)}  均值 {ci(c.toward)}  '
      f'朝向率 {(c.toward>0).mean():.1%}  距离中位数 {c.dist.abs().median():.1f} 点')
for lo, hi in [(1, 5), (5, 10), (10, 20), (20, 60)]:
    s = c[(c.dist.abs() >= lo) & (c.dist.abs() < hi)].toward
    print(f'   距离 {lo:>2}-{hi:<2} 点 n={len(s):4d}  朝向点数 {ci(s)}  朝向率 {(s>0).mean():.0%}')
c.to_parquet('pin_panel.parquet')
