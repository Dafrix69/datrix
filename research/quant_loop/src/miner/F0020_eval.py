"""F-0020 … F-0024 评估: 事件表 → 方向内「此前 60 个事件」三分位 → factor_eval.evaluate。

用法:  python F0020_eval.py disc                 # 发现段, 全部变体
       python F0020_eval.py conf F-0020a ...     # 确认段, 只跑点名的已定型变体 (每个一次)
"""
import os, sys, json, numpy as np, pandas as pd
from math import erfc, sqrt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import evaluate, incremental, _cluster

D2 = os.path.expanduser('~/Data/fopt_cache/miner/d2')
DISC, CONF = ('20230703', '20250630'), ('20250701', '20261105')
NPREV, L, M = 60, 10, 5
FWD = ['f15', 'f1', 'f5', 'f30', 'f15_lag1']


def add_factors(e):
    A_drop = -e.dir * e.sd_drop; A_st = -e.dir * e.sd_stall
    v = (e.ad_drop + e.ad_stall) / (L + M)
    e['F-0020a'] = (A_drop / L - A_st / M) / v
    e['F-0020b'] = np.where(A_drop > 0, -(A_st / M) / (A_drop / L).where(A_drop > 0), np.nan)
    e['F-0021a'] = e.dir * e.sd_stall / e.ad_stall
    e['F-0021b'] = np.where((A_drop > 0) & (A_st < 0), 1.0, -1.0)
    e['F-0022a'] = -1e4 * np.abs(np.log(e.ext / e.kv_s))
    e['F-0023a'] = -1e4 * np.abs(np.log(e.ext / e.koi))
    # F-0024 (交互, 仅当 F-0020a 与 F-0022a 发现段同号时才评估): 两者在方向内滚动秩的均值
    return e


def roll_side(e, col, q=3):
    """方向内, 与此前 NPREV 个同方向事件比: +1 高于 (1-1/q) 分位, −1 低于 1/q 分位。另给滚动分位秩 (0..1)。"""
    side = pd.Series(np.nan, index=e.index); rk = pd.Series(np.nan, index=e.index)
    for d, g in e.groupby('dir'):
        g = g[g[col].notna()]; v = g[col].values
        for k in range(NPREV, len(g)):
            h = v[k - NPREV:k]; lo, hi = np.quantile(h, [1 / q, 1 - 1 / q])
            side.loc[g.index[k]] = 1.0 if v[k] > hi else (-1.0 if v[k] < lo else 0.0)
            rk.loc[g.index[k]] = (h < v[k]).mean()
    return side, rk


def diff_t(x, grp, date):
    """高组均值 − 低组均值, 按天聚类 t (对组别哑变量回归)。"""
    ok = np.isfinite(x) & (grp != 0); x, g, date = x[ok], (grp[ok] > 0).astype(float), date[ok]
    if g.sum() < 5 or (1 - g).sum() < 5: return np.nan, np.nan, int(g.sum()), int((1 - g).sum())
    gm = g - g.mean(); b = (gm * x).sum() / (gm ** 2).sum(); res = x - x.mean() - b * gm
    s = pd.Series(gm * res).groupby(date).sum(); se = np.sqrt((s ** 2).sum()) / (gm ** 2).sum()
    return b, b / se, int(g.sum()), int((1 - g).sum())


