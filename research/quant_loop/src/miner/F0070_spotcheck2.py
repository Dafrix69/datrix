"""F-0070 … F-0072 抽查 (续): 每个因子再补 2 个事件 (覆盖另一侧 / 另一种结局), 独立写法见 F0070_spotcheck.py。只读发现段。
用法: python F0070_spotcheck2.py"""
import os, sys, math, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from F0070_spotcheck import raw, machine, show, DISC, D7, hm

x = DISC(pd.read_parquet(f'{D7}/f70_disc.parquet')); A = DISC(pd.read_parquet(f'{D7}/f71a_disc.parquet')); t72 = DISC(pd.read_parquet(f'{D7}/f72_disc.parquet'))
ev = DISC(pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d5/events_disc.parquet'))); ok = []
for r in (x[(x.side == -1) & (x.kmax >= 2)].iloc[100], x[(x.side == 1) & (x.kmax >= 2) & (x.f15 > 10)].iloc[40]):
    P, _ = raw(r.date); i = int(r.i_break); br = [b for b in machine(P, r.side) if b[0] == i][0]; f15 = 1e4 * -r.side * math.log(P[i + 16] / P[i + 1])
    print(f'\n=== F-0070 {r.date} side {r.side}: 表 破位 {hm(i)} 锚 {r.anchor:.2f} k {r.kmax} f15 {r.f15:.2f} | 独立: 锚 {br[1]:.2f} k {br[2]} 破位线 {br[3]:.2f} f15(延续) {f15:.2f}')
    print('   价格 ' + ' '.join(f'{hm(j)}={P[j]:.2f}' for j in (i - 2, i - 1, i, i + 1, i + 6, i + 16))); ok.append(abs(f15 - r.f15) < 1e-6 and br[2] == r.kmax)
for r in (A[(A.side == 1) & (A.kmax >= 2)].iloc[60], A[(A.kmax >= 2) & (A.f15 < -10)].iloc[10]):
    P, _ = raw(r.date); ib, j = int(r.i_break), int(r.i); br = [b for b in machine(P, r.side) if b[0] == ib][0]
    first = next(q for q in range(ib + 1, ib + 11) if (P[q] >= br[1] if r.side == 1 else P[q] <= br[1])); f15 = 1e4 * r.side * math.log(P[j + 16] / P[j + 1])
    print(f'\n=== F-0071a {r.date} side {r.side}: 表 破位 {hm(ib)} 锚 {r.anchor:.2f} 收回 {hm(j)} f15 {r.f15:.2f} | 独立: 破位线 {br[3]:.2f} 收回 {hm(first)} f15 {f15:.2f}')
    print('   价格 ' + ' '.join(f'{hm(q)}={P[q]:.2f}' for q in list(range(ib - 1, j + 2)) + [j + 16])); ok.append(first == j and abs(f15 - r.f15) < 1e-6)
for r in (t72[(t72.dir == 1) & (t72.sa_how == 'tp')].iloc[80], t72[(t72.dir == -1) & (t72.sa_how == 'stop')].iloc[120]):
    e = ev[(ev.date == r.date) & (ev.dir == r.dir) & (ev.i == r.i)].iloc[0]; P, _ = raw(r.date); ie = int(r.i) + 1; s = r.dir
    lo, hi = e.anchor * math.exp(-s * e.d), e.anchor * math.exp(s * e.B)            # 止盈位 (区外 δ), 止损位 (锚 + B); 高点区镜像
    for j in range(ie + 1, min(ie + 30, 390) + 1):
        if (P[j] < lo if s == 1 else P[j] > lo): pnl, how = 1e4 * s * math.log(P[ie] / lo), 'tp'; break
        if (P[j] >= hi if s == 1 else P[j] <= hi): pnl, how = 1e4 * s * math.log(P[ie] / P[j]), 'stop'; break
    else: j = min(ie + 30, 390); pnl, how = 1e4 * s * math.log(P[ie] / P[j]), 'time'
    print(f'\n=== F-0072a {r.date} dir {r.dir} 回踩 {hm(r.i)} k {r.k}: 锚 {e.anchor:.2f} 止盈位 {lo:.2f} 止损位 {hi:.2f} 入场 {P[ie]:.2f}; 表 {r.sa:.2f} bp {r.sa_how} @ {hm(r.sa_exit)} | 独立 {pnl:.2f} bp {how} @ {hm(j)} 价 {P[j]:.2f}')
    ok.append(abs(pnl - r.sa) < 1e-6 and j == r.sa_exit)
print('\n6 个补充抽查一致:', [bool(v) for v in ok])
# F-0073 的「难受在哪」: 高组做多、低组做空的每笔 f15 (与 evaluate 同一分组口径)
from factor_eval import _buckets
import numpy as np
o = DISC(pd.read_parquet(f'{D7}/f73_obs_disc.parquet')).dropna(subset=['F-0073a']).reset_index(drop=True); o['bk'] = _buckets(o, 'F-0073a', 5, 20)
g = o[o.bk.abs() == 1].sort_values(['date', 'T']); v = (-g.bk * g.f15).values; m = c = 0     # 预期方向 = 逆彩票流
for q in v: c = c + 1 if q <= 0 else 0; m = max(m, c)
print(f'F-0073a 逆彩票流方向 (极端五分位, {len(v)} 个观测): 胜率 {np.mean(v > 0):.3f}, 均值 {v.mean():.2f} bp, 最大连亏 {m} 个观测 (观测每 5 分钟一个、窗口重叠)')
