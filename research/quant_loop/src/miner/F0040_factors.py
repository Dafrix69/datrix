"""F-0040 … F-0044: 报价面板 → 分钟特征 → 观测时点因子 → factor_eval.evaluate。定义见 factors/F-0040.md … F-0044.md。

用法:  python F0040_factors.py disc                    # 发现段 2023-07-03..2025-06-30, 全部变体
       python F0040_factors.py conf F-0040a ...        # 确认段 2025-07-01..2026-11-05, 只跑点名的已定型变体; 每个变体只许一次 (落标记文件)
       python F0040_factors.py spot 20240911 630 780 930   # 抽查: 打印分钟特征
观测时点 T = 09:45 … 15:40 每 5 分钟。报价 T 行 = T 时刻快照, S(T) = T 时刻价格, 都在 T 已知。
"""
import os, sys, glob, json, warnings, numpy as np, pandas as pd
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from factor_eval import evaluate, incremental, report, _cluster
import F0010_factors as F10

D4 = os.path.expanduser('~/Data/fopt_cache/miner/d4'); Q = os.path.join(D4, 'q')
DISC = ('20230703', '20250630'); CONF = ('20250701', '20261105')
TS = list(range(585, 941, 5)); NK = 8; M0 = 575                                     # 09:35 起算当天常态


def day_feat(f):
    """一天的分钟特征 (index m = 570..959)。"""
    p = pd.read_parquet(f); n = 390; sh = (n, 2 * NK + 1, 2)
    A = {c: np.full(sh, np.nan) for c in ('bid', 'ask', 'bsz', 'asz', 'K')}
    i, j, c = p.m.values - 570, p.k.values + NK, (p.cp.values == 1).astype(int)       # c: 0 = put, 1 = call
    for col in A: A[col][i, j, c] = p[col].values
    S = np.full(n, np.nan); S[i] = p.S.values
    bid, ask = A['bid'], A['ask']; sp = ask - bid; mid = (ask + bid) / 2; sz = A['bsz'] + A['asz']
    ok = (ask > 0) & (ask > bid) & ((bid > 0) | (ask <= 0.05))
    def agg(sel):                                                                   # sel: [(k, c), ...]
        kk = np.array([s[0] + NK for s in sel]); cc = np.array([s[1] for s in sel]); o = ok[:, kk, cc]
        cnt = o.sum(1); W = np.where(o, sp[:, kk, cc], 0).sum(1) / np.maximum(cnt, 1) * 100
        R = np.where(o, sp[:, kk, cc], 0).sum(1) / np.maximum(np.where(o, mid[:, kk, cc], 0).sum(1), 1e-9)
        z = np.where(o, np.log(np.maximum(sz[:, kk, cc], 1)), 0).sum(1) / np.maximum(cnt, 1)
        return cnt, W, R, z
    strip = [(k, 1) for k in range(0, 5)] + [(-k, 0) for k in range(0, 5)]
    cnt, W, R, z = agg(strip); bad = cnt < 8; W[bad] = R[bad] = z[bad] = np.nan
    c4, _, _, z4 = agg([(0, 1), (1, 1), (0, 0), (-1, 0)]); z4[c4 < 3] = np.nan
    cp_, Wp, _, zp = agg([(-k, 0) for k in range(1, 5)]); Wp[cp_ < 3] = zp[cp_ < 3] = np.nan
    cc_, Wc, _, zc = agg([(k, 1) for k in range(1, 5)]); Wc[cc_ < 3] = zc[cc_ < 3] = np.nan
    # 无模型方差 (±8 档): K>K0 call 中间价, K<K0 put 中间价, K0 两者均值; 无效合约按 0
    qm = np.where((ask > 0) & (ask >= bid), mid, 0.0); K = A['K']
    V = np.zeros(n)
    for k in range(-NK, NK + 1):
        Qk = qm[:, k + NK, 1] if k > 0 else qm[:, k + NK, 0] if k < 0 else (qm[:, NK, 0] + qm[:, NK, 1]) / 2
        Kk = np.where(np.isfinite(K[:, k + NK, 1]), K[:, k + NK, 1], K[:, k + NK, 0]); V += np.nan_to_num(2 * Qk / Kk ** 2)
    V[~np.isfinite(S)] = np.nan; V[V <= 0] = np.nan
    # 最近行权价跨式: T 时刻买 (两腿 ask), T+15 卖 (两腿 bid); 行权价在 T 定死
    K0 = np.where(np.isfinite(K[:, NK, 1]), K[:, NK, 1], K[:, NK, 0])
    st_real = np.full(n, np.nan); st_mid = np.full(n, np.nan); st_cost = np.full(n, np.nan)
    for m in range(n - 15):
        if not np.isfinite(K0[m]) or not np.isfinite(K0[m + 15]): continue
        j2 = NK + int(round(K0[m] - K0[m + 15]))                                    # 行权价间距 1 美元时的档位; 下面核对 K
        if j2 < 0 or j2 > 2 * NK: continue
        b0, a0 = bid[m, NK, :], ask[m, NK, :]; b1, a1 = bid[m + 15, j2, :], ask[m + 15, j2, :]
        if not (np.all(K[m + 15, j2, :] == K0[m]) and np.all(b0 > 0) and np.all(a0 > b0) and np.all(b1 > 0) and np.all(a1 > b1)): continue
        st_real[m] = 100 * (b1.sum() - a0.sum()); st_mid[m] = 100 * ((b1 + a1).sum() - (b0 + a0).sum()) / 2; st_cost[m] = 100 * ((a0 - b0).sum() + (a1 - b1).sum()) / 2
    return pd.DataFrame(dict(m=np.arange(570, 960), S=S, W=W, R=R, z=z, z4=z4, Wp=Wp, Wc=Wc, zp=zp, zc=zc, V=V, K0=K0, st_real=st_real, st_mid=st_mid, st_cost=st_cost, cnt=cnt))


