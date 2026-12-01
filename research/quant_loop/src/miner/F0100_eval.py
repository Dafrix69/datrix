"""F-0100 … F-0104 出数: 波动开关 S 的领先窗口 (T−15..T−5) × 噪声带。口径见 factors/F-0100.md「共用口径」与各卡片。
    python F0100_eval.py disc                 # 发现段: F-0100, F-0101a/b/c, F-0102, F-0103a/b (F-0104 仅当立项条件满足)
    python F0100_eval.py spot                 # 发现段两天抽查 (2025-04-09, 2024-12-18)
    python F0100_eval.py conf F-0100 ...      # 确认段: 只跑名单里已定型的变体, 每个只许一次 (d10/CONF_DONE_<id>)
只读缓存 (d3 / d4 / min) 与 ~/Data/tws_etf_1m 的 1 分钟 K 线; 不读原始 ThetaData 文件。
"""
import sys, os, json, glob
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from math import erfc, sqrt
from fopt_common import CACHE
from factor_eval import evaluate, report, partial, _cluster

SEG = sys.argv[1]; MODE = 'disc' if SEG in ('disc', 'spot') else 'conf'
ALLV = ['F-0100', 'F-0101a', 'F-0101b', 'F-0101c', 'F-0102', 'F-0103a', 'F-0103b', 'F-0104a', 'F-0104b']
CONF_OK = ['F-0100', 'F-0102', 'F-0103a', 'F-0103b', 'F-0104a', 'F-0104b']      # F-0101 的确认段数据不在许可内
LOCKED = sys.argv[2:] if MODE == 'conf' else ALLV
D3 = os.path.join(CACHE, 'miner', 'd3'); D4 = os.path.join(CACHE, 'miner', 'd4'); MIN = os.path.join(CACHE, 'miner', 'min')
OUT = os.path.join(CACHE, 'miner', 'd10'); os.makedirs(OUT, exist_ok=True)
COMP = ['F-0041a', 'F-0044a', 'F-0040a', 'F-0013b']; CTRL = ['rvp15x', 'rvp15xx', 'absr5']
if MODE == 'conf':
    assert LOCKED and all(v in CONF_OK for v in LOCKED), '确认段须给出定型变体名单 (F-0101 不许)'
    for v in LOCKED: assert not os.path.exists(f'{OUT}/CONF_DONE_{v}'), f'{v} 的确认段已跑过, 拒绝重跑'
pd.set_option('display.width', 320); pd.set_option('display.max_columns', 60)

# ---------------- 读缓存 + 时间墙
px = pd.read_parquet(f'{D3}/px_disc.parquet'); day = pd.read_parquet(f'{D3}/day_disc.parquet')
px = px[(px.index >= '20230703') & (px.index <= '20250630')]; day = day[(day.index >= '20230703') & (day.index <= '20250630')]   # 时间墙: 发现段
obs = pd.read_parquet(f'{D4}/obs_disc.parquet', columns=['date', 'T'] + COMP + CTRL + (['F-0042a', 'F-0042b'] if MODE == 'disc' else []))
obs = obs[(obs.date >= '20230703') & (obs.date <= '20250630')]                                                               # 时间墙: 发现段
vb = pd.read_parquet(os.path.expanduser('~/Data/tws_etf_1m/QQQ/qqq_1m_20230703_20261105.parquet'), columns=['ts', 'close', 'volume'])
if MODE == 'disc':
    vb = vb[(vb.ts >= '2023-07-03') & (vb.ts < '2025-07-01')]                                                                # 时间墙: 发现段
    EV0, EV1 = '20230703', '20250630'
else:
    pc = pd.read_parquet(f'{D3}/px_conf.parquet'); dc = pd.read_parquet(f'{D3}/day_conf.parquet')
    if 'date' in dc.columns: dc = dc.set_index('date')
    pc.index = pc.index.astype(str); dc.index = dc.index.astype(str)
    pc = pc[(pc.index >= '20230703') & (pc.index <= '20261105')]; dc = dc[(dc.index >= '20230703') & (dc.index <= '20261105')]  # 时间墙: 预热 + 确认段
    ov = px.index.intersection(pc.index); print(f'px 重叠 {len(ov)} 天, 最大 |差| {np.nanmax(np.abs(px.loc[ov].values - pc.loc[ov].values)) if len(ov) else np.nan:.2e}')
    px = pd.concat([px[~px.index.isin(pc.index)], pc]).sort_index(); day = pd.concat([day[~day.index.isin(dc.index)], dc[day.columns]]).sort_index()
    oc_ = pd.read_parquet(f'{D4}/obs_conf.parquet', columns=['date', 'T'] + COMP + CTRL)                                     # 只读许可列
    oc_ = oc_[(oc_.date >= '20230703') & (oc_.date <= '20261105')]                                                          # 时间墙: 确认段(+重叠预热)
    m_ = obs.merge(oc_, on=['date', 'T'], suffixes=('', '_c'))
    for c in COMP:
        a, b = m_[c].values, m_[c + '_c'].values; ok = np.isfinite(a) & np.isfinite(b)
        print(f'重叠行核对 {c}: {ok.sum()} 行, 最大 |差| {np.abs(a[ok] - b[ok]).max() if ok.any() else np.nan:.2e}')
    obs = pd.concat([obs[~obs.date.isin(set(oc_.date))], oc_]).sort_values(['date', 'T'])
    vb = vb[(vb.ts >= '2023-07-03') & (vb.ts < '2026-11-06')]                                                                # 时间墙: 发现段(预热) + 确认段
    EV0, EV1 = '20250701', '20261105'
