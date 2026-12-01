"""F-0060..F-0064 共用面板: 分钟价 (只读复用 d3/px_<seg>.parquet, 由 F0030_build.py 从 underlying_1m 建) + 5 分钟 K 线累计 VWAP。不算任何收益。
    python F0060_build.py disc    # 发现段 2023-07-03..2025-06-30
    python F0060_build.py conf    # 发现段最后 40 个交易日(预热) + 确认段 2025-07-01..2026-11-05; 定型之后才跑
输出 ~/Data/fopt_cache/miner/d6/vw_<seg>.parquet: date × g (g = 5, 10, ..., 390), vw[g] = 起始时间 < 09:30+g 的全部 5 分钟 K 线的 Σ(wap×volume)/Σvolume
     (g 时刻这些 K 线都已收盘); day_<seg>.parquet: open_bar, nbar, half
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import bars, CACHE

SEG = sys.argv[1]; D3 = os.path.join(CACHE, 'miner', 'd3'); OUT = os.path.join(CACHE, 'miner', 'd6')
px = pd.read_parquet(f'{D3}/px_{SEG}.parquet')
if SEG == 'disc':
    px = px[(px.index >= '20230703') & (px.index <= '20250630')]            # 时间墙: 发现段
else:
    px = px[(px.index >= '20230703') & (px.index <= '20261105')]            # 时间墙: 发现段末 40 天预热 + 确认段
    assert (px.index <= '20250630').sum() == 40
b = bars('QQQ'); b = b[b.exch == 'SMART']
b = b.assign(date=b.index.strftime('%Y%m%d'), m=b.index.hour * 60 + b.index.minute - 570)
b = b[b.date.isin(px.index) & (b.m >= 0) & (b.m < 390)]                     # 时间墙: 只取本段价格面板里的日期
vw, day = {}, []
for d, g in b.groupby('date'):
    g = g.sort_values('m'); v = g.volume.values.astype(float)
    cv = np.cumsum(g.wap.values * v) / np.maximum(np.cumsum(v), 1)
    row = np.full(78, np.nan)
    for j, gg in enumerate(range(5, 391, 5)):
        k = (g.m.values < gg).sum(); row[j] = cv[k - 1] if k else np.nan
    vw[d] = row
    day.append(dict(date=d, open_bar=g.open.iloc[0] if g.m.iloc[0] == 0 else np.nan, nbar=len(g), ngrid=g.m.nunique(),
                    half=bool(v[g.m >= 215].sum() < 0.1 * v[g.m < 210].sum())))
vw = pd.DataFrame(vw).T; vw.columns = [str(x) for x in range(5, 391, 5)]
day = pd.DataFrame(day).set_index('date')
vw.to_parquet(f'{OUT}/vw_{SEG}.parquet'); day.to_parquet(f'{OUT}/day_{SEG}.parquet')
d3 = pd.read_parquet(f'{D3}/day_{SEG}.parquet')
cols = [f'vwap{m}' for m in range(30, 391, 30)]
e = (vw[[c[4:] for c in cols]].values - d3.reindex(vw.index)[cols].values)
print(SEG, 'vw', vw.shape, vw.index[0], vw.index[-1], '| 与 d3 的 30 分钟 VWAP 最大差', np.nanmax(np.abs(e)), '| 半天', list(day.index[day.half]), '| nbar!=78', day[(day.nbar != 78) & ~day.half].nbar.to_dict(),
      '| px 有而 K 线没有的天', sorted(set(px.index) - set(vw.index)))
x = px.reindex(vw.index); dev = (x[vw.columns].values / vw.values - 1) * 1e4
print('P(g)/VWAP(g) − 1 (bp) 的 |.| 分位 50/90/99:', np.nanpercentile(np.abs(dev), [50, 90, 99]).round(1))
