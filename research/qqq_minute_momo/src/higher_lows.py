"""急跌后低点抬高 (镜像: 急涨后高点降低)。规则见 SPEC.md 第三轮。只用训练期。"""
import os, numpy as np, pandas as pd
from multiprocessing import get_context
ROOT = os.path.expanduser('~/Data/thetadata/QQQ'); COMM = 0.013; Z = 2.5; HS = (5, 15, 30, 60); TSTOP = 60
m1 = pd.read_parquet('data/qqq_1m.parquet'); m1 = m1[m1.ts < pd.Timestamp('2024-11-01')].sort_values('ts')   # 时间墙
m1['date'] = m1.ts.dt.strftime('%Y%m%d'); m1['mod'] = m1.ts.dt.hour * 60 + m1.ts.dt.minute - 570
full = m1.groupby('date')['mod'].count(); m1 = m1[m1.date.isin(full[full == 390].index)]; m1['b5'] = m1['mod'] // 5
days = sorted(m1.date.unique()); G = {d: g for d, g in m1.groupby('date')}
B = {d: g.groupby('b5').agg(high=('high', 'max'), low=('low', 'min'), close=('close', 'last')) for d, g in G.items()}
r5 = pd.Series({d: np.diff(np.log(B[d].close.values)) for d in days})
sig = {d: np.concatenate(r5.iloc[i - 5:i].values).std() for i, d in enumerate(days) if i >= 5}

def detect(H, L, C, s):
    """多头视角 (做空时传入取负互换后的序列)。返回 [(版本, e, 入场K线 j, 止损价, D)]"""
    out = []; n = len(L)
    for e in range(6, n - 2):
        if L[e] > L[e - 6:e].min(): continue
        D = H[e - 6:e].max() - L[e]
        if D / abs(C[e]) < Z * s * np.sqrt(6): continue
        piv = []; done = set()
        for j in range(e + 1, min(e + 13, n)):
            if L[j] < L[e]: break
            if j == e + 4 and 'ctl' not in done: out.append(('ctl', e, j, L[e] - .01, D)); done.add('ctl')
            p = j - 1
            if p >= e + 2 and L[p] < L[p - 1] and L[j] > L[p] and L[p] > L[e]:
                piv.append(p)
                if 'N1' not in done: out.append(('N1', e, j, L[p] - .01, D)); done.add('N1')
                if len(piv) >= 2 and L[piv[-1]] > L[piv[-2]] and 'N2' not in done: out.append(('N2', e, j, L[p] - .01, D)); done.add('N2')
    return out

ev = []
for d in days:
    if d not in sig: continue
    b = B[d]; g = G[d]; h1, l1, c1 = g.high.values, g.low.values, g.close.values
    for side in (1, -1):
        H, L, C = (b.high.values, b.low.values, b.close.values) if side == 1 else (-b.low.values, -b.high.values, -b.close.values)
        for (v, e, j, stp, D) in detect(H, L, C, sig[d]):
            k = 5 * j + 4
            if k < 15 or k > 320: continue
            entry = c1[k]; stop = side * stp; R = side * (entry - stop)
            r = dict(date=d, v=v, side=side, e=e, j=j, k=k, entry=entry, Dbp=D / entry * 1e4, wait=(j - e) * 5, R=R,
                     retr=side * (entry - side * L[e]) / D)
            for hh in HS: r[f'f{hh}'] = side * (c1[k + hh] / entry - 1) * 1e4 if k + hh < 390 else np.nan
            x, px = min(k + TSTOP, 384), None
            if R >= .05:
                tgt = entry + side * 2 * R
                for q in range(k + 1, x + 1):
                    if (l1[q] <= stop) if side == 1 else (h1[q] >= stop): x, px = q, stop; break
                    if (h1[q] >= tgt) if side == 1 else (l1[q] <= tgt): x, px = q, tgt; break
                if px is None: px = c1[x]
                r.update(x=x, r=side * (px - entry) / R)
            else: r.update(x=-1, r=np.nan)
            ev.append(r)
E = pd.DataFrame(ev)

def price_day(args):
    d, t = args; t = t.copy(); t['opt'] = np.nan; t['opt30'] = np.nan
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
        a = px(right, k0, r.k + 1, 'ask')
        res.append(((px(right, k0, r.x + 1, 'bid') - a - COMM) * 100 if r.x > 0 else np.nan, (px(right, k0, r.k + 31, 'bid') - a - COMM) * 100))
    t[['opt', 'opt30']] = res
    return t
with get_context('fork').Pool(8) as p: E = pd.concat(p.map(price_day, [(d, g) for d, g in E.groupby('date')]))
E['yr'] = np.where(E.date < '20231101', 'Y1', 'Y2'); E.to_parquet('out/higher_lows_events.parquet')

def cl(x, col):
    x = x.dropna(subset=[col]); n = len(x)
    if n < 20: return f'n={n}'
    m = x[col].mean(); s = x.groupby('date')[col].agg(lambda v: (v - m).sum()); se = np.sqrt((s ** 2).sum()) / n
    return f'{m:+.2f} [{m-1.96*se:+.2f},{m+1.96*se:+.2f}] z={m/se:+.1f}'
pd.set_option('display.width', 320)
print(f'训练期 {days[5]}..{days[-1]}; f* = 入场后 h 分钟顺向收益 bp; r = 规则的 R(止盈 2R); opt = 期权净盈亏 美元/张; 区间按天聚类')
rows = []
for v in ('N1', 'N2', 'ctl'):
    g = E[E.v == v]
    for nm, x in (('ALL', g), ('Y1', g[g.yr == 'Y1']), ('Y2', g[g.yr == 'Y2']), ('急跌后做多', g[g.side == 1]), ('急涨后做空', g[g.side == -1])):
        tr = x.dropna(subset=['r'])
        rows.append(dict(v=v, part=nm, n=len(x), days=x.date.nunique(), Dbp=round(x.Dbp.median(), 0), wait=x.wait.median(), retr=round(x.retr.median(), 2),
                         f5=cl(x, 'f5'), f15=cl(x, 'f15'), f30=cl(x, 'f30'), f60=cl(x, 'f60'), win=round((tr.r > 0).mean(), 3), r=cl(tr, 'r'), opt=cl(tr, 'opt'), opt30=cl(x, 'opt30')))
print(pd.DataFrame(rows).to_string(index=False))