obs = obs.sort_values(['date', 'T']).reset_index(drop=True)
assert (obs.groupby('date').size() == 72).all() and (obs.groupby('date')['T'].first() == 585).all()
day = day.reindex(px.index)
full = (~day.half.astype(bool)) & (px.notna().sum(axis=1) == 391)
px = px[full]; day = day[full]; days = list(px.index); P = px.values; O = P[:, 0]; DI = {d: i for i, d in enumerate(days)}

# ---------------- S (F-0080 口径, prior_rank 照搬) 与领先量 L / C
def prior_rank(o, col, lookback=20, minn=720):
    dts = sorted(o.date.unique()); by = {k: g[col].values for k, g in o.groupby('date')}
    u = pd.Series(np.nan, index=o.index); q50 = {}
    for i, d in enumerate(dts):
        if i < lookback: continue
        h = np.concatenate([by[x] for x in dts[i - lookback:i]]); h = np.sort(h[np.isfinite(h)])
        if len(h) < minn: continue
        idx = o.index[o.date == d]; v = o.loc[idx, col].values
        u.loc[idx] = np.where(np.isfinite(v), np.searchsorted(h, v, 'left') / len(h), np.nan); q50[d] = np.median(h)
    return u, q50

def prior_q(o, col, qs, lookback=20, minn=720):
    """date -> 此前 lookback 个面板日该列非空值的分位 (不含当天)。"""
    dts = sorted(o.date.unique()); by = {k: g[col].values for k, g in o.groupby('date')}; out = {}
    for i, d in enumerate(dts):
        if i < lookback: continue
        h = np.concatenate([by[x] for x in dts[i - lookback:i]]); h = h[np.isfinite(h)]
        if len(h) >= minn: out[d] = np.quantile(h, qs)
    return out

for c in COMP: obs['u_' + c], _ = prior_rank(obs, c)
obs['S'] = obs[['u_' + c for c in COMP]].mean(axis=1, skipna=False)
_, s50 = prior_rank(obs, 'S'); obs['thr'] = obs.date.map(s50)
g_ = obs.groupby('date')
obs['L'] = sum(g_.S.shift(k) for k in (1, 2, 3)) / 3                         # T−5, T−10, T−15; 任一为空 -> 空; 不含 T
obs['C'] = sum(g_.S.shift(k) for k in range(1, 8)) / 7                       # T−5 … T−35
for c in CTRL: obs[c + '_l'] = g_[c].shift(1)                                # 朴素领先量: T−5 时刻的过去波动
if MODE == 'disc':
    for c in ('F-0042a', 'F-0042b'): obs[c + '_L'] = sum(g_[c].shift(k) for k in (1, 2, 3)) / 3
qL = prior_q(obs, 'L', [1 / 3, .5, 2 / 3]); qC = prior_q(obs, 'C', [1 / 3])
obs['L33'] = obs.date.map(lambda d: qL[d][0] if d in qL else np.nan); obs['Lmed'] = obs.date.map(lambda d: qL[d][1] if d in qL else np.nan)
obs['L67'] = obs.date.map(lambda d: qL[d][2] if d in qL else np.nan); obs['C33'] = obs.date.map(lambda d: qC[d][0] if d in qC else np.nan)
q_ = prior_q(obs, 'rvp15xx_l', [.5]); obs['nv_med'] = obs.date.map(lambda d: q_[d][0] if d in q_ else np.nan)
obs['m'] = obs['T'] - 570

# ---------------- 逐分钟 z (相对今开, F-0030 口径)
dev = np.abs(P / O[:, None] - 1); Z = np.full(P.shape, np.nan)
for i in range(14, len(days)): Z[i] = (P[i] / O[i] - 1) / dev[i - 14:i].mean(axis=0)

# ---------------- 1 分钟成交量: V[day, j] = 起始于 09:30 + j 分钟的那根
vb['date'] = vb.ts.dt.strftime('%Y%m%d'); vb['j'] = vb.ts.dt.hour * 60 + vb.ts.dt.minute - 570
vb = vb[(vb.j >= 0) & (vb.j < 390) & vb.date.isin(DI)]
V = np.full((len(days), 390), np.nan); CL = np.full((len(days), 390), np.nan)
ii = vb.date.map(DI).values; V[ii, vb.j.values] = vb.volume.values; CL[ii, vb.j.values] = vb.close.values
vok = np.isfinite(V).sum(axis=1) == 390; V[~vok] = np.nan
NV = np.full(V.shape, np.nan)                                                # 此前 20 个完整(且成交量齐全)交易日同一分钟均量
okidx = np.where(vok)[0]
for n_, i in enumerate(okidx):
    if n_ >= 20: NV[i] = V[okidx[n_ - 20:n_]].mean(axis=0)
vr = V / NV; rows = []
for i, d in enumerate(days):
    if not np.isfinite(NV[i]).all(): continue
    for T in range(600, 945, 5):
        j = T - 570; r = dict(date=d, T=T)
        if j >= 35: r['VR'] = V[i, j - 35:j - 5].sum() / NV[i, j - 35:j - 5].sum()
        r['A'] = vr[i, j - 5:j].mean() / vr[i, j - 30:j - 5].mean(); r['H'] = vr[i, j - 1] / vr[i, j - 5:j].sum()
        rows.append(r)
