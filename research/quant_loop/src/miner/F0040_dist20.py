"""F-0040: 发现段连续 20 天上只看点差 / 报价量的分布 (不读任何未来收益或波动), 用来在跑数前定定义。"""
import os, glob, numpy as np, pandas as pd
Q = os.path.expanduser('~/Data/fopt_cache/miner/d4/q')
fs = [f for f in sorted(glob.glob(Q + '/*.parquet')) if '20230703' <= os.path.basename(f)[:8] <= '20250630'][200:220]   # 发现段
print(os.path.basename(fs[0]), os.path.basename(fs[-1]))
d = pd.concat([pd.read_parquet(f).assign(date=os.path.basename(f)[:8]) for f in fs]); d = d[d.m >= 575]
d['sp'] = d.ask - d.bid; d['mid'] = (d.ask + d.bid) / 2
print('bid_condition', d.bc.value_counts().to_dict(), 'ask_condition', d.ac.value_counts().to_dict())
print('strike step 分布', pd.Series(np.diff(np.sort(d[d.date == d.date.iloc[0]].K.unique()))).value_counts().to_dict())
print('bid=0 %.4f  ask=0 %.4f  交叉 %.4f  锁定 %.4f' % ((d.bid == 0).mean(), (d.ask == 0).mean(), (d.ask < d.bid).mean(), ((d.ask == d.bid) & (d.bid > 0)).mean()))
d['otm'] = ((d.cp == 1) & (d.k >= 0)) | ((d.cp == -1) & (d.k <= 0))
g = d[(d.bid > 0) & (d.ask > d.bid)]
print('点差(分) 按档位 k × C/P 的中位数 / 均值 / ≥2 分占比')
t = g.assign(c=(g.sp * 100).round()).groupby(['k', 'cp']).c.agg(['median', 'mean', lambda x: (x >= 2).mean()]); print(t.unstack().round(2).to_string())
print('bid=0 占比按档位'); print(d.assign(z=d.bid == 0).groupby(['k', 'cp']).z.mean().unstack().round(3).to_string())
print('报价量 bsz+asz 中位数按档位'); print(g.assign(z=g.bsz + g.asz).groupby(['k', 'cp']).z.median().unstack().to_string())
# 候选聚合: 价外一侧 k=0..4 (call k>=0, put k<=0), 共 10 个合约
o = g[g.otm & (g.k.abs() <= 4)]
a = o.groupby(['date', 'm']).agg(n=('sp', 'size'), spc=('sp', lambda x: x.mean() * 100), w2=('sp', lambda x: (x > 0.015).mean()), mid=('mid', 'sum'), sz=('bsz', 'sum'), sz2=('asz', 'sum'))
a['rel'] = a.spc / 100 * a.n / a.mid; a['size'] = a.sz + a.sz2
print('每分钟合格合约数', a.n.value_counts().sort_index().to_dict())
print(a[['spc', 'w2', 'rel', 'size', 'mid']].describe(percentiles=[.05, .25, .5, .75, .95, .99]).round(3).to_string())
a = a.reset_index(); a['hh'] = a.m // 30 * 30
print('按半小时的中位数'); print(a.groupby('hh')[['spc', 'w2', 'rel', 'size', 'mid']].median().round(3).to_string())
print('秩相关 (全部分钟)'); print(a[['spc', 'w2', 'rel', 'size', 'mid']].corr(method='spearman').round(2).to_string())
# 减同一时刻(20 天内)的中位数后的相关, 和 1 分钟 / 5 分钟自相关
for c in ['spc', 'w2', 'rel', 'size', 'mid']: a[c + '_x'] = a[c] / a.groupby('m')[c].transform('median')
print('除以同一时刻中位数后的秩相关'); print(a[[c + '_x' for c in ['spc', 'w2', 'rel', 'size', 'mid']]].corr(method='spearman').round(2).to_string())
for c in ['spc_x', 'size_x', 'w2_x']:
    w = a.pivot(index='m', columns='date', values=c); print(c, '自相关 lag1 %.2f lag5 %.2f lag30 %.2f' % tuple(np.nanmean([w[x].autocorr(l) for x in w]) for l in (1, 5, 30)),
          ' 日间: 日中位数的变异系数 %.2f, 日内(除以日中位数后)的 p50/p90/p99 = %s' % (w.median().std() / w.median().mean(), np.round(np.nanquantile((w / w.median()).values, [.5, .9, .99]), 2)))
