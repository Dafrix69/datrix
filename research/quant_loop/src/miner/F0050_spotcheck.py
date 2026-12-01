"""F-0050 抽查: 独立实现 (价格比值而非对数差、直接读 underlying_1m 原始行) 与事件表逐个对上; 打印原始序列供手工数。
用法: python F0050_spotcheck.py            # 自动挑 3 天: 低点区 k>=3 / 有破位清零 / 高点区
只读发现段。"""
import os, sys, math, pandas as pd, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
D5 = os.path.expanduser('~/Data/fopt_cache/miner/d5')
ev = pd.read_parquet(f'{D5}/events_disc.parquet'); ep = pd.read_parquet(f'{D5}/episodes_disc.parquet')
ev = ev[(ev.date >= '20230703') & (ev.date <= '20250630')]            # 发现段
hm = lambda i: f'{(570 + i) // 60:02d}:{(570 + i) % 60:02d}'


def raw_prices(day):
    path = dict(opt_files('underlying_1m'))[pd.Timestamp(day)]
    u = read_opt(path, usecols=['timestamp', 'underlying_price'])
    m = ((pd.to_datetime(u.timestamp) - pd.Timestamp(day)).dt.total_seconds() // 60).astype(int)
    s = pd.Series(u.underlying_price.values, index=m.values); s = s[s > 0]; s = s[~s.index.duplicated()]
    return s.reindex(range(570, 961)).ffill().values, u


def indep(P, side):
    """独立实现: 用价格比值。side=+1 低点区。返回 [(i, k, anchor)] 与逐分钟标记。"""
    out, marks = [], {}
    ssq, anchor, frozen, armed, k, last = 0.0, P[0], False, False, 0, -999
    for i in range(1, len(P)):
        ssq += math.log(P[i] / P[i - 1]) ** 2
        u = math.sqrt(15 * ssq / i) if i >= 15 else None
        below = (lambda a, b: a < b) if side == 1 else (lambda a, b: a > b)
        if not frozen:
            if below(P[i], anchor): anchor = P[i]; marks[i] = 'L'
        elif below(P[i], anchor * math.exp(-side * 0.4 * u)):
            marks[i] = 'BREAK'; anchor, frozen, armed, k, last = P[i], False, False, 0, -999; continue
        if u is None: continue
        conf = anchor * math.exp(side * 0.6 * u); zone = anchor * math.exp(side * 0.4 * u)
        if not armed:
            if not below(P[i], conf): armed = True; frozen = True; marks[i] = marks.get(i, '') + 'arm'
        elif not below(zone, P[i]):
            if i - last >= 5: k += 1; out.append((i, k, anchor)); marks[i] = f'TEST k={k}'
            else: marks[i] = 'merged'
            last = i; armed = False
    return out, marks


def check(day, side, show):
    P, u = raw_prices(day); got, marks = indep(P, side)
    tab = ev[(ev.date == day) & (ev.dir == side)].sort_values('i')
    a = [(int(r.i), int(r.k), round(r.anchor, 2)) for r in tab.itertuples()]; b = [(i, k, round(x, 2)) for i, k, x in got]
    print(f'\n=== {day} side={side}: 表 {len(a)} 个事件, 独立实现 {len(b)} 个, 一致 = {a == b}')
    print('事件 (时刻, k, 锚):', [(hm(i), k, x) for i, k, x in b])
    print('原始行 (前 3 行):'); print(u.head(3).to_string(index=False))
    lo, hi = show; ssq = np.cumsum(np.diff(np.log(P)) ** 2)
    print('时刻   价格   u(bp)  标记')
    for i in range(lo, hi + 1):
        uu = 1e4 * math.sqrt(15 * ssq[i - 1] / i) if i >= 15 else float('nan')
        print(f'{hm(i)} {P[i]:8.2f} {uu:6.1f}  {marks.get(i, "")}')
    return a == b


if __name__ == '__main__':
    w = ev[ev.in_window]
    c1 = w[(w.dir == 1) & (w.k == 3)].iloc[40]                                  # 低点区 k>=3
    e2 = ep[(ep.side == 1) & ep.broken & (ep.kmax >= 2)].iloc[25]               # 低点区, 有回踩后破位清零
    c3 = w[(w.dir == -1) & (w.k == 2)].iloc[200]                                # 高点区
    ok = []
    for day, side, i0, i1 in ((c1.date, 1, int(c1.iL) - 3, int(c1.i) + 3), (e2.date, 1, int(e2.iL) - 3, int(e2.i_break) + 8), (c3.date, -1, int(c3.iL) - 3, int(c3.i) + 3)):
        ok.append(check(day, side, (max(i0, 0), min(i1, 390))))
    # 全部发现段的天也对一遍 (只比事件列表)
    bad = 0; n = 0
    for day in sorted(ev.date.unique())[::10]:
        P, _ = raw_prices(day)
        for side in (1, -1):
            tab = ev[(ev.date == day) & (ev.dir == side)].sort_values('i'); got, _ = indep(P, side)
            n += 1; bad += [(int(r.i), int(r.k)) for r in tab.itertuples()] != [(i, k) for i, k, _ in got]
    print(f'\n3 天抽查一致: {ok}; 每 10 天取 1 天的全量比对: {n} 个 (天×方向), 不一致 {bad}')