VF = pd.DataFrame(rows)
for c, qs, nm in (('VR', [1 / 3], 'VR33'), ('A', [.5], 'Amed'), ('H', [.5], 'Hmed')):
    q_ = prior_q(VF, c, qs); VF[nm] = VF.date.map(lambda d: q_[d][0] if d in q_ else np.nan)
obs = obs.merge(VF, on=['date', 'T'], how='left')
OB = obs.set_index(['date', 'm'])

# ---------------- F-0032 状态机 (逐行同 F0080_eval.noise(None))
def noise():
    moves, prev_close, out, tr = [], None, [], []
    for i, dte in enumerate(days):
        c = P[i, 1:]; o = day.open_bar.iloc[i] if np.isfinite(day.open_bar.iloc[i]) else O[i]
        row = dict(date=dte, oc=(c[-1] / o - 1) * 1e4, gross=0., n=0, ready=False)
        if len(moves) >= 14 and prev_close is not None:
            row['ready'] = True
            sg = np.mean(moves[-14:], axis=0); ub = max(o, prev_close) * (1 + sg); lb = min(o, prev_close) * (1 - sg)
            p, ep, em = 0, None, None
            for m in list(range(30, 390, 30)) + [390]:
                k = m - 1; pxx = c[k]; vw = day[f'vwap{m}'].iloc[i]
                if p != 0 and (m == 390 or ((pxx < max(ub[k], vw)) if p == 1 else (pxx > min(lb[k], vw)))):
                    rr = p * (pxx / ep - 1) * 1e4; row['gross'] += rr; row['n'] += 2
                    tr.append(dict(date=dte, dir=float(p), m_in=em, m_out=m, ret=rr, ep=ep, xp=pxx, ub=eub, lb=elb)); p = 0
                if p == 0 and m < 390:
                    want = 1 if pxx > ub[k] else (-1 if pxx < lb[k] else 0)
                    if want != 0: p, ep, em, eub, elb = want, pxx, m, ub[k], lb[k]
        moves.append(np.abs(c / o - 1)); prev_close = c[-1]; out.append(row)
    D = pd.DataFrame(out); return D[D.ready].set_index('date'), pd.DataFrame(tr)

B, TB = noise()
EVD = [d for d in B.index if EV0 <= d <= EV1 and d in qL]                    # 评估日: F-0032 可交易 且 L 的阈值非空
EVS = set(EVD); RES = dict(seg=SEG, eval_days=len(EVD), first=EVD[0], last=EVD[-1])
print(f'[{SEG}] 完整交易日 {len(days)} ({days[0]}..{days[-1]}); 评估日 {len(EVD)} ({EVD[0]}..{EVD[-1]}); 分年 {pd.Series(EVD).str[:4].value_counts().sort_index().to_dict()}')

def tline(x): x = np.asarray(x, float); n = len(x); m = x.mean(); t = m / x.std(ddof=1) * np.sqrt(n); return m, t
def cdiff(y, g, date):
    y = np.asarray(y, float); g = np.asarray(g, bool); n = len(y); p1 = g.mean(); m1, m0 = y[g].mean(), y[~g].mean()
    psi = np.where(g, (y - m1) / p1, -(y - m0) / (1 - p1)); se = np.sqrt((pd.Series(psi).groupby(np.asarray(date)).sum() ** 2).sum()) / n
    t = (m1 - m0) / se; return m1 - m0, t, erfc(abs(t) / sqrt(2))
def sess_of(m): return np.where(m <= 90, 'am', np.where(m <= 240, 'mid', 'pm'))

# 已知答案核对
if MODE == 'disc':
    B0 = B[B.index >= '20230703']; print(f'已知答案 (1): F-0032 {len(B0)} 天 毛 {B0.gross.mean():+.2f} 每天 {B0.n.mean():.2f} 边 (原 481 / +5.85 / 1.84)')
    assert len(B0) == 481 and abs(B0.gross.mean() - 5.85) < 0.01
    ev80 = [d for d in B.index if d in s50]; t80 = TB[TB.date.isin(ev80)].copy()
    s_ = OB.S.reindex(list(zip(t80.date, t80.m_in))).values; th_ = OB.thr.reindex(list(zip(t80.date, t80.m_in))).values; on = s_ > th_
    print(f'已知答案 (2): F-0080 评估日 {len(ev80)}; 同时刻放行 {on.sum()} 笔 {t80.ret[on].mean():+.2f} / 被拒 {(~on).sum()} 笔 {t80.ret[~on].mean():+.2f} (原 454 天, 242 笔 +10.10 / 175 笔 −0.15)')
    assert len(ev80) == 454 and on.sum() == 242 and abs(t80.ret[on].mean() - 10.10) < 0.01 and abs(t80.ret[~on].mean() + 0.15) < 0.01
    pn = pd.read_parquet(f'{D3}/panel_disc.parquet', columns=['date', 'm', 'z']); pn = pn[(pn.date >= '20230703') & (pn.date <= '20250630')]   # 时间墙: 发现段
    zz = np.array([Z[DI[d], m] for d, m in zip(pn.date, pn.m)]); print(f'已知答案 (3): 逐分钟 z 对 panel_disc.z {len(pn)} 行, 最大 |差| {np.nanmax(np.abs(zz - pn.z.values)):.2e}')
    assert np.nanmax(np.abs(zz - pn.z.values)) < 1e-9
    ck_ = np.arange(30, 361, 30); dd_ = np.abs(CL[:, ck_ - 1] / P[:, ck_] - 1) * 1e4
    print(f'已知答案 (4): 起始于 T−1 的 1 分钟 K 线收盘 对 P(m): |差| 中位 {np.nanmedian(dd_):.3f} bp, 99 分位 {np.nanquantile(dd_, .99):.2f} bp; 成交量齐全的天 {vok.sum()} / {len(days)}')
    assert np.nanmedian(dd_) < 1

