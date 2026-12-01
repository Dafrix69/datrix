"""F-0040 … F-0044 共用: QQQ 0DTE 每分钟 NBBO → 每天一张近价报价面板 (~/Data/fopt_cache/miner/d4/q/<YYYYMMDD>.parquet)。

用法:  python F0040_build_quotes.py disc     # 发现段 2023-07-03..2025-06-30
       python F0040_build_quotes.py conf     # 发现段最后 40 天(预热, 已建) + 确认段 2025-07-01..2026-11-05; 定型之后才许跑
只经 fopt_common 读数。每行 = (分钟 m, 档位 k, 右 cp): m = 距零点分钟数 (570 = 09:30), quote_1m_dte0 的 T 行 = T 时刻 NBBO 快照;
k = 行权价在当日行权价列表里相对「最接近 S(m) 的行权价」的位置差 (−8..+8), S(m) = underlying_1m 在 m 的值 (= m 时刻价格, 0 值向后填)。
列: K, bid, ask, bsz, asz, bc, ac (bid/ask condition), S。原始行不做任何清洗, 清洗在因子脚本里。
"""
import os, sys, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt

OUT = os.path.expanduser('~/Data/fopt_cache/miner/d4/q'); os.makedirs(OUT, exist_ok=True)
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30'))
CONF = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-11-05'))
NK = 8


def build_one(a):
    day, path, upath = a; f = os.path.join(OUT, day.strftime('%Y%m%d') + '.parquet')
    if os.path.exists(f): return day, 0
    d = read_opt(path, usecols=['strike', 'right', 'timestamp', 'bid_size', 'bid', 'bid_condition', 'ask_size', 'ask', 'ask_condition'])
    u = read_opt(upath, usecols=['timestamp', 'underlying_price'])
    d['m'] = ((pd.to_datetime(d.timestamp) - day).dt.total_seconds() // 60).astype(int)
    d = d[(d.m >= 570) & (d.m < 960)]
    um = ((pd.to_datetime(u.timestamp) - day).dt.total_seconds() // 60).astype(int)
    S = pd.Series(u.underlying_price.values, index=um.values); S = S[S > 0]; S = S[~S.index.duplicated()]
    S = S.reindex(range(570, 961)).ffill()
    ks = np.sort(d.strike.unique()); pos = pd.Series(np.arange(len(ks)), index=ks)
    Sm = S.reindex(d.m).values; ok = np.isfinite(Sm); d = d[ok].copy(); Sm = Sm[ok]
    ctr = np.abs(ks[None, :] - S.reindex(range(570, 960)).fillna(-1e9).values[:, None]).argmin(1)     # 每分钟最近行权价的位置
    d['k'] = pos.reindex(d.strike).values - ctr[d.m.values - 570]; d['S'] = Sm
    d = d[d.k.abs() <= NK]
    o = pd.DataFrame(dict(m=d.m.values.astype('int16'), k=d.k.values.astype('int8'), cp=np.where(d.right.str[0] == 'C', 1, -1).astype('int8'),
                          K=d.strike.values, bid=d.bid.values, ask=d.ask.values, bsz=d.bid_size.values, asz=d.ask_size.values,
                          bc=d.bid_condition.values.astype('int16'), ac=d.ask_condition.values.astype('int16'), S=d.S.values))
    o = o.sort_values(['m', 'k', 'cp']); o.to_parquet(f + '.tmp'); os.replace(f + '.tmp', f)
    return day, len(o)


def day_list(mode):
    q = dict(opt_files('quote_1m_dte0')); u = dict(opt_files('underlying_1m')); days = sorted(set(q) & set(u))
    disc = [d for d in days if DISC[0] <= d <= DISC[1]]             # 发现段
    use = disc if mode == 'disc' else disc[-40:] + [d for d in days if CONF[0] <= d <= CONF[1]]   # 确认段 + 预热
    return use, q, u


if __name__ == '__main__':
    mode = sys.argv[1]; use, q, u = day_list(mode)
    with Pool(3) as p:
        n = 0
        for day, k in p.imap_unordered(build_one, [(d, q[d], u[d]) for d in use], chunksize=4): n += k > 0
    print('done', mode, len(use), 'built', n)
