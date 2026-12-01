"""第三轮补充: 低点抬高后爆量触发。读 out/higher_lows_events.parquet 的 N1 事件。只用训练期。"""
import os, numpy as np, pandas as pd
import importlib.util, sys
ROOT = os.path.expanduser('~/Data/thetadata/QQQ'); COMM = 0.013; HS = (5, 15, 30, 60); TSTOP = 60; VM = 3.0
m1 = pd.read_parquet('data/qqq_1m.parquet'); m1 = m1[m1.ts < pd.Timestamp('2024-11-01')].sort_values('ts')
m1['date'] = m1.ts.dt.strftime('%Y%m%d'); G = {d: g for d, g in m1.groupby('date')}
N1 = pd.read_parquet('out/higher_lows_events.parquet'); N1 = N1[N1.v == 'N1']
ev = []
for t in N1.itertuples():
    g = G[t.date]; o, h, l, c, v = g.open.values, g.high.values, g.low.values, g.close.values, g.volume.values
    side = t.side; stop = t.entry - side * t.R
    ext = l[5 * t.e:5 * t.e + 5].min() if side == 1 else h[5 * t.e:5 * t.e + 5].max()
    got = set()
    for k in range(t.k + 1, min(5 * t.e + 4 + 60, 320) + 1):
        if (l[k] < ext) if side == 1 else (h[k] > ext): break
        if v[k] < VM * v[k - 20:k].mean(): continue
        for name, ok in (('V-up', side * (c[k] - o[k]) > 0), ('V-any', True)):
            if not ok or name in got: continue
            got.add(name); entry = c[k]; R = side * (entry - stop)
            r = dict(date=t.date, v=name, side=side, k=k, entry=entry, R=R, wait=k - (5 * t.e + 4), volx=v[k] / v[k - 20:k].mean())
            for hh in HS: r[f'f{hh}'] = side * (c[k + hh] / entry - 1) * 1e4 if k + hh < 390 else np.nan
            x, px = min(k + TSTOP, 384), None
            if R >= .05:
                tgt = entry + side * 2 * R
                for q in range(k + 1, x + 1):
                    if (l[q] <= stop) if side == 1 else (h[q] >= stop): x, px = q, stop; break
                    if (h[q] >= tgt) if side == 1 else (l[q] <= tgt): x, px = q, tgt; break
                if px is None: px = c[x]
                r.update(x=x, r=side * (px - entry) / R)
            else: r.update(x=-1, r=np.nan)
            ev.append(r)
        if len(got) == 2: break
E = pd.DataFrame(ev)
def price_day(d, t):
    t = t.copy(); t['opt'] = np.nan; t['opt30'] = np.nan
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
        k0 = strikes[np.argmin(np.abs(strikes - r.entry))]; right = 'CALL' if r.side == 1 else 'PUT'; a = px(right, k0, r.k + 1, 'ask')
        res.append(((px(right, k0, r.x + 1, 'bid') - a - COMM) * 100 if r.x > 0 else np.nan, (px(right, k0, r.k + 31, 'bid') - a - COMM) * 100))
    t[['opt', 'opt30']] = res
    return t
E = pd.concat([price_day(d, g) for d, g in E.groupby('date')]); E['yr'] = np.where(E.date < '20231101', 'Y1', 'Y2'); E.to_parquet('out/higher_lows_vol_events.parquet')
def cl(x, col):
    x = x.dropna(subset=[col]); n = len(x)
    if n < 20: return f'n={n}'
    m = x[col].mean(); s = x.groupby('date')[col].agg(lambda v: (v - m).sum()); se = np.sqrt((s ** 2).sum()) / n
    return f'{m:+.2f} [{m-1.96*se:+.2f},{m+1.96*se:+.2f}] z={m/se:+.1f}'
pd.set_option('display.width', 320); rows = []
for v in ('V-up', 'V-any'):
    g = E[E.v == v]
    for nm, x in (('ALL', g), ('Y1', g[g.yr == 'Y1']), ('Y2', g[g.yr == 'Y2']), ('急跌后做多', g[g.side == 1]), ('急涨后做空', g[g.side == -1])):
        tr = x.dropna(subset=['r'])
        rows.append(dict(v=v, part=nm, n=len(x), days=x.date.nunique(), wait=x.wait.median(), volx=round(x.volx.median(), 1), f5=cl(x, 'f5'), f15=cl(x, 'f15'), f30=cl(x, 'f30'), f60=cl(x, 'f60'),
                         win=round((tr.r > 0).mean(), 3), r=cl(tr, 'r'), opt=cl(tr, 'opt'), opt30=cl(x, 'opt30')))
print(f'N1 事件 {len(N1)} 个; 其中出现爆量: ' + str(E.groupby("v").size().to_dict()))
print(pd.DataFrame(rows).to_string(index=False))
