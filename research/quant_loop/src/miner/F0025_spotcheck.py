"""F-0025 抽查: 结构数、爆量占比、3 根爆量 K 线的原始行与手算。发现段。"""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import bars
x = pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d2/F0025_disc.parquet'))
x = x[(x.date >= '20230703') & (x.date <= '20250630')]                              # 发现段
print('待命 K 线', len(x), '| 不同的 (日, 急跌低点 e, 方向) 结构数', x.groupby(['date', 'e', 'dir']).ngroups, '| 有结构的天数', x.date.nunique())
b = bars('QQQ'); b = b[b.exch == 'SMART']; b['date'] = b.index.strftime('%Y%m%d'); b['m'] = b.index.hour * 60 + b.index.minute
b = b[(b.date >= '20230703') & (b.date <= '20250630') & (b.m >= 570) & (b.m < 960)].copy()   # 发现段, 常规时段
b = b[b.groupby('date').m.transform('size') == 78]; b['slot'] = (b.m - 570) // 5
V = b.pivot(index='date', columns='slot', values='volume')
b['v20'] = b.volume.rolling(20).mean().shift(1)
print('全部常规时段 K 线', len(b), '| 字面 3 倍爆量占比', round((b.volume >= 3 * b.v20).mean(), 4),
      '| 其中 09:30 那根', int(((b.volume >= 3 * b.v20) & (b.slot == 0)).sum()), '15:55 那根', int(((b.volume >= 3 * b.v20) & (b.slot == 77)).sum()),
      '| 其余时刻', int(((b.volume >= 3 * b.v20) & (b.slot > 0) & (b.slot < 77)).sum()))
print(x[x.a == 1].to_string())
for _, r in x[x.a == 1].iloc[[0, 3, 6]].iterrows():
    g = b[b.date == r.date].reset_index(); j, e = int(r.j), int(r.e); days = list(V.index); k = days.index(r.date)
    sm = V.iloc[k - 20:k]                                                             # 此前 20 天同一时刻
    allb = b.reset_index(); pos = allb.index[(allb.date == r.date) & (allb.slot == j)][0]
    prev = allb.iloc[pos - 20:pos]; xprev = [pv / V.iloc[days.index(pd_) - 20:days.index(pd_)][ps].mean() for pv, pd_, ps in zip(prev.volume, prev.date, prev.slot)]
    xj = g.volume[j] / sm[j].mean()
    print(f"\n### {r.date} dir={int(r.dir)} e={e} ({g.ts[e].strftime('%H:%M')}) 爆量 K 线 j={j} ({g.ts[j].strftime('%H:%M')})")
    print(g.loc[e - 6:j + 3, ['ts', 'open', 'high', 'low', 'close', 'volume']].to_string())
    print(f"手算: volume {g.volume[j]:.0f} ÷ 同一时刻 20 天均量 {sm[j].mean():.0f} = x {xj:.2f}; 此前 20 根 x 均值 {np.mean(xprev):.2f}; 比值 {xj/np.mean(xprev):.2f} (≥ 3 → 爆量) | "
          f"字面: ÷ 此前 20 根均量 {prev.volume.mean():.0f} = {g.volume[j]/prev.volume.mean():.2f} | f15 手算 {1e4*r.dir*np.log(g.close[j+3]/g.close[j]):+.2f} 表 {r.f15:+.2f}")