# ---------------- 带内观测面板 (F-0100 / F-0101)
def band_frame():
    rows = []
    for i, d in enumerate(days):
        if i < 14: continue
        for m in range(30, 331, 30):
            z = Z[i, m]; zf = Z[i, m + 1:m + 31]; ex = np.where(np.abs(zf) >= 1)[0]
            rows.append(dict(date=d, m=m, z=z, absz=abs(z), inband=abs(z) < 1, B=float(len(ex) > 0), exdir=np.sign(zf[ex[0]]) if len(ex) else 0.,
                             f30=1e4 * np.log(P[i, m + 30] / P[i, m]), r15=1e4 * np.log(P[i, m] / P[i, m - 15])))
    F = pd.DataFrame(rows); F['af30'] = F.f30.abs(); F['brk30x'] = np.nan; F['af30x'] = np.nan
    for m, x in F.groupby('m'):                                               # 减此前 20 个交易日同一 m 的均值
        b = x.B.where(x.inband); cnt = b.notna().astype(float).rolling(20).sum().shift(1); mu = b.fillna(0).rolling(20).sum().shift(1) / cnt
        F.loc[x.index, 'brk30x'] = np.where(x.inband & (cnt >= 5), x.B - mu, np.nan)
        F.loc[x.index, 'af30x'] = x.af30 - x.af30.rolling(20).mean().shift(1)
    F = F.merge(obs[['date', 'm', 'S', 'L', 'L67', 'Lmed'] + [c + '_l' for c in CTRL] + (['F-0042a_L', 'F-0042b_L'] if MODE == 'disc' else [])], on=['date', 'm'], how='left')
    F['sess'] = sess_of(F.m.values); F['yr'] = F.date.str[:4]
    return F

def run_f0100(F):
    print('\n================ F-0100: 带内时的领先 S → 30 分钟内是否出带 ================')
    lo = sorted(d for d in days if d < EV0)[-20:] if MODE == 'conf' else []
    A = F[F.date.isin(EVS | set(lo))]; e = A[A.inband & A.L.notna() & A.brk30x.notna()].sort_values(['date', 'm']).reset_index(drop=True)
    Av = A[A.date.isin(EVS)]; print(f'评估日检查点 {len(Av)} 个, 带内 {Av.inband.mean():.3f}; 带内观测的无条件 30 分钟出带率 {Av.B[Av.inband].mean():.3f}; 进评估的带内观测 {int(e.date.isin(EVS).sum())}')
    r = evaluate(e, 'L', ['brk30x', 'af30x', 'B'], part_cols=['sess']); print(report(r)); r0 = r['rows'][0]
    K0 = ['absz'] + [c + '_l' for c in CTRL]; ev = e[e.date.isin(EVS)]
    p0 = partial(ev, 'L', K0, 'brk30x'); p1 = partial(ev, 'L', K0 + ['S'], 'brk30x'); p2 = partial(ev, 'S', K0 + ['L'], 'brk30x'); p3 = partial(ev, 'S', K0, 'brk30x')
    pn_ = partial(ev, 'rvp15xx_l', ['absz'], 'brk30x'); pz = partial(ev, 'absz', ['L'], 'brk30x')
    print(f'【主统计量】brk30x ls_mean {r0["ls_mean"]:+.4f} (t {r0["ls_t"]:+.2f}, p {r0["p"]:.2e}), n_ext {r0["n_ext"]}, {r["days"]} 天; 高组出带率 {r["rows"][2]["hi"]:.3f} / 低组 {r["rows"][2]["lo"]:.3f}; 分年 ' + str({k[3:]: round(v, 4) for k, v in r0.items() if k.startswith('ls_20')}))
    print(f'增量(闸门): L | K0=[|z|, rvp15x(T−5), rvp15xx(T−5), absr5(T−5)] 偏相关 {p0["ic"]:+.4f} (t {p0["ic_t"]:+.2f}, n {p0["n"]})')
    print(f'另报: L | K0+S(T) {p1["ic"]:+.4f} (t {p1["ic_t"]:+.2f}); S(T) | K0+L {p2["ic"]:+.4f} (t {p2["ic_t"]:+.2f}); S(T) | K0 {p3["ic"]:+.4f} (t {p3["ic_t"]:+.2f}); 朴素 rvp15xx(T−5) | |z| {pn_["ic"]:+.4f} (t {pn_["ic_t"]:+.2f}); |z| | L {pz["ic"]:+.4f} (t {pz["ic_t"]:+.2f})')
    print('秩相关: L~S(T) %.3f, L~rvp15x(T−5) %.3f, L~rvp15xx(T−5) %.3f, L~|z| %.3f' % tuple(ev.L.rank().corr(ev[c].rank()) for c in ('S', 'rvp15x_l', 'rvp15xx_l', 'absz')))
    x = ev[ev.B == 1]; print(f'出带的 {len(x)} 个观测里, 出带方向与 sign(z(T)) 相同的比例 {(x.exdir == np.sign(x.z)).mean():.3f}; 向上 {(x.exdir > 0).mean():.3f}')
    RES['F-0100'] = dict(ls=r0['ls_mean'], t=r0['ls_t'], p=r0['p'], n_ext=r0['n_ext'], days=r['days'], partial=p0, by={k: v for k, v in r0.items() if k.startswith('ls_')})

