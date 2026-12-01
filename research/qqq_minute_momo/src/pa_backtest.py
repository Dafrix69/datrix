"""PA 小波段回测, 规则见 SPEC.md。只用训练期。
    ../spx_fly/.venv/bin/python src/pa_backtest.py > out/pa_summary.txt
"""
import os, numpy as np, pandas as pd
from multiprocessing import get_context
Pool = get_context('fork').Pool
ROOT = os.path.expanduser('~/Data/thetadata/QQQ')
TRAIN_END = pd.Timestamp('2024-11-01'); COMM = 0.013
TARGETS = (1.0, 2.0); MAXTR = 6; TSTOP = 30; NBASE = 5
rng = np.random.default_rng(20261126)

m1 = pd.read_parquet('data/qqq_1m.parquet')
m1 = m1[m1.ts < TRAIN_END].sort_values('ts').reset_index(drop=True)       # 时间墙
m1['date'] = m1.ts.dt.strftime('%Y%m%d'); m1['mod'] = (m1.ts.dt.hour * 60 + m1.ts.dt.minute) - 570
m1 = m1[(m1['mod'] >= 0) & (m1['mod'] < 390)]
full = m1.groupby('date')['mod'].count(); m1 = m1[m1.date.isin(full[full == 390].index)]   # 只要完整交易日
m1['b5'] = m1['mod'] // 5
b5 = m1.groupby(['date', 'b5']).agg(open=('open', 'first'), high=('high', 'max'), low=('low', 'min'), close=('close', 'last')).reset_index()
b5['ema'] = b5.close.ewm(span=20, adjust=False).mean()
b5['ctx'] = np.where((b5.close > b5.ema) & (b5.ema > b5.ema.shift(3)), 1, np.where((b5.close < b5.ema) & (b5.ema < b5.ema.shift(3)), -1, 0))
rngb = b5.high - b5.low
b5['avgr'] = rngb.shift(1).rolling(20).mean()
b5['hh12'] = b5.high.shift(1).rolling(12).max(); b5['ll12'] = b5.low.shift(1).rolling(12).min()

def orders_for_day(g):
    """返回 [(setup, side, 生效的5分钟K线序号, 触发价, 止损价)]; 只用到 bar i 收盘为止的信息。"""
    o = []; H, L, O, C = g.high.values, g.low.values, g.open.values, g.close.values
    ctx, avgr, hh, ll = g.ctx.values, g.avgr.values, g.hh12.values, g.ll12.values
    n = len(g)
    for side in (1, -1):                      # S1: H2 / L2 状态机 (空头把高低互换)
        X = H if side == 1 else -L            # “高点”序列
        st = 0; pbh = None
        for i in range(1, n - 1):
            if st == 3 and X[i] > X[i - 1]: st = 0          # 上一根的挂单已触发(由模拟器成交), 重新计数
            if st == 0:
                if X[i] < X[i - 1]: st, pbh = 1, X[i - 1]
            elif st == 1:
                if X[i] > X[i - 1]: st = 2                    # H1
            elif st == 2:
                if X[i] > pbh: st = 0                         # 创新高, 回调结束
                elif X[i] < X[i - 1]: st = 3
            if st == 3 and ctx[i] == side:
                o.append(('S1', side, i + 1, (H[i] + .01) if side == 1 else (L[i] - .01), (L[i] - .01) if side == 1 else (H[i] + .01)))
    for i in range(1, n - 1):
        r = H[i] - L[i]
        if not np.isfinite(avgr[i]) or r <= 0: continue
        body = abs(C[i] - O[i])
        if body >= .6 * r and r >= avgr[i]:                  # S2
            if C[i] > hh[i]: o.append(('S2', 1, i + 1, H[i] + .01, L[i] - .01))
            if C[i] < ll[i]: o.append(('S2', -1, i + 1, L[i] - .01, H[i] + .01))
        mid = (H[i] + L[i]) / 2                              # S3
        if H[i] > hh[i] and C[i] < hh[i] and C[i] < mid: o.append(('S3', -1, i + 1, L[i] - .01, H[i] + .01))
        if L[i] < ll[i] and C[i] > ll[i] and C[i] > mid: o.append(('S3', 1, i + 1, H[i] + .01, L[i] - .01))
    return o

def run_exit(h, l, c, k0, side, entry, R, tm):
    """从 1 分钟序号 k0+1 起找出场。返回 (出场分钟序号, 出场价)。"""
    stop, tgt = entry - side * R, entry + side * tm * R
    last = min(k0 + TSTOP, 384)               # 15:55 = 第 385 分钟开始前
    for k in range(k0 + 1, last + 1):
        if side == 1:
            if l[k] <= stop: return k, stop
            if h[k] >= tgt: return k, tgt
        else:
            if h[k] >= stop: return k, stop
            if l[k] <= tgt: return k, tgt
    return last, c[last]

