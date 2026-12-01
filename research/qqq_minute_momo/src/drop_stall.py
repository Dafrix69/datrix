"""急跌后横盘→反弹(镜像:急涨后横盘→回落)。规则见 SPEC.md 第二轮。只用训练期。
    ../spx_fly/.venv/bin/python src/drop_stall.py > out/drop_stall_summary.txt
"""
import os, numpy as np, pandas as pd
from multiprocessing import get_context
ROOT = os.path.expanduser('~/Data/thetadata/QQQ'); COMM = 0.013
Z, RNG, NEWLOW = 2.5, 0.4, 0.1; HS = (1, 3, 5, 10, 15); TSTOP = 15
m1 = pd.read_parquet('data/qqq_1m.parquet'); m1 = m1[m1.ts < pd.Timestamp('2024-11-01')].sort_values('ts')   # 时间墙
m1['date'] = m1.ts.dt.strftime('%Y%m%d'); m1['mod'] = m1.ts.dt.hour * 60 + m1.ts.dt.minute - 570
full = m1.groupby('date')['mod'].count(); m1 = m1[m1.date.isin(full[full == 390].index)]
days = sorted(m1.date.unique()); G = {d: g for d, g in m1.groupby('date')}
sd = pd.Series({d: np.diff(np.log(G[d].close.values)) for d in days})
sig = {d: np.concatenate(sd.iloc[i - 5:i].values).std() for i, d in enumerate(days) if i >= 5}      # 只用之前 5 天

ev = []
for d in days:
    if d not in sig: continue
    g = G[d]; h, l, c = g.high.values, g.low.values, g.close.values; s = sig[d]
    for L in (5, 10):
        for M in (3, 5):
            last = {1: -99, -1: -99}; lastc = {1: -99, -1: -99}
            for t in range(15, 361):                       # 09:45–15:30
                a, b = t - M - L, t - M
                if a < 0: continue
                ret = np.log(c[b] / c[a])
                if abs(ret) < Z * s * np.sqrt(L): continue
                side = 1 if ret < 0 else -1                # 急跌→做多(side=+1)
                if side == 1:
                    ext = l[a + 1:b + 1].min(); D = c[a] - ext
                    ok = D > 0 and (h[b + 1:t + 1].max() - l[b + 1:t + 1].min() <= RNG * D) and (l[b + 1:t + 1].min() >= ext - NEWLOW * D)
                    stop = l[b + 1:t + 1].min() - .01; tgt = ext + .5 * D
                else:
                    ext = h[a + 1:b + 1].max(); D = ext - c[a]
                    ok = D > 0 and (h[b + 1:t + 1].max() - l[b + 1:t + 1].min() <= RNG * D) and (h[b + 1:t + 1].max() <= ext + NEWLOW * D)
                    stop = h[b + 1:t + 1].max() + .01; tgt = ext - .5 * D
                key = 'stall' if ok else 'nostall'
                lst = last if ok else lastc
                if t - lst[side] < L + M: continue
                lst[side] = t
                r = dict(date=d, L=L, M=M, kind=key, side=side, k=t, entry=c[t], D=D, Dbp=D / c[t] * 1e4)
                for hh in HS: r[f'f{hh}'] = side * (c[t + hh] / c[t] - 1) * 1e4 if t + hh < 390 else np.nan
                # 交易规则
                R = side * (c[t] - stop); r['R'] = R; r['x'] = -1; r['r'] = np.nan
                if ok and R >= .05 and side * (tgt - c[t]) > 0:
                    x, px = min(t + TSTOP, 384), None
                    for k in range(t + 1, min(t + TSTOP, 384) + 1):
                        if (l[k] <= stop) if side == 1 else (h[k] >= stop): x, px = k, stop; break
                        if (h[k] >= tgt) if side == 1 else (l[k] <= tgt): x, px = k, tgt; break
                    if px is None: px = c[x]
                    r.update(x=x, r=side * (px - c[t]) / R, usd=side * (px - c[t]), tgtR=side * (tgt - c[t]) / R)
                ev.append(r)
E = pd.DataFrame(ev)

