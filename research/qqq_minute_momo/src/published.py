"""四条已发表日内策略在 QQQ 上的复现。规则见 SPEC.md 第四轮。只用训练期。
    ../spx_fly/.venv/bin/python src/published.py > out/published_summary.txt
"""
import os, glob, numpy as np, pandas as pd
from multiprocessing import get_context
ROOT = os.path.expanduser('~/Data/thetadata/QQQ'); COMM = 0.013
m1 = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob('data/qqq_1m*.parquet'))]).drop_duplicates('ts')
m1 = m1[m1.ts < pd.Timestamp('2024-11-01')].sort_values('ts')                      # 时间墙
m1['date'] = m1.ts.dt.strftime('%Y%m%d'); m1['mod'] = m1.ts.dt.hour * 60 + m1.ts.dt.minute - 570
full = m1.groupby('date')['mod'].count(); m1 = m1[m1.date.isin(full[full == 390].index)]
days = sorted(m1.date.unique()); G = {d: g for d, g in m1.groupby('date')}
daily, trades = [], []
moves = []                                  # 每天 |close_t/open-1| 序列, 给 NOISE 用
prev_close = None
for d in days:
    g = G[d]; o, h, l, c, v = g.open.values, g.high.values, g.low.values, g.close.values, g.volume.values.astype(float)
    row = dict(date=d, oc=(c[-1] / o[0] - 1) * 1e4)
    vwap = np.cumsum((h + l + c) / 3 * v) / np.maximum(np.cumsum(v), 1)
    # --- ORB
    side = np.sign(c[4] - o[0]); row['orb'] = 0.; row['orb_n'] = 0; row['orb_side'] = side
    if side != 0:
        entry = o[5]; stop = l[:5].min() if side == 1 else h[:5].max(); R = side * (entry - stop)
        if R > 0:
            tgt = entry + side * 10 * R; x, px = 389, c[389]
            for k in range(5, 390):
                if (l[k] <= stop) if side == 1 else (h[k] >= stop): x, px = k, stop; break
                if (h[k] >= tgt) if side == 1 else (l[k] <= tgt): x, px = k, tgt; break
            row.update(orb=side * (px / entry - 1) * 1e4, orb_n=2, orb_R=side * (px - entry) / R)
            trades.append(dict(date=d, strat='ORB', side=side, k=4, x=min(x, 384), entry=entry))   # 期权: 09:35 快照进
    # --- VWAP 趋势 (在每根收盘按收盘价调仓)
    pos = np.sign(c - vwap); pos[pos == 0] = np.nan; pos = pd.Series(pos).ffill().fillna(0).values
    ret = np.diff(c) / c[:-1]
    row['vwap'] = (pos[:-1] * ret).sum() * 1e4
    row['vwap_long'] = (np.where(pos[:-1] > 0, ret, 0)).sum() * 1e4; row['vwap_short'] = (np.where(pos[:-1] < 0, -ret, 0)).sum() * 1e4
    row['vwap_n'] = np.abs(np.diff(np.concatenate([[0], pos[:-1], [0]]))).sum()                     # 成交的「边」数(反手算 2)
    # --- NOISE
    row['noise'] = 0.; row['noise_n'] = 0; row['noise_long'] = 0.; row['noise_short'] = 0.
    if len(moves) >= 14 and prev_close is not None:
        sg = np.mean(moves[-14:], axis=0)
        ub = max(o[0], prev_close) * (1 + sg); lb = min(o[0], prev_close) * (1 - sg)
        p, ep, ek = 0, None, None
        for m in list(range(30, 390, 30)) + [390]:
            k = m - 1; px = c[k]                                 # m 时刻价格 = 第 m-1 根收盘
            if p != 0 and (m == 390 or ((px < max(ub[k], vwap[k])) if p == 1 else (px > min(lb[k], vwap[k])))):
                r = p * (px / ep - 1) * 1e4; row['noise'] += r; row['noise_long' if p == 1 else 'noise_short'] += r; row['noise_n'] += 2
                trades.append(dict(date=d, strat='NOISE', side=p, k=ek, x=min(k, 384), entry=ep)); p = 0
            if p == 0 and m < 390:
                if px > ub[k]: p = 1
                elif px < lb[k]: p = -1
                if p != 0: ep, ek = px, k
    # --- GAO
    row['gao'] = 0.; row['gao_n'] = 0
    if prev_close is not None:
        s = np.sign(c[29] / prev_close - 1)
        if s != 0:
            row.update(gao=s * (c[389] / c[359] - 1) * 1e4, gao_n=2, gao_side=s)
            trades.append(dict(date=d, strat='GAO', side=s, k=359, x=384, entry=c[359]))
    row['last30'] = (c[389] / c[359] - 1) * 1e4
    moves.append(np.abs(c / o[0] - 1)); prev_close = c[-1]; daily.append(row)
