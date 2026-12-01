"""F-0040/41/44 抽查: 不经报价面板, 直接从原始 quote_1m_dte0 / underlying_1m 用最笨的逐行写法重算 2024-09-11 三个时点的因子值, 与 obs_disc.parquet 对比。只读发现段。"""
import os, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
DAY = pd.Timestamp('2024-09-11'); TSC = [630, 780, 930]
q = dict(opt_files('quote_1m_dte0')); u = dict(opt_files('underlying_1m'))
days = sorted(d for d in set(q) & set(u) if pd.Timestamp('2023-07-03') <= d <= pd.Timestamp('2025-06-30'))   # 发现段
i0 = days.index(DAY); use = days[i0 - 20:i0 + 1]


def one(day):
    d = read_opt(q[day]); uu = read_opt(u[day], usecols=['timestamp', 'underlying_price'])
    d['m'] = pd.to_datetime(d.timestamp).dt.hour * 60 + pd.to_datetime(d.timestamp).dt.minute
    uu['m'] = pd.to_datetime(uu.timestamp).dt.hour * 60 + pd.to_datetime(uu.timestamp).dt.minute
    S = uu[uu.underlying_price > 0].drop_duplicates('m').set_index('m').underlying_price.reindex(range(570, 961)).ffill()
    ks = np.sort(d.strike.unique()); W = {}; Z = {}; V = {}
    for m, g in d[(d.m >= 570) & (d.m < 960)].groupby('m'):
        s = S[m]
        if not np.isfinite(s): continue
        c = int(np.abs(ks - s).argmin()); sps = []; lz = []; v = 0.0
        for k in range(-8, 9):
            if c + k < 0 or c + k >= len(ks): continue
            K = ks[c + k]
            for right in ('CALL', 'PUT'):
                r = g[(g.strike == K) & (g.right == right)]
                if not len(r): continue
                b, a, bs, as_ = r.bid.iloc[0], r.ask.iloc[0], r.bid_size.iloc[0], r.ask_size.iloc[0]
                otm = (right == 'CALL' and 0 <= k <= 4) or (right == 'PUT' and -4 <= k <= 0)
                if otm and a > 0 and a > b and (b > 0 or a <= 0.05): sps.append(a - b); lz.append(np.log(max(bs + as_, 1)))
                mid = (a + b) / 2 if (a > 0 and a >= b) else 0.0
                wgt = 1.0 if (right == 'CALL' and k > 0) or (right == 'PUT' and k < 0) else 0.5 if k == 0 else 0.0
                v += 2 * wgt * mid / K ** 2
        if len(sps) >= 8: W[m] = 100 * np.mean(sps); Z[m] = np.mean(lz)
        V[m] = v
    return pd.Series(W), pd.Series(Z), pd.Series(V), d, S


res = {day: one(day) for day in use}
Wd, Zd, Vd, raw, S = res[DAY]
obs = pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d4/obs_disc.parquet')); obs = obs[obs.date == '20240911'].set_index('T')
for T in TSC:
    pmW = {m: np.mean([res[x][0].get(m, np.nan) for x in use[:-1]]) for m in range(575, T + 1)}       # 此前 20 天同一分钟均值 (缺一天即为空)
    pmZ = {m: np.mean([res[x][1].get(m, np.nan) for x in use[:-1]]) for m in range(575, T + 1)}
    a = {m: Wd.get(m, np.nan) / pmW[m] for m in pmW}; az = {m: Zd.get(m, np.nan) - pmZ[m] for m in pmZ}
    f40 = np.nanmean([a[m] for m in range(T - 4, T + 1)]) / np.nanmedian([a[m] for m in range(575, T - 4)])
    f41 = -(np.nanmean([az[m] for m in range(T - 4, T + 1)]) - np.nanmedian([az[m] for m in range(575, T - 4)]))
    f44 = np.log(np.sqrt(Vd[T] / (960 - T)) / np.sqrt(Vd[T - 5] / (960 - T + 5)))
    K0 = raw.strike.unique()[np.abs(raw.strike.unique() - S[T]).argmin()]
    r0 = raw[(raw.m == T) & (raw.strike == K0)]; r1 = raw[(raw.m == T + 15) & (raw.strike == K0)]
    real = 100 * (r1.bid.sum() - r0.ask.sum()); mid = 100 * ((r1.bid + r1.ask).sum() - (r0.bid + r0.ask).sum()) / 2
    print(f'T={T} S={S[T]} K0={K0}  W(T)={Wd[T]:.3f} 20天均值={pmW[T]:.4f}  z(T)={Zd[T]:.4f}  V(T)={Vd[T]:.4e}')
    print(f'   手算 F-0040a={f40:.6f} F-0041a={f41:.6f} F-0044a={f44:.6f} 跨式实际={real:.1f} 中间价={mid:.1f}')
    o = obs.loc[T]; print(f'   脚本 F-0040a={o["F-0040a"]:.6f} F-0041a={o["F-0041a"]:.6f} F-0044a={o["F-0044a"]:.6f} 跨式实际={o.st_real:.1f} 中间价={o.st_mid:.1f}')
    print('   T 行:', r0[['strike', 'right', 'bid', 'ask']].values.tolist(), ' T+15 行:', r1[['strike', 'right', 'bid', 'ask']].values.tolist())
