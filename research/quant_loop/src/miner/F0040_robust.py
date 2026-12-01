"""F-0040 … F-0044 发现段的补充诊断 (定型之前; 只读发现段): incremental() 对重尾因子做合并线性回归, 残差的秩被离群值支配
(F-0040a 的残差对 rv15x 的 IC 出现 −0.39 这种假象)。这里把因子、控制变量、预测对象都先换成正态分数再求偏相关, 并加更细的过去波动控制。
用法: python F0040_robust.py disc            # 只许 disc; 确认段的同一诊断由 F0040_factors.py conf 之后的 F0040_robust.py conf <变体> 出
"""
import os, sys, glob, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
from scipy.stats import norm
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import _cluster
D4 = os.path.expanduser('~/Data/fopt_cache/miner/d4'); DISC = ('20230703', '20250630'); CONF = ('20250701', '20261105')
if os.environ.get('F0040_DRY'): CONF = ('20250102', '20250630'); sys.argv[1] = 'disc_as_conf'   # 干跑: 用发现段末段冒充确认段, 只验证代码路径


def gz(x): r = x.rank(); return pd.Series(norm.ppf((r - 0.5) / r.notna().sum()), index=x.index)


def partial(d, f, known, y):
    g = d[['date', f, y, *known]].dropna(); X = np.column_stack([np.ones(len(g))] + [gz(g[k]).values for k in known])
    rf = gz(g[f]).values; ry = gz(g[y]).values; rf = rf - X @ np.linalg.lstsq(X, rf, rcond=None)[0]; ry = ry - X @ np.linalg.lstsq(X, ry, rcond=None)[0]
    m, se, t, n = _cluster(rf / rf.std() * ry / ry.std(), g.date.values); return m, t, n


def load(mode):
    dry = mode == 'disc_as_conf'; mode = 'conf' if dry else mode
    d = pd.read_parquet(os.path.join(D4, 'obs_disc.parquet' if dry else f'obs_{mode}.parquet'))
    lo, hi = DISC if mode == 'disc' else CONF
    rows = []
    for day in sorted(d.date.unique()):                                             # 过去 5 / 30 分钟波动、|r1|: 从报价面板的 S 列算
        s = pd.read_parquet(os.path.join(D4, 'q', day + '.parquet'), columns=['m', 'S']).drop_duplicates('m').set_index('m').S.reindex(range(570, 960)).values
        lr2 = np.diff(np.log(s)) ** 2
        for T in range(585, 941, 5):
            i = T - 570; rows.append((day, T, 1e4 * np.sqrt(np.nansum(lr2[i - 5:i])), 1e4 * np.sqrt(np.nansum(lr2[max(i - 30, 1):i])), 1e4 * abs(np.log(s[i] / s[i - 1]))))
    d = d.merge(pd.DataFrame(rows, columns=['date', 'T', 'rvp5', 'rvp30', 'absr1']), on=['date', 'T'], how='left')
    if mode == 'conf':                                                              # 分桶预热: 保留确认段之前的最后 20 天, 与 evaluate 一致; 出数前再按确认段过滤
        days = sorted(d.date.unique()); i = days.index([x for x in days if x >= lo][0]); return d[(d.date >= days[i - 20]) & (d.date <= hi)].reset_index(drop=True)
    return d[(d.date >= lo) & (d.date <= hi)].reset_index(drop=True)                # 发现段过滤


if __name__ == '__main__':
    mode = sys.argv[1]; dry = mode == 'disc_as_conf'; names = sys.argv[2:] or ['F-0040a', 'F-0040b', 'F-0041a', 'F-0041b', 'F-0044a', 'F-0044b']
    assert mode == 'disc' or dry or (sys.argv[2:] and all(os.path.exists(os.path.join(D4, f'CONF_DONE_{n}')) for n in names)), '确认段只对已跑过确认段的定型变体出同一诊断'
    dall = load(mode); mode = 'conf' if dry else mode; LO = (DISC if mode == 'disc' else CONF)[0]
    d = dall[dall.date >= LO].reset_index(drop=True); print(mode, d.date.nunique(), '天', d.date.min(), d.date.max())   # 偏相关: 只用本段的行
    K3 = ['rvp15x', 'absr5', 'F-0013b']; K4 = K3 + ['rvp15xx']; K8 = K4 + ['rvp5', 'rvp30', 'absr1', 'rvd', 'T']
    for nm in names:
        print(nm, ' '.join(f'| {lab}->{y}: {partial(d, nm, kn, y)[0]:+.4f} (t {partial(d, nm, kn, y)[1]:.2f})' for lab, kn in (('K3', K3), ('K4', K4), ('K8', K8)) for y in ('rv15xx', 'rv15x')))
    print('因子之间的秩相关'); print(d[names + ['F-0013b', 'rvp15x', 'rvp15xx', 'rvp5']].corr(method='spearman').round(2).to_string())
    # 跨式: 因子在此前 20 天分位的高 / 低组 (与 evaluate 同法) 的原始损益差
    from factor_eval import _buckets
    for nm in names:
        g = dall.dropna(subset=[nm]).reset_index(drop=True); g['side'] = _buckets(g, nm, 5, 20); g = g.dropna(subset=['side']); g = g[g.date >= LO]
        out = []
        for y in ('rv15', 'st_real', 'st_mid', 'st_cost'):
            a, b = g[g.side == 1], g[g.side == -1]; xa, xb = a[y].dropna(), b[y].dropna()
            inf = pd.concat([(xa - xa.mean()) / len(xa), -(xb - xb.mean()) / len(xb)]); dt = pd.concat([a.loc[xa.index, 'date'], b.loc[xb.index, 'date']])
            se = np.sqrt((inf.groupby(dt.values).sum() ** 2).sum()); out.append(f'{y}: 高 {xa.mean():.2f} 低 {xb.mean():.2f} 差 {xa.mean() - xb.mean():+.2f} (t {(xa.mean() - xb.mean()) / se:.2f})')
        print(nm, ' | '.join(out))
