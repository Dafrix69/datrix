"""F-0090c 确认段, 只跑一次。python F0090_conf.py --locked    (先 python F0090_build.py conf --locked)"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from F0090_core import *
if '--locked' not in sys.argv: raise SystemExit('要 --locked')
flag = f'{OUT}/CONF_DONE_F0090c'
if os.path.exists(flag): raise SystemExit('确认段已跑过一次')
open(flag, 'w').write('1'); np.seterr(all='ignore'); pd.set_option('display.width', 250)
P = Panel('conf', warm=20); cc = P.c; q = P.qqq
b1 = np.full(cc.shape, np.nan); b1[:, 2:] = 1e4 * (cc[:, 1:-1] / cc[:, :-2] - 1); b1 = np.where(np.roll(P.v, 1, 1) > 0, b1, np.nan)
r1 = np.full_like(q, np.nan); r1[:, 1:] = 1e4 * np.log(q[:, 1:] / q[:, :-1])
S0, S1 = P.stock_fwd(0, 2), P.stock_fwd(1, 2)
D = P.frame(dict(br1=P.basket(b1), r1=r1, e0h2=P.basket(S0), e1h2=P.basket(S1), cost=P.basket_cost(S1))); D = D[(D.m >= 5) & (D.m <= 380)].reset_index(drop=True)
D.loc[D.date.isin(P.warm_days), ['e0h2', 'e1h2']] = np.nan                      # 预热天(发现段末 20 天)只供分位阈值
D['half'] = np.where(D.date <= SPLIT['conf'], 'H1', 'H2'); D['am'] = np.where(D.m < 150, 'am', 'pm')
x = D[~D.date.isin(P.warm_days)]; assert x.date.min() >= '20250602' and x.date.max() <= '20251031'      # 时间墙: 确认段
print('确认段', x.date.nunique(), '天', x.date.min(), x.date.max())
print(fe.report(fe.evaluate(D, 'br1', ['e0h2', 'e1h2'], part_cols=('half', 'am'))))
print('partial br1 | r1:', fe.partial(x, 'br1', ['r1'], 'e0h2'))
d = D.dropna(subset=['br1']).reset_index(drop=True); d['side'] = fe._buckets(d, 'br1', 5, 20); d = d[d.side.notna() & (d.side != 0) & ~d.date.isin(P.warm_days)]
print('多:', cl(d[d.side == 1].e0h2, d[d.side == 1].date), ' 空:', cl(-d[d.side == -1].e0h2, d[d.side == -1].date))
print('g 口径 ls:', cl(d.side * d.e1h2, d.date), ' 篮子成本', round(d.cost.mean(), 1), ' 净', round((d.side * d.e1h2 - d.cost).mean(), 2))
di = pd.Series(range(P.nd), index=P.days); ii = di[d.date].values; mm = d.m.values
for nm, ss in [('窄 4 只(发现段定)', ['OKLO', 'ALAB', 'CRDO', 'LITE']), ('IREN/RKLB/CLSK', ['IREN', 'RKLB', 'CLSK'])]:
    jj = [SYMS.index(s) for s in ss]; g_ = np.nanmean(S1[ii][:, :, jj][np.arange(len(ii)), mm], 1) * d.side.values; c = P.cost[ii][:, jj].mean(1)
    print(nm, 'g', cl(g_, d.date.values), '成本', round(c.mean(), 1), '净', round(np.nanmean(g_ - c), 2))
print('平均往返成本 bp:', pd.Series(np.nanmean(P.cost[len(P.warm_days):], 0), index=SYMS).round(1).to_dict())
