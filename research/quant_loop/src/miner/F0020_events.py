"""F-0020 … F-0025 共用: 急跌 / 急涨后横盘事件表 (1 分钟价, L=10, M=5) + 事件层面的流与墙特征。

用法:  python F0020_events.py disc      # 发现段 2023-07-03..2025-06-30
       python F0020_events.py conf      # 确认段 2025-07-01..2026-11-05 (+ 发现段尾部作 σ 预热); 定型之后才许跑
输出 ~/Data/fopt_cache/miner/d2/events_<mode>.parquet。**不含未来收益列以外的任何 t 之后的量**; 未来收益 f* 单独一组列,
由评估脚本使用。只经 fopt_common 读原始文件; 分钟流取自另一发掘人的面板 ~/Data/fopt_cache/miner/min/<day>.parquet
(列定义见 F0010_build_minutes.py: 桶 m = [m, m+1) 内的合格单腿成交 (条件码 18/95/125/126, bid>0, ask>bid);
 sd_all = Σ s·delta·张数 (call 主动买 / put 主动卖为正); ad_all = Σ |delta|·张数; S = m 时刻的标的价)。
"""
import os, sys, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt

MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
OUT = os.path.expanduser('~/Data/fopt_cache/miner/d2'); os.makedirs(OUT, exist_ok=True)
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30'))
CONF = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-11-05'))
L, M, KS, STALL, BRK = 10, 5, 2.5, 0.4, 0.1          # 原规格的阈值, 不调
T0, T1 = 585, 930                                    # t ∈ 09:45..15:30
HS = (1, 5, 15, 30)


def load_day(day):
    f = os.path.join(MIN, day.strftime('%Y%m%d') + '.parquet')
    if not os.path.exists(f): return None
    g = pd.read_parquet(f, columns=['m', 'sd_all', 'ad_all', 'S', 'S960', 'last_trade_m', 'cb', 'cs', 'pb', 'ps'])
    P = np.append(g.S.values, g.S960.values[0])       # P[i] = 570+i 时刻的价格, i = 0..390
    return g, P


def find_events(P, sig):
    """返回 [(t, dir)]; dir = +1 急跌后(反弹 = 涨), −1 急涨后(反弹 = 跌)。只用到 t 为止的价格。"""
    ev = []; last = {1: -999, -1: -999}
    for t in range(T0, T1 + 1):
        i = t - 570; a, b = i - M - L, i - M           # 急跌段 [a, b], 横盘段 (b, i]
        seg = P[a:i + 1]
        if not np.all(np.isfinite(seg)): continue
        r = np.log(P[b] / P[a])
        for d in (1, -1):
            if -d * r < KS * sig * np.sqrt(L): continue
            x = d * P                                   # 急涨镜像: 取负后同样是「跌」
            ext = x[a:b + 1].min(); D = x[a] - ext      # D = 起点 − 急跌段最低
            if D <= 0: continue
            st = x[b + 1:i + 1]
            if st.max() - st.min() > STALL * D or st.min() < ext - BRK * D: continue
            if t - last[d] < L + M: continue
            last[d] = t; ev.append((t, d))
    return ev