def minute_panel(mode):
    files = sorted(glob.glob(os.path.join(Q, '*.parquet'))); days = [os.path.basename(f)[:8] for f in files]
    disc = [d for d in days if DISC[0] <= d <= DISC[1]]
    keep = set(disc) if mode == 'disc' else set(disc[-40:]) | {d for d in days if CONF[0] <= d <= CONF[1]}   # 发现段 / 确认段 + 预热
    return pd.concat([day_feat(f).assign(date=d) for f, d in zip(files, days) if d in keep], ignore_index=True)


def prior_min(mp, col, n=20):
    """此前 n 个交易日同一分钟的均值 (不含当天)。"""
    w = mp.pivot(index='date', columns='m', values=col).sort_index(); return w, w.rolling(n, min_periods=n).mean().shift(1)


def build(mode):
    mp = minute_panel(mode)                                                         # 已按 mode 过滤到发现段 / 确认段 + 预热
    obs = F10.add_factors(F10.obs_frame(mode))                                      # 同口径的 rv15、rvp15x、absr5、r5、F-0013b (半天已剔除)
    mp = mp[mp.date.isin(set(obs.date))].reset_index(drop=True)                     # 半天交易日 (F-0010 口径) 不进「此前 20 天同一分钟均值」: 13:00 后报价冻结
    w = {}
    for c in ('W', 'R', 'Wp', 'Wc'): x, pm = prior_min(mp, c); w['a' + c] = x / pm
    for c in ('z', 'z4', 'zp', 'zc'): x, pm = prior_min(mp, c); w['a' + c] = x - pm
    w['d'] = w['aWp'] - w['aWc']; w['dz'] = -(w['azp'] - w['azc'])
    raw = {c: mp.pivot(index='date', columns='m', values=c).sort_index() for c in ('S', 'V', 'K0', 'st_real', 'st_mid', 'st_cost', 'W', 'z')}
    cols = list(range(570, 960)); rows = []
    for day in raw['S'].index:
        g = {k: v.loc[day].reindex(cols).values for k, v in w.items()}; S = raw['S'].loc[day].reindex(cols).values
        V = raw['V'].loc[day].reindex(cols).values; lr2 = np.diff(np.log(S)) ** 2; ix = lambda m: m - 570
        for T in TS:
            r = dict(date=day, T=T); i = ix(T)
            def win(k, a, b): return np.nanmean(g[k][i - a:i - b + 1]) if np.isfinite(g[k][i - a:i - b + 1]).sum() >= (a - b + 1) // 2 + 1 else np.nan
            def base(k, end): x = g[k][ix(M0):i - end + 1]; x = x[np.isfinite(x)]; return np.median(x) if len(x) >= 6 else np.nan
            r['F-0040a'] = win('aW', 4, 0) / base('aW', 5); r['F-0040b'] = win('aR', 4, 0) / base('aR', 5)
            r['F-0041a'] = -(win('az', 4, 0) - base('az', 5)); r['F-0041b'] = -(win('az4', 4, 0) - base('az4', 5))
            r['F-0042a'] = win('d', 4, 0) - base('d', 5); r['F-0042b'] = win('dz', 4, 0) - base('dz', 5)
            b11 = base('aW', 11); r['E'] = win('aW', 10, 5) / b11; r['L'] = win('aW', 2, 0) / b11
            x = lr2[1:i]; x = x[np.isfinite(x)]; rvm = np.sqrt(x.mean()) if len(x) >= 10 else np.nan      # 09:32..T 的 1 分钟收益
            r['rvd'] = 1e4 * rvm * np.sqrt(15)
            sg = np.sqrt(V / (960 - np.arange(570, 960))); r['F-0044a'] = np.log(sg[i] / sg[i - 5]); r['G44'] = np.log(sg[i] / rvm) if rvm and rvm > 0 else np.nan
            r['r10'] = 1e4 * np.log(S[i] / S[i - 10]); r['r15'] = 1e4 * np.log(S[i] / S[i - 15]); r['off'] = (S[i] - raw['K0'].loc[day, T]) / S[i]
            for c in ('st_real', 'st_mid', 'st_cost', 'W', 'z'): r[c] = raw[c].loc[day, T]
            rows.append(r)
    d = pd.DataFrame(rows).merge(obs[['date', 'T', 'f1', 'f5', 'f15', 'r5', 'rv15', 'rvp15', 'rv15x', 'rvp15x', 'absr5', 'F-0013b', 'pm']], on=['date', 'T'], how='inner')
    d = d.sort_values(['date', 'T']).reset_index(drop=True)
    d['q'] = d.rv15 / d.rvd; d['rv15xx'] = d.q - F10.prior_mean(d, 'q'); d['qp'] = d.rvp15 / d.rvd; d['rvp15xx'] = d.qp - F10.prior_mean(d, 'qp')
    d['F-0044b'] = d.G44 - F10.prior_mean(d, 'G44')
    for c in ('st_real', 'st_mid'): d[c + '_x'] = d[c] - F10.prior_mean(d, c)
    # F-0043: 放大事件 = E > 此前 20 个交易日全部观测时点 E 的 90 分位
    days = sorted(d.date.unique()); by = {k: g.E.dropna().values for k, g in d.groupby('date')}; thr = {}
    for n_, day in enumerate(days):
        h = np.concatenate([by[x] for x in days[max(0, n_ - 20):n_]]) if n_ else np.array([])
        thr[day] = np.quantile(h, 0.9) if n_ >= 20 and len(h) >= 20 * len(TS) * 0.8 else np.nan
    d['E90'] = d.date.map(thr); ok = np.isfinite(d.E) & np.isfinite(d.L) & np.isfinite(d.E90) & np.isfinite(d.r10)
    ev = ok & (d.E > d.E90); nar = d.L <= 1 + 0.25 * (d.E - 1); rev = -np.sign(d.r10)
    d['F-0043a'] = np.where(ok, np.where(ev & nar, rev, 0.0), np.nan); d['F-0043b'] = np.where(ok, np.where(ev & ~nar, rev, 0.0), np.nan)
    d['ev43'] = np.where(ok, np.where(ev & nar, 1, np.where(ev, 2, 0)), -1); d['negr10'] = -d.r10
    return d


