"""F-0030..F-0033 共用: 每日分钟价格面板 (QQQ underlying_1m) + 5 分钟 K 线的开盘价与累计 VWAP。不算任何收益。
    python F0030_build.py disc    # 发现段 2023-07-03..2025-06-30
    python F0030_build.py conf    # 发现段最后 40 个交易日(预热) + 确认段 2025-07-01..2026-11-05; 定型之后才跑
输出 ~/Data/fopt_cache/miner/d3/px_<seg>.parquet (date × m, m = 0..390, P[m] = 09:30+m 分钟时刻的价格), day_<seg>.parquet
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from multiprocessing import Pool
from fopt_common import opt_files, read_opt, bars, CACHE

SEG = sys.argv[1]; OUT = os.path.join(CACHE, 'miner', 'd3')
DISC = (pd.Timestamp('2023-07-03'), pd.Timestamp('2025-06-30')); CONF = (pd.Timestamp('2025-07-01'), pd.Timestamp('2026-11-05'))
FU = opt_files('underlying_1m')
if SEG == 'disc':
    FU = [(d, f) for d, f in FU if DISC[0] <= d <= DISC[1]]            # 时间墙: 发现段
else:
    warm = [x for x in FU if DISC[0] <= x[0] <= DISC[1]][-40:]          # 预热: 发现段最后 40 天
    FU = warm + [(d, f) for d, f in FU if CONF[0] <= d <= CONF[1]]      # 时间墙: 确认段


def one(a):
    d, f = a
    u = read_opt(f, usecols=['timestamp', 'underlying_price'])
    t = pd.to_datetime(u.timestamp); m = (t.dt.hour * 60 + t.dt.minute - 570).values
    s = pd.Series(u.underlying_price.values, index=m); s = s[(s.index >= 0) & (s.index <= 390)]
    s = s[~s.index.duplicated()].reindex(range(391)).replace(0, np.nan)
    return d.strftime('%Y%m%d'), s.values


if __name__ == '__main__':
    with Pool(3) as p:
        rows = p.map(one, FU, chunksize=16)
    px = pd.DataFrame({d: v for d, v in rows}).T; px.columns = [str(c) for c in range(391)]
    b = bars('QQQ'); b = b[b.exch == 'SMART']
    lo, hi = FU[0][0], FU[-1][0] + pd.Timedelta(days=1)
    b = b[(b.index.tz_localize(None) >= lo) & (b.index.tz_localize(None) < hi)]   # 时间墙: 与本段的价格文件同范围
    b = b.assign(date=b.index.strftime('%Y%m%d'), m=b.index.hour * 60 + b.index.minute - 570)
    b = b[(b.m >= 0) & (b.m < 390)]
    day = []
    for d, g in b.groupby('date'):
        g = g.sort_values('m'); v = g.volume.values.astype(float)
        r = dict(date=d, open_bar=g.open.iloc[0] if g.m.iloc[0] == 0 else np.nan, nbar=len(g),
                 vol_am=v[g.m < 210].sum(), vol_pm=v[g.m >= 215].sum(), close_bar=g.close.iloc[-1], last_m=g.m.iloc[-1])
        cv = np.cumsum(g.wap.values * v) / np.maximum(np.cumsum(v), 1)
        for mm in range(30, 391, 30):                                  # mm 时刻的 VWAP: 起始时间 < mm 的全部 5 分钟 K 线
            k = (g.m.values < mm).sum(); r[f'vwap{mm}'] = cv[k - 1] if k else np.nan
        for mm in (30, 60, 390): r[f'c{mm}'] = g.close[g.m == mm - 5].iloc[0] if (g.m == mm - 5).any() else np.nan
        day.append(r)
    day = pd.DataFrame(day).set_index('date')
    day['nzero'] = px.isna().sum(axis=1); day['p0'] = px['0']
    day['half'] = (day.vol_pm < 0.1 * day.vol_am) | (px.loc[:, '215':'389'].nunique(axis=1).reindex(day.index) < 20)
    px.to_parquet(f'{OUT}/px_{SEG}.parquet'); day.to_parquet(f'{OUT}/day_{SEG}.parquet')
    print(SEG, px.shape, px.index[0], px.index[-1], 'bars days', len(day), 'px days not in bars', sorted(set(px.index) - set(day.index)))
    print('半天:', list(day.index[day.half])); print('nbar != 78:', day[(day.nbar != 78) & ~day.half][['nbar', 'last_m']].to_string())
    print('每日缺失/为0 的分钟数分布:', day.nzero.value_counts().sort_index().to_dict(), ' 09:30 为空的天数', int(day.p0.isna().sum()))
    x = day[~day.half]; pxx = px.reindex(x.index)
    for nm, a_, b_ in (('P(09:30) − 5 分钟 K 线 09:30 open', pxx['0'], x.open_bar), ('P(09:31) − open', pxx['1'], x.open_bar),
                       ('P(10:00) − 09:55 K 线收盘', pxx['30'], x.c30), ('P(10:30) − 10:25 K 线收盘', pxx['60'], x.c60),
                       ('P(16:00) − 15:55 K 线收盘', pxx['390'], x.c390), ('P(15:59) − 15:55 K 线收盘', pxx['389'], x.c390)):
        e = ((a_ - b_) / b_ * 1e4).dropna()
        print(f'{nm}: n {len(e)}, 中位 {e.median():+.2f} bp, |差| 中位 {e.abs().median():.2f}, 90 分位 {e.abs().quantile(.9):.2f}, 最大 {e.abs().max():.1f}')
