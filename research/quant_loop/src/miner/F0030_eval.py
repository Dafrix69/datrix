"""F-0030 / F-0031 / F-0032 / F-0033 出数。口径见 factors/F-0030.md「共用口径」与各卡片。
    python F0030_eval.py disc            # 发现段
    python F0030_eval.py conf            # 确认段, 定型之后只跑一次
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import CACHE
from factor_eval import evaluate, report, incremental, _buckets, _cluster

SEG = sys.argv[1]; OUT = os.path.join(CACHE, 'miner', 'd3')
px = pd.read_parquet(f'{OUT}/px_{SEG}.parquet'); day = pd.read_parquet(f'{OUT}/day_{SEG}.parquet')
if SEG == 'disc':
    px = px[(px.index >= '20230703') & (px.index <= '20250630')]          # 时间墙: 发现段
    EV0 = '20230703'
else:
    warm = sorted(px.index[px.index <= '20250630'])
    px = px[(px.index >= warm[0]) & (px.index <= '20261105')]              # 时间墙: 发现段末 40 天预热 + 确认段
    EV0 = '20250701'                                                       # 出数只在确认段
day = day.reindex(px.index)
full = (~day.half.astype(bool)) & (px.notna().sum(axis=1) == 391)
px = px[full]; day = day[full]; days = list(px.index); P = px.values; O = P[:, 0]
print(f'{SEG}: 完整交易日 {len(days)} ({days[0]}..{days[-1]}); 剔除 {int((~full).sum())} 天')
mv = np.abs(P / O[:, None] - 1)
sig = np.full_like(P, np.nan)
for i in range(14, len(days)): sig[i] = mv[i - 14:i].mean(axis=0)          # 只用此前 14 个完整交易日
z = (P / O[:, None] - 1) / sig

dl = pd.read_parquet(os.path.join(CACHE, 'daily.parquet')); dl.index = dl.index.strftime('%Y%m%d')
dl = dl[dl.index <= days[-1]]                                              # 时间墙: 不读本段之后的行
dl['iv_med'] = dl.iv30.shift(1).rolling(60, min_periods=60).median()
gexn = (dl.gex < 0).astype(float).where(dl.gex.notna()); ivhi = (dl.iv30 > dl.iv_med).astype(float).where(dl.iv_med.notna())

CH = list(range(30, 361, 30)); rows = []
for i, d in enumerate(days):
    for m in CH:
        rows.append(dict(date=d, m=m, z=z[i, m], f30=1e4 * np.log(P[i, m + 30] / P[i, m]), fcl=1e4 * np.log(P[i, 390] / P[i, m]),
                         r30=1e4 * np.log(P[i, m] / P[i, m - 30]), oc=1e4 * np.log(P[i, 390] / O[i])))
df = pd.DataFrame(rows).dropna(subset=['z']).reset_index(drop=True)
df['sess'] = np.where(df.m <= 90, 'am', np.where(df.m <= 240, 'mid', 'pm'))
df['gex_neg'] = df.date.map(gexn); df['iv_hi'] = df.date.map(ivhi)
if SEG == 'conf':
    keep = sorted(d for d in df.date.unique() if d < EV0)[-20:]            # evaluate 的 20 天分位预热
    df = df[(df.date >= keep[0])].reset_index(drop=True)
RES = {}


def extra(d, f, tag):
    """d 已含 side。多空、|z| 分档、每天合计、去掉最好 5 天、与 |oc| 的相关。"""
    e = d[d.side != 0].copy(); e['ls'] = e.side * e[f]
    ds = e.groupby('date').ls.sum().reindex(sorted(d.date.unique())).fillna(0); oc = d.groupby('date').oc.first().reindex(ds.index)
    o = dict(long=_cluster(e.ls[e.side == 1], e.date[e.side == 1])[:4], short=_cluster(e.ls[e.side == -1], e.date[e.side == -1])[:4],
             per_day_trades=len(e) / len(ds), day_sum_mean=ds.mean(), day_sum_t=ds.mean() / ds.std() * np.sqrt(len(ds)),
             day_sum_ex5=ds.sort_values().iloc[:-5].mean(), corr_absoc=np.corrcoef(ds, oc.abs())[0, 1], corr_oc=np.corrcoef(ds, oc)[0, 1])
    print(f'  [{tag}] 做多组 均值 {o["long"][0]:+.3f} (t {o["long"][2]:+.2f}, n {o["long"][3]}) | 做空组(顺势) {o["short"][0]:+.3f} (t {o["short"][2]:+.2f}, n {o["short"][3]})'
          f' | 每天 {o["per_day_trades"]:.2f} 笔 | 每天合计 {o["day_sum_mean"]:+.2f} bp (t {o["day_sum_t"]:+.2f}), 去掉最好 5 天 {o["day_sum_ex5"]:+.2f}'
          f' | 与 |开到收| 相关 {o["corr_absoc"]:+.2f}, 与开到收 {o["corr_oc"]:+.2f}')
    return o


def absz(d, f):
    out = []
    for lo, hi in ((0, .5), (.5, 1), (1, 1.5), (1.5, 2), (2, 99)):
        x = d[(d.z.abs() >= lo) & (d.z.abs() < hi)]; m_, se, t, n = _cluster(np.sign(x.z) * x[f], x.date)
        out.append((lo, hi, m_, t, n, x.date.nunique()))
    print('  |z| 分档的顺势收益 sign(z)×' + f + ': ' + ' | '.join(f'[{a},{b}) {m_:+.2f} (t {t:+.2f}, n {n}, {nd} 天)' for a, b, m_, t, n, nd in out))
    return out


# ---------- F-0030 / F-0031a
r = evaluate(df, 'z', ['f30', 'fcl'], cost=0.5, part_cols=['sess', 'gex_neg', 'iv_hi']); print(report(r)); RES['eval_z'] = r
d = df.copy(); d['side'] = _buckets(d, 'z', 5, 20); d = d.dropna(subset=['side']).reset_index(drop=True)
assert len(d) == r['n']
for f, tag in (('f30', 'F-0030'), ('fcl', 'F-0031a')):
    RES[tag + '_extra'] = extra(d, f, tag); RES[tag + '_absz'] = absz(d, f)
    RES[tag + '_inc_r30'] = incremental(d, 'z', ['r30'], f); print('  控制 r30 后残差 IC:', RES[tag + '_inc_r30'])
print('  z 与 r30 秩相关', round(d.z.rank().corr(d.r30.rank()), 3), '; 极端组占比', round((d.side != 0).mean(), 3), '; |z|>1 占比', round((d.z.abs() > 1).mean(), 3))

# ---------- F-0031b: 每天第一个 |z| > 1 的检查点, 持有到收盘
b = d[d.z.abs() > 1].sort_values(['date', 'm']).groupby('date').head(1).copy(); b['ls'] = np.sign(b.z) * b.fcl; b['yr'] = b.date.str[:4]
m_, se, t, n = _cluster(b.ls, b.date); nd = d.date.nunique()
print(f'F-0031b: {n} 个事件 / {nd} 天 ({n/nd:.2f}); 每事件 {m_:+.2f} bp (t {t:+.2f}); 分年 {b.groupby("yr").ls.mean().round(2).to_dict()}; '
      f'多 {b.ls[b.z>0].mean():+.2f} (n {(b.z>0).sum()}), 空 {b.ls[b.z<0].mean():+.2f} (n {(b.z<0).sum()}); 去掉最好 5 个 {b.ls.sort_values().iloc[:-5].mean():+.2f}; '
      f'入场时刻中位 m={b.m.median():.0f}; 与 |oc| 相关 {np.corrcoef(b.ls, b.oc.abs())[0,1]:+.2f}')
RES['F-0031b'] = dict(mean=m_, t=t, n=n, days=nd, by_year=b.groupby('yr').ls.mean().to_dict())

# ---------- F-0033: 同一分组下, 两种状态的顺势收益之差
def delta(col, f, tag):
    e = d[(d.side != 0) & d[col].notna()].copy(); e['ls'] = e.side * e[f]; e['yr'] = e.date.str[:4]
    def dd(x):
        a = _cluster(x.ls[x[col] == 1], x.date[x[col] == 1]); c = _cluster(x.ls[x[col] == 0], x.date[x[col] == 0])
        se = np.sqrt(a[1] ** 2 + c[1] ** 2); return a[0] - c[0], (a[0] - c[0]) / se, a, c
    D, t, a, c = dd(e); yr = {y: round(dd(x)[0], 3) for y, x in e.groupby('yr')}
    from math import erfc, sqrt
    print(f'{tag}: {col}=1 {a[0]:+.3f} (t {a[2]:+.2f}, n {a[3]}, {e.date[e[col]==1].nunique()} 天) | {col}=0 {c[0]:+.3f} (t {c[2]:+.2f}, n {c[3]}, {e.date[e[col]==0].nunique()} 天)'
          f' | Δ {D:+.3f} (t {t:+.2f}, p {erfc(abs(t)/sqrt(2)):.3f}) | 分年 Δ {yr}')
    return dict(delta=D, t=t, p=erfc(abs(t) / sqrt(2)), a=a, c=c, by_year=yr)
RES['F-0033a'] = delta('gex_neg', 'f30', 'F-0033a'); RES['F-0033b'] = delta('gex_neg', 'fcl', 'F-0033b'); RES['F-0033c'] = delta('iv_hi', 'f30', 'F-0033c(对照)')
RES['F-0033c_cl'] = delta('iv_hi', 'fcl', '  描述: iv_hi × fcl')
e = d[d.side != 0].copy(); e['ls'] = e.side * e.f30; ds = e.groupby('date').ls.sum().reindex(sorted(d.date.unique())).fillna(0); gn = ds.index.map(gexn).values
x = ds.values * (gn == 1) - ds.values
print(f'  只在负 GEX 日做 − 全做 (f30, 每天合计): {x.mean():+.3f} bp/天 (t {x.mean()/x.std()*np.sqrt(len(x)):+.2f}); gex_neg 与 iv_hi 的相关 {np.corrcoef(d.gex_neg.fillna(0), d.iv_hi.fillna(0))[0,1]:+.2f}; 负 GEX 日占比 {np.nanmean(gn):.2f}')

# ---------- F-0032: published.py 的 NOISE 段原样
def noise(dates_eval):
    moves, prev_close, out, tr = [], None, [], []
    for i, dte in enumerate(days):
        c = P[i, 1:]; o = day.open_bar.iloc[i] if np.isfinite(day.open_bar.iloc[i]) else O[i]
        row = dict(date=dte, oc=(c[-1] / o - 1) * 1e4, noise=0., n=0, long=0., short=0., ready=False)
        if len(moves) >= 14 and prev_close is not None:
            row['ready'] = True
            sg = np.mean(moves[-14:], axis=0); ub = max(o, prev_close) * (1 + sg); lb = min(o, prev_close) * (1 - sg)
            p, ep, em = 0, None, None
            for m in list(range(30, 390, 30)) + [390]:
                k = m - 1; pxx = c[k]; vw = day[f'vwap{m}'].iloc[i]
                if p != 0 and (m == 390 or ((pxx < max(ub[k], vw)) if p == 1 else (pxx > min(lb[k], vw)))):
                    rr = p * (pxx / ep - 1) * 1e4; row['noise'] += rr; row['long' if p == 1 else 'short'] += rr; row['n'] += 2
                    tr.append(dict(date=dte, side=float(p), m_in=em, m_out=m, ret=rr, ub=ub[em - 1], lb=lb[em - 1], ep=ep)); p = 0
                if p == 0 and m < 390:
                    if pxx > ub[k]: p = 1
                    elif pxx < lb[k]: p = -1
                    if p != 0: ep, em = pxx, m
        moves.append(np.abs(c / o - 1)); prev_close = c[-1]; out.append(row)
    D = pd.DataFrame(out); D = D[D.ready & D.date.isin(dates_eval)]; T = pd.DataFrame(tr); T = T[T.date.isin(dates_eval)]
    return D, T

def nline(D, tag):
    x = D.noise; n = len(x); net = x - 0.25 * D.n
    s = (f'{tag}: {n} 天, 毛 {x.mean():+.2f} bp/天 (t {x.mean()/x.std()*np.sqrt(n):+.2f}), 每边 0.25 bp 后 {net.mean():+.2f} (t {net.mean()/net.std()*np.sqrt(n):+.2f}), '
         f'每天 {D.n.mean():.2f} 边, 有交易的天 {(D.n>0).mean():.2f}, 多 {D.long.mean():+.2f} / 空 {D.short.mean():+.2f} bp/天, QQQ 开到收 {D.oc.mean():+.2f}')
    print(s); return dict(days=n, gross=x.mean(), t=x.mean() / x.std() * np.sqrt(n), net=net.mean(), sides=D.n.mean())

from math import erfc, sqrt
D, T = noise([x for x in days if x >= EV0]); D['yr'] = D.date.str[:4]
RES['F-0032'] = nline(D, 'F-0032 ' + SEG); RES['F-0032']['p'] = erfc(abs(RES['F-0032']['t']) / sqrt(2))
print('  分年:', {y: (round(x.noise.mean(), 2), len(x)) for y, x in D.groupby('yr')}, '| 去掉最好 5 天', round(D.noise.sort_values().iloc[:-5].mean(), 2),
      '| 与 |开到收| 相关', round(np.corrcoef(D.noise, D.oc.abs())[0, 1], 2), '| 与开到收', round(np.corrcoef(D.noise, D.oc)[0, 1], 2), '| 最好 5 天', D.nlargest(5, 'noise')[['date', 'noise']].round(0).values.tolist())
if SEG == 'disc':
    Y2 = D[(D.date >= '20231101') & (D.date <= '20241031')]; RES['F-0032_Y2'] = nline(Y2, '  已知答案核对 Y2 2023-11..2024-10 (原 250 天 毛 +2.71 t 1.1 每天 1.8 边, 多 +3.53/空 +1.44 为两年合并, 有交易的天 0.57)')
    for nm, a, b_ in (('2023-07..2024-10 (与 F-0006 重叠)', '20230703', '20241031'), ('2024-11..2025-06 (F-0006 没见过)', '20241101', '20250630')):
        nline(D[(D.date >= a) & (D.date <= b_)], '  ' + nm)
if len(T):
    T = T.sort_values(['date', 'm_in']).reset_index(drop=True); T['raw'] = T.side * T.ret       # ret = 每笔损益(已带方向); raw = 持有期内 QQQ 的原始收益, evaluate 再乘 side
    pad = pd.DataFrame([dict(date=x, side=s, raw=np.nan) for x in sorted(set(days) - set(T.date)) for s in (1., -1.)])   # evaluate 需要每天都有行才能数 lookback; 无交易日补空行
    r2 = evaluate(pd.concat([T[['date', 'side', 'raw']], pad]).sort_values('date').reset_index(drop=True), 'side', ['raw']); print(report(r2)); RES['F-0032_eval'] = r2
    print(f'  每笔: {len(T)} 笔, 均值 {T.ret.mean():+.2f} bp, 胜率 {(T.ret>0).mean():.3f}, 平均持有 {(T.m_out-T.m_in).mean():.0f} 分钟')
T.to_parquet(f'{OUT}/F0032_trades_{SEG}.parquet'); df.to_parquet(f'{OUT}/panel_{SEG}.parquet')
json.dump(RES, open(f'{OUT}/results_{SEG}.json', 'w'), default=lambda o: o if isinstance(o, (int, float, str)) else (float(o) if np.isscalar(o) else str(o)), indent=1, ensure_ascii=False)
