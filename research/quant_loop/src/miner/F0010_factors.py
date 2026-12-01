"""F-0010 … F-0015: 从分钟面板算观测时点因子并用 factor_eval.evaluate 出数。

用法:  python F0010_factors.py disc                 # 发现段, 全部变体
       python F0010_factors.py conf F-0010a ...     # 确认段, 只跑点名的已定型变体, 每个只许一次
观测时点 T = 09:45 … 15:40 每 5 分钟; T 时刻因子只用分钟桶 m <= T-1 (成交时刻 < T)。定义见 factors/F-0010.md … F-0015.md。
"""
import os, sys, glob, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import evaluate, incremental, report, _cluster

MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
DISC = ('20230703', '20250630'); CONF = ('20250701', '20261105')
TS = list(range(585, 941, 5))                       # 09:45 … 15:40
SUMS = ['sd_all', 'ad_all', 'sp_all', 'pv_all', 'sd_l90', 'sd_l99', 'sd_near', 'ad_near', 'sd_far', 'ad_far', 'sd_sw', 'cb', 'cs', 'pb', 'ps', 'n', 'n_l90', 'n_l99']


def obs_frame(mode):
    files = sorted(glob.glob(os.path.join(MIN, '*.parquet'))); days = [os.path.basename(f)[:8] for f in files]
    disc = [d for d in days if DISC[0] <= d <= DISC[1]]
    if mode == 'disc': keep = set(disc)                                             # 发现段 2023-07-03..2025-06-30
    else: keep = set(disc[-40:]) | {d for d in days if CONF[0] <= d <= CONF[1]}     # 确认段 2025-07-01..2026-11-05 + 发现段末 40 天预热
    rows = []; nhalf = 0
    for f, day in zip(files, days):
        if day not in keep: continue
        p = pd.read_parquet(f).set_index('m')
        if p.last_trade_m.iloc[0] < 810: nhalf += 1; continue                       # 半天: 13:30 之后无单腿成交
        S = np.append(p.S.values, p.S960.iloc[0]); lr = np.diff(np.log(S)); idx = lambda m: m - 570
        c = {k: np.concatenate([[0.0], np.cumsum(p[k].values)]) for k in SUMS}      # c[k][j] = 分钟 570..570+j-1 之和
        win = lambda k, T, a, b: c[k][idx(T) - b] - c[k][idx(T) - a]                # 分钟桶 [T-a, T-b) 之和
        for T in TS:
            r = dict(date=day, T=T, S=S[idx(T)])
            for k in SUMS: r[k + '5'] = win(k, T, 5, 0)
            r['sd1'] = win('sd_all', T, 1, 0); r['ad1'] = win('ad_all', T, 1, 0)
            r['early'] = win('sd_all', T, 15, 3); r['late'] = win('sd_all', T, 3, 0); r['ad12'] = win('ad_all', T, 15, 3)
            for h in (1, 5, 15): r[f'f{h}'] = 1e4 * np.log(S[idx(T) + h] / S[idx(T)])
            r['r5'] = 1e4 * np.log(S[idx(T)] / S[idx(T) - 5])
            r['rv15'] = 1e4 * np.sqrt(np.sum(lr[idx(T):idx(T) + 15] ** 2)); r['rvp15'] = 1e4 * np.sqrt(np.sum(lr[idx(T) - 15:idx(T)] ** 2))
            rows.append(r)
    d = pd.DataFrame(rows); print(f'{mode}: {d.date.nunique()} 天, 剔除半天 {nhalf}, {d.date.min()}..{d.date.max()}')
    return d


def prior_mean(d, col, n=20):
    """此前 n 个交易日同一时刻的均值 (不含当天)。"""
    w = d.pivot(index='date', columns='T', values=col).sort_index()
    m = w.rolling(n, min_periods=n).mean().shift(1)
    return m.stack(future_stack=True).rename('x').reset_index().merge(d[['date', 'T']], on=['date', 'T'], how='right')['x'].values


def add_factors(d):
    d = d.sort_values(['date', 'T']).reset_index(drop=True)
    nA5 = prior_mean(d, 'ad_all5'); nP5 = prior_mean(d, 'pv_all5'); nA1 = prior_mean(d, 'ad1'); nA12 = prior_mean(d, 'ad12')
    nN = prior_mean(d, 'ad_near5'); nF = prior_mean(d, 'ad_far5')
    d['F-0010a'] = d.sd_all5 / nA5; d['F-0010b'] = d.sp_all5 / nP5; d['F-0010c'] = d.sd1 / nA1
    d['F-0011a'] = d.sd_l905 / nA5; d['F-0011b'] = d.sd_l995 / nA5
    d['F-0015a'] = d.sd_sw5 / nA5
    d['Fn'] = d.sd_near5 / nN; d['Ff'] = d.sd_far5 / nF; d['F-0014a'] = d.Fn - d.Ff; d['F-0014b'] = d.Ff
    d['F-0013a'] = np.minimum(d.cb5 - d.cs5, d.pb5 - d.ps5) / nP5; d['F-0013b'] = np.minimum(d.cb5, d.pb5) / nP5
    d['rv15x'] = d.rv15 - prior_mean(d, 'rv15'); d['rvp15x'] = d.rvp15 - prior_mean(d, 'rvp15'); d['absr5'] = d.r5.abs()
    # F-0012: 强度 z 对此前 20 个交易日全部观测时点的 80 分位
    d['z12'] = d.early.abs() / nA12; days = sorted(d.date.unique()); by = {k: g.z12.dropna().values for k, g in d.groupby('date')}
    thr = {}
    for i, day in enumerate(days):
        h = [by[x] for x in days[max(0, i - 20):i]]; h = np.concatenate(h) if h else np.array([])
        thr[day] = np.quantile(h, 0.8) if i >= 20 and len(h) >= 20 * len(TS) * 0.9 else np.nan
    d['z80'] = d.date.map(thr); ok = np.isfinite(d.z12) & np.isfinite(d.z80); strong = ok & (d.z12 > d.z80); sg = np.sign(d.early)
    fadeA = sg * d.late / 3 <= 0.25 * d.early.abs() / 12; fadeB = sg * d.late <= 0
    d['F-0012a'] = np.where(ok, np.where(strong & fadeA, -sg, 0.0), np.nan); d['F-0012b'] = np.where(ok, np.where(strong & fadeB, -sg, 0.0), np.nan)
    d['F-0012a_ctl'] = np.where(ok, np.where(strong & ~fadeA, -sg, 0.0), np.nan); d['F-0012b_ctl'] = np.where(ok, np.where(strong & ~fadeB, -sg, 0.0), np.nan)
    d['pm'] = (d['T'] >= 720).astype(int)
    return d


