"""F-0091 (穿越并站住) / F-0092 (被拒、守住) / F-0093 (盘前位置)。定义见 factors/F-0091.md, F-0092.md, F-0093.md。
    python F0091_events.py disc --counts     # 只出事件数与幅度匹配, 不算收益
    python F0091_events.py disc              # 发现段出数
"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from F0090_core import *

seg = sys.argv[1]
if seg != 'disc': raise SystemExit('确认段脚本另写, 只对过闸的变体')
COUNTS = '--counts' in sys.argv
P = Panel(seg); q = P.qqq; pd.set_option('display.width', 250); np.seterr(all='ignore')
GRIDS = {'a': (5, [0.0], [1.27, 2.63, 3.81]), 'b': (10, [0.0], [2.27, 3.63, 6.31, 7.73])}


def cross_events(x, step, off):
    ev = []
    for c in range(5, 388):
        for d in (1, -1):
            if d == 1 and x[c] > x[c - 1]:
                L = np.floor((x[c] - off) / step) * step + off
                if x[c - 1] < L <= x[c] and (x[c - 5:c] < L).all() and (x[c + 1:c + 4] >= L).all(): ev.append((c + 3, 1, L))
            if d == -1 and x[c] < x[c - 1]:
                L = np.ceil((x[c] - off) / step) * step + off
                if x[c - 1] > L >= x[c] and (x[c - 5:c] > L).all() and (x[c + 1:c + 4] <= L).all(): ev.append((c + 3, -1, L))
    return ev


def reject_events(x, step, off):
    ev = []; lr = np.diff(np.log(x))
    for a in range(30, 380):
        sig = lr[:a].std(); d = 1.0 * sig * np.sqrt(5) * x[a]
        Lu = np.ceil((x[a] - off) / step) * step + off          # 上方最近的关口(严格在上: x[a] < Lu)
        if Lu == x[a]: Lu += step
        if Lu * (1 - 0.001) <= x[a] < Lu and x[a - 1] < Lu * (1 - 0.001) and (x[a - 10:a] < Lu).all():
            for j in range(a + 1, min(a + 11, 391)):
                if x[j] >= Lu: break
                if x[j] <= x[a:j + 1].max() - d: ev.append((j, -1, Lu)); break
        Ld = np.floor((x[a] - off) / step) * step + off
        if Ld == x[a]: Ld -= step
        if Ld < x[a] <= Ld * (1 + 0.001) and x[a - 1] > Ld * (1 + 0.001) and (x[a - 10:a] > Ld).all():
            for j in range(a + 1, min(a + 11, 391)):
                if x[j] <= Ld: break
                if x[j] >= x[a:j + 1].min() + d: ev.append((j, 1, Ld)); break
    return ev


def build(kind, var):
    step, real, plac = GRIDS[var]; rows = []
    for g, off in [(1, o) for o in real] + [(0, o) for o in plac]:
        for i, day in enumerate(P.days):
            ev = sorted((cross_events if kind == 'cross' else reject_events)(q[i], step, off)); last = -99
            for m, d, L in ev:
                if m - last < 15: continue                       # 同一网格内去重
                last = m
                if 8 <= m <= 358: rows.append(dict(date=day, di=i, m=m, dir=d, L=L, real=g, off=off))
    return pd.DataFrame(rows)


bet = np.nanmean(P.betas(), 1)                                    # 篮子 beta = 各股 beta 的均值(同一 x 的过原点回归可加)
F = {(e, h): P.stock_fwd(e, h) for e in (0, 1) for h in (5, 15, 30)}
B = {k: P.basket(v) for k, v in F.items()}; C15 = P.basket_cost(F[(1, 15)])
cm = pd.Series(np.nanmean(P.cost, 0), index=SYMS); narrow = [SYMS.index(s) for s in cm.sort_values().index[:4]]; named = [SYMS.index(s) for s in ['IREN', 'RKLB', 'CLSK']]
dly = pd.read_parquet(f'{OUT}/daily_{seg}.parquet')


def attach(E):
    i, m, d = E.di.values, E.m.values, E.dir.values
    E['pre8'] = 1e4 * d * np.log(q[i, m] / q[i, m - 8]); E['hour'] = (m + 30) // 60; E['half'] = np.where(E.date <= SPLIT[seg], 'H1', 'H2')
    if COUNTS: return E
    for h in (5, 15, 30):
        E[f'y{h}'] = d * B[(0, h)][i, m]; E[f'g{h}'] = d * B[(1, h)][i, m]; E[f'q{h}'] = 1e4 * d * (q[i, np.minimum(m + h, 390)] / q[i, m] - 1)
    E['x15'] = E.y15 - bet[i] * E.q15; E['cost'] = C15[i, m]; E['beta'] = bet[i]
    E['g15_narrow'] = d * np.nanmean(F[(1, 15)][i, m][:, narrow], 1); E['c_narrow'] = P.cost[i][:, narrow].mean(1)
    E['g15_named'] = d * np.nanmean(F[(1, 15)][i, m][:, named], 1); E['c_named'] = P.cost[i][:, named].mean(1)
    return E


def reg_ctrl(E, y):
    """y ~ real + pre8 + 时段哑变量, 按天聚类; 返回 real 的系数与 t。"""
    d = E.dropna(subset=[y]); X = np.column_stack([np.ones(len(d)), d.real.values, d.pre8.values] + [(d.hour == h).values.astype(float) for h in sorted(d.hour.unique())[1:]])
    b = np.linalg.lstsq(X, d[y].values, rcond=None)[0]; u = d[y].values - X @ b; XtX = np.linalg.inv(X.T @ X)
    G = pd.DataFrame(X * u[:, None]).groupby(d.date.values).sum().values; V = XtX @ (G.T @ G) @ XtX
    return round(b[1], 2), round(b[1] / np.sqrt(V[1, 1]), 2)


def fmt(r): return {k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()}


ALL = {}
for kind, fid in [('cross', 'F-0091'), ('reject', 'F-0092')]:
    for var in ('a', 'b'):
        E = attach(build(kind, var)); ALL[(fid, var)] = E; R, Pl = E[E.real == 1], E[E.real == 0]
        print(f'\n===== {fid}{var}: 真关口 {len(R)} 事件 / {R.date.nunique()} 天; 安慰剂 {len(Pl)} 事件({Pl.off.nunique()} 个网格) =====')
        print('  方向 上/下: 真', (R.dir == 1).sum(), (R.dir == -1).sum(), ' 安慰剂', (Pl.dir == 1).sum(), (Pl.dir == -1).sum())
        print('  事件前 8 分钟 QQQ 顺势幅度 bp: 真 均值 %.1f 中位 %.1f | 安慰剂 %.1f %.1f' % (R.pre8.mean(), R.pre8.median(), Pl.pre8.mean(), Pl.pre8.median()))
        print('  时段分布(小时: 占比) 真', R.hour.value_counts(normalize=True).sort_index().round(2).to_dict(), '\n                     安慰剂', Pl.hour.value_counts(normalize=True).sort_index().round(2).to_dict())
        print('  H1/H2 事件数: 真', (R.half == 'H1').sum(), (R.half == 'H2').sum())
        if COUNTS: continue
        print('  主 D15:', fmt(diff_cl(E.y15, E.real, E.date)))
        for hh in ('H1', 'H2'): print(f'    {hh}:', fmt(diff_cl(E[E.half == hh].y15, E[E.half == hh].real, E[E.half == hh].date)))
        print('  真关口原始 y15:', fmt(cl(R.y15, R.date)), ' evaluate(dir→f15):')
        Rr = R.assign(f15=R.dir * R.y15, f5=R.dir * R.y5, f30=R.dir * R.y30).sort_values(['date', 'm'])
        if R.dir.nunique() == 2 and len(R) >= 60: print(fe.report(fe.evaluate(Rr, 'dir', ['f15', 'f5', 'f30'], cost=float(R.cost.mean()))))
        for col in ('y5', 'y30', 'g15', 'q15', 'x15'): print(f'  D({col}):', fmt(diff_cl(E[col], E.real, E.date)))
        print('  回归控制(pre8、时段) real 系数,t: y15', reg_ctrl(E, 'y15'), ' x15', reg_ctrl(E, 'x15'))
        for dd, nm in ((1, '多'), (-1, '空')): print(f'  {nm}: D15', fmt(diff_cl(E[E.dir == dd].y15, E[E.dir == dd].real, E[E.dir == dd].date)))
        print('  真关口 g15 %.2f, 篮子成本 %.1f, 净 %.2f | 窄 4 只 g15 %.2f 成本 %.1f 净 %.2f | IREN/RKLB/CLSK g15 %.2f 成本 %.1f 净 %.2f' % (
            R.g15.mean(), R.cost.mean(), (R.g15 - R.cost).mean(), R.g15_narrow.mean(), R.c_narrow.mean(), (R.g15_narrow - R.c_narrow).mean(), R.g15_named.mean(), R.c_named.mean(), (R.g15_named - R.c_named).mean()))
        print('  胜率(y15>0): 真 %.3f 安慰剂 %.3f; y15 标准差 真 %.1f' % ((R.y15 > 0).mean(), (Pl.y15 > 0).mean(), R.y15.std()))
        E.to_parquet(f'{OUT}/events_{fid}{var}_{seg}.parquet')

if not COUNTS:
    da, db = diff_cl(ALL[('F-0091', 'a')].y15, ALL[('F-0091', 'a')].real, ALL[('F-0091', 'a')].date)['diff'], diff_cl(ALL[('F-0092', 'a')].y15, ALL[('F-0092', 'a')].real, ALL[('F-0092', 'a')].date)['diff']
    use = [k for k, v in ((('F-0091', 'a'), da), (('F-0092', 'a'), db)) if v > 0]
    print('\n===== F-0093 开跑条件: F-0091a D15 %.2f, F-0092a D15 %.2f → 用' % (da, db), use)
    if use:
        E = pd.concat([ALL[k][ALL[k].real == 1] for k in use]).merge(dly[['pmh', 'pml', 'prev_close']], left_on='date', right_index=True)
        o0 = q[E.di.values, 0]; pos = (o0 - E.pml) / (E.pmh - E.pml); gap = np.sign(o0 - E.prev_close)
        E['a'] = np.where(((pos > 2 / 3) & (E.dir == 1)) | ((pos < 1 / 3) & (E.dir == -1)), 1., np.where(((pos > 2 / 3) & (E.dir == -1)) | ((pos < 1 / 3) & (E.dir == 1)), 0., np.nan))
        E['b'] = (np.minimum((E.L / E.pmh - 1).abs(), (E.L / E.pml - 1).abs()) <= 0.0015).astype(float); E['c'] = (gap == E.dir).astype(float)
        print('开盘位置三分位分布(天):', pd.cut(pos.groupby(E.date).first(), [-9, 1 / 3, 2 / 3, 9]).value_counts().to_dict())
        for v in 'abc':
            print(f'  F-0093{v}:', fmt(diff_cl(E.y15, E[v], E.date)), ' H1', fmt(diff_cl(E[E.half == 'H1'].y15, E[E.half == 'H1'][v], E[E.half == 'H1'].date)), ' H2', fmt(diff_cl(E[E.half == 'H2'].y15, E[E.half == 'H2'][v], E[E.half == 'H2'].date)))
    else: print('F-0093 不立项')
