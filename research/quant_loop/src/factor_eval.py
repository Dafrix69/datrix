"""因子统一评估。发掘人、提案人共用; 只做计算, 不读数据, 时间墙由调用方负责。

    from factor_eval import evaluate, report
    res = evaluate(df, factor='ofi_5m', fwd=['f1', 'f5', 'f15'], cost=0.5)
    print(report(res))

df: 每行一个观测时点, 按时间排序。必须有 `date`(YYYYMMDD 字符串)、因子列、若干未来收益列(单位自定, 建议 bp)。
未来收益列必须只用 t 之后的数据; 因子列必须只用 t 及之前的数据 —— 这里无法替你检查。
分位阈值只取**此前 lookback 天**的因子值(不含当天), 所以当天内不变的因子(gamma 状态、事件日、开盘方向)也能评估;
取值不超过 3 种的因子按「最大值组 − 最小值组」比较, 不分位。
预测对象有日内形状(波动、点差、成交量)时, 调用方先减去同一时刻的过去 N 天均值。
"""
import numpy as np, pandas as pd


def _cluster(x, date):
    """均值、按天聚类标准误、t、n。"""
    x = np.asarray(x, float); date = np.asarray(date); ok = np.isfinite(x); x, date = x[ok], date[ok]; n = len(x)
    if n < 30: return np.nan, np.nan, np.nan, n
    m = x.mean(); s = pd.Series(x - m).groupby(date).sum(); se = np.sqrt((s ** 2).sum()) / n
    return m, se, (m / se if se > 0 else np.nan), n


def _buckets(d, factor, q, lookback):
    """+1 = 高于此前 lookback 天的 (1-1/q) 分位, -1 = 低于 1/q 分位, 0 = 中间, nan = 历史不够。"""
    if d[factor].nunique() <= 3:
        hi, lo = d[factor].max(), d[factor].min()
        return np.where(d[factor] == hi, 1., np.where(d[factor] == lo, -1., 0.))
    side = pd.Series(np.nan, index=d.index); days = sorted(d.date.unique()); by = {k: g[factor].values for k, g in d.groupby('date')}
    for i, day in enumerate(days):
        if i < lookback: continue
        hist = np.concatenate([by[x] for x in days[i - lookback:i]])
        lo, hi = np.quantile(hist, [1 / q, 1 - 1 / q]); idx = d.index[d.date == day]; v = d.loc[idx, factor]
        side.loc[idx] = np.where(v > hi, 1., np.where(v < lo, -1., 0.))
    return side.values


def evaluate(df, factor, fwd, cost=0.0, q=5, lookback=20, part_cols=()):
    """每个未来收益列: 合并样本的秩相关(按天聚类 t)、高组减低组的收益差(按天聚类 t、双侧 p)、分年、分组、扣往返成本后的差。"""
    from math import erfc, sqrt
    d = df[['date', factor, *fwd, *part_cols]].dropna(subset=[factor]).reset_index(drop=True)
    d['side'] = _buckets(d, factor, q, lookback); d = d.dropna(subset=['side']); d['yr'] = d.date.str[:4]
    out = dict(factor=factor, n=len(d), days=d.date.nunique(), rows=[])
    for f in fwd:
        g = d.dropna(subset=[f]); rx, ry = g[factor].rank(), g[f].rank()
        zx, zy = (rx - rx.mean()) / rx.std(), (ry - ry.mean()) / ry.std()
        ic, _, ic_t, _ = _cluster(zx * zy, g.date)
        ls = np.where(g.side != 0, g.side * g[f], np.nan)                 # 高组做多、低组做空, 每笔的收益
        m, se, t, n = _cluster(ls, g.date)
        row = dict(fwd=f, ic=ic, ic_t=ic_t, hi=g[g.side == 1][f].mean(), lo=g[g.side == -1][f].mean(), ls_mean=m, ls_t=t,
                   p=erfc(abs(t) / sqrt(2)) if np.isfinite(t) else np.nan, n_ext=n, ls_net=(m - cost) if np.isfinite(m) else np.nan)
        for col in ('yr', *part_cols):
            for v, x in g.groupby(col):
                lv = np.where(x.side != 0, x.side * x[f], np.nan); row[f'ls_{v}' if col == 'yr' else f'ls_{col}={v}'] = np.nanmean(lv) if np.isfinite(lv).sum() >= 30 else np.nan
        out['rows'].append(row)
    return out


def _nscore(x):
    """秩 → 正态分数。重尾的比值型因子直接做线性回归时, 残差的秩被离群值支配, 会出假象(2026-11-26 F-0040a: 原始秩相关 −0.02,
    旧 incremental 给出 −0.39)。"""
    from statistics import NormalDist
    r = pd.Series(x).rank(); n = r.notna().sum(); nd = NormalDist()
    return r.map(lambda v: nd.inv_cdf((v - 0.5) / n) if np.isfinite(v) else np.nan).values


