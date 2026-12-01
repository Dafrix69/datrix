"""Adversarial checks on the 15:50 follow rule picked on train (imp window 0s, enter +5s, exit 15:54:59, |imp|>=2.25)."""
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore'); rng = np.random.default_rng(5)
es = pd.read_parquet('sec_es_wide.parquet').sort_index(); n = len(es); te = es.index[n // 2:]
imp = es['15:50:00'] - es['15:49:59']
def pnl(k='15:50:05', ex='15:54:59', thr=2.25, idx=es.index):
    m = imp.loc[idx].abs() >= thr; return (np.sign(imp) * (es[ex] - es[k])).loc[idx][m]
x = pnl(idx=te) - 0.35
print(f'1) 测试期 n={len(x)} 均值 {x.mean():+.2f} 中位 {x.median():+.2f}  去掉最好 3 笔均值 {x.sort_values().iloc[:-3].mean():+.2f}  最好 3 笔 {x.nlargest(3).round(1).tolist()}')
print('   按月:', (x.groupby(x.index.to_period("M")).agg(["count","mean"]).round(2)).to_dict("index"))
B = np.array([rng.choice(x.values, len(x)).mean() for _ in range(20000)]); print(f'   单边 bootstrap p(均值≤0) = {(B<=0).mean():.4f};  Bonferroni×168 = {min(1,(B<=0).mean()*168):.3f}')
# sign-flip permutation: random direction instead of following impulse
g = (np.sign(imp) * (es['15:54:59'] - es['15:50:05'])).loc[te][imp.loc[te].abs() >= 2.25]
perm = [np.mean(g.abs().values * rng.choice([-1, 1], len(g)) * np.sign(g.values) * np.sign(g.values)) for _ in range(1)]
print('\n2) 相邻参数(测试期净值, 成本 0.35):')
rows = {}
for k in ['15:50:01', '15:50:02', '15:50:03', '15:50:05', '15:50:10', '15:50:30']:
    rows[k] = {ex: round((pnl(k, ex, 2.25, te) - .35).mean(), 2) for ex in ['15:51:00', '15:52:00', '15:53:00', '15:54:59', '15:57:00', '15:59:59']}
print(pd.DataFrame(rows).T.to_string())
print('   门槛:', {t: (len(pnl(thr=t, idx=te)), round((pnl(thr=t, idx=te) - .35).mean(), 2)) for t in [0.25, 1, 1.5, 2.25, 3, 4]})
print('   全 195 天, 门槛 2.25:', len(pnl()), round((pnl() - .35).mean(), 2))
# 3) independent: 7 years of SPX minute data (2020-01..2026-11-05). impulse = minute 15:50-15:51 (label 15:51); continuation 15:51->15:55 (labels 15:52..15:55)
m = pd.read_parquet('minret.parquet'); px = pd.read_parquet('minpx.parquet')
i1 = m['15:51']; c = m[['15:52', '15:53', '15:54', '15:55']].sum(axis=1)
mid = np.sqrt((m[[cc for cc in m.columns if '10:30' < cc <= '15:00']] ** 2).mean(axis=1))
print('\n3) 7 年 SPX 分钟线: 15:50→15:51 方向 对 15:51→15:55 (点)')
for nm, msk in [('全部', i1.abs() > 0), ('|冲击|≥2×午盘σ', i1.abs() >= 2 * mid), ('|冲击|≥3×午盘σ', i1.abs() >= 3 * mid)]:
    for era, e in [('2020-21', m.index.year <= 2021), ('2022-24', (m.index.year >= 2022) & (m.index.year <= 2024)), ('2025-26', m.index.year >= 2025)]:
        s = (np.sign(i1) * c * px['15:51'])[msk & e]
        b = [rng.choice(s.values, len(s)).mean() for _ in range(2000)]
        print(f'   {nm:<14} {era}: n={len(s):4d}  顺向收益 {s.mean():+.2f} 点 [{np.percentile(b,2.5):+.2f},{np.percentile(b,97.5):+.2f}]  同向 {(s>0).mean():.0%}')
