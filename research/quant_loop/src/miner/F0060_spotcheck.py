"""F-0060 批抽查: 不经面板, 直接读原始 underlying_1m 与 5 分钟 K 线, 用逐分钟的朴素循环重算 VWAP、持仓、换边时刻与当日损益, 与 F0060_eval.py 的输出对照。
抽查日在跑数前选定: 2024-05-08、2025-02-13 (发现段)。"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import opt_files, read_opt, bars, CACHE
FU = [(d, f) for d, f in opt_files('underlying_1m') if pd.Timestamp('2023-07-03') <= d <= pd.Timestamp('2025-06-30')]   # 时间墙: 发现段
HALF = {'20230703', '20231124', '20240703', '20241129', '20241224'}
FU = [(d, f) for d, f in FU if d.strftime('%Y%m%d') not in HALF]; idx = {d.strftime('%Y%m%d'): i for i, (d, f) in enumerate(FU)}
B = bars('QQQ'); B = B[(B.exch == 'SMART') & (B.index.tz_localize(None) <= pd.Timestamp('2025-07-01'))]                  # 时间墙: 发现段
DL = pd.read_parquet(os.path.join(CACHE, 'miner/d6/daily_disc.parquet')).set_index('date')
hm = lambda m: f'{(570 + m) // 60:02d}:{(570 + m) % 60:02d}'

def raw(i):
    u = read_opt(FU[i][1], usecols=['timestamp', 'underlying_price']); return u.set_index(u.timestamp.str[11:16]).underlying_price

for d in ('20240508', '20250213'):
    i = idx[d]; u = raw(i); P = np.array([u[hm(m)] for m in range(391)])
    b = B[B.index.strftime('%Y%m%d') == d]; b = b[(b.index.hour * 60 + b.index.minute >= 570) & (b.index.hour * 60 + b.index.minute < 960)]
    print(f'\n===== {d}: 原始 5 分钟 K 线前 3 根'); print(b[['open', 'high', 'low', 'close', 'volume', 'wap']].head(3).to_string())
    cpv = cv = 0.; VW = {}
    for k, (ts, r) in enumerate(b.iterrows()): cpv += r.wap * r.volume; cv += r.volume; VW[5 * (k + 1)] = cpv / cv        # 第 k 根 (起始 5k) 收盘于 5(k+1)
    print(' 手算 VWAP(09:35) = wap×vol/vol =', round(VW[5], 4), '; VWAP(09:40) =', f'({b.wap.iloc[0]}×{b.volume.iloc[0]:.0f} + {b.wap.iloc[1]}×{b.volume.iloc[1]:.0f}) / {b.volume.iloc[:2].sum():.0f} =', round(VW[10], 4))
    # F-0060 朴素循环
    pos, cur, flips, pnl, sides = [], 0, [], 0., 0
    for m in range(5, 390):
        v = VW[5 * (m // 5)]; new = 1 if P[m] > v else (-1 if P[m] < v else cur)
        if new != cur: flips.append((hm(m), P[m], round(v, 3), cur, new)); sides += abs(new - cur)
        cur = new; pos.append(cur); pnl += cur * (P[m + 1] / P[m] - 1) * 1e4
    sides += abs(cur)
    print(f' F-0060 手算: 毛 {pnl:+.3f} bp, {sides} 边, 净(0.2) {pnl - 0.2 * sides:+.3f} | 脚本: 毛 {DL.loc[d, "F-0060_gross"]:+.3f}, {DL.loc[d, "F-0060_sides"]:.0f} 边, 净 {DL.loc[d, "F-0060"]:+.3f}')
    assert abs(pnl - DL.loc[d, 'F-0060_gross']) < 1e-6 and sides == DL.loc[d, 'F-0060_sides']
    print(' 前 12 次换边 (时刻, 价格, VWAP, 原仓位 -> 新仓位):'); [print('   ', f) for f in flips[:12]]
    print(' 09:35–09:50 逐分钟 (时刻 价格 VWAP 仓位):', ' | '.join(f'{hm(m)} {P[m]:.2f} {VW[5 * (m // 5)]:.2f} {pos[m - 5]:+d}' for m in range(5, 21)))
    # 把换边列表拼回当日损益: 每段 = side × (出场价/入场价 − 1)
    segs = flips + [('16:00', P[390], None, cur, 0)]; tot = 0.
    for a, c in zip(segs[:-1], segs[1:]): tot += a[4] * (c[1] / a[1] - 1) * 1e4
    print(f' 由换边时刻的价格逐段复算 (单利相加): {tot:+.3f} bp (与逐分钟相加差 {tot - pnl:+.4f}, 来自复利)')
    # F-0062c: 30 分钟检查
    cur, pnl2, s2, fl2 = 0, 0., 0, []
    for m in range(5, 390):
        if m % 30 == 0:
            v = VW[m]; new = 1 if P[m] > v else (-1 if P[m] < v else cur)
            if new != cur: fl2.append((hm(m), P[m], round(v, 3), cur, new)); s2 += abs(new - cur)
            cur = new
        pnl2 += cur * (P[m + 1] / P[m] - 1) * 1e4
    s2 += abs(cur)
    print(f' F-0062c 手算: 毛 {pnl2:+.3f}, {s2} 边 | 脚本 {DL.loc[d, "F-0062c_gross"]:+.3f}, {DL.loc[d, "F-0062c_sides"]:.0f} 边; 换边: {fl2}')
    assert abs(pnl2 - DL.loc[d, 'F-0062c_gross']) < 1e-6 and s2 == DL.loc[d, 'F-0062c_sides']
    # F-0061c 与 F-0063: σ5、z30 从此前 14 天的原始文件手算
    prev = [raw(j) for j in range(i - 14, i)]; pp = np.array([[p[hm(m)] for m in range(391)] for p in prev])
    s5 = np.abs(pp[:, 5:] / pp[:, :-5] - 1).mean(axis=0); z30 = (P[30] / P[0] - 1) / np.abs(pp[:, 30] / pp[:, 0] - 1).mean()
    cur, pnl3, s3 = 0, 0., 0
    for m in range(5, 390):
        dv = P[m] / VW[5 * (m // 5)] - 1; bnd = 1.0 * s5[m - 5]; new = 1 if dv > bnd else (-1 if dv < -bnd else cur)
        s3 += abs(new - cur); cur = new; pnl3 += cur * (P[m + 1] / P[m] - 1) * 1e4
    s3 += abs(cur)
    print(f' F-0061c 手算: σ5(10:00) {s5[25] * 1e4:.2f} bp, σ5(12:00) {s5[145] * 1e4:.2f} bp; 毛 {pnl3:+.3f}, {s3} 边 | 脚本 {DL.loc[d, "F-0061c_gross"]:+.3f}, {DL.loc[d, "F-0061c_sides"]:.0f} 边')
    assert abs(pnl3 - DL.loc[d, 'F-0061c_gross']) < 1e-6 and s3 == DL.loc[d, 'F-0061c_sides']
    s = np.sign(z30); cur, pnl4, s4 = 0, 0., 0
    if abs(z30) >= 1:
        for m in range(30, 390):
            v = VW[5 * (m // 5)]; new = (s if np.sign(P[m] - v) == s else 0) if P[m] != v else cur
            s4 += abs(new - cur); cur = new; pnl4 += cur * (P[m + 1] / P[m] - 1) * 1e4
        s4 += abs(cur)
    print(f' F-0063b 手算: z30 = {z30:+.3f} (P(09:30) {P[0]}, P(10:00) {P[30]}); 毛 {pnl4:+.3f}, {s4:.0f} 边 | 脚本 {DL.loc[d, "F-0063b_gross"]:+.3f}, {DL.loc[d, "F-0063b_sides"]:.0f} 边')
    assert abs(pnl4 - DL.loc[d, 'F-0063b_gross']) < 1e-6 and s4 == DL.loc[d, 'F-0063b_sides']
    # F-0064a
    cur, pnl5, s5n, nl = 0, 0., 0, 0
    for m in range(5, 390):
        v = VW[5 * (m // 5)]; new = 1 if P[m] > v else (0 if P[m] < v else cur)
        s5n += abs(new - cur); cur = new; nl += cur; pnl5 += cur * (P[m + 1] / P[m] - 1) * 1e4
    s5n += abs(cur); f = nl / 385; r = (P[390] / P[5] - 1) * 1e4
    print(f' F-0064a 手算: 毛 {pnl5:+.3f}, {s5n} 边, 持多比例 {f:.3f}, 窗口收益 {r:+.2f}, 基准 {f * r:+.2f}, 超额净 {pnl5 - 0.2 * s5n - f * r:+.3f} | 脚本 主 {DL.loc[d, "F-0064a"]:+.3f}')
    assert abs(pnl5 - 0.2 * s5n - f * r - DL.loc[d, 'F-0064a']) < 1e-6
print('\n全部对上。')
