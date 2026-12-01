"""F-0070 … F-0073 抽查: 直接读 underlying_1m / trade_quote_dte0 原始行 (经 fopt_common), 用独立写法重算, 与 d7 的表对上。只读发现段。
用法: python F0070_spotcheck.py"""
import os, sys, math, numpy as np, pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from fopt_common import opt_files, read_opt
D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); hm = lambda i: f'{(570 + int(i)) // 60:02d}:{(570 + int(i)) % 60:02d}'
DISC = lambda t: t[(t.date >= '20230703') & (t.date <= '20250630')]                       # 发现段
UF = dict(opt_files('underlying_1m'))


def raw(day):
    u = read_opt(UF[pd.Timestamp(day)], usecols=['timestamp', 'underlying_price'])
    m = ((pd.to_datetime(u.timestamp) - pd.Timestamp(day)).dt.total_seconds() // 60).astype(int)
    s = pd.Series(u.underlying_price.values, index=m.values); s = s[s > 0]; s = s[~s.index.duplicated()]
    return s.reindex(range(570, 961)).ffill().values, u


def machine(P, side):
    """独立实现 (价格比值): 返回 [(破位 i, 锚, 回踩次数, 破位线价)]。"""
    out = []; ssq, anchor, frozen, armed, k, last = 0.0, P[0], False, False, 0, -999
    lt = (lambda a, b: a < b) if side == 1 else (lambda a, b: a > b)
    for i in range(1, len(P)):
        ssq += math.log(P[i] / P[i - 1]) ** 2; u = math.sqrt(15 * ssq / i) if i >= 15 else None
        if not frozen:
            if lt(P[i], anchor): anchor = P[i]
        elif lt(P[i], anchor * math.exp(-side * 0.4 * u)):
            out.append((i, anchor, k, anchor * math.exp(-side * 0.4 * u))); anchor, frozen, armed, k, last = P[i], False, False, 0, -999; continue
        if u is None: continue
        if not armed:
            if not lt(P[i], anchor * math.exp(side * 0.6 * u)): armed = True; frozen = True
        elif not lt(anchor * math.exp(side * 0.4 * u), P[i]):
            if i - last >= 5: k += 1
            last = i; armed = False
    return out


def show(P, a, b, marks):
    for i in range(max(a, 0), min(b, 390) + 1): print(f'   {hm(i)} {P[i]:8.2f}  {marks.get(i, "")}')


if __name__ == "__main__":
    x = DISC(pd.read_parquet(f'{D7}/f70_disc.parquet')); A = DISC(pd.read_parquet(f'{D7}/f71a_disc.parquet')); t72 = DISC(pd.read_parquet(f'{D7}/f72_disc.parquet'))
    # 1) F-0070: 低点区 k>=2 的破位
    r = x[(x.side == 1) & (x.kmax >= 3)].iloc[30]; P, u = raw(r.date); i = int(r.i_break); br = [b for b in machine(P, 1) if b[0] == i][0]
    f15 = 1e4 * -math.log(P[i + 16] / P[i + 1]); ssq = sum(math.log(P[j] / P[j - 1]) ** 2 for j in range(1, i)); u1 = math.sqrt(15 * ssq / (i - 1)); mv = math.log(P[i - 1] / P[i]) / u1
    print(f'=== F-0070 {r.date} 低点区: 表 破位 {hm(i)} 锚 {r.anchor:.2f} k {r.kmax} mv {r.mv:.3f} f15 {r.f15:.2f} | 独立: 锚 {br[1]:.2f} k {br[2]} 破位线 {br[3]:.2f} mv {mv:.3f} f15(做空) {f15:.2f}')
    print('   原始行前 2 行:', u.head(2).values.tolist()); show(P, i - 4, i + 17, {i: f'<-- 破位 (< {br[3]:.2f})', i + 1: '<-- 入场 (做空)', i + 16: '<-- 15 分钟'})
    ok1 = abs(f15 - r.f15) < 1e-6 and abs(mv - r.mv) < 1e-6 and br[2] == r.kmax
    # 2) F-0071a: 高点区 k>=2, 突破后收回
    r = A[(A.side == -1) & (A.kmax >= 2)].iloc[20]; P, u = raw(r.date); ib, j = int(r.i_break), int(r.i); br = [b for b in machine(P, -1) if b[0] == ib][0]
    first = next(q for q in range(ib + 1, ib + 11) if P[q] <= br[1]); f15 = 1e4 * -math.log(P[j + 16] / P[j + 1])
    print(f'\n=== F-0071a {r.date} 高点区: 表 突破 {hm(ib)} 锚 {r.anchor:.2f} 收回 {hm(j)} f15 {r.f15:.2f} | 独立: 锚 {br[1]:.2f} 突破线 {br[3]:.2f} 第一个 <= 锚 的分钟 {hm(first)} f15(做空) {f15:.2f}')
    show(P, ib - 3, j + 17, {ib: f'<-- 突破 (> {br[3]:.2f})', j: f'<-- 收回 (<= {br[1]:.2f})', j + 1: '<-- 入场 (做空)', j + 16: '<-- 15 分钟'})
    ok2 = first == j and abs(f15 - r.f15) < 1e-6
    # 3) F-0072a: 镜像规则的一笔 (低点区, 止损出场)
    ev = DISC(pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d5/events_disc.parquet')))
    r = t72[(t72.dir == 1) & (t72.sa_how == 'stop')].iloc[50]; e = ev[(ev.date == r.date) & (ev.dir == 1) & (ev.i == r.i)].iloc[0]; P, u = raw(r.date); ie = int(r.i) + 1
    lo, hi = e.anchor * math.exp(-e.d), e.anchor * math.exp(e.B); pnl = None
    for j in range(ie + 1, min(ie + 30, 390) + 1):
        if P[j] < lo: pnl, how = 1e4 * math.log(P[ie] / lo), 'tp'; break
        if P[j] >= hi: pnl, how = 1e4 * math.log(P[ie] / P[j]), 'stop'; break
    else: j = min(ie + 30, 390); pnl, how = 1e4 * math.log(P[ie] / P[j]), 'time'
    print(f'\n=== F-0072a {r.date} 低点区回踩 {hm(r.i)} k {r.k}: 锚 {e.anchor:.2f} 止盈位 {lo:.2f} 止损位 {hi:.2f}; 表 {r.sa:.2f} bp {r.sa_how} @ {hm(r.sa_exit)} (原做多 {r.long_a:.2f}) | 独立 {pnl:.2f} bp {how} @ {hm(j)}')
    show(P, int(r.i) - 1, j + 1, {int(r.i): '<-- 回踩事件', ie: '<-- 入场 (做空)', j: f'<-- 出场 ({how})'})
    ok3 = abs(pnl - r.sa) < 1e-6 and j == r.sa_exit
    # 全量: 每 10 天取 1 天, 破位时刻与 k 逐个对
    bad = n = 0; ep = DISC(pd.read_parquet(f'{D7}/episodes_disc.parquet'))
    for day in sorted(ep.date.unique())[::10]:
        P, _ = raw(day)
        for side in (1, -1):
            tab = ep[(ep.date == day) & (ep.side == side) & ep.broken].sort_values('i_break'); got = machine(P, side)
            n += 1; bad += [(int(a), int(b)) for a, b in zip(tab.i_break, tab.kmax)] != [(g[0], g[2]) for g in got]
    print(f'\n3 个抽查一致: {[ok1, ok2, ok3]}; 每 10 天取 1 天的破位 (时刻, k) 比对: {n} 个 (天×方向), 不一致 {bad}')
    # 4) F-0073: 3 个时点, 原始逐笔手工筛 (独立的隐含波动求根)
    o = DISC(pd.read_parquet(f'{D7}/f73_obs_disc.parquet')); TQ = dict(opt_files('trade_quote_dte0'))
    for day, T in (('20240105', 660), ('20240919', 840), ('20250410', 600)):
        d = read_opt(TQ[pd.Timestamp(day)], usecols=['strike', 'right', 'trade_timestamp', 'condition', 'size', 'price', 'bid', 'ask'])
        sec = (pd.to_datetime(d.trade_timestamp) - pd.Timestamp(day)).dt.total_seconds(); d = d[(sec >= (T - 15) * 60) & (sec < T * 60)].copy(); d['sec'] = sec
        d = d[d.condition.isin([18, 95, 125, 126]) & (d.bid > 0) & (d.ask > d.bid) & (d.price >= d.ask) & (d['size'] <= 5) & (d['size'] > 0)]
        P, _ = raw(day); tot = {'C': 0.0, 'P': 0.0}; cnt = 0
        for q in d.itertuples():
            S = P[int(q.sec // 60) - 570]; K = q.strike; tau = max(960 * 60 - q.sec, 60) / (365 * 24 * 3600); mid = (q.bid + q.ask) / 2; c = q.right[0] == 'C'
            def px(sg):
                d1 = (math.log(S / K) + 0.5 * sg * sg * tau) / (sg * math.sqrt(tau)); call = S * norm.cdf(d1) - K * norm.cdf(d1 - sg * math.sqrt(tau)); return (call if c else call - S + K) - mid
            if mid <= max((S - K) if c else (K - S), 0) + 1e-9: continue            # 深度实值: |delta| = 1
            try: sg = brentq(px, 0.005, 20)
            except ValueError: sg = 0.005 if px(0.005) > 0 else 20.0
            dl = norm.cdf((math.log(S / K) + 0.5 * sg * sg * tau) / (sg * math.sqrt(tau))) - (0 if c else 1)
            if abs(dl) < 0.2: tot[q.right[0]] += q.price * q.size * 100; cnt += 1
        w = o[(o.date == day) & (o['T'] == T)].iloc[0]
        print(f'F-0073 {day} {hm(T - 570)}: 独立 call {tot["C"]:.0f} put {tot["P"]:.0f} 净 {tot["C"] - tot["P"]:.0f} 笔数 {cnt} | 表 净 {w.la:.0f} 合计 {w["lt"]:.0f} 笔数 {w.ln:.0f} | 因子值 {w["F-0073a"]:.3f}')
        if T == 660: print('   原始行 (筛后前 3 笔):'); print(d.head(3).to_string(index=False))
