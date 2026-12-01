"""F-0010 … F-0015 共用: QQQ 0DTE 单腿成交 → 每天一张分钟面板 (~/Data/fopt_cache/miner/min/<YYYYMMDD>.parquet)。

用法:  python F0010_build_minutes.py disc [N]     # 发现段 2023-07-03..2025-06-30 (N = 只跑均匀抽的前 N 天, 试跑用)
       python F0010_build_minutes.py conf         # 发现段最后 40 天(预热) + 确认段 2025-07-01..2026-11-05; 定型之后才许跑
只经 fopt_common 读数。分钟桶 m = 成交时刻落在 [m, m+1 分钟) 的成交; 列 S = underlying_1m 在 m 的值 = m 时刻的价格。
"""
import os, sys, numpy as np, pandas as pd
from math import erf
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt

OUT = os.path.expanduser('~/Data/fopt_cache/miner/min'); os.makedirs(OUT, exist_ok=True)
HIST = os.path.expanduser('~/Data/fopt_cache/miner/size_hist'); os.makedirs(HIST, exist_ok=True)
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30'))
CONF = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-11-05'))
KEEP = (18, 95, 125, 126)                      # 单腿: 常规、ISO 扫单、单腿拍卖(非 ISO / ISO)。冻结
COLS = ['strike', 'right', 'trade_timestamp', 'condition', 'size', 'price', 'bid', 'ask']
YEAR = 365.0 * 24 * 3600
HMAX = 5000


def ncdf(x):
    from scipy.special import ndtr
    return ndtr(x)


def bs_delta(S, K, tau, mid, is_call):
    """用中间价二分反推隐含波动, 返回带号 delta (call 正 put 负)。中间价 <= 内在价值 → ±1。"""
    intr = np.where(is_call, np.maximum(S - K, 0), np.maximum(K - S, 0))
    lo = np.full(len(S), 0.005); hi = np.full(len(S), 20.0); st = np.sqrt(tau)
    for _ in range(40):
        sg = (lo + hi) / 2; d1 = (np.log(S / K) + 0.5 * sg * sg * tau) / (sg * st); d2 = d1 - sg * st
        call = S * ncdf(d1) - K * ncdf(d2); px = np.where(is_call, call, call - S + K)
        up = px < mid; lo = np.where(up, sg, lo); hi = np.where(up, hi, sg)
    sg = (lo + hi) / 2; d1 = (np.log(S / K) + 0.5 * sg * sg * tau) / (sg * st)
    dl = np.where(is_call, ncdf(d1), ncdf(d1) - 1.0)
    deep = mid <= intr + 1e-9
    return np.where(deep, np.where(is_call, 1.0, -1.0), dl)