SPEC = {  # 变体: (主持有期列, 增量的控制变量)
    'F-0010a': ('f5', ['r5']), 'F-0010b': ('f5', ['r5']), 'F-0010c': ('f1', ['r5']),
    'F-0011a': ('f5', ['r5']), 'F-0011b': ('f5', ['r5']),
    'F-0012a': ('f5', ['r5']), 'F-0012b': ('f5', ['r5']),
    'F-0013a': ('rv15x', ['rvp15x', 'absr5']), 'F-0013b': ('rv15x', ['rvp15x', 'absr5']),
    'F-0014a': ('f5', ['r5']), 'F-0014b': ('f5', ['r5']),
    'F-0015a': ('f5', ['r5']),
}


def diff_means(d, fa, fb, y):
    """(fa 的极端组每笔收益均值) − (fb 的), 按天聚类 t。"""
    a = d[d[fa].fillna(0) != 0]; b = d[d[fb].fillna(0) != 0]; xa = (a[fa] * a[y]).dropna(); xb = (b[fb] * b[y]).dropna()
    ma, mb = xa.mean(), xb.mean(); inf = pd.concat([(xa - ma) / len(xa), -(xb - mb) / len(xb)]); dt = pd.concat([d.loc[xa.index, 'date'], d.loc[xb.index, 'date']])
    se = np.sqrt((inf.groupby(dt.values).sum() ** 2).sum()); return ma, mb, ma - mb, (ma - mb) / se


def run(d, names, mode):
    out = []
    if mode == 'conf':                                  # evaluate 丢掉前 20 天作分位预热: 交给它发现段末 20 天 + 确认段
        days = sorted(d.date.unique()); first = [x for x in days if x >= CONF[0]][0]; i = days.index(first)
        d = d[d.date >= days[i - 20]].reset_index(drop=True)
    for nm in names:
        y, known = SPEC[nm]; fw = ['rv15x'] if y == 'rv15x' else ['f1', 'f5', 'f15']
        res = evaluate(d, nm, fw, cost=0.5, part_cols=('pm',)); print(report(res))
        e = d[d.date.isin(sorted(d.date.unique())[20:])] if mode == 'conf' else d
        if mode == 'conf': e = e[e.date >= CONF[0]]     # 确认段: 增量诊断也只用确认段的行
        inc = incremental(e, nm, known, y); zero = float((e[nm].dropna() == 0).mean())
        cr = {k: float(e[[nm, k]].corr(method='spearman').iloc[0, 1]) for k in known + (['F-0010a'] if nm != 'F-0010a' else [])}
        row = next(r for r in res['rows'] if r['fwd'] == y)
        print(f'  主统计量({y}) ls_mean={row["ls_mean"]:.3f} t={row["ls_t"]:.2f} p={row["p"]:.4f} n_ext={row["n_ext"]}  秩相关={row["ic"]:.4f}(t {row["ic_t"]:.2f})  '
              f'增量(控制 {known}) ic={inc["ic"]:.4f} t={inc["ic_t"]:.2f}  零值占比={zero:.3f}  相关={ {k: round(v, 3) for k, v in cr.items()} }')
        if nm.startswith('F-0012'):
            ma, mb, df_, t = diff_means(e[e.date.isin(set(res_days(e)))], nm, nm + '_ctl', y); print(f'  衰竭组 {ma:.3f}  未衰竭对照 {mb:.3f}  差 {df_:.3f} (t {t:.2f})')
            row = dict(row, fade=ma, ctl=mb, fade_minus_ctl=df_, fade_minus_ctl_t=t)
        out.append(dict(name=nm, mode=mode, n=res['n'], days=res['days'], inc_ic=inc['ic'], inc_t=inc['ic_t'], zero=zero, corr=cr, rows=res['rows'], main=row))
        print()
    return out


def res_days(e):
    return sorted(e.date.unique())[20:] if e.date.min() < CONF[0] else sorted(e.date.unique())


if __name__ == '__main__':
    mode = sys.argv[1]; names = sys.argv[2:] or list(SPEC)
    assert mode == 'disc' or sys.argv[2:], '确认段必须点名已定型的变体'
    d = add_factors(obs_frame(mode))
    out = run(d, names, mode)
    f = os.path.expanduser(f'~/Data/fopt_cache/miner/F0010_results_{mode}.json')
    old = json.load(open(f)) if os.path.exists(f) and mode == 'conf' else []
    json.dump(old + out, open(f, 'w'), ensure_ascii=False, indent=1, default=float)
