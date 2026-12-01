"""F-0110 批抽查: 3 个发现段交易日, 打印 15:00–16:00 的原始 1 分钟 K 线(节选关键根)、官方收盘、0DTE 成交量, 手算信号与收益, 与面板对照。"""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import opt_files, read_opt
p = pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d11/panel_disc.parquet')).set_index('date')
m = pd.read_parquet(os.path.expanduser('~/Data/tws_etf_1m/QQQ/qqq_1m_20230703_20261105.parquet')); m['ts'] = pd.to_datetime(m.ts)
m = m[(m.ts >= '2023-07-03') & (m.ts < '2025-07-01')]                       # 时间墙: 发现段
ge = dict(opt_files('greeks_eod')); gd = sorted(ge)
full = '--full' in sys.argv
for day in ['20240313', '20240805', '20250409']:
    d = pd.Timestamp(day); g = m[m.ts.dt.normalize() == d].copy(); g['hm'] = g.ts.dt.strftime('%H:%M')
    keys = ['14:59', '15:00', '15:29', '15:30', '15:49', '15:50', '15:54', '15:55', '15:58', '15:59']
    print(f'\n===== {day} =====')
    print((g[(g.hm >= '15:00')] if full else g[g.hm.isin(keys)])[['hm', 'open', 'high', 'low', 'close', 'volume']].to_string(index=False))
    nd = m[m.ts.dt.normalize() == sorted(x for x in m.ts.dt.normalize().unique() if x > d)[0]].iloc[0]
    pcd = gd[gd.index(d) - 1]; pc = read_opt(ge[pcd], usecols=['underlying_price'], nrows=1).iloc[0, 0]; C = read_opt(ge[d], usecols=['underlying_price'], nrows=1).iloc[0, 0]
    print(f'昨收({pcd.date()}) greeks_eod = {pc}; 当日官方收盘 greeks_eod = {C}; 次日首根 {nd.ts} open = {nd.open}')
    c = lambda t: g[g.hm == t].close.iloc[0]; o = lambda t: g[g.hm == t].open.iloc[0]
    hand = dict(x00=(c('14:59') / pc - 1) * 1e4, x30=(c('15:29') / pc - 1) * 1e4, x50=(c('15:49') / pc - 1) * 1e4, yb=(o('15:30') / o('15:00') - 1) * 1e4,
                yc=(o('15:50') / o('15:30') - 1) * 1e4, ya=(C / o('15:50') - 1) * 1e4, y5055=(o('15:55') / o('15:50') - 1) * 1e4, yJ=(C / c('15:59') - 1) * 1e4, yon=(nd.open / C - 1) * 1e4)
    print(pd.DataFrame({'手算': hand, '面板': {k: p.loc[day, k] for k in hand}}).round(3).T.to_string())
    f0 = [f for dd, e, f in opt_files('ohlc_1m_w7') if dd == d and e == d][0]; v = read_opt(f0, usecols=['strike', 'right', 'timestamp', 'volume'])
    v = v[(v.timestamp.str[11:16] >= '09:30') & (v.timestamp.str[11:16] < '15:30')]; S = c('15:29'); bs = v.groupby('strike').volume.sum()
    near = bs[(bs.index >= S * 0.9975) & (bs.index <= S * 1.0025)]
    print(f'S(15:30) = {S}; ±0.25 % = [{S * 0.9975:.2f}, {S * 1.0025:.2f}]; 带内行权价成交量: {near.to_dict()}; 合计 {near.sum()} / 全部 {bs.sum()} = {near.sum() / bs.sum():.4f}; 面板 C0 = {p.loc[day, "C0"]:.4f}')
    r = np.diff(np.log(g.close.values)); hr = g.hm.values[1:]; L = np.sqrt(np.mean(r[(hr >= '09:35') & (hr <= '15:29')] ** 2) * 30); q = np.sqrt(np.sum(r[hr >= '15:30'] ** 2)) / L
    print(f'L = {L * 1e4:.3f} bp (面板 {p.loc[day, "L"]:.3f}); q = {q:.4f} (面板 {p.loc[day, "q"]:.4f}); 15:30 之后 1 分钟收益个数 {np.sum(hr >= "15:30")}')
