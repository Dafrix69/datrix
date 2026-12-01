"""F-0060..F-0064 出数。口径见 factors/F-0060.md「共用口径」与各卡片。
    python F0060_eval.py disc                 # 发现段: 全部 12 个变体
    python F0060_eval.py conf                 # 确认段: 只算、只打印 FROZEN 里的变体; 定型之后只跑一次
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from math import erfc, sqrt
from fopt_common import CACHE

FROZEN = []          # 发现段过闸后写死; 确认段只跑这里的变体
SEG = sys.argv[1]; D3 = os.path.join(CACHE, 'miner', 'd3'); OUT = os.path.join(CACHE, 'miner', 'd6'); COST = 0.2
px = pd.read_parquet(f'{D3}/px_{SEG}.parquet'); vw = pd.read_parquet(f'{OUT}/vw_{SEG}.parquet'); day = pd.read_parquet(f'{OUT}/day_{SEG}.parquet')
if SEG == 'disc':
    px = px[(px.index >= '20230703') & (px.index <= '20250630')]; EV0 = '20230703'      # 时间墙: 发现段
else:
    assert FROZEN, '确认段只在定型之后跑'
    px = px[(px.index >= '20230703') & (px.index <= '20261105')]; EV0 = '20250701'      # 时间墙: 发现段末 40 天预热 + 确认段; 只在确认段出数
vw = vw.reindex(px.index); day = day.reindex(px.index)
full = (~day.half.fillna(True).astype(bool)) & (px.notna().sum(axis=1) == 391) & (day.nbar == 78) & (vw.notna().sum(axis=1) == 78)
px, vw, day = px[full], vw[full], day[full]; days = np.array(px.index); P = px.values; n = len(days)
V = np.full_like(P, np.nan)
for m in range(5, 391): V[:, m] = vw[str(5 * (m // 5))].values                         # m 时刻用的 VWAP: 最近一个 5 分钟格点的值
R = np.zeros_like(P); R[:, :390] = (P[:, 1:] / P[:, :-1] - 1) * 1e4                    # R[m] = m -> m+1 的收益 bp
dev = P / V - 1
ev = np.zeros(n, bool); ev[14:] = True; ev &= days >= EV0                              # 评估日: 第 15 个完整交易日起, 且在本段出数范围内
print(f'{SEG}: 完整交易日 {n} ({days[0]}..{days[-1]}), 剔除 {int((~full).sum())}; 评估日 {ev.sum()} ({days[ev][0]}..{days[ev][-1]})')

sig5 = np.full_like(P, np.nan); a5 = np.full_like(P, np.nan); a5[:, 5:] = np.abs(P[:, 5:] / P[:, :-5] - 1)
mv30 = np.abs(P[:, 30] / P[:, 0] - 1); z30 = np.full(n, np.nan)
for i in range(14, n):
    sig5[i] = a5[i - 14:i].mean(axis=0); z30[i] = (P[i, 30] / P[i, 0] - 1) / mv30[i - 14:i].mean()   # 只用此前 14 个完整交易日


def follow(start=5, step=1, band=None, mode='both', active=None):
    """状态机。返回 pos (n × 391), pos[:, m] 持有 m -> m+1; pos[:, 390] = 0。"""
    pos = np.zeros_like(P); cur = np.zeros(n)
    s = np.sign(z30) if mode == 'zdir' else None
    for m in range(start, 390):
        if m % step == 0:
            d = dev[:, m]; b = band * sig5[:, m] if band is not None else 0.
            up = d > b; dn = d < -b
            if mode == 'both': cur = np.where(up, 1., np.where(dn, -1., cur))
            elif mode == 'long': cur = np.where(up, 1., np.where(dn, 0., cur))
            elif mode == 'zdir': cur = np.where(up, np.where(s > 0, 1., 0.), np.where(dn, np.where(s < 0, -1., 0.), cur))
        pos[:, m] = cur
    if active is not None: pos[~active] = 0
    return pos


def f0032():
    """F0030_eval.py noise() 逐行照搬; c[k] = P[k+1]; VWAP 取本面板 30 分钟格点 (与 d3 相同)。返回每日毛损益与边数。"""
    moves, prev_close = [], None; g = np.zeros(n); ns = np.zeros(n)
    for i in range(n):
        c = P[i, 1:]; o = day.open_bar.iloc[i] if np.isfinite(day.open_bar.iloc[i]) else P[i, 0]
        if len(moves) >= 14 and prev_close is not None:
            sg = np.mean(moves[-14:], axis=0); ub = max(o, prev_close) * (1 + sg); lb = min(o, prev_close) * (1 - sg); p, ep = 0, None
            for m in list(range(30, 390, 30)) + [390]:
                k = m - 1; pxx = c[k]; v = V[i, m]
                if p != 0 and (m == 390 or ((pxx < max(ub[k], v)) if p == 1 else (pxx > min(lb[k], v)))):
                    g[i] += p * (pxx / ep - 1) * 1e4; ns[i] += 2; p = 0
                if p == 0 and m < 390:
                    if pxx > ub[k]: p = 1
                    elif pxx < lb[k]: p = -1
                    if p != 0: ep = pxx
        moves.append(np.abs(c / o - 1)); prev_close = c[-1]
    return g, ns


act = np.abs(z30) >= 1
VAR = {
    'F-0060':  lambda: follow(),
    'F-0061a': lambda: follow(band=0.25), 'F-0061b': lambda: follow(band=0.5), 'F-0061c': lambda: follow(band=1.0),
    'F-0062a': lambda: follow(step=5), 'F-0062b': lambda: follow(start=15, step=15), 'F-0062c': lambda: follow(start=30, step=30),
    'F-0063a': lambda: follow(start=30, active=act), 'F-0063b': lambda: follow(start=30, mode='zdir', active=act),
    'F-0063c': lambda: follow(start=30, step=5, mode='zdir', active=act),
    'F-0064a': lambda: follow(mode='long'), 'F-0064b': lambda: follow(step=5, mode='long'),
}
names = list(VAR) if SEG == 'disc' else FROZEN
g32, n32 = f0032(); net32 = (g32 - COST * n32)[ev]; d_ev = days[ev]; yr = pd.Series(d_ev).str[:4].values
if SEG == 'conf': yr = np.where(pd.Series(d_ev).str[:6].values <= '202512', '2025H2', '2026')
oc = ((P[:, 390] / P[:, 0] - 1) * 1e4)[ev]
ts = lambda x: (x.mean(), x.mean() / x.std(ddof=1) * np.sqrt(len(x)))
m32, t32 = ts(g32[ev]); print(f'F-0032 重算: {ev.sum()} 天, 毛 {m32:+.2f} bp/天 (t {t32:+.2f}), 每天 {n32[ev].mean():.2f} 边, 净(0.2) {net32.mean():+.2f}; QQQ 开到收 {oc.mean():+.2f} bp/天')


def ols(y, x):
    X = np.column_stack([np.ones(len(x)), x]); b, *_ = np.linalg.lstsq(X, y, rcond=None); e = y - X @ b
    se = np.sqrt(np.diag(np.linalg.inv(X.T @ X) * (e @ e) / (len(y) - 2))); return b[0], b[0] / se[0], b[1]


RES, DAILY = {}, {'date': d_ev, 'F-0032_net': net32, 'oc': oc}
keep5 = np.argsort(net32)[:-5]
for nm in names:
    pos = VAR[nm](); gross = (pos * R).sum(axis=1)[ev]
    sides = np.abs(np.diff(np.concatenate([np.zeros((n, 1)), pos], axis=1), axis=1)).sum(axis=1)[ev]
    net = gross - COST * sides; main = net.copy(); o = {}
    if nm.startswith('F-0064'):
        f = (pos[:, 5:390] == 1).mean(axis=1); r = (P[:, 390] / P[:, 5] - 1) * 1e4
        fbar = pd.Series(np.where(np.arange(n) >= 14, f, np.nan)).shift(1).rolling(20, min_periods=5).mean().values   # 此前 20 个评估日
        main = net - (f * r)[ev]; alt = net - np.nan_to_num(fbar * r, nan=0.)[ev]
        o.update(frac_long=f[ev].mean(), bench=(f * r)[ev].mean(), excess_gross=ts(gross - (f * r)[ev]), excess_fixed=ts(alt[np.isfinite(fbar[ev])]), unbench_net=ts(net))
    lg = (np.where(pos > 0, pos * R, 0)).sum(axis=1)[ev]; sh = (np.where(pos < 0, pos * R, 0)).sum(axis=1)[ev]
    dl = np.zeros(n); dl[:] = (pos[:, 5:389] * R[:, 6:390]).sum(axis=1); dln = dl[ev] - COST * sides                 # 晚一分钟成交
    mm, tt = ts(main); a, at, be = ols(main, net32); a5_, at5, _ = ols(main[keep5], net32[keep5])
    o.update(days=int(ev.sum()), gross=gross.mean(), gross_t=ts(gross)[1], sides=sides.mean(), per_side=gross.mean() / max(sides.mean(), 1e-9),
             main=mm, t=tt, p=erfc(abs(tt) / sqrt(2)), cost_tbl={c: ts(main + (COST - c) * sides) for c in (0, .1, .2, .3, .5)},
             by_year={y: (round(main[yr == y].mean(), 2), int((yr == y).sum())) for y in sorted(set(yr))},
             long=lg.mean(), short=sh.mean(), ex5=np.sort(main)[:-5].mean(), corr_absoc=np.corrcoef(main, np.abs(oc))[0, 1], corr_oc=np.corrcoef(main, oc)[0, 1],
             corr32=np.corrcoef(main, net32)[0, 1], alpha=a, alpha_t=at, beta=be, alpha_ex5=a5_, alpha_ex5_t=at5,
             delay_gross=dl[ev].mean(), delay_net=ts(dln - (gross - COST * sides - main)),
             gate=bool(mm > 0 and all(main[yr == y].mean() > 0 for y in set(yr))))
    if nm.startswith('F-0063'):
        A = act[ev]; o.update(active=A.mean(), active_net=main[A].mean(), active_sides=sides[A].mean(), active_per_side=gross[A].sum() / max(sides[A].sum(), 1))
    RES[nm] = o; DAILY[nm] = main; DAILY[nm + '_gross'] = gross; DAILY[nm + '_sides'] = sides
    print(f'\n{nm}: 毛 {o["gross"]:+.2f} (t {o["gross_t"]:+.2f}) | {o["sides"]:.2f} 边/天 | 每边毛 = 打平成本 {o["per_side"]:.3f} bp | 主统计量 {mm:+.2f} (t {tt:+.2f}, p {o["p"]:.3f})'
          + (f' | 闸门 {"过" if o["gate"] else "不过"}' if SEG == 'disc' else ''))
    print('   成本表 ' + '  '.join(f'{c}: {v[0]:+.2f} (t {v[1]:+.2f})' for c, v in o['cost_tbl'].items()))
    print(f'   分年 {o["by_year"]} | 多头段 {o["long"]:+.2f} / 空头段 {o["short"]:+.2f} (毛) | 去掉最好 5 天 {o["ex5"]:+.2f} | 与 |开到收| {o["corr_absoc"]:+.2f}, 与开到收 {o["corr_oc"]:+.2f}')
    print(f'   对 F-0032: 相关 {o["corr32"]:+.2f}, α {a:+.2f} (t {at:+.2f}), β {be:.2f}; 去掉 F-0032 最好 5 天 α {a5_:+.2f} (t {at5:+.2f}) | 晚一分钟成交: 毛 {o["delay_gross"]:+.2f}, 主 {o["delay_net"][0]:+.2f} (t {o["delay_net"][1]:+.2f})')
    if nm.startswith('F-0063'): print(f'   启动日占比 {o["active"]:.2f}; 启动日: 主 {o["active_net"]:+.2f} bp/天, {o["active_sides"]:.1f} 边, 每边毛 {o["active_per_side"]:.3f}')
    if nm.startswith('F-0064'): print(f'   持多比例 {o["frac_long"]:.3f}; 逐日基准 {o["bench"]:+.2f}; 毛超额 {o["excess_gross"][0]:+.2f} (t {o["excess_gross"][1]:+.2f}); 固定比例基准下净超额 {o["excess_fixed"][0]:+.2f} (t {o["excess_fixed"][1]:+.2f}); 未扣基准净 {o["unbench_net"][0]:+.2f} (t {o["unbench_net"][1]:+.2f})')
    if nm == 'F-0060':
        if SEG == 'disc':
            y2 = (d_ev >= '20231101') & (d_ev <= '20241031')
            print(f'   已知答案核对 Y2 2023-11..2024-10 (原: 250 天, 毛 +6.86, 34.6 边): {y2.sum()} 天, 毛 {gross[y2].mean():+.2f} (t {ts(gross[y2])[1]:+.2f}), {sides[y2].mean():.1f} 边')
        rows = []                                                                    # 持有段长度 × 毛损益
        for i in np.where(ev)[0]:
            p = pos[i, 5:390]; cut = np.flatnonzero(np.diff(p) != 0) + 1; st = np.concatenate([[0], cut]); en = np.concatenate([cut, [385]])
            for s_, e_ in zip(st, en):
                if p[s_] != 0: rows.append((e_ - s_, (p[s_:e_] * R[i, 5 + s_:5 + e_]).sum()))
        S = pd.DataFrame(rows, columns=['len', 'pnl']); S['bk'] = pd.cut(S.len, [0, 2, 5, 15, 60, 400], labels=['1-2', '3-5', '6-15', '16-60', '>60'])
        t_ = S.groupby('bk', observed=True).agg(n=('pnl', 'size'), mean=('pnl', 'mean'), total=('pnl', 'sum')); t_['per_day'] = t_.total / ev.sum(); t_['n_per_day'] = t_.n / ev.sum()
        print('   持有段(分钟) × 毛损益:\n' + t_.round(3).to_string()); o['seg'] = t_.round(4).to_dict()
pd.DataFrame(DAILY).to_parquet(f'{OUT}/daily_{SEG}.parquet')
json.dump(RES, open(f'{OUT}/results_{SEG}.json', 'w'), default=lambda x: float(x) if np.isscalar(x) else str(x), indent=1, ensure_ascii=False)