def load_trades(day, path, upath):
    """合格单腿成交 + 每笔的 s、delta。返回 (trades, 分钟标的价序列)。"""
    d = read_opt(path, usecols=COLS)
    u = read_opt(upath, usecols=['timestamp', 'underlying_price'])
    ts = pd.to_datetime(d.trade_timestamp); sec = (ts - day).dt.total_seconds().values
    d['sec'] = sec; d['m'] = np.floor(sec / 60).astype(int)
    d = d[d.condition.isin(KEEP) & (d.bid > 0) & (d.ask > d.bid) & (d.m >= 570) & (d.m < 960) & (d['size'] > 0)].copy()
    um = ((pd.to_datetime(u.timestamp) - day).dt.total_seconds() // 60).astype(int)
    S = pd.Series(u.underlying_price.values, index=um.values); S = S[S > 0]; S = S[~S.index.duplicated()]
    S = S.reindex(range(570, 961)).ffill()                         # 0 值行: 用当天前一分钟顶 (只向后填, 不用未来)
    d['S'] = S.reindex(d.m).values; d = d[np.isfinite(d.S)].copy()
    d['s'] = np.where(d.price >= d.ask, 1.0, np.where(d.price <= d.bid, -1.0, 0.0))
    call = (d.right.str[0] == 'C').values
    tau = np.maximum(960 * 60 - d.sec.values, 60.0) / YEAR
    d['delta'] = bs_delta(d.S.values, d.strike.values, tau, ((d.bid + d.ask) / 2).values, call)
    d['cp'] = np.where(call, 1.0, -1.0)
    return d, S


def hist_one(a):
    day, path, upath = a; f = os.path.join(HIST, day.strftime('%Y%m%d') + '.npy')
    if os.path.exists(f): return
    d = read_opt(path, usecols=COLS)
    sec = (pd.to_datetime(d.trade_timestamp) - day).dt.total_seconds().values; m = np.floor(sec / 60)
    ok = d.condition.isin(KEEP).values & (d.bid > 0).values & (d.ask > d.bid).values & (m >= 570) & (m < 960) & (d['size'] > 0).values
    np.save(f, np.bincount(np.minimum(d['size'].values[ok], HMAX), minlength=HMAX + 1))


def size_thresholds(days):
    """每天的大单阈值: 此前 20 个交易日全部合格单腿成交张数的合并 90 / 99 分位 (按笔数)。不足 20 天 → nan。"""
    hs = {d: np.load(os.path.join(HIST, d.strftime('%Y%m%d') + '.npy')) for d in days}; out = {}
    for i, d in enumerate(days):
        if i < 20: out[d] = (np.nan, np.nan); continue
        c = np.cumsum(sum(hs[x] for x in days[i - 20:i])); tot = c[-1]
        out[d] = (float(np.searchsorted(c, 0.90 * tot)), float(np.searchsorted(c, 0.99 * tot)))
    return out


def build_one(a):
    day, path, upath, q90, q99 = a; f = os.path.join(OUT, day.strftime('%Y%m%d') + '.parquet')
    if os.path.exists(f): return day, 0
    d, S = load_trades(day, path, upath)
    sz = d['size'].values.astype(float); sd = d.s.values * d.delta.values * sz; ad = np.abs(d.delta.values) * sz
    prem = d.price.values * sz * 100.0; s = d.s.values; cp = d.cp.values
    near = np.abs(d.delta.values) >= 0.2; m1 = np.abs(d.strike.values / d.S.values - 1) <= 0.01
    l90 = sz >= q90 if np.isfinite(q90) else np.zeros(len(d), bool); l99 = sz >= q99 if np.isfinite(q99) else np.zeros(len(d), bool)
    sw = d.condition.values == 95
    cols = dict(n=np.ones(len(d)), vol=sz, sd_all=sd, ad_all=ad, sp_all=s * cp * prem, pv_all=prem,
                sd_l90=sd * l90, sd_l99=sd * l99, n_l90=l90 * 1.0, n_l99=l99 * 1.0,
                sd_near=sd * near, ad_near=ad * near, sd_far=sd * ~near, ad_far=ad * ~near, ad_m1=ad * m1, vol_m1=sz * m1, vol_near=sz * near,
                sd_sw=sd * sw, ad_sw=ad * sw,
                cb=prem * (cp > 0) * (s > 0), cs=prem * (cp > 0) * (s < 0), pb=prem * (cp < 0) * (s > 0), ps=prem * (cp < 0) * (s < 0))
    g = pd.DataFrame(cols).groupby(d.m.values).sum().reindex(range(570, 960)).fillna(0.0)
    g['S'] = S.reindex(range(570, 960)).values; g['S960'] = S.get(960, np.nan)
    g['q90'] = q90; g['q99'] = q99; g['last_trade_m'] = d.m.max() if len(d) else -1
    g.index.name = 'm'; g.reset_index().to_parquet(f + '.tmp'); os.replace(f + '.tmp', f)
    return day, len(d)


def day_list(mode):
    tq = dict(opt_files('trade_quote_dte0')); u = dict(opt_files('underlying_1m'))
    days = sorted(set(tq) & set(u))
    disc = [d for d in days if DISC[0] <= d <= DISC[1]]             # 发现段
    if mode == 'disc': use = disc
    else: use = disc[-40:] + [d for d in days if CONF[0] <= d <= CONF[1]]   # 确认段 + 预热(发现段最后 40 天)
    return use, tq, u


if __name__ == '__main__':
    mode = sys.argv[1]; use, tq, u = day_list(mode)
    if len(sys.argv) > 2:
        n = int(sys.argv[2]); i0 = 200; use = use[i0 - 20:i0 + n]      # 试跑: 连续的一段 (前 20 天只为阈值预热)
    with Pool(8) as p:
        p.map(hist_one, [(d, tq[d], u[d]) for d in use], chunksize=4)
        th = size_thresholds(use)
        for day, n in p.imap_unordered(build_one, [(d, tq[d], u[d], *th[d]) for d in use], chunksize=2):
            if n: print(day.date(), n, flush=True)
    print('done', mode, len(use))
