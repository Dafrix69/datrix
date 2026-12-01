"""F-0090 (滞后) 与 F-0094 (高 beta 5 只)。python F0090_eval.py disc | conf --locked [--variants a,b]"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from F0090_core import *

seg = sys.argv[1]
if seg == 'conf':
    if '--locked' not in sys.argv: raise SystemExit('确认段要 --locked')
    flag = f'{OUT}/CONF_DONE_F0090'
    if os.path.exists(flag): raise SystemExit('确认段已跑过一次')
    open(flag, 'w').write('1')
VAR = sys.argv[sys.argv.index('--variants') + 1].split(',') if '--variants' in sys.argv else ['a', 'b']
P = Panel(seg, warm=20 if seg == 'conf' else None)
pd.set_option('display.width', 250); np.seterr(all='ignore')
q = P.qqq; r1 = np.full_like(q, np.nan); r1[:, 1:] = 1e4 * np.log(q[:, 1:] / q[:, :-1]); r5 = np.full_like(q, np.nan); r5[:, 5:] = 1e4 * np.log(q[:, 5:] / q[:, :-5])
S = {(e, h): P.stock_fwd(e, h) for e, h in [(0, 1), (0, 2), (0, 5), (1, 1), (1, 2), (1, 5), (2, 1), (3, 1), (4, 1), (5, 1)]}
cols = dict(r1=r1, r5=r5)
for (e, h), a in S.items(): cols[f'e{e}h{h}'] = P.basket(a)
cols['f2raw'] = P.basket(P.stock_fwd(0, 2, filt=False)); cols['f1raw'] = P.basket(P.stock_fwd(0, 1, filt=False))
# 篮子自身过去收益(收盘到收盘), m 时刻已知
cc = P.c; b1 = np.full(cc.shape, np.nan); b1[:, 2:] = 1e4 * (cc[:, 1:-1] / cc[:, :-2] - 1); b5 = np.full(cc.shape, np.nan); b5[:, 6:] = 1e4 * (cc[:, 5:-1] / cc[:, :-6] - 1)
b1 = np.where(np.roll(P.v, 1, 1) > 0, b1, np.nan)                 # 那一分钟有成交
cols['br1'] = P.basket(b1); cols['br5'] = P.basket(b5)
cols['cost2'] = P.basket_cost(S[(1, 2)]); cols['cost5'] = P.basket_cost(S[(1, 5)])
bet = P.betas(); top = np.zeros(bet.shape, bool)
for i in range(P.nd):
    if np.isfinite(bet[i]).all(): top[i, np.argsort(-bet[i])[:5]] = True
has = top.any(1)
cols['f2top'] = np.where(has[:, None], P.basket(S[(0, 2)], top, 3), np.nan); cols['f2rest'] = np.where(has[:, None], P.basket(S[(0, 2)], ~top, 3), np.nan)
cols['g2top'] = np.where(has[:, None], P.basket(S[(1, 2)], top, 3), np.nan); cols['g2rest'] = np.where(has[:, None], P.basket(S[(1, 2)], ~top, 3), np.nan)
D = P.frame(cols); D = D[(D.m >= 5) & (D.m <= 380)].reset_index(drop=True)
fw = [c for c in D.columns if c[0] in 'efg' and c not in ('date',)]
D.loc[D.date.isin(P.warm_days), fw] = np.nan                        # 预热天不计入结果
D['am'] = np.where(D.m < 150, 'am', 'pm'); D['half'] = np.where(D.date <= SPLIT[seg], 'H1', 'H2')
print(seg, P.nd, '天(含预热', len(P.warm_days), ')', P.days[0], P.days[-1])
cm = pd.Series(np.nanmean(P.cost[len(P.warm_days):], 0), index=SYMS).round(1); print('平均往返成本 bp:', cm.to_dict(), '均值', round(cm.mean(), 1))
print('平均开盘价:', pd.Series(np.nanmean(P.px0, 0), index=SYMS).round(2).to_dict())
narrow = list(cm.sort_values().index[:4]); print('窄价差 4 只(本段成本排序):', narrow)
x = D[~D.date.isin(P.warm_days)]
print('同步相关 QQQ r1(m) 对篮子同一分钟收盘到收盘:', round(x[['r1', 'br1']].corr().iloc[0, 1], 3), ' 秩:', round(x[['r1', 'br1']].corr('spearman').iloc[0, 1], 3))
print('5 分钟同步相关 r5 对 br5:', round(x[['r5', 'br5']].corr().iloc[0, 1], 3))
print('同步 beta(1 分钟 OLS):', round(np.polyfit(x.dropna(subset=['r1', 'br1']).r1, x.dropna(subset=['r1', 'br1']).br1, 1)[0], 3))
print('滞后剖面: 篮子 o(m+k)→o(m+k+1) 对 r1(m) 的斜率(bp/bp) 与相关')
for k in range(6):
    y = x.dropna(subset=['r1', f'e{k}h1']); print('  k=%d slope %.4f corr %.4f n %d' % (k, np.polyfit(y.r1, y[f'e{k}h1'], 1)[0], np.corrcoef(y.r1, y[f'e{k}h1'])[0, 1], len(y)))
print('不做成交过滤 k=0 斜率:', round(np.polyfit(*x.dropna(subset=['r1', 'f1raw'])[['r1', 'f1raw']].values.T, 1)[0], 4))

res = {}
for v, fac, main, alt, cost in [('a', 'r1', 'e0h2', ['e0h1', 'e0h5', 'e1h1', 'e1h2', 'e1h5', 'f2raw'], 'cost2'), ('b', 'r5', 'e0h5', ['e0h1', 'e0h2', 'e1h1', 'e1h2', 'e1h5'], 'cost5')]:
    if v not in VAR: continue
    print(f'\n===== F-0090{v}: {fac} → {main} =====')
    R = fe.evaluate(D, fac, [main] + alt, part_cols=('am', 'half')); print(fe.report(R))
    print('partial 控制 br1, br5:', fe.partial(x, fac, ['br1', 'br5'], main), ' 晚一分钟:', fe.partial(x, fac, ['br1', 'br5'], main.replace('e0', 'e1')))
    d = D.dropna(subset=[fac]).reset_index(drop=True); d['side'] = fe._buckets(d, fac, 5, 20); d = d[d.side.notna() & (d.side != 0)]
    for nm, col in [('f 口径', main), ('g 口径(晚一分钟)', main.replace('e0', 'e1'))]:
        print(nm, '多:', cl(d[d.side == 1][col], d[d.side == 1].date), ' 空:', cl(-d[d.side == -1][col], d[d.side == -1].date))
    g = main.replace('e0', 'e1'); print('g 口径 ls:', cl(d.side * d[g], d.date), ' 篮子平均成本:', round(d[cost].mean(), 1), ' 扣成本:', cl(d.side * d[g] - d[cost], d.date)['mean'])
    print('极端组 |因子| 均值 bp:', round(d[fac].abs().mean(), 2), ' 极端组行数/天:', round(len(d) / d.date.nunique(), 1))
    # 逐只
    e, h = 0, int(main[-1]); rows = []
    di = pd.Series(range(P.nd), index=P.days); ii = di[d.date].values; mm = d.m.values
    for j, s in enumerate(SYMS):
        f = S[(0, h)][ii, mm, j] * d.side.values; g_ = S[(1, h)][ii, mm, j] * d.side.values; c = P.cost[ii, j]
        k0 = S[(0, 1)][:, :, j].reshape(-1); xx = P.frame(dict(r1=r1, y=S[(0, 1)][:, :, j], y1=S[(1, 1)][:, :, j])); xx = xx[(xx.m >= 5) & (xx.m <= 380) & ~xx.date.isin(P.warm_days)].dropna(subset=['r1'])
        a0 = xx.dropna(subset=['y']); a1 = xx.dropna(subset=['y1'])
        rows.append(dict(sym=s, ls_f=np.nanmean(f), t_f=cl(f, d.date.values)['t'], ls_g=np.nanmean(g_), t_g=cl(g_, d.date.values)['t'], cost=np.nanmean(np.where(np.isfinite(g_), c, np.nan)), net_g=np.nanmean(g_ - c),
                         valid=np.isfinite(f).mean(), slope_k0=np.polyfit(a0.r1, a0.y, 1)[0], slope_k1=np.polyfit(a1.r1, a1.y1, 1)[0]))
    T = pd.DataFrame(rows).set_index('sym'); print(T.round(3))
    for nm, ss in [('窄 4 只', narrow), ('IREN/RKLB/CLSK', ['IREN', 'RKLB', 'CLSK'])]:
        jj = [SYMS.index(s) for s in ss]; f = np.nanmean(S[(0, h)][ii][:, :, jj][np.arange(len(ii)), mm], 1) * d.side.values; g_ = np.nanmean(S[(1, h)][ii][:, :, jj][np.arange(len(ii)), mm], 1) * d.side.values
        c = P.cost[ii][:, jj].mean(1); print(nm, 'f', cl(f, d.date.values), 'g', cl(g_, d.date.values), '成本', round(c.mean(), 1), 'g 净', round(np.nanmean(g_ - c), 2))
    if v == 'a':
        print('\n===== F-0094: TOP5 beta − REST, F-0090a 的分组 =====')
        z = d.side * (d.f2top - d.f2rest); print('主: ', cl(z, d.date), ' H1', cl(z[d.half == 'H1'], d.date[d.half == 'H1']), ' H2', cl(z[d.half == 'H2'], d.date[d.half == 'H2']))
        print('TOP ls', cl(d.side * d.f2top, d.date), ' REST ls', cl(d.side * d.f2rest, d.date)); print('g 口径 TOP', cl(d.side * d.g2top, d.date), ' REST', cl(d.side * d.g2rest, d.date))
        bt = np.where(top, bet, np.nan); br = np.where(~top & has[:, None], bet, np.nan); print('平均 beta TOP', round(np.nanmean(bt), 2), 'REST', round(np.nanmean(br), 2))
        print('TOP 名单出现次数:', pd.Series(top[has].sum(0), index=SYMS).to_dict())
