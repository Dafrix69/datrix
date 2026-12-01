"""F-0110 批评估。  F0110_eval.py disc            发现段全部变体 + 事先列出的报告项
                   F0110_eval.py conf --locked a c ...  确认段, 只算点名的已定型变体 (每个只许一次, 写 CONF_DONE_<变体>)
闸门与定义见 factors/F-0111.md / F-0112.md / F-0115.md。"""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from factor_eval import evaluate, report, partial, _cluster, _buckets
D = os.path.expanduser('~/Data/fopt_cache/miner/d11')
VAR = {'F-0111a': ('x50', 'ya', 0.5), 'F-0111b': ('x00', 'yb', 0.5), 'F-0111c': ('x30', 'yc', 0.5), 'F-0115': ('x50', 'yon', 0.5), 'F-0112a': ('C0', 'yq', 0.0), 'F-0112b': ('C1', 'yq', 0.0)}
seg = sys.argv[1]; names = [a for a in sys.argv[2:] if a in VAR]
if seg == 'conf':
    if '--locked' not in sys.argv or not names: sys.exit('确认段需要 --locked 和变体名')
    for n in names:
        if os.path.exists(f'{D}/CONF_DONE_{n}'): sys.exit(f'{n} 的确认段已经跑过')
p = pd.read_parquet(f'{D}/panel_{seg}.parquet')
lo, hi = ('20230703', '20250630') if seg == 'disc' else ('20250701', '20261105')
ycols = [c for c in p.columns if c.startswith('y') or c in ('q', 'absclose')]
p.loc[p.warm == 1, ycols] = np.nan                                   # 预热行只留因子值 (分位阈值用), 预测对象置空
p = p[(p.date >= lo) | (p.warm == 1)]; assert p[p.warm == 0].date.between(lo, hi).all()   # 时间墙: 本段
if seg == 'disc': names = list(VAR)
pd.set_option('display.width', 250)


def tstat(x, date=None):
    x = pd.Series(x).dropna(); return x.mean(), x.mean() / (x.std() / np.sqrt(len(x))), len(x)


for n in names:
    f, y, cost = VAR[n]
    res = evaluate(p, f, [y], cost=cost); print(f'\n##### {n}: {f} -> {y}'); print(report(res))
    d = p[['date', f, y]].dropna(subset=[f]).reset_index(drop=True); d['sd'] = _buckets(d, f, 5, 20); d = d.dropna(subset=['sd', y]); ext = d[d.sd != 0].copy(); ext['pl'] = ext.sd * ext[y]
    print(f'  极端组 {len(ext)} 天 (高 {int((ext.sd == 1).sum())} / 低 {int((ext.sd == -1).sum())}); 高组 y 均值 t: {tstat(ext[ext.sd == 1][y])[1]:.2f}, 低组: {tstat(ext[ext.sd == -1][y])[1]:.2f}; 全部日子 y 无条件均值 {d[y].mean():.3f}')
    s = ext.pl.sort_values(); sign = np.sign(res['rows'][0]['ls_mean'])
    best = s.iloc[:-5] if sign > 0 else s.iloc[5:]
    print(f'  去掉(顺主统计量方向)最好 5 天后 ls_mean {best.mean():.3f}; 胜率(按主统计量方向) {(np.sign(ext.pl) == sign).mean():.3f}; 每笔标准差 {ext.pl.std():.2f}')
    if n.startswith('F-0111') or n == 'F-0115':
        d['fol'] = np.sign(d[f]) * d[y]; m, t, k = tstat(d.fol); print(f'  [报告] 不看幅度每天顺 sign({f}): 均值 {m:.3f} bp (t {t:.2f}, n {k}); 涨日 {d[d[f] > 0][y].mean():.3f} (n {(d[f] > 0).sum()}) / 跌日 {d[d[f] < 0][y].mean():.3f} (n {(d[f] < 0).sum()})')
        a = d[f].abs(); q1 = a.shift(1).rolling(60, min_periods=40).quantile(1 / 3); q2 = a.shift(1).rolling(60, min_periods=40).quantile(2 / 3)
        d['bk'] = np.where(q1.isna(), np.nan, np.where(a <= q1, 0, np.where(a <= q2, 1, 2)))
        print('  [报告] |x| 三分位(此前 60 天)的顺势收益: ' + '; '.join(f'档{int(b)} {g.fol.mean():+.3f} (t {tstat(g.fol)[1]:+.2f}, n {len(g)})' for b, g in d.dropna(subset=['bk']).groupby('bk')))
        rk = d[f].rank(); print(f'  [报告] 相对 sign 的增量: partial({f} | sign) ic_t = {partial(d.assign(sg=np.sign(d[f])), f, ["sg"], y)["ic_t"]:.2f}')
if seg == 'disc':
    print('\n##### [报告] 以 x30 的极端组 (F-0111c 的分组) 看尾盘四段 + a 的两段拆分')
    for f, ys in (('x30', ['y3055', 'y5055', 'y55L', 'yJ']), ('x50', ['ya1', 'yJ'])):
        r = evaluate(p, f, ys); print(pd.DataFrame(r['rows'])[['fwd', 'ic', 'ic_t', 'hi', 'lo', 'ls_mean', 'ls_t', 'p', 'n_ext', 'ls_2023', 'ls_2024', 'ls_2025']].round(3).to_string(index=False))
    print('\n##### F-0112 闸门 2 / 3 与报告项')
    K = ['L', 'rng', 'absx30', 'rvpre']
    for f in ('C0', 'C1'):
        print(f, 'partial(yq | L, rng, absx30, rvpre):', {k: round(v, 4) for k, v in partial(p, f, K, 'yq').items()}, '| 原始秩相关对 K:', {k: round(p[f].corr(p[k], method='spearman'), 2) for k in K})
    r = evaluate(p, 'C0', ['q', 'absclose']); print(pd.DataFrame(r['rows'])[['fwd', 'ic', 'ic_t', 'hi', 'lo', 'ls_mean', 'ls_t', 'p', 'n_ext']].round(3).to_string(index=False))
    print('C0 与 C1 秩相关', round(p.C0.corr(p.C1, method='spearman'), 3))
    try:
        o = pd.read_parquet(os.path.expanduser('~/Data/fopt_cache/miner/d4/obs_disc.parquet'), columns=['date', 'T', 'F-0041a', 'F-0044a', 'F-0040a', 'F-0013b'])
        print('d4 面板 T 的取值样例:', sorted(o['T'].unique())[-4:]); o = o[o['T'].astype(str).str.contains('15:30|930')]
        mm = p.merge(o.drop(columns='T').drop_duplicates('date'), on='date'); print('合并行数', len(mm))
        if len(mm) > 100: print('partial(C0 | K + 四个波动因子):', partial(mm, 'C0', K + ['F-0041a', 'F-0044a', 'F-0040a', 'F-0013b'], 'yq'))
    except Exception as e: print('d4 面板控制未做:', e)
else:
    for n in names: open(f'{D}/CONF_DONE_{n}', 'w').write(pd.Timestamp.now().isoformat())