def price_day(args):
    d, t = args; t = t.copy()
    for col in ('opt', 'opt_lat1', 'opt5', 'opt10'): t[col] = np.nan
    f = f'{ROOT}/quote_1m_dte0/{d[:4]}/{d}.csv.gz'
    if not os.path.exists(f): return t
    q = pd.read_csv(f, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'], parse_dates=['timestamp'])
    q = q[(q.bid > 0) & (q.ask > q.bid)]; q['m'] = q.timestamp.dt.hour * 60 + q.timestamp.dt.minute - 570
    q = q.drop_duplicates(['right', 'strike', 'm']).set_index(['right', 'strike', 'm']).sort_index()
    strikes = np.array(sorted(q.index.get_level_values(1).unique()))
    def px(right, k0, m, col):
        try: return float(q.at[(right, k0, m), col])
        except KeyError: return np.nan
    res = []
    for r in t.itertuples():
        k0 = strikes[np.argmin(np.abs(strikes - r.entry))]; right = 'CALL' if r.side == 1 else 'PUT'
        a0, a1 = px(right, k0, r.k + 1, 'ask'), px(right, k0, r.k + 2, 'ask')        # K 线 k 收盘 = 快照 k+1
        bx = px(right, k0, r.x + 1, 'bid') if r.x > 0 else np.nan
        res.append(((bx - a0 - COMM) * 100, (bx - a1 - COMM) * 100 if r.x > r.k + 1 else np.nan,
                    (px(right, k0, r.k + 6, 'bid') - a0 - COMM) * 100, (px(right, k0, r.k + 11, 'bid') - a0 - COMM) * 100))
    t[['opt', 'opt_lat1', 'opt5', 'opt10']] = res
    return t
S = E[E.kind == 'stall']
with get_context('fork').Pool(8) as p: S = pd.concat(p.map(price_day, [(d, g) for d, g in S.groupby('date')]))
E = pd.concat([S, E[E.kind != 'stall']]); E['yr'] = np.where(E.date < '20231101', 'Y1', 'Y2'); E.to_parquet('out/drop_stall_events.parquet')

def cl(x, col):
    x = x.dropna(subset=[col]); n = len(x)
    if n < 20: return f'n={n}'
    m = x[col].mean(); s = x.groupby('date')[col].agg(lambda v: (v - m).sum()); se = np.sqrt((s ** 2).sum()) / n
    return f'{m:+.2f} [{m-1.96*se:+.2f},{m+1.96*se:+.2f}] z={m/se:+.1f}'
pd.set_option('display.width', 300); pd.set_option('display.max_colwidth', 40)
print(f'训练期 {days[5]}..{days[-1]}; f* = t 之后 h 分钟「反弹方向」收益(bp), 正 = 反转; 区间按天聚类\n')
print('== 1. 事件研究: 横盘(stall) vs 未横盘(nostall), 两方向合并 ==')
rows = []
for (L, M, kind), g in E.groupby(['L', 'M', 'kind']):
    rows.append(dict(L=L, M=M, kind=kind, n=len(g), Dbp=round(g.Dbp.median(), 1), **{f'f{h}': cl(g, f'f{h}') for h in (1, 5, 10, 15)}))
print(pd.DataFrame(rows).to_string(index=False))
print('\n== 2. 横盘事件分年、分方向 (f5, f10) ==')
rows = []
for (L, M), g in S.assign(yr=np.where(S.date < '20231101', 'Y1', 'Y2')).groupby(['L', 'M']):
    for nm, x in (('Y1', g[g.yr == 'Y1']), ('Y2', g[g.yr == 'Y2']), ('急跌后', g[g.side == 1]), ('急涨后', g[g.side == -1])):
        rows.append(dict(L=L, M=M, part=nm, n=len(x), f5=cl(x, 'f5'), f10=cl(x, 'f10')))
print(pd.DataFrame(rows).to_string(index=False))
print('\n== 3. 交易规则与期权口径 (美元/张, 扣点差佣金) ==')
rows = []
S['yr'] = np.where(S.date < '20231101', 'Y1', 'Y2')
for (L, M), g in S.groupby(['L', 'M']):
    for nm, x in (('ALL', g), ('Y1', g[g.yr == 'Y1']), ('Y2', g[g.yr == 'Y2'])):
        tr = x.dropna(subset=['r'])
        rows.append(dict(L=L, M=M, yr=nm, n=len(tr), win=round((tr.r > 0).mean(), 3), tgtR=round(tr.tgtR.median(), 2), meanR=cl(tr, 'r'),
                         opt=cl(tr, 'opt'), opt_lat1=cl(tr, 'opt_lat1'), opt_hold5=cl(x, 'opt5'), opt_hold10=cl(x, 'opt10')))
print(pd.DataFrame(rows).to_string(index=False))