D = pd.DataFrame(daily); T = pd.DataFrame(trades)

def price_day(args):
    d, t = args; t = t.copy(); t['opt'] = np.nan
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
        res.append((px(right, k0, r.x + 1, 'bid') - px(right, k0, r.k + 1, 'ask') - COMM) * 100)
    t['opt'] = res; return t
Topt = T[T.date >= '20221101']
with get_context('fork').Pool(8) as p: Topt = pd.concat(p.map(price_day, [(d, g) for d, g in Topt.groupby('date')]))
D.to_parquet('out/published_daily.parquet'); Topt.to_parquet('out/published_trades.parquet')

def line(x, col, ncol, cost):
    r = x[col] - cost * x[ncol]; n = len(r); m, s = r.mean(), r.std()
    return f'{m:+.2f} (t={m/s*np.sqrt(n):+.1f}, SR={m/s*np.sqrt(252):+.2f})'
END = dict(orb='20230217', vwap='20230928', noise='20240430', gao='20131231')
pd.set_option('display.width', 300)
print(f'数据 {days[0]}..{days[-1]}, {len(days)} 天; 每日收益 bp(正股, 不加杠杆); t 按天; SR = 年化夏普; 成本 = 每边 bp\n')
rows = []
for s in ('orb', 'vwap', 'noise', 'gao'):
    for nm, x in (('论文样本内', D[D.date <= END[s]]), ('发表后', D[D.date > END[s]]), ('Y1 2022-11..2023-10', D[(D.date >= '20221101') & (D.date < '20231101')]), ('Y2 2023-11..2024-10', D[D.date >= '20231101'])):
        if len(x) < 30: continue
        rows.append(dict(strat=s.upper(), part=nm, days=len(x), sides_per_day=round(x[f'{s}_n'].mean(), 1), QQQ_oc=round(x.oc.mean(), 2),
                         gross=line(x, s, f'{s}_n', 0), c025=line(x, s, f'{s}_n', .25), c05=line(x, s, f'{s}_n', .5), c1=line(x, s, f'{s}_n', 1)))
print(pd.DataFrame(rows).to_string(index=False))
print('\n== 细节 ==')
t = D[D.orb_n > 0]; print(f'ORB: {len(t)} 笔, 胜率 {(t.orb_R > 0).mean():.3f}, 平均 {t.orb_R.mean():+.3f}R (论文 24% / +0.13R); 多单 {t[t.orb_side==1].orb.mean():+.2f} bp ({(t.orb_side==1).sum()} 笔), 空单 {t[t.orb_side==-1].orb.mean():+.2f} bp')
for a, b in (('20160101', '20230217'), ('20230218', '20241031')):
    y = t[(t.date >= a) & (t.date <= b)]
    if len(y): print(f'   {a}..{b}: {len(y)} 笔, 胜率 {(y.orb_R>0).mean():.3f}, 平均 {y.orb_R.mean():+.3f}R')
print(f'VWAP: 多头段 {D.vwap_long.mean():+.2f} bp/天, 空头段 {D.vwap_short.mean():+.2f} bp/天, 每天成交 {D.vwap_n.mean():.0f} 边')
print(f'NOISE: 多 {D.noise_long.mean():+.2f} bp/天, 空 {D.noise_short.mean():+.2f} bp/天, 有交易的天占 {(D.noise_n>0).mean():.2f}')
g = D[D.gao_n > 0]; print(f'GAO: 做多日 {g[g.gao_side==1].gao.mean():+.2f} bp ({(g.gao_side==1).sum()} 天), 做空日 {g[g.gao_side==-1].gao.mean():+.2f} bp; 尾盘 30 分钟无条件做多 {D.last30.mean():+.2f} bp; 方向正确率 {(g.gao>0).mean():.3f}')
print('\n== 0DTE 期权口径 (美元/张, ask 进 bid 出扣佣金; 2022-11 起) ==')
for s, x in Topt.groupby('strat'):
    y = x.dropna(subset=['opt']); dm = y.groupby('date').opt.sum(); se = dm.std() / np.sqrt(len(dm))
    print(f'{s}: {len(y)} 笔, 每笔 {y.opt.mean():+.1f}, 每天 {dm.mean():+.1f} [{dm.mean()-1.96*se:+.1f}, {dm.mean()+1.96*se:+.1f}], 胜率 {(y.opt>0).mean():.3f}')
