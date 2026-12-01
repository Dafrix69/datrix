"""QQQ 0DTE 单腿：点差成本 vs 分钟级波动（只用训练期 date < 2024-11-01）。
用法: python3 src/feasibility.py [起始日 YYYYMMDD] [结束日 YYYYMMDD]
成交口径: 买在 ask, 卖在 bid, 佣金 0.65 美元/张/边。信号只用到 T 为止的标的价, 入场用 T+1 的快照。
"""
import sys, glob, os, gzip
import numpy as np, pandas as pd
from multiprocessing import Pool

ROOT = os.path.expanduser('~/Data/thetadata/QQQ')
TRAIN_END = '20241101'
COMM = 0.0065 * 2          # 往返佣金, 折成每股美元
HS = (1, 3, 5, 10)
K = 3
LAT = int(os.environ.get('LAT', '1'))
OUT = os.environ.get('OUT', 'out/feasibility_rows.parquet')

def one_day(d):
    y = d[:4]
    qf = f'{ROOT}/quote_1m_dte0/{y}/{d}.csv.gz'; uf = f'{ROOT}/underlying_1m/{y}/{d}.csv.gz'
    if not (os.path.exists(qf) and os.path.exists(uf)): return None
    u = pd.read_csv(uf, usecols=['timestamp', 'underlying_price'], parse_dates=['timestamp'])
    u = u[u.underlying_price > 0].set_index('timestamp').underlying_price
    q = pd.read_csv(qf, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'], parse_dates=['timestamp'])
    q = q[(q.bid > 0) & (q.ask > q.bid)]
    bid = q.pivot_table(index='timestamp', columns=['right', 'strike'], values='bid')
    ask = q.pivot_table(index='timestamp', columns=['right', 'strike'], values='ask')
    idx = pd.date_range(f'{d} 09:30', f'{d} 16:00', freq='1min')
    u = u.reindex(idx); bid = bid.reindex(idx); ask = ask.reindex(idx)
    rows = []
    strikes = np.array(sorted(set(bid.columns.get_level_values(1))))
    for i in range(K + 5, len(idx) - 16):       # 09:38 .. 15:44, 留出持有期
        s = u.iloc[i]
        if not np.isfinite(s) or not np.isfinite(u.iloc[i - K]): continue
        mom = np.log(s / u.iloc[i - K])
        j = i + LAT                               # LAT=1: 入场快照严格晚于信号; LAT=0: 零延迟上限
        for off in (0, 1):                        # 0=最近行权价(ATM), 1=虚一档
            for right, sgn in (('CALL', 1), ('PUT', -1)):
                k0 = strikes[np.argmin(np.abs(strikes - s))] + sgn * off
                c = (right, k0)
                if c not in ask.columns: continue
                a, b = ask[c].iloc[j], bid[c].iloc[j]
                if not (np.isfinite(a) and np.isfinite(b)): continue
                r = dict(date=d, t=idx[i].strftime('%H:%M'), right=right, off=off, mom=mom,
                         spot=s, ask=a, bid=b)
                for h in HS:
                    r[f'bid{h}'] = bid[c].iloc[j + h]; r[f'ask{h}'] = ask[c].iloc[j + h]
                    r[f'u{h}'] = u.iloc[j + h] / u.iloc[j] - 1 if np.isfinite(u.iloc[j]) else np.nan
                rows.append(r)
    return pd.DataFrame(rows)

if __name__ == '__main__':
    lo = sys.argv[1] if len(sys.argv) > 1 else '20231101'
    hi = sys.argv[2] if len(sys.argv) > 2 else '20241031'
    days = sorted(os.path.basename(f)[:8] for f in glob.glob(f'{ROOT}/quote_1m_dte0/*/*.csv.gz'))
    days = [d for d in days if lo <= d <= hi and d < TRAIN_END]   # 时间墙
    with Pool(8) as p: dfs = [x for x in p.map(one_day, days) if x is not None and len(x)]
    df = pd.concat(dfs); df.to_parquet(OUT)
    print('days', df.date.nunique(), 'rows', len(df), lo, hi)