def run_f0101(F, CPf):
    print('\n================ F-0101: 领先 S 上三分位 × 两侧不对称 → f30 ================')
    A = F[F.inband].merge(CPf, on=['date', 'm'], how='left').sort_values(['date', 'm']).reset_index(drop=True)
    for vid, col in (('F-0101a', 'CP'), ('F-0101b', 'F-0042a_L'), ('F-0101c', 'F-0042b_L')):
        q = prior_q(A, col, [1 / 3, 2 / 3], minn=60); lo_ = A.date.map(lambda d: q[d][0] if d in q else np.nan); hi_ = A.date.map(lambda d: q[d][1] if d in q else np.nan)
        A['g'] = np.where(A[col] > hi_, 1., np.where(A[col] < lo_, -1., 0.)); A.loc[A[col].isna() | lo_.isna(), 'g'] = np.nan
        e = A[A.date.isin(EVS) & A.g.notna() & A.L.notna()].copy(); hiS = e.L > e.L67; s = e[hiS]; c = e[~hiS]
        r = evaluate(s, 'g', ['f30'], cost=0.5, part_cols=['sess']); r0 = r['rows'][0]
        pp = partial(s, col, ['r15', 'z'], 'f30')
        rc = evaluate(c, 'g', ['f30']); rc0 = rc['rows'][0]
        ex = e[e.g != 0].copy(); ex['ls'] = ex.g * ex.f30; dd = cdiff(ex.ls, (ex.L > ex.L67), ex.date)
        sb = s[(s.B == 1) & (s.g != 0)]
        print(f'--- {vid} ({col}): S 高子样本 {len(s)} 观测 / {s.date.nunique()} 天 (带内观测 {len(e)})')
        print(f'【主统计量】f30 ls_mean {r0["ls_mean"]:+.3f} bp (t {r0["ls_t"]:+.2f}, p {r0["p"]:.3f}), n_ext {r0["n_ext"]}; 高组 {r0["hi"]:+.2f} / 低组 {r0["lo"]:+.2f}; 扣 0.5 bp {abs(r0["ls_mean"]) - 0.5:+.2f}; 分年/时段 ' + str({k[3:]: round(v, 2) for k, v in r0.items() if k.startswith('ls_') and k not in ('ls_mean', 'ls_t', 'ls_net')}))
        print(f'   偏相关 | r15, z: {pp["ic"]:+.4f} (t {pp["ic_t"]:+.2f}); 秩相关 ic {r0["ic"]:+.4f} (t {r0["ic_t"]:+.2f}); 因子与 r15 的秩相关 {s[col].rank().corr(s.r15.rank()):+.3f}')
        print(f'   对照 L ≤ L67 的带内观测: ls_mean {rc0["ls_mean"]:+.3f} (t {rc0["ls_t"]:+.2f}, n_ext {rc0["n_ext"]}); S 高 − 其余 {dd[0]:+.3f} (t {dd[1]:+.2f})')
        print(f'   [以未来为条件, 仅描述] S 高且之后出带的 {len(sb)} 个极端组观测里 g 与出带方向一致的比例 {(sb.g == sb.exdir).mean():.3f}')
        RES[vid] = dict(ls=r0['ls_mean'], t=r0['ls_t'], p=r0['p'], n_ext=r0['n_ext'], partial=pp, by={k: v for k, v in r0.items() if k.startswith('ls_')})

def trade_frame():
    t = TB[TB.date.isin(EVS)].copy().reset_index(drop=True); k = list(zip(t.date, t.m_in))
    for c in ('S', 'thr', 'L', 'Lmed', 'C', 'C33', 'VR', 'VR33', 'A', 'Amed', 'H', 'Hmed', 'rvp15xx_l', 'nv_med', 'rvp15x_l', 'absr5_l'): t[c] = OB[c].reindex(k).values
    t['yr'] = t.date.str[:4]; t['sess'] = sess_of(t.m_in.values); t['oc'] = t.date.map(B.oc); t['hold'] = t.m_out - t.m_in
    return t

def placebo(t, lab, n=2000, seed=0):
    """标签矩阵(评估日 × 检查点)逐列置换, 在入场点读标签重算 Δ。lab: 列名对 (值列, 阈值列, 方向 '>' / '<')。"""
    col, thr, op = lab; ck = obs[obs.date.isin(EVS) & (obs.m % 30 == 0) & (obs.m >= 30) & (obs.m <= 360)]
    lv = ((ck[col] > ck[thr]) if op == '>' else (ck[col] < ck[thr])).astype(float).where(ck[col].notna() & ck[thr].notna())
    W = pd.DataFrame(dict(date=ck.date.values, m=ck.m.values, v=lv.values)).pivot(index='date', columns='m', values='v').reindex(EVD)
    di = np.array([EVD.index(d) for d in t.date]); ci = np.array([list(W.columns).index(m) for m in t.m_in]); Wv = W.values; y = t.ret.values
    rng = np.random.default_rng(seed); out = []
    for _ in range(n):
        g = np.array([Wv[rng.permutation(len(EVD)), j] for j in range(Wv.shape[1])]).T[di, ci]; ok = np.isfinite(g)
        out.append(y[ok & (g == 1)].mean() - y[ok & (g == 0)].mean())
    return np.array(out), np.nanmean(Wv)