def run(e, col, seg, binary=False):
    lo_d, hi_d = seg
    if binary: e['side'] = e[col]; e['rk'] = e[col]
    else: e['side'], e['rk'] = roll_side(e, col)
    x = e[(e.date >= lo_d) & (e.date <= hi_d)].dropna(subset=['side']).copy()   # 出数的只有本段
    x['pm'] = np.where(x.t >= 720, 'pm', 'am'); x['dirn'] = np.where(x.dir == 1, 'long', 'short')
    res = evaluate(x.assign(sidef=x.side), 'sidef', FWD, cost=0.5, part_cols=['dirn', 'pm'])
    out = dict(col=col, n=len(x), days=x.date.nunique(), rows=res['rows'])
    r0 = res['rows'][0]
    print(f"\n=== {col}  事件 {len(x)}  天 {x.date.nunique()}  极端组 {r0['n_ext']}  (hi {(x.side==1).sum()}, lo {(x.side==-1).sum()})")
    print(pd.DataFrame(res['rows']).round(3).to_string(index=False))
    # 连续因子的秩相关: 方向内滚动分位秩 vs f15 (方向内去均值)
    y = x.f15 - x.groupby('dir').f15.transform('mean'); rx, ry = x.rk.rank(), y.rank()
    ic, _, ict, _ = _cluster(((rx - rx.mean()) / rx.std()) * ((ry - ry.mean()) / ry.std()), x.date)
    b, t, nh, nl = diff_t(x.f15.values, x.side.values, x.date.values)
    print(f"秩相关(滚动分位秩, f15) {ic:+.3f} t {ict:+.2f};  高−低 f15 {b:+.2f} bp t {t:+.2f} p {erfc(abs(t)/sqrt(2)):.3f} (n {nh}/{nl})")
    # 增量 1: 高 / 低组减同方向全部事件均值
    for d, g in x.groupby('dirn'):
        m = g.f15.mean(); bb, tt, a_, b_ = diff_t(g.f15.values, g.side.values, g.date.values)
        print(f"  {d}: 全部 {m:+.2f} (n {len(g)}) | 高组 {g[g.side==1].f15.mean():+.2f} (增量 {g[g.side==1].f15.mean()-m:+.2f}, n {(g.side==1).sum()}) | "
              f"低组 {g[g.side==-1].f15.mean():+.2f} (增量 {g[g.side==-1].f15.mean()-m:+.2f}, n {(g.side==-1).sum()}) | 高−低 {bb:+.2f} t {tt:+.2f}")
    # 增量 2: 控制 Dbp, r_stall 后残差秩相关
    inc = incremental(x.assign(fc=x.rk), 'fc', ['Dbp', 'r_stall'], 'f15')
    print(f"  控制 Dbp、r_stall 后残差秩相关 {inc['ic']:+.3f} t {inc['ic_t']:+.2f};  与 r_stall 秩相关 {x.rk.corr(x.r_stall, method='spearman'):+.2f}, 与 Dbp {x.rk.corr(x.Dbp, method='spearman'):+.2f}")
    out.update(ic=ic, ic_t=ict, hl=b, hl_t=t, nh=nh, nl=nl, inc=inc)
    return out


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'disc':
        e = pd.read_parquet(os.path.join(D2, 'events_disc.parquet'))
        e = e[(e.date >= DISC[0]) & (e.date <= DISC[1])]                       # 发现段
        cols = sys.argv[2:] or ['F-0020a', 'F-0020b', 'F-0021a', 'F-0021b', 'F-0022a', 'F-0023a']; seg = DISC
    else:
        a = pd.read_parquet(os.path.join(D2, 'events_disc.parquet')); b = pd.read_parquet(os.path.join(D2, 'events_conf.parquet'))
        e = pd.concat([a, b]); e = e[(e.date >= DISC[0]) & (e.date <= CONF[1])]   # 发现段只作滚动分位的种子; 出数只有确认段
        cols = sys.argv[2:]; seg = CONF; assert cols, '确认段必须点名已定型的变体'
    e = add_factors(e.sort_values(['date', 't']).reset_index(drop=True))
    if 'F-0024a' in cols:
        _, r1 = roll_side(e, 'F-0020a'); _, r2 = roll_side(e, 'F-0022a'); e['F-0024a'] = (r1 + r2) / 2
    print(f"{mode}: 事件 {len(e)}; 无条件 f15 (反弹方向): " + ', '.join(
        f"{'急跌后' if d==1 else '急涨后'} {g.f15.mean():+.2f} bp (n {len(g)}, t {_cluster(g.f15.values, g.date.values)[2]:+.2f})"
        for d, g in e[(e.date >= seg[0]) & (e.date <= seg[1])].groupby('dir')))
    allr = [run(e, c, seg, binary=c.endswith('21b')) for c in cols]
    json.dump(allr, open(os.path.join(D2, f'results_{mode}_{"_".join(cols)[:60]}.json'), 'w'), default=float, indent=1)
