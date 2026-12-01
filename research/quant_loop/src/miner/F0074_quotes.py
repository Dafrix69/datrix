"""F-0074 (描述): F-0052a 的每笔期权交易 + 随机对照, 取入场 / 出场分钟的 bid / ask、标的价、入场 delta。只跑发现段 2023-07-03..2025-06-30。
输出 ~/Data/fopt_cache/miner/d7/f74_quotes.parquet (eid, date, kind=event/ctl, right(C/P), strike, m0, m1, bid0, ask0, bid1, ask1, S0, S1, delta0)。
用法: python F0074_quotes.py"""
import os, sys, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from fopt_common import opt_files, read_opt
from F0010_build_minutes import bs_delta, YEAR
D5 = os.path.expanduser('~/Data/fopt_cache/miner/d5'); D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
NCTL, HOLD = 5, 9


def one(a):
    day, path, evs = a
    q = read_opt(path, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'])
    q['m'] = ((pd.to_datetime(q.timestamp) - pd.Timestamp(day)).dt.total_seconds() // 60).astype(int); q['right'] = q.right.str[0]
    q = q[(q.bid > 0) & (q.ask > q.bid)].set_index(['right', 'm', 'strike']).sort_index()
    p = pd.read_parquet(f'{MIN}/{day}.parquet', columns=['m', 'S', 'S960']); S = dict(zip(p.m, p.S)); S[960] = p.S960.iloc[0]
    rng = np.random.default_rng(74000000 + int(day) % 1000000); rows = []
    cand = [('event', r, k, m0, m1) for r, k, m0, m1 in evs]
    for _ in range(NCTL * len(evs)):
        m0 = int(rng.integers(600, 931)); cand.append(('ctl', 'C' if rng.random() < 0.5 else 'P', None, m0, m0 + HOLD))
    for kind, right, k, m0, m1 in cand:
        try:
            c0 = q.loc[(right, m0)]
            if k is None:
                k = c0.index[np.argmin(np.abs(c0.index.values - S[m0]))]
                if abs(k - S[m0]) > 1.0: continue
            if m1 >= 960: continue
            b0, a0 = c0.loc[k, 'bid'], c0.loc[k, 'ask']; b1, a1 = q.loc[(right, m1, k), ['bid', 'ask']]
        except KeyError: continue
        rows.append(dict(date=day, kind=kind, right=right, strike=float(k), m0=m0, m1=m1, bid0=b0, ask0=a0, bid1=b1, ask1=a1, S0=S[m0], S1=S[m1]))
    return rows


if __name__ == '__main__':
    o = pd.read_parquet(f'{D5}/options_disc.parquet'); o = o[(o.date >= '20230703') & (o.date <= '20250630')].dropna(subset=['usd'])     # 发现段
    paths = {d.strftime('%Y%m%d'): p for d, p in opt_files('quote_1m_dte0')}
    jobs = [(d, paths[d], [('C' if r.dir == 1 else 'P', r.strike, 570 + int(r.i) + 1, 570 + int(r.i) + 1 + int(r.hold)) for r in g.itertuples()]) for d, g in o.groupby('date')]
    with Pool(4) as pool: res = [x for r in pool.imap(one, jobs, chunksize=4) for x in r]
    t = pd.DataFrame(res); t['eid'] = np.arange(len(t))
    tau = (960 - t.m0.values) * 60.0 / YEAR
    t['delta0'] = bs_delta(t.S0.values, t.strike.values, tau, ((t.bid0 + t.ask0) / 2).values, (t.right == 'C').values)
    t.to_parquet(f'{D7}/f74_quotes.parquet'); print(t.kind.value_counts().to_dict(), '原表', len(o)); print(t.head(3).to_string())
    # 与 F-0052 期权口径的已知答案核对: 100·(bid1 − ask0) − 1.30 的均值应为 −4.51
    e = t[t.kind == 'event']; print('ask 买 bid 卖 −1.30:', round((100 * (e.bid1 - e.ask0) - 1.30).mean(), 2), ' 入场点差', round(100 * (e.ask0 - e.bid0).mean(), 2))