def split_variant(vid, t, lab, sign, seed, extra=None):
    col, thr, op = lab
    e = t[t[col].notna() & t[thr].notna()].copy()
    if vid.startswith('F-0103'): e = e[e.m_in > 30]
    e['g'] = ((e[col] > e[thr]) if op == '>' else (e[col] < e[thr])); a, b = e[e.g], e[~e.g]
    print(f'\n================ {vid}: F-0032 入场按 [{col} {op} {thr}] 拆分 ================')
    print(f'入场 {len(e)} 笔 / {e.date.nunique()} 天 (该量为空或被排除 {len(t) - len(e)} 笔)')
    def gl(x, nm): m1, se, t1, n = _cluster(x.ret, x.date) if len(x) >= 30 else (x.ret.mean(), np.nan, np.nan, len(x)); return f'{nm}: {len(x)} 笔 / {x.date.nunique()} 天, 每笔 {m1:+.2f} bp (t {t1:+.2f}), 胜率 {(x.ret > 0).mean():.3f}, 标准差 {x.ret.std():.1f}, 持有 {x.hold.mean():.0f} 分钟, 合计 {x.ret.sum():+.0f}'
    print(gl(a, 'g=1') + '\n' + gl(b, 'g=0'))
    D_, t_, p_ = cdiff(e.ret, e.g, e.date); yr = {k: round(cdiff(x.ret, x.g, x.date)[0], 2) for k, x in e.groupby('yr') if x.g.sum() >= 5 and (~x.g).sum() >= 5}
    pl, base = placebo(e, lab, seed=seed); pct = (pl < D_).mean()
    print(f'【主统计量】Δ = g1 − g0 = {D_:+.2f} bp/笔, 按天聚类 t {t_:+.3f}, p {p_:.4f}; 分年 Δ {yr}; 分年 n(g=1) {a.groupby("yr").size().to_dict()}')
    print(f'安慰剂 2000 次: 均值 {pl.mean():+.2f}, 5%..95% [{np.quantile(pl, .05):+.2f}, {np.quantile(pl, .95):+.2f}], 实际所处分位 {pct:.3f}; 入场时 g=1 的比例 {e.g.mean():.3f} 对全部检查点常态 {base:.3f}')
    print('多空: ' + ' | '.join(f'{nm}: g1 {x.ret[x.g].mean():+.2f} (n {int(x.g.sum())}) / g0 {x.ret[~x.g].mean():+.2f} (n {int((~x.g).sum())}), Δ t {cdiff(x.ret, x.g, x.date)[1]:+.2f}' for nm, x in (('多', e[e.dir == 1]), ('空', e[e.dir == -1]))))
    print('时段: ' + ' | '.join(f'{s}: g1 {x.ret[x.g].mean():+.2f} (n {int(x.g.sum())}) / g0 {x.ret[~x.g].mean():+.2f} (n {int((~x.g).sum())})' for s, x in e.groupby('sess')))
    dom = a if D_ >= 0 else b; ds = dom.groupby('date').ret.sum(); top = ds.sort_values().index[-5:]; e5 = e[~e.date.isin(top)]; d5 = cdiff(e5.ret, e5.g, e5.date)
    e9 = e[e.date != '20250409']; d9 = cdiff(e9.ret, e9.g, e9.date) if len(e9) < len(e) else (np.nan, np.nan)
    dsa = a.groupby('date').ret.sum().reindex(EVD).fillna(0); oc = B.oc.reindex(EVD).abs()
    print(f'集中度: 去掉占优组最好 5 天 ({[(x, round(ds[x])) for x in top[::-1]]}) Δ {d5[0]:+.2f} (t {d5[1]:+.2f}); 去掉 2025-04-09 Δ {d9[0]:+.2f} (t {d9[1]:+.2f}); g=1 组每日合计与 |开到收| 相关 {np.corrcoef(dsa, oc)[0, 1]:+.2f}; 每笔 ret 与 |开到收| 相关 g1 {np.corrcoef(a.ret, a.oc.abs())[0, 1]:+.2f} / g0 {np.corrcoef(b.ret, b.oc.abs())[0, 1]:+.2f}; |开到收| 均值 g1 {a.oc.abs().mean():.0f} / g0 {b.oc.abs().mean():.0f}')
    print(f'成本: 占优组扣 0.5 bp 后每笔 {dom.ret.mean() - 0.5:+.2f}; 另一组 {(b if D_ >= 0 else a).ret.mean() - 0.5:+.2f}')
    ee = e[['date', 'ret', 'sess']].copy(); ee['gf'] = e.g.astype(float).values
    r = evaluate(ee.sort_values('date').reset_index(drop=True), 'gf', ['ret'], cost=0.5); print('evaluate(二值, 最大值组 − 最小值组分支):\n' + report(r))
    if MODE == 'disc':                                                      # 事后补的必报项 (第三次运行加): 相对朴素领先量的增量
        y = e.dropna(subset=['rvp15x_l', 'rvp15xx_l', 'absr5_l', 'nv_med']).copy(); pp = partial(y, col, ['rvp15x_l', 'rvp15xx_l', 'absr5_l'], 'ret'); y['gN'] = y.rvp15xx_l > y.nv_med
        X = np.column_stack([np.ones(len(y)), y.g.astype(float), y.gN.astype(float)]); bta = np.linalg.lstsq(X, y.ret.values, rcond=None)[0]; u = y.ret.values - X @ bta; XtXi = np.linalg.inv(X.T @ X)
        sc = pd.DataFrame(X * u[:, None]).groupby(y.date.values).sum().values; Vc = XtXi @ (sc.T @ sc) @ XtXi
        print(f'朴素领先量: partial({col} → ret | rvp15x, rvp15xx, absr5 @T−5) {pp["ic"]:+.4f} (t {pp["ic_t"]:+.2f}, n {pp["n"]}); 回归 ret = a + b·g + c·g_N: b {bta[1]:+.2f} (t {bta[1] / np.sqrt(Vc[1, 1]):+.2f}), c {bta[2]:+.2f} (t {bta[2] / np.sqrt(Vc[2, 2]):+.2f}); g 与 g_N 一致率 {(y.g == y.gN).mean():.3f}')
    if extra: extra(e)
    RES[vid] = dict(delta=D_, t=t_, p=p_, n1=len(a), n0=len(b), m1=a.ret.mean(), m0=b.ret.mean(), by_year=yr, placebo_pct=pct, drop5=d5[0])
    return e