def wall_feats(day, P, evs, oi_path, ohlc_path):
    """成交量墙 (0DTE, 含多腿成交; ohlc_1m_w7 时间戳 = 分钟起点, 已对逐笔核过) 与前收 OI 墙。"""
    o = read_opt(ohlc_path, usecols=['strike', 'right', 'timestamp', 'volume'])
    o['m'] = ((pd.to_datetime(o.timestamp) - day).dt.total_seconds() // 60).astype(int)
    o = o[(o.volume > 0) & (o.m >= 570) & (o.m < 960)]
    q = read_opt(oi_path)
    q = q[(pd.to_datetime(q.expiration) >= day) & (pd.to_datetime(q.expiration) <= day + pd.Timedelta(days=7))]
    out = []
    for t, d in evs:
        i = t - 570; right = 'PUT' if d == 1 else 'CALL'
        P0 = P[i - M - L]; ext = d * (d * P[i - M - L:i + 1]).min()   # 事件极值 (含横盘段)
        rec = dict(P0=P0, ext=ext)
        for tag, mm in (('t', t), ('s', t - M - L)):                    # 累计到 t / 累计到急跌起点
            v = o[(o.right == right) & (o.m < mm)].groupby('strike').volume.sum()
            rec[f'kv_{tag}'] = v.idxmax() if len(v) else np.nan
            rec[f'kv_{tag}_share'] = v.max() / v.sum() if len(v) else np.nan
            side = v[(v.index <= P0) if d == 1 else (v.index >= P0)]     # 只取急跌起点价之下 (急涨: 之上) 的行权价
            rec[f'kvs_{tag}'] = side.idxmax() if len(side) else np.nan
        w = q[q.right == right].groupby('strike').open_interest.sum()
        side = w[((w.index <= P0) & (w.index >= 0.95 * P0)) if d == 1 else ((w.index >= P0) & (w.index <= 1.05 * P0))]
        rec['koi'] = side.idxmax() if len(side) and side.max() > 0 else np.nan
        out.append(rec)
    return out


def one(a):
    day, sig, oi_path, ohlc_path = a
    ld = load_day(day)
    if ld is None: return []
    g, P = ld
    if g.last_trade_m.iloc[0] < 810: return []                          # 半天交易日
    evs = find_events(P, sig)
    if not evs: return []
    W = wall_feats(day, P, evs, oi_path, ohlc_path) if (oi_path and ohlc_path) else [{} for _ in evs]
    sd, ad = g.sd_all.values, g.ad_all.values; rows = []
    for (t, d), w in zip(evs, W):
        i = t - 570; a_, b_ = i - M - L, i - M
        rec = dict(date=day.strftime('%Y%m%d'), t=t, dir=d, sig=sig, Pt=P[i],
                   Dbp=1e4 * abs(np.log(P[b_] / P[a_])),
                   sd_drop=sd[a_:b_].sum(), ad_drop=ad[a_:b_].sum(), sd_stall=sd[b_:i].sum(), ad_stall=ad[b_:i].sum(),
                   r_stall=1e4 * d * np.log(P[i] / P[b_]), **w)
        for h in HS:                                                    # 未来收益 (反弹方向为正); 只供评估脚本
            rec[f'f{h}'] = 1e4 * d * np.log(P[i + h] / P[i]) if i + h <= 390 and np.isfinite(P[i + h]) else np.nan
        rec['f15_lag1'] = 1e4 * d * np.log(P[i + 16] / P[i + 1]) if i + 16 <= 390 else np.nan
        rows.append(rec)
    return rows


def main(mode):
    u = [d for d, _ in opt_files('underlying_1m')]
    days = [d for d in u if os.path.exists(os.path.join(MIN, d.strftime('%Y%m%d') + '.parquet'))]
    oi = dict(opt_files('oi')); oh = {d: p for d, e, p in opt_files('ohlc_1m_w7') if d == e}
    lo, hi = DISC if mode == 'disc' else CONF
    use = [d for d in days if lo <= d <= hi]                             # 时间墙: 只取本段
    # σ: 此前 5 个交易日的 1 分钟对数收益标准差 (不含隔夜)。确认段头 5 天用发现段尾部的价格 (只取价格, 不出事件)
    rets = {}
    for d in days:
        if d < use[0] - pd.Timedelta(days=12) or d > use[-1]: continue
        P = load_day(d)[1]; r = np.diff(np.log(P)); rets[d] = r[np.isfinite(r)]
    ds = sorted(rets); args = []
    for d in use:
        k = ds.index(d)
        if k < 5: continue
        sig = np.concatenate([rets[x] for x in ds[k - 5:k]]).std()
        args.append((d, sig, oi.get(d), oh.get(d)))
    with Pool(4) as p:
        rows = [r for rs in p.imap(one, args, chunksize=8) for r in rs]
    df = pd.DataFrame(rows); df.to_parquet(os.path.join(OUT, f'events_{mode}.parquet'))
    print(mode, 'days', len(args), 'events', len(df), 'event days', df.date.nunique(), df.dir.value_counts().to_dict(),
          df.date.min(), df.date.max())


if __name__ == '__main__':
    main(sys.argv[1])
