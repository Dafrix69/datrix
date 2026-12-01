"""F-0073: 小单彩票流 (size<=5, |delta|<0.2, 主动买入, call − put 权利金, 15 分钟窗) → 之后 15 分钟 QQQ 收益。定义见 factors/F-0073.md。
用法: python F0073_eval.py disc       # 只有发现段 2023-07-03..2025-06-30 (本因子发现段不过闸则没有确认段模式)"""
import os, sys, glob, json, numpy as np, pandas as pd
from scipy.stats import norm
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import evaluate, report, _cluster
D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); MIN = os.path.expanduser('~/Data/fopt_cache/miner/min')
TS = list(range(585, 941, 5)); pd.set_option('display.width', 250)


def obs():
    rows = []
    for f in sorted(glob.glob(f'{D7}/tick/*_min.parquet')):
        ds = os.path.basename(f)[:8]
        if not ('20230703' <= ds <= '20250630'): continue                                   # 发现段
        g = pd.read_parquet(f).set_index('m'); p = pd.read_parquet(f'{MIN}/{ds}.parquet').set_index('m')
        if p.last_trade_m.iloc[0] < 810: continue                                           # 半天
        S = np.append(p.S.values, p.S960.iloc[0]); c = {k: np.concatenate([[0.0], np.cumsum(g[k].values)]) for k in ('lcb', 'lpb', 'acb', 'apb', 'ln')}
        for T in TS:
            i = T - 570; w = lambda k: c[k][i] - c[k][i - 15]
            rows.append(dict(date=ds, T=T, la=w('lcb') - w('lpb'), lt=w('lcb') + w('lpb'), aa=w('acb') - w('apb'), at=w('acb') + w('apb'), ln=w('ln'),
                             f15=1e4 * np.log(S[i + 15] / S[i]), f5=1e4 * np.log(S[i + 5] / S[i]), r15=1e4 * np.log(S[i] / S[i - 15])))
    return pd.DataFrame(rows)


def prior_mean(d, col, n=20):
    w = d.pivot(index='date', columns='T', values=col).sort_index(); m = w.rolling(n, min_periods=n).mean().shift(1)
    return m.stack(future_stack=True).rename('x').reset_index().merge(d[['date', 'T']], on=['date', 'T'], how='right')['x'].values


def ns(x): return norm.ppf(x.rank() / (len(x) + 1))


def partial(d, fac, ctrl, y):
    """因子与控制变量都先转正态分数; 残差与 y 的秩相关, 按天聚类。"""
    g = d[['date', fac, y, *ctrl]].dropna().reset_index(drop=True); X = np.column_stack([np.ones(len(g))] + [ns(g[c]) for c in ctrl]); z = ns(g[fac])
    res = pd.Series(z - X @ np.linalg.lstsq(X, z, rcond=None)[0]); rx, ry = res.rank(), g[y].rank()
    m, se, t, n = _cluster(((rx - rx.mean()) / rx.std()) * ((ry - ry.mean()) / ry.std()), g.date); return dict(ic=round(m, 4), t=round(t, 2), n=n)


if __name__ == '__main__':
    assert sys.argv[1] == 'disc'
    d = obs().sort_values(['date', 'T']).reset_index(drop=True)
    d['F-0073a'] = d.la / prior_mean(d, 'lt'); d['F-0073b'] = d.aa / prior_mean(d, "at"); d['pm'] = (d['T'] >= 720).astype(int)
    print(f'{d.date.nunique()} 天 {d.date.min()}..{d.date.max()}; 窗内彩票买入笔数 中位 {d.ln.median():.0f}; 彩票权利金 ÷ 低 delta 全部买入权利金 = {d["lt"].sum() / d["at"].sum():.3f}')
    g = d.dropna(subset=['F-0073a', 'F-0073b'])
    print('秩相关: a~b %.3f, a~r15 %.3f, b~r15 %.3f' % (g['F-0073a'].corr(g['F-0073b'], 'spearman'), g['F-0073a'].corr(g.r15, 'spearman'), g['F-0073b'].corr(g.r15, 'spearman')))
    res = {}
    for nm in ('F-0073a', 'F-0073b'):
        r = evaluate(d, nm, ['f15', 'f5'], cost=0.5, part_cols=['pm']); print('\n#####', nm); print(report(r)); res[nm] = r
        print('  控制 r15 后 (正态分数) 残差秩相关:', partial(d, nm, ['r15'], 'f15'))
    print('\n  a 控制 b 与 r15 后:', partial(d, 'F-0073a', ['F-0073b', 'r15'], 'f15'), ' r15 自身对 f15:', partial(d, 'r15', [], 'f15'))
    json.dump(res, open(f'{D7}/results_F0073_disc.json', 'w'), default=float, ensure_ascii=False, indent=1); d.to_parquet(f'{D7}/f73_obs_disc.parquet')