def extra_0102(e):
    x = e[e.S.notna() & e.thr.notna()].copy(); x['gS'] = x.S > x.thr; dS = cdiff(x.ret, x.gS, x.date)
    print(f'对照 同时刻 S(T) > thr (同一批入场): Δ {dS[0]:+.2f} (t {dS[1]:+.2f}); g_L 与 g_S 一致率 {(x.g == x.gS).mean():.3f}; 四格每笔均值 (n): ' + ' '.join(f'L{int(i)}S{int(j)} {x.ret[(x.g == i) & (x.gS == j)].mean():+.1f} ({int(((x.g == i) & (x.gS == j)).sum())})' for i in (1, 0) for j in (1, 0)))
    y = e[e.rvp15xx_l.notna() & e.nv_med.notna()].copy(); y['gN'] = y.rvp15xx_l > y.nv_med; dN = cdiff(y.ret, y.gN, y.date)
    print(f'对照 朴素领先量 rvp15xx(T−5) > 此前 20 天中位数: Δ {dN[0]:+.2f} (t {dN[1]:+.2f}), n1 {int(y.gN.sum())} / n0 {int((~y.gN).sum())}; 与 g_L 一致率 {(y.g == y.gN).mean():.3f}')
    def reg(xx, cols):
        X = np.column_stack([np.ones(len(xx))] + [xx[c].astype(float).values for c in cols]); bta = np.linalg.lstsq(X, xx.ret.values, rcond=None)[0]
        u = xx.ret.values - X @ bta; XtXi = np.linalg.inv(X.T @ X); sc = pd.DataFrame(X * u[:, None]).groupby(xx.date.values).sum().values; Vc = XtXi @ (sc.T @ sc) @ XtXi
        return ', '.join(f'{c} {bta[k + 1]:+.2f} (t {bta[k + 1] / np.sqrt(Vc[k + 1, k + 1]):+.2f})' for k, c in enumerate(cols))
    x['gN'] = (x.rvp15xx_l > x.nv_med)
    print('回归 ret = a + b·g_L + c·g_S(T): ' + reg(x, ['g', 'gS']) + ' || ret = a + b·g_L + c·g_N: ' + reg(x.dropna(subset=['rvp15xx_l', 'nv_med']), ['g', 'gN']))
    for nm, K in (('S(T)', ['S']), ('过去波动(T−5)', ['rvp15x_l', 'rvp15xx_l', 'absr5_l'])):
        pp = partial(x, 'L', K, 'ret'); print(f'   partial(L → ret | {nm}): {pp["ic"]:+.4f} (t {pp["ic_t"]:+.2f}, n {pp["n"]})')
    pp = partial(x, 'S', ['L'], 'ret'); print(f'   partial(S(T) → ret | L): {pp["ic"]:+.4f} (t {pp["ic_t"]:+.2f})')

