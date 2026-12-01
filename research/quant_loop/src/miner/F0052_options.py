"""F-0052 期权口径 (描述): 规则 a 的每笔交易, t+1 分钟按 ask 买最近行权价的 0DTE call (做空事件买 put), 出场分钟按 bid 卖, 每边 0.65 美元/张。
只跑发现段 (2023-07-03..2025-06-30)。假设 quote_1m_dte0 的时间戳 T = T 时刻的快照。出场在 16:00 的不算。
用法: python F0052_options.py"""
import os, sys, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
from factor_eval import _cluster
D5 = os.path.expanduser('~/Data/fopt_cache/miner/d5')


def one(a):
    day, path, trs = a
    q = read_opt(path, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'])
    q['m'] = ((pd.to_datetime(q.timestamp) - pd.Timestamp(day)).dt.total_seconds() // 60).astype(int)
    q = q[(q.bid > 0) & (q.ask > q.bid)].set_index(['right', 'm', 'strike']).sort_index()
    out = []
    for dir_, i, ex, entry, bp in trs:
        right = 'CALL' if dir_ == 1 else 'PUT'; m0, m1 = 570 + i + 1, 570 + ex
        rec = dict(date=day, dir=dir_, i=i, stock_bp=bp, usd=np.nan, ask0=np.nan, bid1=np.nan, spread0=np.nan, hold=ex - i - 1)
        try:
            c0 = q.loc[(right, m0)]; k = c0.index[np.argmin(np.abs(c0.index.values - entry))]
            if abs(k - entry) <= 1.0 and m1 < 960:
                a0, b0 = c0.loc[k, 'ask'], c0.loc[k, 'bid']; b1 = q.loc[(right, m1, k), 'bid']
                rec.update(usd=100 * (b1 - a0) - 1.30, ask0=a0, bid1=b1, spread0=a0 - b0, strike=k)
        except KeyError: pass
        out.append(rec)
    return out


if __name__ == '__main__':
    tr = pd.read_parquet(f'{D5}/trades_disc.parquet'); tr = tr[(tr.date >= '20230703') & (tr.date <= '20250630')]     # 发现段
    paths = {d.strftime('%Y%m%d'): p for d, p in opt_files('quote_1m_dte0')}
    jobs = [(d, paths[d], [(int(r.dir), int(r.i), int(r.ta_exit), r.entry, r.ta_bp) for r in g.itertuples()]) for d, g in tr.groupby('date') if d in paths]
    with Pool(3) as pool: res = [x for r in pool.imap_unordered(one, jobs, chunksize=4) for x in r]
    o = pd.DataFrame(res); o.to_parquet(f'{D5}/options_disc.parquet'); g = o.dropna(subset=['usd'])
    m, se, t, n = _cluster(g.usd, g.date)
    print(f'交易 {len(o)}, 有报价 {len(g)} ({g.date.nunique()} 天); 每笔 {m:.2f} 美元/张 (t {t:.2f}); 胜率 {(g.usd > 0).mean():.3f}; 入场点差均值 {100 * g.spread0.mean():.2f} 美元; 入场 ask 均值 {g.ask0.mean():.2f}; 持有分钟均值 {g.hold.mean():.1f}')
    print('不计佣金:', round(m + 1.30, 2), ' 分方向:', g.groupby('dir').usd.mean().round(2).to_dict(), ' 分年:', g.groupby(g.date.str[:4]).usd.mean().round(2).to_dict())
    print('同一批的正股每笔 bp:', round(g.stock_bp.mean(), 2))
    print('抽 3 笔原始:'); print(g.sample(3, random_state=1).to_string(index=False))