VOLK = ['rvp15x', 'absr5', 'F-0013b', 'rvp15xx']
SPEC = {  # 变体: (主预测对象, 增量控制变量, evaluate 的列, 成本)
    'F-0040a': ('rv15xx', VOLK), 'F-0040b': ('rv15xx', VOLK), 'F-0041a': ('rv15xx', VOLK), 'F-0041b': ('rv15xx', VOLK),
    'F-0042a': ('f5', ['r5', 'r15', 'off']), 'F-0042b': ('f5', ['r5', 'r15', 'off']),
    'F-0043a': ('f5', ['negr10']), 'F-0043b': ('f5', ['negr10']),
    'F-0044a': ('rv15xx', VOLK), 'F-0044b': ('rv15xx', VOLK),
}
VOLF = ['rv15xx', 'rv15x', 'st_real_x', 'st_mid_x', 'st_real', 'st_mid', 'st_cost']


def diff_groups(e, mask_a, mask_b, y):
    """mask_a 组均值 − mask_b 组均值, 按天聚类 t。"""
    a = e.loc[mask_a, y].dropna(); b = e.loc[mask_b, y].dropna(); ma, mb = a.mean(), b.mean()
    inf = pd.concat([(a - ma) / len(a), -(b - mb) / len(b)]); dt = pd.concat([e.loc[a.index, 'date'], e.loc[b.index, 'date']])
    se = np.sqrt((inf.groupby(dt.values).sum() ** 2).sum()); return ma, mb, ma - mb, (ma - mb) / se, len(a), len(b)