def sim_day(args):
    d, g1, g5 = args
    o, h, l, c = g1.open.values, g1.high.values, g1.low.values, g1.close.values
    trades = []
    ords = orders_for_day(g5)
    for setup in ('S1', 'S2', 'S3'):
        for tm in TARGETS:
            busy_until, cnt = -1, 0
            for (s, side, bi, trig, stp) in sorted([x for x in ords if x[0] == setup], key=lambda x: x[2]):
                if cnt >= MAXTR: break
                for k in range(bi * 5, bi * 5 + 5):
                    if k < 10 or k > 355 or k <= busy_until: continue          # 09:40–15:25, 一次一笔
                    hit = (h[k] >= trig) if side == 1 else (l[k] <= trig)
                    if not hit: continue
                    entry = max(trig, o[k]) if side == 1 else min(trig, o[k])
                    R = side * (entry - stp)
                    if R < .05: break
                    x, px = run_exit(h, l, c, k, side, entry, R, tm)
                    trades.append(dict(date=d, setup=setup, tm=tm, side=side, k=k, x=x, entry=entry, R=R, r=side * (px - entry) / R, base=0))
                    busy_until, cnt = x, cnt + 1
                    break
    return trades

days = sorted(m1.date.unique())
G1 = {d: g for d, g in m1.groupby('date')}; G5 = {d: g for d, g in b5.groupby('date')}
real = [t for d in days for t in sim_day((d, G1[d], G5[d]))]
# 基准: 同一小时、背景方向一致的随机分钟, 同样 R 与出场
ctx_min = {}                                  # (小时, side) -> [(date, k)]  k 分钟时已知的背景 = 上一根已收盘 5 分钟 K 线
for d in days:
    cx = G5[d].ctx.values
    for k in range(10, 356):
        s = cx[k // 5 - 1]
        if s: ctx_min.setdefault(((k + 570) // 60, s), []).append((d, k))
base = []
for t in real:
    pool = ctx_min.get(((t['k'] + 570) // 60, t['side']), [])
    for j in rng.integers(0, len(pool), NBASE):
        d, k = pool[j]; g = G1[d]; h, l, c = g.high.values, g.low.values, g.close.values
        entry = c[k]; x, px = run_exit(h, l, c, k, t['side'], entry, t['R'], t['tm'])
        base.append(dict(date=d, setup=t['setup'], tm=t['tm'], side=t['side'], k=k, x=x, entry=entry, R=t['R'], r=t['side'] * (px - entry) / t['R'], base=1))
T = pd.DataFrame(real + base)

def price_day(args):
    d, t = args
    f = f'{ROOT}/quote_1m_dte0/{d[:4]}/{d}.csv.gz'
    t = t.copy(); t['opt'] = np.nan
    if not os.path.exists(f): return t
    q = pd.read_csv(f, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'], parse_dates=['timestamp'])
    q = q[(q.bid > 0) & (q.ask > q.bid)]
    q['m'] = (q.timestamp.dt.hour * 60 + q.timestamp.dt.minute) - 570
    q = q.set_index(['right', 'strike', 'm']).sort_index()
    strikes = np.array(sorted(q.index.get_level_values(1).unique()))
    out = []
    for r in t.itertuples():
        k0 = strikes[np.argmin(np.abs(strikes - r.entry))]; right = 'CALL' if r.side == 1 else 'PUT'
        try:   # 快照 m 是 m 时刻; 1 分钟 K 线 k 覆盖 [k, k+1), 所以用 k+1 的快照
            a = q.loc[(right, k0, r.k + 1), 'ask']; b = q.loc[(right, k0, r.x + 1), 'bid']
            out.append((float(np.atleast_1d(b)[0]) - float(np.atleast_1d(a)[0]) - COMM) * 100)
        except KeyError: out.append(np.nan)
    t['opt'] = out
    return t

with Pool(8) as p: T = pd.concat(p.map(price_day, [(d, g) for d, g in T.groupby('date')]))
T['yr'] = np.where(T.date < '20231101', 'Y1', 'Y2')
T.to_parquet('out/pa_trades.parquet')

def cl(x, col):                                # 按天聚类的均值与 95% 区间、z
    x = x.dropna(subset=[col]); n = len(x)
    if n < 30: return np.nan, np.nan, np.nan, np.nan
    m = x[col].mean(); s = x.groupby('date')[col].agg(lambda v: (v - m).sum())
    se = np.sqrt((s ** 2).sum()) / n
    return m, m - 1.96 * se, m + 1.96 * se, m / se

pd.set_option('display.width', 250)
rows = []
for (setup, tm), g in T.groupby(['setup', 'tm']):
    for yr in ('Y1', 'Y2', 'ALL'):
        x = g if yr == 'ALL' else g[g.yr == yr]; a, b = x[x.base == 0], x[x.base == 1]
        mo, lo, hi, z = cl(a, 'opt'); mr, rlo, rhi, zr = cl(a, 'r')
        rows.append(dict(setup=setup, tgt=f'{tm:g}R', yr=yr, n=len(a), per_day=len(a) / x.date.nunique(), win=(a.r > 0).mean(), R_med=a.R.median(),
                         meanR=mr, R_lo=rlo, R_hi=rhi, baseR=b.r.mean(), opt=mo, opt_lo=lo, opt_hi=hi, z=z,
                         base_opt=b.opt.mean(), hold=(a.x - a.k).mean(), opt_na=a.opt.isna().mean()))
print(f'训练期 {days[0]}..{days[-1]}, {len(days)} 个完整交易日; opt = 期权净盈亏 美元/张(买ask卖bid扣佣金); meanR = 标的口径(不计滑点); base = 随机基准')
print(pd.DataFrame(rows).round(3).to_string(index=False))
