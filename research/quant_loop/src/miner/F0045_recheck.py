"""复核 F-0045 (= F-0040a) 与 F-0016 (= F-0013b): 闸门见 FACTORS.md「复核（2026-11-26）」。
    python F0045_recheck.py disc | conf
只读 d4 观测面板里闸门列出的列。确认段面板含确认段之前约 20 天的预热行(分桶用), 出数前按确认段过滤。
"""
import os, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import _cluster, _buckets, partial
D4 = os.path.expanduser('~/Data/fopt_cache/miner/d4'); SEG = dict(disc=('20230703', '20250630'), conf=('20250701', '20261105'))
mode = sys.argv[1]; lo, hi = SEG[mode]
COLS = ['date', 'T', 'F-0040a', 'F-0013b', 'F-0041a', 'F-0044a', 'rv15xx', 'rvp15x', 'absr5', 'rvp15xx', 'st_real', 'st_mid']
d = pd.read_parquet(os.path.join(D4, f'obs_{mode}.parquet'), columns=COLS)
d = d[d.date <= hi].sort_values(['date', 'T']).reset_index(drop=True)          # 时间墙上界; 下界在分桶之后
print(mode, '面板', d.date.min(), d.date.max(), '| 本段', lo, hi)
K = ['rvp15x', 'absr5', 'rvp15xx', 'F-0041a', 'F-0044a']
for new, old, known in (('F-0045', 'F-0040a', K + ['F-0013b']), ('F-0016', 'F-0013b', K)):
    g = d.dropna(subset=[old]).reset_index(drop=True); g['side'] = _buckets(g, old, 5, 20); g = g.dropna(subset=['side'])
    g = g[(g.date >= lo) & (g.date <= hi)].reset_index(drop=True)             # 本段
    ls = np.where(g.side != 0, g.side * g.rv15xx, np.nan); m, se, t, n = _cluster(ls, g.date.values)
    yr = {y: round(float(np.nanmean(np.where(x.side != 0, x.side * x.rv15xx, np.nan))), 4) for y, x in g.groupby(g.date.str[:4])}
    pc = partial(g, old, known, 'rv15xx')
    out = [f'{new} (= {old}) {g.date.nunique()} 天 {len(g)} 观测', f'  闸1 主统计量 ls_mean(rv15xx) = {m:+.4f}  t {t:.2f}  n_ext {n}  分年 {yr}',
           f"  闸2 增量 partial(K) = {pc['ic']:+.4f}  t {pc['ic_t']:.2f}  n {pc['n']}"]
    for y in ('st_real', 'st_mid'):
        a, b = g[g.side == 1][['date', y]].dropna(), g[g.side == -1][['date', y]].dropna()
        inf = pd.concat([(a[y] - a[y].mean()) / len(a), -(b[y] - b[y].mean()) / len(b)]); se2 = np.sqrt((inf.groupby(pd.concat([a.date, b.date]).values).sum() ** 2).sum())
        out.append(f'  闸3 跨式 {y}: 高 {a[y].mean():+.2f} 低 {b[y].mean():+.2f} 差 {a[y].mean() - b[y].mean():+.2f} 美元/组 (t {(a[y].mean() - b[y].mean()) / se2:.2f})')
    print('\n'.join(out))