def run(d, names, mode):
    out = []
    if mode == 'conf':                                  # evaluate 丢掉前 20 天作分位预热: 交给它发现段末 20 天 + 确认段
        days = sorted(d.date.unique()); i = days.index([x for x in days if x >= CONF[0]][0]); d = d[d.date >= days[i - 20]].reset_index(drop=True)
    e = d[d.date >= CONF[0]] if mode == 'conf' else d    # 增量诊断与描述项: 确认段只用确认段的行
    for nm in names:
        y, known = SPEC[nm]; fw = VOLF if y == 'rv15xx' else ['f1', 'f5', 'f15']
        res = evaluate(d, nm, fw, cost=0.5 if y == 'f5' else 0.0, part_cols=('pm',)); print(report(res))
        inc = incremental(e, nm, known, y); row = next(r for r in res['rows'] if r['fwd'] == y)
        cr = {k: round(float(e[[nm, k]].corr(method='spearman').iloc[0, 1]), 3) for k in known}
        print(f'  主统计量({y}) ls_mean={row["ls_mean"]:.4f} t={row["ls_t"]:.2f} p={row["p"]:.2e} n_ext={row["n_ext"]}  秩相关={row["ic"]:.4f}(t {row["ic_t"]:.2f})  '
              f'增量(控制 {known}) ic={inc["ic"]:.4f} t={inc["ic_t"]:.2f}  与控制变量秩相关={cr}')
        extra = {}
        if y == 'rv15xx':
            for kn in (['rvp15x', 'absr5', 'F-0013b'], ['rvp15x', 'absr5', 'F-0013b', 'rvp15xx']):
                for yy in ('rv15xx', 'rv15x'):
                    ii = incremental(e, nm, kn, yy); extra[f'inc[{len(kn)}]->{yy}'] = (ii['ic'], ii['ic_t'])
            print('  增量明细 (控制 3 个 / 4 个已知量; 对 rv15xx / rv15x):', {k: (round(v[0], 4), round(v[1], 2)) for k, v in extra.items()})
        if nm.startswith('F-0043'):
            g = e[e.ev43 >= 0]; ret = g.f5 * -np.sign(g.r10)
            for lab, mk in (('收窄事件', g.ev43 == 1), ('未收窄事件', g.ev43 == 2), ('非事件', g.ev43 == 0)):
                m_, se, t, n = _cluster(ret[mk], g.date[mk]); print(f'  {lab}: 反转方向 f5 均值 {m_:.3f} bp (t {t:.2f}, n {n}); rv15xx 均值 {g.rv15xx[mk].mean():.4f}')
            for yy, lab in (('rv15xx', 'rv15xx'),):
                ma, mb, df_, t, na, nb = diff_groups(g, g.ev43 == 1, g.ev43 == 2, yy); print(f'  收窄 − 未收窄 {lab}: {ma:.4f} − {mb:.4f} = {df_:.4f} (t {t:.2f})'); extra['narrow_minus_wide_rv15xx'] = (df_, t)
            g2 = g.assign(ret=ret); ma, mb, df_, t, na, nb = diff_groups(g2, g2.ev43 == 1, g2.ev43 == 2, 'ret'); print(f'  收窄 − 未收窄 反转收益: {df_:.3f} bp (t {t:.2f})'); extra['narrow_minus_wide_rev'] = (df_, t)
        out.append(dict(name=nm, mode=mode, n=res['n'], days=res['days'], inc_ic=inc['ic'], inc_t=inc['ic_t'], corr=cr, extra=extra, rows=res['rows'], main=row)); print()
    return out


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'spot':
        f = os.path.join(Q, sys.argv[2] + '.parquet'); assert DISC[0] <= sys.argv[2] <= DISC[1], '抽查只在发现段'   # 发现段
        x = day_feat(f).set_index('m'); pd.set_option('display.width', 250); print(x.loc[[int(m) for m in sys.argv[3:]]].round(4).to_string()); sys.exit()
    names = sys.argv[2:] or list(SPEC)
    assert mode == 'disc' or sys.argv[2:], '确认段必须点名已定型的变体'
    if mode == 'conf':
        for nm in names:
            mk = os.path.join(D4, f'CONF_DONE_{nm}'); assert not os.path.exists(mk), f'{nm} 已在确认段跑过, 拒绝重跑'
    cache = os.path.join(D4, f'obs_{mode}.parquet')
    d = build(mode); d.to_parquet(cache)
    print(f'{mode}: {d.date.nunique()} 天, {len(d)} 个观测, {d.date.min()}..{d.date.max()}')
    if mode == 'conf':
        for nm in names: open(os.path.join(D4, f'CONF_DONE_{nm}'), 'w').write(pd.Timestamp.now().isoformat())
    out = run(d, names, mode)
    f = os.path.join(D4, f'results_{mode}.json'); old = json.load(open(f)) if os.path.exists(f) and mode == 'conf' else []
    json.dump(old + out, open(f, 'w'), ensure_ascii=False, indent=1, default=float)
