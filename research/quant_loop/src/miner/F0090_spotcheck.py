"""抽查(发现段): 3 个 F-0091a 真关口事件 + 1 个 F-0092a 事件的原始行, 手算篮子收益与成本; F-0090 一个观测手算; 事后描述 F-0090c。"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from F0090_core import *
np.seterr(all='ignore'); pd.set_option('display.width', 250)
RAW = pd.read_parquet(f'{OUT}/panel_disc.parquet'); RAW = RAW[(RAW.date >= WALL['disc'][0]) & (RAW.date <= WALL['disc'][1])]      # 时间墙: 发现段
def hm(m): return '%02d:%02d' % ((570 + m) // 60, (570 + m) % 60)
def show(E, k, label):
    e = E.iloc[k]; x = RAW[RAW.date == e.date].set_index('m'); m = int(e.m)
    print(f'\n--- {label} {e.date} 事件时刻 {hm(m)} (m={m}) dir={e.dir} L={e.L} 存盘 y15={e.y15:.2f} cost={e.cost:.2f}')
    print('QQQ 1 分钟价:', {hm(j): float(x.qqq[j]) for j in list(range(m - 9, m + 2)) + [m + 15]})
    rows = []
    for s in SYMS:
        ok = x[f'v_{s}'][m - 1] > 0 and x[f'v_{s}'][m] > 0 and x[f'v_{s}'][m + 15] > 0; px = x[f'o_{s}'][0]
        rows.append(dict(sym=s, v_prev=x[f'v_{s}'][m - 1], o_in=x[f'o_{s}'][m], v_in=x[f'v_{s}'][m], o_out=x[f'o_{s}'][m + 15], v_out=x[f'v_{s}'][m + 15], ok=ok,
                         ret_bp=1e4 * (x[f'o_{s}'][m + 15] / x[f'o_{s}'][m] - 1), px_open=px, cost=max(SPREAD.get(s, 10.0), 100 / px) + 70 / px))
    T = pd.DataFrame(rows).set_index('sym'); print(T.round(3)); v = T[T.ok]
    print('手算: 有效 %d 只, 篮子 dir×收益 = %.2f bp; g15 口径成本(另一有效集) 手算 f 口径集合成本 = %.2f bp' % (len(v), e.dir * v.ret_bp.mean(), v.cost.mean()))
E1 = pd.read_parquet(f'{OUT}/events_F-0091a_disc.parquet'); E1 = E1[E1.real == 1].reset_index(drop=True)
E2 = pd.read_parquet(f'{OUT}/events_F-0092a_disc.parquet'); E2 = E2[E2.real == 1].reset_index(drop=True)
show(E1, 0, 'F-0091a'); show(E1, 180, 'F-0091a'); show(E1, 300, 'F-0091a'); show(E2, 100, 'F-0092a')
# F-0090 一个观测
day, m = '20250304', 91; x = RAW[RAW.date == day].set_index('m')
print(f'\n--- F-0090 观测 {day} {hm(m)}: qqq(m-1)={x.qqq[m-1]} qqq(m)={x.qqq[m]} r1={1e4*np.log(x.qqq[m]/x.qqq[m-1]):.2f} bp')
r = {s: 1e4 * (x[f'o_{s}'][m + 2] / x[f'o_{s}'][m] - 1) for s in SYMS if x[f'v_{s}'][m - 1] > 0 and x[f'v_{s}'][m] > 0 and x[f'v_{s}'][m + 2] > 0}
print('各股 o(m)→o(m+2) bp:', {k: round(v, 1) for k, v in r.items()}, ' 篮子 f2 手算 = %.3f' % np.mean(list(r.values())))
P = Panel('disc'); print('脚本 f2 =', round(P.basket(P.stock_fwd(0, 2))[P.days.index(day), m], 3))
# 事后描述 F-0090c: 篮子自身过去 1 分钟收益 → f2 (不进确认段)
q = P.qqq; r1 = np.full_like(q, np.nan); r1[:, 1:] = 1e4 * np.log(q[:, 1:] / q[:, :-1]); cc = P.c
b1 = np.full(cc.shape, np.nan); b1[:, 2:] = 1e4 * (cc[:, 1:-1] / cc[:, :-2] - 1); b1 = np.where(np.roll(P.v, 1, 1) > 0, b1, np.nan); b5 = np.full(cc.shape, np.nan); b5[:, 6:] = 1e4 * (cc[:, 5:-1] / cc[:, :-6] - 1)
D = P.frame(dict(r1=r1, br1=P.basket(b1), br5=P.basket(b5), e0h2=P.basket(P.stock_fwd(0, 2)), e1h2=P.basket(P.stock_fwd(1, 2)))); D = D[(D.m >= 5) & (D.m <= 380)].reset_index(drop=True); D['half'] = np.where(D.date <= SPLIT['disc'], 'H1', 'H2')
print('\n===== F-0090c (事后): 篮子自身 br1 → f2 ====='); print(fe.report(fe.evaluate(D, 'br1', ['e0h2', 'e1h2'], part_cols=('half',))))
print('partial br1 | r1:', fe.partial(D, 'br1', ['r1'], 'e0h2'), ' partial r1 | br1:', fe.partial(D, 'r1', ['br1'], 'e0h2'), ' partial r1 | br1 (g 口径):', fe.partial(D, 'r1', ['br1'], 'e1h2'))
