"""F-0020 … F-0023 抽查: 3 个发现段事件, 从原始 underlying_1m / trade_quote_dte0 / oi 独立重算, 与事件表对比。"""
import os, sys, numpy as np, pandas as pd
from scipy.optimize import brentq
from scipy.stats import norm
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
sys.path.insert(0, os.path.dirname(__file__))
from F0020_eval import add_factors

e = pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d2/events_disc.parquet'))
e = add_factors(e[(e.date >= '20230703') & (e.date <= '20250630')].reset_index(drop=True))   # 发现段
tq = dict(opt_files('trade_quote_dte0')); um = dict(opt_files('underlying_1m')); oi = dict(opt_files('oi'))
pick = [e[(e.dir == 1) & (e.t > 600)].iloc[100], e[(e.dir == -1) & (e.t > 600)].iloc[200], e[(e.dir == 1) & (e.t > 780)].iloc[60]]


def delta(S, K, tau, mid, call):
    intr = max(S - K, 0) if call else max(K - S, 0)
    if mid <= intr + 1e-9: return 1.0 if call else -1.0
    def px(sg):
        d1 = (np.log(S / K) + 0.5 * sg * sg * tau) / (sg * np.sqrt(tau)); c = S * norm.cdf(d1) - K * norm.cdf(d1 - sg * np.sqrt(tau))
        return (c if call else c - S + K) - mid
    try: sg = brentq(px, 0.005, 20.0, xtol=1e-10)
    except ValueError: sg = 0.005 if px(0.005) > 0 else 20.0
    d1 = (np.log(S / K) + 0.5 * sg * sg * tau) / (sg * np.sqrt(tau))
    return norm.cdf(d1) if call else norm.cdf(d1) - 1


for ev in pick:
    day = pd.Timestamp(ev.date); t = int(ev.t); d = int(ev.dir)
    u = read_opt(um[day], usecols=['timestamp', 'underlying_price'])
    u['m'] = ((pd.to_datetime(u.timestamp) - day).dt.total_seconds() // 60).astype(int)
    P = u.set_index('m').underlying_price
    print(f"\n##### {ev.date} t={t//60:02d}:{t%60:02d} dir={d}  σ={ev.sig*1e4:.2f} bp")
    print('原始价 P[t−15..t]:', P.loc[t - 15:t].values.tolist(), ' P[t+15] =', P.get(t + 15))
    r = np.log(P[t - 5] / P[t - 15]); seg = P.loc[t - 15:t - 5]; st = P.loc[t - 4:t]
    ext = seg.min() if d == 1 else seg.max(); D = abs(P[t - 15] - ext)
    print(f"手算: 急动 {1e4*r:+.2f} bp vs 阈值 {2.5*ev.sig*np.sqrt(10)*1e4:.2f}; D={D:.2f}; 横盘幅度 {st.max()-st.min():.2f} ≤ {0.4*D:.3f}; f15 手算 {1e4*d*np.log(P[t+15]/P[t]):+.3f} 表 {ev.f15:+.3f}")
    x = read_opt(tq[day]); sec = (pd.to_datetime(x.trade_timestamp) - day).dt.total_seconds(); x['m'] = (sec // 60).astype(int); x['sec'] = sec
    w = x[(x.m >= t - 15) & (x.m < t)]
    k = w[w.condition.isin([18, 95, 125, 126]) & (w.bid > 0) & (w.ask > w.bid) & (w['size'] > 0)].copy()
    print(f"窗口内成交 {len(w)} 笔, 合格单腿 {len(k)} 笔; 前 3 行原始记录:")
    print(k[['strike', 'right', 'trade_timestamp', 'condition', 'size', 'price', 'bid', 'ask']].head(3).to_string(index=False))
    k['s'] = np.where(k.price >= k.ask, 1.0, np.where(k.price <= k.bid, -1.0, 0.0))
    k['dl'] = [delta(P[m], K, max(57600 - s_, 60) / (365 * 86400), (b + a) / 2, rt[0] == 'C')
               for m, K, s_, b, a, rt in zip(k.m, k.strike, k.sec, k.bid, k.ask, k.right)]
    k['sd'] = k.s * k.dl * k['size']; k['ad'] = k.dl.abs() * k['size']
    dr, stl = k[k.m < t - 5], k[k.m >= t - 5]
    F20 = ((-d * dr.sd.sum()) / 10 - (-d * stl.sd.sum()) / 5) / (k.ad.sum() / 15); F21 = d * stl.sd.sum() / stl.ad.sum()
    print(f"sd_drop 手算 {dr.sd.sum():.3f} 表 {ev.sd_drop:.3f} | sd_stall {stl.sd.sum():.3f} / {ev.sd_stall:.3f} | ad_drop {dr.ad.sum():.3f} / {ev.ad_drop:.3f} | ad_stall {stl.ad.sum():.3f} / {ev.ad_stall:.3f}")
    print(f"F-0020a 手算 {F20:+.5f} 表 {ev['F-0020a']:+.5f} | F-0021a 手算 {F21:+.5f} 表 {ev['F-0021a']:+.5f}")
    right = 'PUT' if d == 1 else 'CALL'
    v = x[(x.right == right) & (x.m >= 570) & (x.m < t - 15)].groupby('strike')['size'].sum().sort_values(ascending=False)
    X = P.loc[t - 15:t].min() if d == 1 else P.loc[t - 15:t].max()
    print(f"成交量墙(逐笔累计到急动起点, {right}) 前 3: {v.head(3).to_dict()} → 手算 K_v {v.index[0]} 表 {ev.kv_s}; F-0022a 手算 {-1e4*abs(np.log(X/v.index[0])):.3f} 表 {ev['F-0022a']:.3f}")
    q = read_opt(oi[day]); q = q[(pd.to_datetime(q.expiration) >= day) & (pd.to_datetime(q.expiration) <= day + pd.Timedelta(days=7)) & (q.right == right)]
    g = q.groupby('strike').open_interest.sum(); P0 = P[t - 15]; g = g[(g.index <= P0) & (g.index >= .95 * P0)] if d == 1 else g[(g.index >= P0) & (g.index <= 1.05 * P0)]
    g = g.sort_values(ascending=False)
    print(f"OI 墙 前 3: {g.head(3).to_dict()} → 手算 K_oi {g.index[0]} 表 {ev.koi}; F-0023a 手算 {-1e4*abs(np.log(X/g.index[0])):.3f} 表 {ev['F-0023a']:.3f}")