def partial(df, factor, known, fwd):
    """稳健偏相关: 因子、控制变量、预测对象都先换成正态分数, 因子和预测对象各自对控制变量回归取残差, 残差相关按天聚类。
    返回 dict(ic, ic_t, n)。合并样本回归, 只作增量判断用。"""
    d = df[['date', factor, fwd, *known]].dropna().reset_index(drop=True)
    X = np.column_stack([np.ones(len(d))] + [_nscore(d[k].values) for k in known])
    rf, ry = _nscore(d[factor].values), _nscore(d[fwd].values)
    rf = rf - X @ np.linalg.lstsq(X, rf, rcond=None)[0]; ry = ry - X @ np.linalg.lstsq(X, ry, rcond=None)[0]
    ic, _, t, n = _cluster(rf / rf.std() * ry / ry.std(), d.date)
    return dict(ic=ic, ic_t=t, n=n)


def incremental(df, factor, known, fwd):
    """控制已成立的因子 / 同期变量 known 之后, factor 对 fwd 还剩多少。2026-11-26 起 = partial()(正态分数偏相关)。
    旧实现保留为 incremental_raw(), 只为复现 F-0010 至 F-0044 批当时的数字, 新因子不要用。"""
    return partial(df, factor, known, fwd)


def incremental_raw(df, factor, known, fwd):
    """[旧, 有缺陷] 原值线性回归取残差, 再求残差与 fwd 的秩相关。对重尾因子会出假象。"""
    d = df[['date', factor, fwd, *known]].dropna().reset_index(drop=True)
    X = np.column_stack([np.ones(len(d))] + [d[k].values for k in known]); b = np.linalg.lstsq(X, d[factor].values, rcond=None)[0]
    res = pd.Series(d[factor].values - X @ b); rx, ry = res.rank(), d[fwd].rank()
    ic, _, t, n = _cluster(((rx - rx.mean()) / rx.std()) * ((ry - ry.mean()) / ry.std()), d.date)
    return dict(ic=ic, ic_t=t, n=n)


def bh(pvals, fdr=0.10):
    """Benjamini–Hochberg。pvals 要含登记簿全部变体(合并登记的行: 最好的 p 一次 + 其余按 1)。"""
    p = np.asarray(pvals, float); o = np.argsort(p); m = len(p); passed = p[o] <= fdr * np.arange(1, m + 1) / m
    k = np.max(np.where(passed)[0]) + 1 if passed.any() else 0; res = np.zeros(m, bool); res[o[:k]] = True; return res


def report(res):
    pd.set_option('display.width', 250)
    return f"因子 {res['factor']}: {res['n']} 个观测, {res['days']} 天\n" + pd.DataFrame(res['rows']).round(3).to_string(index=False)


if __name__ == '__main__':                     # 自检: 有信号的应测出, 噪声不应, 当天不变的因子应有数
    rng = np.random.default_rng(1); n = 60000
    dates = np.repeat([f'2024{m:02d}{d:02d}' for m in range(1, 13) for d in range(1, 21)], n // 240)
    df = pd.DataFrame(dict(date=dates, x=rng.normal(size=n), z=rng.normal(size=n)))
    df['f5'] = 0.05 * df.x + rng.normal(size=n); df['noise'] = rng.normal(size=n)
    reg = pd.Series(rng.choice([-1., 1.], 240), index=sorted(set(dates))); df['regime'] = df.date.map(reg); df['g5'] = 0.05 * df.regime + rng.normal(size=n)
    a, b, c = evaluate(df, 'x', ['f5']), evaluate(df, 'noise', ['f5']), evaluate(df, 'regime', ['g5'])
    for r in (a, b, c): print(report(r))
    print(incremental(df, 'x', ['z'], 'f5'), bh([0.001, 0.04, 0.2, 0.6]))
    assert a['rows'][0]['ls_t'] > 4 and abs(b['rows'][0]['ls_t']) < 3 and c['rows'][0]['ls_t'] > 4
    # 重尾假象: h = 控制变量的重尾变换 × 噪声, 对 y 没有独立信息; 旧函数应出假象, 新函数应接近 0; 真有增量的 x 新函数仍应测出
    df['k'] = rng.normal(size=n); df['y'] = 0.5 * df.k + 0.05 * df.x + rng.normal(size=n); df['h'] = np.exp(3 * df.k + rng.normal(size=n))
    old, new_, real = incremental_raw(df, 'h', ['k'], 'y'), partial(df, 'h', ['k'], 'y'), partial(df, 'x', ['k'], 'y')
    print('重尾对照: 旧', round(old['ic'], 3), round(old['ic_t'], 1), '| 新', round(new_['ic'], 3), round(new_['ic_t'], 1), '| 真增量', round(real['ic'], 3), round(real['ic_t'], 1))
    assert abs(new_['ic_t']) < 3 and real['ic_t'] > 4 and abs(old['ic_t']) > 5