# ---------------- 抽查
if SEG == 'spot':
    F = band_frame(); t = trade_frame()
    for d in ('20250409', '20241218'):
        i = DI[d]; o = obs[obs.date == d].set_index('T')
        print(f'\n===== 抽查 {d}: Lmed {o.Lmed.iloc[0]:.4f} L33 {o.L33.iloc[0]:.4f} L67 {o.L67.iloc[0]:.4f} C33 {o.C33.iloc[0]:.4f} thr(S 中位数) {o.thr.iloc[0]:.4f}')
        print('F-0100 观测点:'); print(F[F.date == d][['m', 'z', 'inband', 'B', 'exdir', 'f30', 'brk30x', 'S', 'L']].assign(T=lambda x: [f'{(570 + m) // 60}:{(570 + m) % 60:02d}' for m in x.m]).round(3).to_string(index=False))
        print('F-0032 入场:'); print(t[t.date == d][['m_in', 'm_out', 'dir', 'ep', 'ub', 'lb', 'ret', 'S', 'thr', 'L', 'Lmed', 'C', 'C33', 'VR', 'VR33', 'A', 'Amed', 'H', 'Hmed']].round(4).to_string(index=False))
        for T0 in sorted(set(570 + m_ for m_ in t[t.date == d].m_in.tolist()) | {720}):
            w = o.loc[T0 - 35:T0, COMP + ['u_' + c for c in COMP] + ['S', 'L', 'C']]; m = T0 - 570
            print(f'--- {d} T = {T0 // 60}:{T0 % 60:02d}: 价 {P[i, m]:.2f}, z {Z[i, m]:+.3f}, 之后 30 分钟 max|z| {np.abs(Z[i, m + 1:m + 31]).max():.3f}' if m <= 360 else '')
            print(w.round(4).to_string())
            h3 = [o.S[T0 - 15], o.S[T0 - 10], o.S[T0 - 5]]; print(f'    手算 L = mean(S[{T0 - 15}], S[{T0 - 10}], S[{T0 - 5}]) = mean({[round(v, 4) for v in h3]}) = {np.mean(h3):.4f} | 脚本 {o.L[T0]:.4f}; 不含 S[{T0}] = {o.S[T0]:.4f}')
            j = T0 - 570; print(f'    成交量: 起始于 T−5..T−1 的 5 根 {V[i, j - 5:j].astype(int).tolist()}, 同分钟 20 天均量 {NV[i, j - 5:j].astype(int).tolist()}; 手算 A = {np.mean(V[i, j - 5:j] / NV[i, j - 5:j]) / np.mean(V[i, j - 30:j - 5] / NV[i, j - 30:j - 5]):.4f}, VR = {V[i, j - 35:j - 5].sum() / NV[i, j - 35:j - 5].sum():.4f}')
        dts = sorted(obs.date.unique()); k = dts.index(d); prev = dts[k - 20:k]; hs = obs[obs.date.isin(prev)].L.dropna().values
        print(f'    手算 Lmed = 此前 20 天 ({prev[0]}..{prev[-1]}) {len(hs)} 个 L 的中位数 {np.median(hs):.4f}, 2/3 分位 {np.quantile(hs, 2 / 3):.4f}')
    sys.exit()

# ---------------- 出数
F = band_frame(); t = trade_frame()
if 'F-0100' in LOCKED: run_f0100(F)
if MODE == 'disc':
    rows = []
    for f in sorted(glob.glob(f'{MIN}/*.parquet')):
        d = os.path.basename(f)[:8]
        if d < '20230703' or d > '20250630' or d not in DI: continue                # 时间墙: 发现段 (按文件名, 不打开之后的)
        x = pd.read_parquet(f, columns=['m', 'cb', 'pb']).set_index('m').reindex(range(570, 960)).fillna(0.)
        for m in range(30, 331, 30):
            T = 570 + m; cb = x.cb.loc[T - 20:T - 6].sum(); pb = x.pb.loc[T - 20:T - 6].sum(); rows.append(dict(date=d, m=m, CB=cb, PB=pb, CP=(cb - pb) / (cb + pb) if cb + pb > 0 else np.nan))
    CPf = pd.DataFrame(rows); CPf.to_parquet(f'{OUT}/cp_disc.parquet'); run_f0101(F, CPf)
E = {}
if 'F-0102' in LOCKED: E['F-0102'] = split_variant('F-0102', t, ('L', 'Lmed', '>'), 0, 102, extra_0102)
if 'F-0103a' in LOCKED: E['F-0103a'] = split_variant('F-0103a', t, ('C', 'C33', '<'), 1, 1031)
if 'F-0103b' in LOCKED: E['F-0103b'] = split_variant('F-0103b', t, ('VR', 'VR33', '<'), 1, 1032)
if MODE == 'disc' and 'F-0103a' in E and 'F-0103b' in E:
    x = E['F-0103a'][['date', 'm_in', 'g']].merge(E['F-0103b'][['date', 'm_in', 'g']], on=['date', 'm_in'], suffixes=('_a', '_b')); print(f'\nF-0103 a 与 b 标签一致率 {(x.g_a == x.g_b).mean():.3f} (共同 {len(x)} 笔; 两者都压缩 {int((x.g_a & x.g_b).sum())})')
go104 = MODE == 'conf' or any(RES.get(v, {}).get('delta', -1) > 0 for v in ('F-0102', 'F-0103a', 'F-0103b'))
if MODE == 'disc': print(f'\nF-0104 立项条件 (F-0102 或 F-0103a/b 的 Δ > 0): {go104}')
if go104:
    if 'F-0104a' in LOCKED: split_variant('F-0104a', t, ('A', 'Amed', '>'), 0, 1041)
    if 'F-0104b' in LOCKED: split_variant('F-0104b', t, ('H', 'Hmed', '>'), 0, 1042)
if MODE == 'disc' and go104:                                                 # 事后加的描述项 (结果出来后): F-0102 与 F-0104a 标签的重合
    x = t[t.L.notna() & t.Lmed.notna() & t.A.notna() & t.Amed.notna()].copy(); x['gL'] = x.L > x.Lmed; x['gA'] = x.A > x.Amed
    print(f'\n[事后描述] F-0102 与 F-0104a 标签一致率 {(x.gL == x.gA).mean():.3f}; 四格每笔均值 (n): ' + ' '.join(f'L{int(i)}A{int(j)} {x.ret[(x.gL == i) & (x.gA == j)].mean():+.1f} ({int(((x.gL == i) & (x.gA == j)).sum())})' for i in (1, 0) for j in (1, 0)))
json.dump(RES, open(f'{OUT}/results_{SEG}{"" if MODE == "disc" else "_" + "_".join(LOCKED)}.json', 'w'), default=float, indent=1, ensure_ascii=False)
if MODE == 'conf':
    for v in LOCKED: open(f'{OUT}/CONF_DONE_{v}', 'w').write(pd.Timestamp.now().isoformat())
