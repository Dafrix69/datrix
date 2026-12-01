"""F-0030 抽查: 不经面板, 直接从原始 underlying_1m 文件重算 3 天的 σ_m、上下轨、z_m, 与面板对照。只看价格, 不算收益。"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import opt_files, read_opt, CACHE
FU = [(d, f) for d, f in opt_files('underlying_1m') if pd.Timestamp('2023-07-03') <= d <= pd.Timestamp('2025-06-30')]   # 时间墙: 发现段
HALF = {'20230703', '20231124', '20240703', '20241129', '20241224'}
FU = [(d, f) for d, f in FU if d.strftime('%Y%m%d') not in HALF]; idx = {d.strftime('%Y%m%d'): i for i, (d, f) in enumerate(FU)}
pan = pd.read_parquet(os.path.join(CACHE, 'miner/d3/panel_disc.parquet')); dayp = pd.read_parquet(os.path.join(CACHE, 'miner/d3/day_disc.parquet'))

def raw(i):
    u = read_opt(FU[i][1], usecols=['timestamp', 'underlying_price']); return u.set_index(u.timestamp.str[11:16]).underlying_price

for d in ('20240508', '20241218', '20250409'):
    i = idx[d]; u = raw(i); O = u['09:30']; prev = [raw(j) for j in range(i - 14, i)]; pc = prev[-1]['16:00']
    print(f'\n== {d}: 原始行 09:30 {O}  10:00 {u["10:00"]}  12:00 {u["12:00"]}  16:00 {u["16:00"]}; 昨收({FU[i-1][0].date()} 16:00) {pc}; 5 分钟 K 线 open {dayp.open_bar[d]}')
    print(' 时刻    价格     σ_t(%)   上轨      下轨      z(手算)  z(面板)')
    for hhmm in ('10:00', '10:30', '11:00', '12:00', '13:00', '14:00', '15:00', '15:30'):
        ab = [abs(p[hhmm] / p['09:30'] - 1) for p in prev]; sg = float(np.mean(ab)); z = (u[hhmm] / O - 1) / sg
        m = int(hhmm[:2]) * 60 + int(hhmm[3:]) - 570; zp = pan[(pan.date == d) & (pan.m == m)].z.iloc[0]
        print(f' {hhmm}  {u[hhmm]:8.2f}  {sg*100:6.3f}  {max(O, pc)*(1+sg):8.2f}  {min(O, pc)*(1-sg):8.2f}  {z:+7.3f}  {zp:+7.3f}')
        assert abs(z - zp) < 1e-9
    if d == '20240508':
        print(' 手算 12:00 的 σ: 此前 14 天 |P(12:00)/P(09:30)−1| ×1e4 =', [round(abs(p['12:00'] / p['09:30'] - 1) * 1e4, 1) for p in prev], '-> 均值', round(np.mean([abs(p['12:00'] / p['09:30'] - 1) for p in prev]) * 1e4, 2), 'bp')
        print(' 这 14 天:', [FU[j][0].strftime('%m-%d') for j in range(i - 14, i)])
T = pd.read_parquet(os.path.join(CACHE, 'miner/d3/F0032_trades_disc.parquet')); print('\nF-0032 这三天的成交:'); print(T[T.date.isin(['20240508', '20241218', '20250409'])].round(3).to_string(index=False))
