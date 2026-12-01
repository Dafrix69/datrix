"""F-0064 次要口径(固定比例基准)的分年, 只作描述; 发现段。重用 F0060_eval.py 的状态机(作为模块执行 disc)。"""
import sys, os, runpy, io, contextlib
import numpy as np, pandas as pd
sys.argv = ['F0060_eval.py', 'disc']                                   # 时间墙: 发现段
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path(os.path.join(os.path.dirname(__file__), 'F0060_eval.py'))
P, R, ev, n, days = g['P'], g['R'], g['ev'], g['n'], g['days']; yr = pd.Series(days[ev]).str[:4].values
assert days[ev].min() >= '20230703' and days[ev].max() <= '20250630'
for nm in ('F-0064a', 'F-0064b'):
    pos = g['VAR'][nm](); gross = (pos * R).sum(axis=1); sides = np.abs(np.diff(np.concatenate([np.zeros((n, 1)), pos], axis=1), axis=1)).sum(axis=1)
    f = (pos[:, 5:390] == 1).mean(axis=1); r = (P[:, 390] / P[:, 5] - 1) * 1e4
    fbar = pd.Series(np.where(np.arange(n) >= 14, f, np.nan)).shift(1).rolling(20, min_periods=5).mean().values
    x = (gross - 0.2 * sides - fbar * r)[ev]; ok = np.isfinite(x); x, y = x[ok], yr[ok]
    print(nm, f'固定比例基准下超额净 {x.mean():+.2f} (t {x.mean()/x.std(ddof=1)*np.sqrt(len(x)):+.2f}, {len(x)} 天); 分年', {k: round(x[y == k].mean(), 2) for k in sorted(set(y))},
          f'; 去掉最好 5 天 {np.sort(x)[:-5].mean():+.2f}; f̄ 均值 {np.nanmean(fbar[ev]):.3f}')
