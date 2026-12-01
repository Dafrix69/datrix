"""F-0080 / F-0081 / F-0082a,b / F-0083 出数。口径见 factors/F-0080.md「共用口径」与各卡片。只读缓存, 不读原始文件。
    python F0080_eval.py disc                      # 发现段: 五个变体全部
    python F0080_eval.py conf F-0080 F-0082a ...   # 确认段: 只跑名单里已定型的变体, 每个只许一次(标记文件)
    python F0080_eval.py spot                      # 发现段两天抽查 (2025-04-09, 2024-12-18)
    python F0080_eval.py aux                       # 发现段, 事后加的描述项: 置换安慰剂闸门、iv_hi 非空日上的日频对照、组件空值数
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from math import erfc, sqrt
from fopt_common import CACHE
from factor_eval import evaluate, report, _buckets, _cluster

SEG = sys.argv[1]; MODE = 'disc' if SEG in ('disc', 'spot', 'aux') else 'conf'
LOCKED = sys.argv[2:] if MODE == 'conf' else ['F-0080', 'F-0081', 'F-0082a', 'F-0082b', 'F-0083']
D3 = os.path.join(CACHE, 'miner', 'd3'); D4 = os.path.join(CACHE, 'miner', 'd4'); OUT = os.path.join(CACHE, 'miner', 'd8'); os.makedirs(OUT, exist_ok=True)
COMP = ['F-0041a', 'F-0044a', 'F-0040a', 'F-0013b']; COLS = ['date', 'T'] + COMP
COST = 0.2
if MODE == 'conf':
    assert LOCKED and all(v in ('F-0080', 'F-0081', 'F-0082a', 'F-0082b', 'F-0083') for v in LOCKED), '确认段须给出定型变体名单'
    for v in LOCKED:
        assert not os.path.exists(f'{OUT}/CONF_DONE_{v}'), f'{v} 的确认段已跑过, 拒绝重跑'

# ---------------- 读缓存 + 时间墙
px = pd.read_parquet(f'{D3}/px_{MODE}.parquet'); day = pd.read_parquet(f'{D3}/day_{MODE}.parquet')
panel = pd.read_parquet(f'{D3}/panel_{MODE}.parquet')
obs = pd.read_parquet(f'{D4}/obs_disc.parquet', columns=COLS)
if MODE == 'disc':
    px = px[(px.index >= '20230703') & (px.index <= '20250630')]            # 时间墙: 发现段
    obs = obs[(obs.date >= '20230703') & (obs.date <= '20250630')]          # 时间墙: 发现段
    panel = panel[(panel.date >= '20230703') & (panel.date <= '20250630')]  # 时间墙: 发现段
    EV0, EV1 = '20230703', '20250630'
else:
    oc_ = pd.read_parquet(f'{D4}/obs_conf.parquet', columns=COLS)           # 只读四个组件列
    ov = obs.merge(oc_, on=['date', 'T'], suffixes=('', '_c'))
    for c in COMP:
        a, b = ov[c].values, ov[c + '_c'].values; ok = np.isfinite(a) & np.isfinite(b)
        print(f'重叠行核对 {c}: {ok.sum()} 行, 最大 |差| {np.abs(a[ok] - b[ok]).max() if ok.any() else np.nan:.2e}, 一边空一边不空 {(np.isfinite(a) != np.isfinite(b)).sum()}')
    obs = pd.concat([obs[~obs.date.isin(set(oc_.date))], oc_]).sort_values(['date', 'T'])
    obs = obs[(obs.date >= '20230703') & (obs.date <= '20261105')]          # 时间墙: 发现段(仅作预热) + 确认段
    px = px[(px.index >= '20230703') & (px.index <= '20261105')]            # 时间墙: 发现段末 40 天预热 + 确认段
    panel = panel[(panel.date >= '20230703') & (panel.date <= '20261105')]
    EV0, EV1 = '20250701', '20261105'                                       # 出数只在确认段
obs = obs.reset_index(drop=True)
day = day.reindex(px.index)
full = (~day.half.astype(bool)) & (px.notna().sum(axis=1) == 391)
px = px[full]; day = day[full]; days = list(px.index); P = px.values; O = P[:, 0]

# ---------------- 开关: 组件相对此前 20 个面板交易日(全部时点合并)的经验分位, 取平均
def prior_rank(o, col, lookback=20, minn=720):
    """u = 该列在此前 lookback 个面板日非空值中严格小于它的比例; q50 / q33 = 此前 lookback 天的中位数 / 三分之一分位。"""
    dts = sorted(o.date.unique()); by = {k: g[col].values for k, g in o.groupby('date')}
    u = pd.Series(np.nan, index=o.index); q50 = {}; q33 = {}
    for i, d in enumerate(dts):
        if i < lookback: continue
        h = np.concatenate([by[x] for x in dts[i - lookback:i]]); h = np.sort(h[np.isfinite(h)])
        if len(h) < minn: continue
        idx = o.index[o.date == d]; v = o.loc[idx, col].values
        u.loc[idx] = np.where(np.isfinite(v), np.searchsorted(h, v, 'left') / len(h), np.nan)
        q50[d] = np.median(h); q33[d] = np.quantile(h, 1 / 3)
    return u, q50, q33

for c in COMP: obs['u_' + c], q50, _ = prior_rank(obs, c); obs['med_' + c] = obs.date.map(q50)
obs['S'] = obs[['u_' + c for c in COMP]].mean(axis=1, skipna=False)
_, s50, s33 = prior_rank(obs, 'S'); obs['thr'] = obs.date.map(s50); obs['thr33'] = obs.date.map(s33)
obs['ON'] = (obs.S > obs.thr).where(obs.thr.notna())                        # S 空 -> False(OFF); thr 空 -> 整天不评估
obs['LOW'] = (obs.S < obs.thr33).where(obs.S.notna() & obs.thr33.notna())
obs['ON_a'] = (obs['F-0041a'] > obs['med_F-0041a']); obs['ON_b'] = (obs['F-0013b'] > obs['med_F-0013b'])
obs['m'] = obs['T'] - 570
ck = obs[(obs.m % 30 == 0) & (obs.m >= 30) & (obs.m <= 360)].copy()
SW = ck.set_index(['date', 'm'])
thr_days = set(ck.date[ck.thr.notna()])

dl = pd.read_parquet(os.path.join(CACHE, 'daily.parquet')); dl.index = dl.index.strftime('%Y%m%d')
dl = dl[(dl.index >= '20230703') & (dl.index <= days[-1])]                  # 时间墙: 不读封存段, 不读本段之后
dl['iv_med'] = dl.iv30.shift(1).rolling(60, min_periods=60).median()
ivhi = (dl.iv30 > dl.iv_med).astype(float).where(dl.iv_med.notna())

# ---------------- F-0032 状态机 (同 F0030_eval.noise), 可带入场闸门
def noise(gate=None):
    """gate(date, m) -> True 放行 / False 拒绝; None = 不加开关。返回 每日表, 成交表, 每个检查点的持仓表。"""
    moves, prev_close, out, tr, pos = [], None, [], [], []
    for i, dte in enumerate(days):
        c = P[i, 1:]; o = day.open_bar.iloc[i] if np.isfinite(day.open_bar.iloc[i]) else O[i]
        row = dict(date=dte, oc=(c[-1] / o - 1) * 1e4, gross=0., n=0, long=0., short=0., nl=0, ns=0, ready=False, rej=0)
        if len(moves) >= 14 and prev_close is not None:
            row['ready'] = True
            sg = np.mean(moves[-14:], axis=0); ub = max(o, prev_close) * (1 + sg); lb = min(o, prev_close) * (1 - sg)
            p, ep, em = 0, None, None
            for m in list(range(30, 390, 30)) + [390]:
                k = m - 1; pxx = c[k]; vw = day[f'vwap{m}'].iloc[i]
                if p != 0 and (m == 390 or ((pxx < max(ub[k], vw)) if p == 1 else (pxx > min(lb[k], vw)))):
                    rr = p * (pxx / ep - 1) * 1e4; row['gross'] += rr; row['long' if p == 1 else 'short'] += rr; row['n'] += 2; row['nl' if p == 1 else 'ns'] += 2
                    tr.append(dict(date=dte, side=float(p), m_in=em, m_out=m, ret=rr, ep=ep, xp=pxx)); p = 0
                if p == 0 and m < 390:
                    want = 1 if pxx > ub[k] else (-1 if pxx < lb[k] else 0)
                    if want != 0:
                        if gate is None or gate(dte, m): p, ep, em = want, pxx, m
                        else: row['rej'] += 1
                pos.append(dict(date=dte, m=m, pos=p, px=pxx, ub=ub[k], lb=lb[k], vwap=vw))
        moves.append(np.abs(c / o - 1)); prev_close = c[-1]; out.append(row)
    D = pd.DataFrame(out); D = D[D.ready].set_index('date'); D['net'] = D.gross - COST * D.n
    return D, pd.DataFrame(tr), pd.DataFrame(pos)

def gate_of(col):
    s = SW[col]
    def g(d, m):
        v = s.get((d, m), np.nan)
        return bool(v) if v == v else False
    return g

def tline(x): x = np.asarray(x, float); n = len(x); m = x.mean(); t = m / x.std(ddof=1) * np.sqrt(n) if x.std() > 0 else np.nan; return m, t, erfc(abs(t) / sqrt(2)) if t == t else np.nan
def fm(x): m, t, p = tline(x); return f'{m:+.2f} (t {t:+.2f}, p {p:.3f})'

B, TB, PB = noise(None)
EVD = [d for d in B.index if EV0 <= d <= EV1 and d in thr_days]             # 评估日: 开关阈值非空 且 F-0032 可交易
RES = dict(seg=SEG, eval_days=len(EVD), first=EVD[0], last=EVD[-1])
print(f'[{SEG}] 完整交易日 {len(days)} ({days[0]}..{days[-1]}); 评估日 {len(EVD)} ({EVD[0]}..{EVD[-1]}); 分年 {pd.Series(EVD).str[:4].value_counts().sort_index().to_dict()}')

if MODE == 'disc':                                                          # ---- 已知答案核对 (先于任何带开关的数字)
    B0 = B[(B.index >= '20230703')]; Y2 = B0[(B0.index >= '20231101') & (B0.index <= '20241031')]
    print(f'已知答案: F-0032 发现段 {len(B0)} 天 毛 {fm(B0.gross)} 每天 {B0.n.mean():.2f} 边 (原 481 天 +5.85 t 2.25 1.84 边) | Y2 {len(Y2)} 天 {Y2.gross.mean():+.2f} (原 +2.62)')
    assert len(B0) == 481 and abs(B0.gross.mean() - 5.85) < 0.01 and abs(Y2.gross.mean() - 2.62) < 0.01
    r = evaluate(panel, 'z', ['f30']); print(f'已知答案: F-0030 ls_mean {r["rows"][0]["ls_mean"]:+.3f} / {r["days"]} 天 (原 +1.587 / 461 天)')
    assert abs(r['rows'][0]['ls_mean'] - 1.587) < 0.001
    o2 = pd.read_parquet(f'{D4}/obs_disc.parquet', columns=['date', 'T', 'rv15xx']).merge(obs, on=['date', 'T'])
    print('方向核对 (发现段, 与 rv15xx 的秩相关):', {c: round(o2[c].rank().corr(o2.rv15xx.rank()), 3) for c in COMP + ['S']})
    print('组件之间的秩相关:\n', obs[COMP + ['S']].rank().corr().round(2).to_string())

if SEG == 'spot':
    def spot(d):
        print(f'\n===== 抽查 {d}  今开 {day.open_bar[d]:.2f}  thr(中位数) {SW.thr.get((d, 30), np.nan):.4f}')
        Gs = {v: noise(gate_of(c)) for v, c in (('F-0080', 'ON'), ('F-0082a', 'ON_a'), ('F-0082b', 'ON_b'))}
        x = PB[PB.date == d].set_index('m')[['px', 'ub', 'lb', 'vwap', 'pos']].rename(columns={'pos': 'pos基线'})
        for v, (_, _, pg) in Gs.items(): x['pos' + v[-5:]] = pg[pg.date == d].set_index('m').pos
        s = SW.xs(d, level='date')[COMP + ['u_' + c for c in COMP] + ['S', 'ON', 'ON_a', 'ON_b']]
        zz = panel[panel.date == d].set_index('m').z
        x = x.join(zz).join(s); x.index = [f'{(570 + m) // 60}:{(570 + m) % 60:02d}' for m in x.index]
        pd.set_option('display.width', 320); pd.set_option('display.max_columns', 40); print(x.round(3).to_string())
        print('基线成交:', TB[TB.date == d].round(2).to_dict('records'))
        for v, (dg, tg, _) in Gs.items(): print(f'{v} 成交:', tg[tg.date == d].round(2).to_dict('records'), '| 净', round(dg.net[d], 2), '基线净', round(B.net[d], 2), '配对差', round(dg.net[d] - B.net[d], 2))
        # 手算一个检查点的分位: 不经 prior_rank, 直接数
        dts = sorted(obs.date.unique()); i = dts.index(d); prev = dts[i - 20:i]; T0 = 570 + int(TB[TB.date == d].m_in.iloc[-1])
        row = obs[(obs.date == d) & (obs['T'] == T0)].iloc[0]; us = []
        for c in COMP:
            h = obs[obs.date.isin(prev)][c].dropna().tolist(); us.append(sum(1 for v in h if v < row[c]) / len(h))
        print(f'手算 T={T0 // 60}:{T0 % 60:02d} 分位(此前 20 天 {prev[0]}..{prev[-1]}):', [round(v, 4) for v in us], '均值', round(float(np.mean(us)), 4), '| 脚本 S', round(row.S, 4))
        hs = sorted(obs[obs.date.isin(prev)].S.dropna().tolist()); print(f'手算 thr = 此前 20 天 S 的中位数 ({len(hs)} 个): {np.median(hs):.4f} | 脚本 {row.thr:.4f}')
    for d in ('20250409', '20241218'): spot(d)
    sys.exit()

Bv = B.loc[EVD]; iv = pd.Series(EVD, index=EVD).map(ivhi)
print(f'基线 F-0032 在评估日上: 毛 {fm(Bv.gross)}, 净(每边 {COST}) {fm(Bv.net)}, 每天 {Bv.n.mean():.2f} 边, 去掉最好 5 天净 {Bv.net.sort_values().iloc[:-5].mean():+.2f}, 与 |开到收| 相关 {np.corrcoef(Bv.net, Bv.oc.abs())[0, 1]:+.2f}; iv_hi 日占比 {iv.mean():.2f} (空 {int(iv.isna().sum())})')
ckv = ck[ck.date.isin(EVD)]

if SEG == 'aux':                                                            # ---- 事后描述项 (登记之后加的, 不是闸门, 不改判定)
    print('评估检查点上组件为空的个数:', {c: int(ckv[c].isna().sum()) for c in COMP}, '/', len(ckv))
    K = iv.index[iv.notna()]; GI, _, _ = noise(lambda dd, m: ivhi.get(dd, np.nan) == 1)
    print(f'iv_hi 非空的 {len(K)} 天: 基线净 {fm(Bv.net[K])}; 日频开关 − 基线 {fm(GI.net[K] - Bv.net[K])}')
    rng = np.random.default_rng(80); evs = np.array(EVD); tbv = TB[TB.date.isin(EVD)]
    for vid, col in (('F-0080', 'ON'), ('F-0082a', 'ON_a'), ('F-0082b', 'ON_b')):
        G, TG, _ = noise(gate_of(col)); print(f'{vid}: 盘中 − 日频 (iv_hi 非空日) {fm(G.net[K] - GI.net[K])}')
        W = ckv.pivot(index='date', columns='m', values=col).reindex(EVD).fillna(False).astype(bool)
        def stats(gf, Gd, Tg):
            on = np.array([gf(a, b) for a, b in zip(tbv.date, tbv.m_in)]); d = Gd.net[EVD] - Bv.net
            tgv = Tg[Tg.date.isin(EVD)]; key = set(zip(tbv.date, tbv.m_in)); late = tgv[[k not in key for k in zip(tgv.date, tgv.m_in)]]
            return d.mean(), tbv.ret[on].mean() - tbv.ret[~on].mean(), on.mean(), len(late), Bv.gross.sum() - Gd.gross[EVD].sum()
        real = stats(gate_of(col), G, TG); pl = []
        for _ in range(200):                                                # 安慰剂: 同一检查点的 ON 在评估日之间随机置换(保留每个时点的 ON 比例, 打断与当天的联系)
            Wp = pd.DataFrame({m: W[m].values[rng.permutation(len(W))] for m in W.columns}, index=EVD); dd = {(d_, m): bool(Wp.at[d_, m]) for d_ in EVD for m in Wp.columns}
            gf = lambda a, b, dd=dd: dd.get((a, b), False); Gp, Tp, _ = noise(gf); pl.append(stats(gf, Gp, Tp))
        pl = np.array(pl); nm = ['配对差 bp/天', '放行−被拒 每笔', '基线入场时 ON 的比例', '迟到放行笔数', '被拒段毛损益合计']
        for j, n_ in enumerate(nm): print(f'   {n_}: 实际 {real[j]:+.3f} | 安慰剂 200 次 均值 {pl[:, j].mean():+.3f}, 5%..95% [{np.quantile(pl[:, j], .05):+.3f}, {np.quantile(pl[:, j], .95):+.3f}], 实际所处分位 {(pl[:, j] < real[j]).mean():.2f}')
    sys.exit()

def rule_variant(vid, col):
    print(f'\n================ {vid}: 开关列 {col} × F-0032 ================')
    G, TG, PG = noise(gate_of(col)); Gv = G.loc[EVD]; d = Gv.net - Bv.net; res = {}
    onr = ckv.groupby('m')[col].apply(lambda s: s.fillna(False).astype(bool).mean())
    print(f'检查点 {len(ckv)} 个, 开关开 {ckv[col].fillna(False).astype(bool).mean():.3f}, 开关值为空(记 OFF) {int(ckv[col].isna().sum()) if col != "ON" else int(ckv.S.isna().sum())}; 12 个检查点的 ON 比例: ' + ' '.join(f'{(570 + m) // 60}:{(570 + m) % 60:02d}={v:.2f}' for m, v in onr.items()))
    print(f'带开关: 毛 {fm(Gv.gross)}, 净 {fm(Gv.net)}, 每天 {Gv.n.mean():.2f} 边 (基线 {Bv.n.mean():.2f}), 有交易的天 {(Gv.n > 0).mean():.2f}, 打平成本 {Gv.gross.sum() / max(Gv.n.sum(), 1):.2f} bp/边 (基线 {Bv.gross.sum() / Bv.n.sum():.2f}), 拒绝的入场检查 {int(Gv.rej.sum())} 次')
    m_, t_, p_ = tline(d); yr = d.groupby(d.index.str[:4]).mean()
    print(f'【主统计量】配对差(带开关 − 基线, 净) {m_:+.3f} bp/天, t {t_:+.2f}, p {p_:.3f}, {len(d)} 天; 分年 {yr.round(2).to_dict()} ; 毛配对差 {fm(Gv.gross - Bv.gross)}')
    res.update(diff=m_, t=t_, p=p_, days=len(d), by_year=yr.to_dict(), gross=Gv.gross.mean(), net=Gv.net.mean(), sides=Gv.n.mean())
    # 基线各笔按入场时的开关拆分
    tb = TB[TB.date.isin(EVD)].copy(); tb['on'] = [gate_of(col)(a, b) for a, b in zip(tb.date, tb.m_in)]
    tg = TG[TG.date.isin(EVD)].copy(); late = []; seg = []
    for r in tb.itertuples():
        if r.on: late.append(False); seg.append(0.); continue
        x = tg[(tg.date == r.date) & (tg.m_in > r.m_in) & (tg.m_in < r.m_out)]
        if len(x): assert len(x) == 1 and x.m_out.iloc[0] == r.m_out and x.side.iloc[0] == r.side; late.append(True); seg.append(r.ret - x.ret.iloc[0])   # 错过的前段 = 基线整笔 − 迟到入场后的那段(按各自入场价计的收益率之差, 精确可加)
        else: late.append(False); seg.append(r.ret)
    tb['late'] = late; tb['seg'] = seg
    A, R = tb[tb.on], tb[~tb.on]
    def tl(x, nm):
        m1, se, t1, n = _cluster(x.ret, x.date) if len(x) >= 30 else (x.ret.mean() if len(x) else np.nan, np.nan, np.nan, len(x))
        return f'{nm}: {len(x)} 笔, 每笔 {m1:+.2f} bp (t {t1:+.2f}), 胜率 {(x.ret > 0).mean():.3f}, 平均持有 {(x.m_out - x.m_in).mean():.0f} 分钟, 合计 {x.ret.sum():+.0f}'
    print('基线各笔按入场时的开关: ' + tl(A, '放行') + ' || ' + tl(R, '被拒'))
    print(f'   被拒的笔里: 之后同一笔内迟到放行 {int(R.late.sum())} 笔 (这些笔基线全程 {R[R.late].ret.sum():+.0f} bp, 其中错过的前段 {R[R.late].seg.sum():+.0f}); 始终未放行 {int((~R.late).sum())} 笔 (基线 {R[~R.late].ret.sum():+.0f} bp, 每笔 {R[~R.late].ret.mean():+.2f})')
    cd = cdiff(tb.ret, tb.on, tb.date); print(f'   放行 − 被拒 每笔之差 {cd[0]:+.2f} bp (按天聚类 t {cd[1]:+.2f}, p {cd[2]:.3f}) [描述项, 结果出来后加的, 不是闸门]')
    saved = COST * (Bv.n.sum() - Gv.n.sum()); chk = -R.seg.sum() + saved
    print(f'   分解核对: −被拒段毛损益 {-R.seg.sum():+.1f} + 省下的成本 {saved:+.1f} = {chk:+.1f}; 配对差合计 {d.sum():+.1f} (差 {d.sum() - chk:+.2e})')
    assert abs(d.sum() - chk) < 1e-6
    res.update(n_adm=len(A), adm=A.ret.mean(), n_rej=len(R), rej=R.ret.mean())
    # 集中度
    top = d.abs().sort_values().index[-5:]
    print(f'集中度: 配对差去掉 |d| 最大 5 天 {fm(d.drop(top))} (这 5 天: {[(x, round(d[x], 0)) for x in top[::-1]]})' + (f'; 单独去掉 2025-04-09 {fm(d.drop("20250409"))}' if '20250409' in d.index else ''))
    print(f'   带开关净去掉最好 5 天 {Gv.net.sort_values().iloc[:-5].mean():+.2f} (基线 {Bv.net.sort_values().iloc[:-5].mean():+.2f}); 与 |开到收| 相关 {np.corrcoef(Gv.net, Gv.oc.abs())[0, 1]:+.2f}; 配对差与 |开到收| 相关 {np.corrcoef(d, Bv.oc.abs())[0, 1]:+.2f}; 配对差非零的天 {(d != 0).sum()}')
    dl_ = (Gv.long - COST * Gv.nl) - (Bv.long - COST * Bv.nl); ds_ = (Gv.short - COST * Gv.ns) - (Bv.short - COST * Bv.ns)
    print(f'多空: 多头 带开关净 {(Gv.long - COST * Gv.nl).mean():+.2f} / 基线 {(Bv.long - COST * Bv.nl).mean():+.2f}, 配对差 {fm(dl_)} | 空头 {(Gv.short - COST * Gv.ns).mean():+.2f} / {(Bv.short - COST * Bv.ns).mean():+.2f}, 配对差 {fm(ds_)}')
    tb['sess'] = np.where(tb.m_in <= 90, 'am', np.where(tb.m_in <= 240, 'mid', 'pm'))
    print('时段(基线入场): ' + ' | '.join(f'{s}: 放行 {int(x.on.sum())} 笔 {x.ret[x.on].mean():+.2f} / 被拒 {int((~x.on).sum())} 笔 {x.ret[~x.on].mean():+.2f}' for s, x in tb.groupby('sess')))
    # 相对日频 iv30 开关
    GI, _, _ = noise(lambda dd, m: ivhi.get(dd, np.nan) == 1); GIv = GI.loc[EVD]; di = GIv.net - Bv.net
    print(f'日频 iv_hi 开关版: 净 {fm(GIv.net)}, {GIv.n.mean():.2f} 边/天, 配对差(日频 − 基线) {fm(di)} | 盘中开关 − 日频开关 {fm(Gv.net - GIv.net)}')
    for v in (1., 0.):
        k = iv.index[iv == v]; print(f'   iv_hi={int(v)} 的 {len(k)} 天: 基线净 {Bv.net[k].mean():+.2f}, 盘中开关配对差 {fm(d[k])}')
    res.update(diff_vs_daily=tline(Gv.net - GIv.net)[0], diff_vs_daily_t=tline(Gv.net - GIv.net)[1])
    if len(tg):
        tg['raw'] = tg.side * tg.ret
        pad = pd.DataFrame([dict(date=x, side=s, raw=np.nan) for x in sorted(set(days) - set(tg.date)) for s in (1., -1.)])
        TGa = TG.copy(); TGa['raw'] = TGa.side * TGa.ret
        r2 = evaluate(pd.concat([TGa[TGa.date <= EV1][['date', 'side', 'raw']], pad]).sort_values('date').reset_index(drop=True), 'side', ['raw'])
        print('每笔口径 evaluate (带开关的成交, 含预热之后全部日子):\n' + report(r2))
    RES[vid] = res; Gv[['gross', 'n', 'net']].assign(base_net=Bv.net, d=d).to_parquet(f'{OUT}/{vid}_daily_{SEG}.parquet')
    return d

def cdiff(y, g, date):
    """mean(y|g=1) − mean(y|g=0), 按天聚类的标准误(影响函数)。"""
    y = np.asarray(y, float); g = np.asarray(g, bool); n = len(y); p1 = g.mean(); m1, m0 = y[g].mean(), y[~g].mean()
    psi = np.where(g, (y - m1) / p1, -(y - m0) / (1 - p1)); se = np.sqrt((pd.Series(psi).groupby(np.asarray(date)).sum() ** 2).sum()) / n
    return m1 - m0, (m1 - m0) / se, erfc(abs((m1 - m0) / se) / sqrt(2))

def event_variant(vid):
    pn = panel.copy(); pn['side'] = _buckets(pn.reset_index(drop=True), 'z', 5, 20); pn = pn[pn.date.isin(EVD)].dropna(subset=['side'])
    pn = pn.merge(ck[['date', 'm', 'S', 'ON', 'LOW']], on=['date', 'm'], how='left'); pn['yr'] = pn.date.str[:4]; pn['iv'] = pn.date.map(ivhi)
    pn['sess'] = np.where(pn.m <= 90, 'am', np.where(pn.m <= 240, 'mid', 'pm'))
    def grp(x, y, nm): m_, se, t_, n = _cluster(x[y], x.date); return f'{nm} n {n} / {x.date.nunique()} 天, 均值 {m_:+.3f} (t {t_:+.2f}), 标准差 {x[y].std():.1f}'
    if vid == 'F-0081':
        print('\n================ F-0081: 开关 × F-0030 极端组的顺势 30 分钟 ================')
        e = pn[pn.side != 0].copy(); e['ls'] = e.side * e.f30; e['g'] = e.ON.fillna(False).astype(bool); y, lab1, lab0 = 'ls', 'ON', 'OFF'
        print(f'评估日上 F-0030 极端组合并: {grp(e, "ls", "全部")}; S 为空记 OFF 的 {int(e.S.isna().sum())} 个')
        for nm, sub in (('ON', e[e.g]), ('OFF', e[~e.g])):
            pad = pd.DataFrame([dict(date=x, side=s, f30=np.nan) for x in sorted(set(EVD) - set(sub.date)) for s in (1., -1.)])
            r = evaluate(pd.concat([sub[['date', 'side', 'f30']], pad]).sort_values('date').reset_index(drop=True), 'side', ['f30'], lookback=0)
            print(f'  evaluate 核对 [{nm}]: ls_mean {r["rows"][0]["ls_mean"]:+.3f} (t {r["rows"][0]["ls_t"]:+.2f}, n {r["rows"][0]["n_ext"]})')
    else:
        print('\n================ F-0083: 开关很低 × 带内偏离 (0.5 ≤ |z| < 1) 的逆势 30 分钟 ================')
        e = pn[(pn.z.abs() >= 0.5) & (pn.z.abs() < 1) & pn.LOW.notna()].copy(); e['ls'] = -np.sign(e.z) * e.f30; e['g'] = e.LOW.astype(bool); y, lab1, lab0 = 'ls', 'LOW', '非LOW'
        print(f'该 |z| 档合并(逆势): {grp(e, "ls", "全部")}; LOW 占比 {e.g.mean():.3f}; LOW 在各检查点的比例: ' + ' '.join(f'{(570 + m) // 60}:{(570 + m) % 60:02d}={v:.2f}' for m, v in e.groupby('m').g.mean().items()))
    a, b = e[e.g], e[~e.g]; D_, t_, p_ = cdiff(e.ls, e.g, e.date)
    print(f'{grp(a, "ls", lab1)} | {grp(b, "ls", lab0)}')
    yr = {k: round(cdiff(x.ls, x.g, x.date)[0], 3) for k, x in e.groupby('yr')}
    print(f'【主统计量】Δ = {lab1} − {lab0} = {D_:+.3f} bp, 按天聚类 t {t_:+.2f}, p {p_:.3f}; 分年 Δ {yr}; 分年 n({lab1}) {a.groupby("yr").size().to_dict()}')
    if vid == 'F-0081': sides = (('做多(z 高)', e.side == 1), ('做空(z 低)', e.side == -1))
    else: sides = (('逆势做空(z>0)', e.z > 0), ('逆势做多(z<0)', e.z < 0))
    print('多空: ' + ' | '.join(f'{nm}: {lab1} {e.ls[k & e.g].mean():+.2f} (n {int((k & e.g).sum())}) / {lab0} {e.ls[k & ~e.g].mean():+.2f} (n {int((k & ~e.g).sum())}), Δ {cdiff(e.ls[k], e.g[k], e.date[k])[0]:+.2f} (t {cdiff(e.ls[k], e.g[k], e.date[k])[1]:+.2f})' for nm, k in sides))
    print('时段: ' + ' | '.join(f'{s}: {lab1} {x.ls[x.g].mean():+.2f} (n {int(x.g.sum())}) / {lab0} {x.ls[~x.g].mean():+.2f} (n {int((~x.g).sum())}), Δ t {cdiff(x.ls, x.g, x.date)[1]:+.2f}' for s, x in e.groupby('sess')))
    for v in (1., 0.):
        x = e[e.iv == v]; dd = cdiff(x.ls, x.g, x.date); print(f'   iv_hi={int(v)}: {lab1} {x.ls[x.g].mean():+.2f} (n {int(x.g.sum())}) / {lab0} {x.ls[~x.g].mean():+.2f} (n {int((~x.g).sum())}), Δ {dd[0]:+.2f} (t {dd[1]:+.2f})')
    x = e.dropna(subset=['iv']); X = np.column_stack([np.ones(len(x)), x.g.astype(float), x.iv]); bta = np.linalg.lstsq(X, x.ls.values, rcond=None)[0]
    u_ = x.ls.values - X @ bta; XtXi = np.linalg.inv(X.T @ X); sc = pd.DataFrame(X * u_[:, None]).groupby(x.date.values).sum().values; V = XtXi @ (sc.T @ sc) @ XtXi
    print(f'   回归 ls = a + b×{lab1} + c×iv_hi (按天聚类): b {bta[1]:+.3f} (t {bta[1] / np.sqrt(V[1, 1]):+.2f}), c {bta[2]:+.3f} (t {bta[2] / np.sqrt(V[2, 2]):+.2f}); 开关与 iv_hi 的相关 {np.corrcoef(x.g, x.iv)[0, 1]:+.2f}')
    ds = a.groupby('date').ls.sum().reindex(EVD).fillna(0); oc = Bv.oc.abs()
    print(f'   {lab1} 组每天合计 {fm(ds)}, 去掉最好 5 天 {ds.sort_values().iloc[:-5].mean():+.2f}, 去掉最差 5 天 {ds.sort_values().iloc[5:].mean():+.2f}, 与 |开到收| 相关 {np.corrcoef(ds, oc)[0, 1]:+.2f}; 每天 {len(a) / len(EVD):.2f} 个事件; 扣 0.5 bp 后每笔 {a.ls.mean() - 0.5:+.2f}')
    RES[vid] = dict(delta=D_, t=t_, p=p_, n1=len(a), n0=len(b), m1=a.ls.mean(), m0=b.ls.mean(), by_year=yr)

DS = {}
for vid, col in (('F-0080', 'ON'), ('F-0082a', 'ON_a'), ('F-0082b', 'ON_b')):
    if vid in LOCKED: DS[vid] = rule_variant(vid, col)
for vid in ('F-0081', 'F-0083'):
    if vid in LOCKED: event_variant(vid)
if len(DS) > 1: print('\n规则版各变体每日配对差之间的相关:\n', pd.DataFrame(DS).corr().round(2).to_string())
json.dump(RES, open(f'{OUT}/results_{SEG}{"" if MODE == "disc" else "_" + "_".join(LOCKED)}.json', 'w'), default=float, indent=1, ensure_ascii=False)
if MODE == 'conf':
    for v in LOCKED: open(f'{OUT}/CONF_DONE_{v}', 'w').write(pd.Timestamp.now().isoformat())
