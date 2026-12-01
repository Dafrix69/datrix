"""F-0044a / 跨式的两项补充检查, 只读发现段 (obs_disc.parquet): (1) 行权价网格污染: 把 |off| 及其 5 分钟变化加进 K8; (2) 跨式缺失与「bid 为 0 按 0 卖出」的敏感性。"""
import os, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import F0040_robust as R
from factor_eval import _buckets
d = R.load('disc'); assert d.date.max() <= '20250630' and d.date.min() >= '20230703'       # 发现段
d['aoff'] = d.off.abs(); d['daoff'] = d.aoff - d.groupby('date').aoff.shift(1)
K8 = ['rvp15x', 'absr5', 'F-0013b', 'rvp15xx', 'rvp5', 'rvp30', 'absr1', 'rvd', 'T']
for y in ('rv15xx', 'rv15x'):
    a = R.partial(d.dropna(subset=['daoff']), 'F-0044a', K8, y); b = R.partial(d, 'F-0044a', K8 + ['aoff', 'daoff'], y)
    print(f'F-0044a K8 -> {y}: {a[0]:+.4f} (t {a[1]:.2f});  K8 + |off| + Δ|off|: {b[0]:+.4f} (t {b[1]:.2f})')
print('F-0044a 与 |off|、Δ|off| 的秩相关', d[['F-0044a', 'aoff', 'daoff']].corr(method='spearman').iloc[0, 1:].round(3).to_dict())
for half, lab in ((d['T'] < 720, '上午'), (d['T'] >= 720, '下午')):
    b = R.partial(d[half], 'F-0044a', K8 + ['aoff', 'daoff'], 'rv15xx'); print(f'  {lab}: {b[0]:+.4f} (t {b[1]:.2f})')
# 跨式缺失
for nm in ('F-0041a', 'F-0044a'):
    g = d.dropna(subset=[nm]).reset_index(drop=True); g['side'] = _buckets(g, nm, 5, 20); g = g.dropna(subset=['side'])
    print(nm, '跨式缺失占比: 高组 %.4f 低组 %.4f' % (g[g.side == 1].st_real.isna().mean(), g[g.side == -1].st_real.isna().mean()),
          ' 缺失时点里 T>=15:00 的占比 %.2f' % (g[g.st_real.isna() & (g.side != 0)]['T'] >= 900).mean())
