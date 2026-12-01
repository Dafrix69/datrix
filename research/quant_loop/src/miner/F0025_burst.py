"""F-0025: 急跌后低点抬高 (F-0004 的 N1, 5 分钟 K 线) × 5 分钟爆量。定义见 factors/F-0025.md。

用法:  python F0025_burst.py disc | conf      # conf 只在卡片写明的条件下跑一次
"""
import os, sys, numpy as np, pandas as pd
from math import erfc, sqrt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from fopt_common import bars
from factor_eval import evaluate, _cluster
sys.path.insert(0, os.path.dirname(__file__))
from F0020_eval import diff_t

MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
SEG = dict(disc=('20230703', '20250630'), conf=('20250701', '20261105'))


def main(mode):
    lo, hi = SEG[mode]
    b = bars('QQQ'); b = b[b.exch == 'SMART']
    b['date'] = b.index.strftime('%Y%m%d'); b['m'] = b.index.hour * 60 + b.index.minute
    # 时间墙: 本段 + 之前 30 个交易日的预热 (只用于 σ5、同一时刻均量), 出数只有本段
    days_all = sorted(b.date.unique()); i0 = max(0, next(i for i, d in enumerate(days_all) if d >= lo) - 30)
    if mode == 'disc': i0 = next(i for i, d in enumerate(days_all) if d >= lo)      # 发现段不向前读 (之前是封存段)
    b = b[(b.date >= days_all[i0]) & (b.date <= hi) & (b.m >= 570) & (b.m < 960)].copy()
    half = set()
    for d in sorted(b.date.unique()):
        f = os.path.join(MIN, d + '.parquet')
        if not os.path.exists(f) or pd.read_parquet(f, columns=['last_trade_m']).last_trade_m.iloc[0] < 810: half.add(d)
    b = b[~b.date.isin(half)]; b = b[b.groupby('date').m.transform('size') == 78]      # 只留完整的常规时段
    b['slot'] = (b.m - 570) // 5; days = sorted(b.date.unique())
    V = b.pivot(index='date', columns='slot', values='volume'); slotmean = V.rolling(20).mean().shift(1)   # 此前 20 天同一时刻
    b['x'] = b.volume.values / slotmean.stack(future_stack=True).reindex(list(zip(b.date, b.slot))).values
    b['v20'] = b.volume.rolling(20).mean().shift(1).values                              # 此前 20 根 (跨日)
    b['x20'] = b.x.rolling(20).mean().shift(1).values
    b['burst_a'] = b.x >= 3 * b.x20; b['burst_b'] = b.volume >= 3 * b.v20
    b['lr'] = np.log(b.close).groupby(b.date).diff()
    sd = b.groupby('date').lr.apply(lambda s: s.dropna().values); sig5 = {}
    for k, d in enumerate(days):
        if k >= 5: sig5[d] = np.concatenate([sd[x] for x in days[k - 5:k]]).std()
    rows = []
    for d, g in b.groupby('date'):
        if d not in sig5 or d < lo or not np.isfinite(g.x20.iloc[0]): continue
        H, Lo, C = g.high.values, g.low.values, g.close.values; ba, bb = g.burst_a.values, g.burst_b.values; s5 = sig5[d]
        for dr in (1, -1):
            lw, hg = (Lo, H) if dr == 1 else (-H, -Lo)                                  # 镜像: 取负
            for e in range(6, 78):
                if lw[e] > lw[e - 6:e + 1].min(): continue
                D = hg[e - 6:e].max() - lw[e]
                if D / abs(lw[e]) < 2.5 * s5 * np.sqrt(6): continue
                c = None; fired = {'a': False, 'b': False}
                for j in range(e + 1, min(e + 13, 78)):
                    if lw[j] < lw[e]: break                                           # 跌破急跌低点: 作废
                    if c is None:
                        p = j - 1                                                      # p 为摆动低点, j = p+1 确认
                        if p > e and lw[p] < lw[p - 1] and lw[j] > lw[p] and lw[p] > lw[e]: c = j
                        continue
                    tc = 570 + 5 * (j + 1)                                             # j 的收盘时刻
                    if tc < 585 or tc > 930 or j + 3 > 77: continue
                    f15 = 1e4 * dr * np.log(C[j + 3] / C[j])
                    rec = dict(date=d, e=e, j=j, dir=dr, f15=f15, f5=1e4 * dr * np.log(C[j + 1] / C[j]),
                               f30=1e4 * dr * np.log(C[j + 6] / C[j]) if j + 6 <= 77 else np.nan)
                    for v, bu in (('a', ba), ('b', bb)):
                        rec[v] = 0.0 if fired[v] else (1.0 if bu[j] else -1.0)         # 每个结构只取第一根爆量; 之后的不进两组
                        if bu[j]: fired[v] = True
                    rows.append(rec)
    x = pd.DataFrame(rows).drop_duplicates(['date', 'j', 'dir'])                        # 同一根 K 线属于多个急跌低点时只算一次
    out = os.path.expanduser(f'~/Data/fopt_cache/miner/d2/F0025_{mode}.parquet'); x.to_parquet(out)
    print(mode, '天', len([d for d in days if d >= lo]), '待命 K 线', len(x), x.dir.value_counts().to_dict())
    for v in ('a', 'b'):
        print(f'\n=== F-0025{v}: 爆量 {int((x[v] == 1).sum())} 根, 未爆量 {int((x[v] == -1).sum())} 根')
        for name, g in (('合并', x), ('急跌后做多', x[x.dir == 1]), ('急涨后做空', x[x.dir == -1])):
            for f in ('f15', 'f5', 'f30'):
                dd, t, nh, nl = diff_t(g[f].values, g[v].values, g.date.values)
                print(f"  {name} {f}: 爆量 {g[g[v]==1][f].mean():+.2f} (n {nh}) | 未爆量 {g[g[v]==-1][f].mean():+.2f} (n {nl}) | 差 {dd:+.2f} t {t:+.2f}"
                      + (f" p {erfc(abs(t)/sqrt(2)):.3f}" if np.isfinite(t) else ''))
        r = evaluate(x.assign(yv=x[v]), 'yv', ['f15'], cost=0.5); print('  evaluate():', {k: (round(z, 3) if isinstance(z, float) else z) for k, z in r['rows'][0].items()})


if __name__ == '__main__':
    main(sys.argv[1])
