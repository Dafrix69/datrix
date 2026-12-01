"""F-0026 = F-0005 原定义, 1 分钟成交量。闸门见 FACTORS.md。
    python F0026_recheck.py repro    # 原样本复现 (已看过的数据)
    python F0026_recheck.py test     # 检验样本 2024-11-01..2026-11-05, 只跑一次
"""
import os, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
mode = sys.argv[1]; Z, HS, VM = 2.5, (5, 15, 30, 60), 3.0
if mode == 'repro':
    m1 = pd.read_parquet(os.path.join(os.path.dirname(__file__), '../../../qqq_minute_momo/data/qqq_1m.parquet')); LO, HI = '20221101', '20241031'
else:
    m1 = pd.read_parquet(os.path.expanduser('~/Data/tws_etf_1m/QQQ/qqq_1m_20230703_20261105.parquet')); LO, HI = '20241101', '20261105'
    m1 = m1[m1.ts >= pd.Timestamp('2024-10-01')]                                   # 2024-10 只作 σ 预热
m1 = m1.sort_values('ts'); m1['date'] = m1.ts.dt.strftime('%Y%m%d'); m1 = m1[m1.date <= HI]
m1['mod'] = m1.ts.dt.hour * 60 + m1.ts.dt.minute - 570
full = m1.groupby('date')['mod'].count(); m1 = m1[m1.date.isin(full[full == 390].index)]; m1['b5'] = m1['mod'] // 5
days = sorted(m1.date.unique()); G = {d: g for d, g in m1.groupby('date')}
B = {d: g.groupby('b5').agg(high=('high', 'max'), low=('low', 'min'), close=('close', 'last')) for d, g in G.items()}
r5 = pd.Series({d: np.diff(np.log(B[d].close.values)) for d in days})
sig = {d: np.concatenate(r5.iloc[i - 5:i].values).std() for i, d in enumerate(days) if i >= 5}

def detect_n1(H, L, C, s):
    out = []; n = len(L)
    for e in range(6, n - 2):
        if L[e] > L[e - 6:e].min(): continue
        D = H[e - 6:e].max() - L[e]
        if D / abs(C[e]) < Z * s * np.sqrt(6): continue
        for j in range(e + 1, min(e + 13, n)):
            if L[j] < L[e]: break
            p = j - 1
            if p >= e + 2 and L[p] < L[p - 1] and L[j] > L[p] and L[p] > L[e]: out.append((e, j, L[p] - .01)); break
    return out

n1, ev = 0, []
for d in days:
    if d not in sig or d < LO: continue
    b = B[d]; g = G[d]; o, h, l, c, v = g.open.values, g.high.values, g.low.values, g.close.values, g.volume.values.astype(float)
    for side in (1, -1):
        H, L, C = (b.high.values, b.low.values, b.close.values) if side == 1 else (-b.low.values, -b.high.values, -b.close.values)
        for (e, j, stp) in detect_n1(H, L, C, sig[d]):
            k0 = 5 * j + 4
            if k0 < 15 or k0 > 320: continue
            n1 += 1; stop = side * stp
            ext = l[5 * e:5 * e + 5].min() if side == 1 else h[5 * e:5 * e + 5].max(); got = set()
            for k in range(k0 + 1, min(5 * e + 4 + 60, 320) + 1):
                if (l[k] < ext) if side == 1 else (h[k] > ext): break
                if v[k] < VM * v[k - 20:k].mean(): continue
                for name, ok in (('V-up', side * (c[k] - o[k]) > 0), ('V-any', True)):
                    if not ok or name in got: continue
                    got.add(name); entry = c[k]; R = side * (entry - stop)
                    r = dict(date=d, v=name, side=side, k=k, R=R)
                    for hh in HS: r[f'f{hh}'] = side * (c[k + hh] / entry - 1) * 1e4 if k + hh < 390 else np.nan
                    x, px = min(k + 60, 384), None
                    if R >= .05:
                        tgt = entry + side * 2 * R
                        for q in range(k + 1, x + 1):
                            if (l[q] <= stop) if side == 1 else (h[q] >= stop): px = stop; break
                            if (h[q] >= tgt) if side == 1 else (l[q] <= tgt): px = tgt; break
                        if px is None: px = c[x]
                        r['r'] = side * (px - entry) / R; r['bp'] = side * (px / entry - 1) * 1e4
                    ev.append(r)
                if len(got) == 2: break
E = pd.DataFrame(ev)
def cl(x, col):
    x = x.dropna(subset=[col]); n = len(x)
    if n < 10: return f'n={n}'
    m = x[col].mean(); s = x.groupby('date')[col].agg(lambda z: (z - m).sum()); se = np.sqrt((s ** 2).sum()) / n
    return f'{m:+.2f} [{m-1.96*se:+.2f},{m+1.96*se:+.2f}] t={m/se:+.2f}'
print(mode, LO, HI, '天', len([d for d in days if d >= LO]), '| N1 事件', n1, '| 爆量', E.groupby('v').size().to_dict())
for v in ('V-up', 'V-any'):
    for nm, x in (('急跌后做多', E[(E.v == v) & (E.side == 1)]), ('急涨后做空', E[(E.v == v) & (E.side == -1)])):
        print(f'{v} {nm} n={len(x)} 天={x.date.nunique()} | f5 {cl(x, "f5")} | f15 {cl(x, "f15")} | f30 {cl(x, "f30")} | f60 {cl(x, "f60")} | 规则R {cl(x, "r")} 每笔bp {cl(x, "bp")} 胜率 {(x.r > 0).mean():.2f}')
        if mode == 'test' and nm == '急跌后做多':
            for a, bnd in (('2024-11..2025-06', ('20241101', '20250630')), ('2025-07..2026-11', ('20250701', '20261105'))):
                y = x[(x.date >= bnd[0]) & (x.date <= bnd[1])]; print(f'      {a}: n={len(y)} f15 {cl(y, "f15")}')
E.to_parquet(os.path.expanduser(f'~/Data/fopt_cache/miner/F0026_{mode}.parquet'))
