"""F-0070 / F-0071 / F-0072: 破位事件、假破位收回、F-0052 的镜像规则。口径见 factors/F-0070.md … F-0072.md。

用法:  python F0070_eval.py disc                         # 发现段 2023-07-03..2025-06-30, 全部变体
       python F0070_eval.py conf --locked F-0070a ...    # 确认段 2025-07-01..2026-11-05; 只算、只打印点名的已过闸变体, 每个一次
       python F0070_eval.py case                         # 2026-11-25 段外案例: 只列认出的区与破位, 不进统计
只读复用 F0050_core.run / F0050_events.panel_days / F0050_eval 的纯函数 (rule_a, gdiff, mean_t); 不写 d5。输出 ~/Data/fopt_cache/miner/d7/。
"""
import os, sys, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from factor_eval import evaluate, report, _cluster
from fopt_common import bars
from F0050_core import run, unit
from F0050_events import panel_days, DISC, CONF, C_B, C_D
from F0050_eval import rule_a, gdiff, mean_t

D5 = os.path.expanduser('~/Data/fopt_cache/miner/d5'); D7 = os.path.expanduser('~/Data/fopt_cache/miner/d7'); os.makedirs(D7, exist_ok=True)
NB, HOLD, T0, T1 = 5, 30, 30, 360
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
hm = lambda i: f'{(570 + int(i)) // 60:02d}:{(570 + int(i)) % 60:02d}'


def tables(days):
    """L 段表 (含破位特征) 与回踩事件表; 只含 t 时刻已知的量。"""
    eps, evs = [], []
    for d in sorted(days):
        P = days[d]; ds = d.strftime('%Y%m%d'); u = unit(P)
        for side in (1, -1):
            y = side * np.log(P); e, ep = run(P, side, C_B, C_D)
            for x in ep:
                ib = x['i_break'] if x['i_break'] is not None else -1
                r = dict(date=ds, side=side, L=x['L'], anchor=float(np.exp(side * x['L'])), iL=x['iL'], i_frozen=x['i_frozen'], kmax=x['kmax'], i_break=ib, broken=ib >= 0)
                if ib >= 0:
                    r.update(mv=(y[ib - 1] - y[ib]) / u[ib - 1], dep=(x['L'] - y[ib]) / u[ib], life=ib - x['i_frozen'], u_b=u[ib],
                             pre5=1e4 * (y[ib] - y[max(ib - 5, 0)]), from_open=1e4 * (y[ib] - y[0]))
                eps.append(r)
            for x in e:
                evs.append(dict(date=ds, dir=side, i=x['i'], k=x['k'], L=x['L'], B=x['B'], d=x['d'], in_window=T0 <= x['i'] <= T1))
    return pd.DataFrame(eps), pd.DataFrame(evs)


def fwd(Y, dstr, rng, date, i, c, hs):
    """c·对数价, 从 i+1 入场; 返回 f_h, b_h (5 个基准均值), x_h。"""
    y = c * Y[date]; ie = i + 1; rec = {}
    for h in hs: rec[f'f{h}'] = 1e4 * (y[ie + h] - y[ie]) if ie + h <= 390 else np.nan
    hr = (570 + i) // 60; bf = {h: [] for h in hs}
    for _ in range(NB):
        while True:
            d2 = dstr[rng.integers(len(dstr))]
            if d2 != date: break
        j = int(rng.integers(max(hr * 60, 600), min(hr * 60 + 59, 930) + 1)) - 570
        y2 = c * Y[d2]; je = j + 1
        for h in hs: bf[h].append(1e4 * (y2[je + h] - y2[je]) if je + h <= 390 else np.nan)
    for h in hs:
        rec[f'b{h}'] = np.nanmean(bf[h]) if np.isfinite(bf[h]).any() else np.nan; rec[f'x{h}'] = rec[f'f{h}'] - rec[f'b{h}']
    return rec


def streak(x):
    m = c = 0
    for v in x:
        c = c + 1 if v <= 0 else 0; m = max(m, c)
    return m


def hard(g, col):
    g = g.dropna(subset=[col]).sort_values(['date', 'i']); v = g[col].values
    return dict(win=round(float((v > 0).mean()), 3), max_losing_streak=int(streak(v)), median=round(float(np.median(v)), 2), p10=round(float(np.quantile(v, .1)), 1), p90=round(float(np.quantile(v, .9)), 1),
                top5pct_share=round(float(np.sort(v)[-max(len(v) // 20, 1):].sum() / v.sum()), 2) if v.sum() != 0 else np.nan)


def ev1(g, cols, parts=('side', 'pm')):
    g = g.copy(); g['one'] = 1.0
    return evaluate(g, 'one', cols, cost=0.5, part_cols=list(parts))


# ---------------- F-0070 ----------------
def f70(eps, Y, dstr, want, res):
    rng = np.random.default_rng(70)
    b = eps[eps.broken & (eps.i_break >= T0) & (eps.i_break <= T1)].reset_index(drop=True)
    rows = [fwd(Y, dstr, rng, r.date, int(r.i_break), -r.side, (1, 5, 15, 30)) for r in b.itertuples()]
    x = pd.concat([b, pd.DataFrame(rows)], axis=1); x['i'] = x.i_break; x['pm'] = (x.i >= 150).astype(int); x['yr'] = x.date.str[:4]; x['g2'] = (x.kmax >= 2).astype(float)
    k2 = x[x.kmax >= 2].reset_index(drop=True); k1 = x[x.kmax <= 1]
    print(f'破位事件 (窗口内): {len(x)}; k>=2: {len(k2)} / {k2.date.nunique()} 天 (低点区 {int((k2.side == 1).sum())}, 高点区 {int((k2.side == -1).sum())}); k<=1: {len(k1)}')
    if 'F-0070a' in want:
        print('\n##### F-0070a  k>=2 破位, 延续方向, x15 (主)')
        r = ev1(k2, ['x15', 'f15', 'b15', 'x1', 'x5', 'x30', 'f1', 'f5', 'f30']); print(report(r)); res['F-0070a'] = r
        print('分侧 x15:', {int(s): mean_t(g.x15, g.date) for s, g in k2.groupby('side')})
        print('分年 n:', k2.groupby('yr').size().to_dict(), ' 分年 x15:', k2.groupby('yr').x15.mean().round(2).to_dict(), ' 分年 f15:', k2.groupby('yr').f15.mean().round(2).to_dict())
        print('难受在哪 (f15, 延续方向):', hard(k2, 'f15'), ' 入场前 5 分钟 (延续方向 bp) 均值', round(-k2.pre5.mean(), 1), ' 离今开 (延续方向 bp) 均值', round(-k2.from_open.mean(), 1), ' mv 中位', round(k2.mv.median(), 2), ' dep 中位', round(k2.dep.median(), 2))
        res['F-0070a_hard'] = hard(k2, 'f15')
        if MODE == 'disc':
            print('--- 分组描述 (事先写死的切点; 不得单独立项) ---')
            k2['kb'] = np.where(k2.kmax >= 4, '4+', k2.kmax.astype(str)); k2['lifeb'] = pd.cut(k2.life, [-1, 29, 90, 999], labels=['<30', '30-90', '>90']).astype(str)
            k2['mvb'] = pd.cut(k2.mv, [-99, 0.25, 0.5, 99], labels=['<0.25', '0.25-0.5', '>0.5']).astype(str)
            for col in ('kb', 'lifeb', 'mvb'):
                t = k2.groupby(col).agg(n=('x15', 'size'), x1=('x1', 'mean'), x5=('x5', 'mean'), x15=('x15', 'mean'), x30=('x30', 'mean'), win15=('f15', lambda v: (v > 0).mean())).round(2)
                t['t15'] = [round(mean_t(g.x15, g.date)['t'], 2) for _, g in k2.groupby(col)]; print(t)
            res['F-0070_groups'] = {col: k2.groupby(col).x15.agg(['size', 'mean']).round(3).reset_index().to_dict('records') for col in ('kb', 'lifeb', 'mvb')}
    if 'F-0070b' in want:
        print('\n##### F-0070b  x15: k>=2 破位 − k<=1 破位')
        d = gdiff(x.x15, x.g2, x.date); print(json.dumps(d, default=float)); res['F-0070b'] = d
        print('  分年差:', {y: round(gdiff(q.x15, q.g2, q.date)['diff'], 2) for y, q in x.groupby('yr')}, ' 分侧:', {int(s): {k: round(v, 3) for k, v in gdiff(q.x15, q.g2, q.date).items()} for s, q in x.groupby('side')})
        print('  k<=1 破位自身 x15:', mean_t(k1.x15, k1.date), ' x1:', mean_t(k1.x1, k1.date), ' x5:', mean_t(k1.x5, k1.date))
    if 'F-0070c' in want:
        print('\n##### F-0070c  k>=2 破位内, mv → x15 (q=3)')
        r = evaluate(k2, 'mv', ['x15', 'f15', 'x5', 'x30'], cost=0.5, q=3, part_cols=['side']); print(report(r)); res['F-0070c'] = r
        g = k2.dropna(subset=['x15', 'mv']); rx, ry = g.mv.rank(), g.x15.rank(); z = ((rx - rx.mean()) / rx.std()) * ((ry - ry.mean()) / ry.std())
        print('  全样本秩相关 (含头 20 天):', [round(v, 3) for v in _cluster(z, g.date)[:3]], ' 分年 ls:', {k: v for k, v in r['rows'][0].items() if k.startswith('ls_20')})
    return x


# ---------------- F-0071 ----------------
def f71(eps, Y, dstr, want, res):
    rng = np.random.default_rng(71); N = 10; A, Bv = [], []
    b = eps[eps.broken & (eps.i_break >= T0) & (eps.i_break <= T1 - N)]
    for r in b.itertuples():
        y = r.side * Y[r.date]; ib = int(r.i_break); j = next((q for q in range(ib + 1, ib + N + 1) if y[q] >= r.L), None)
        base = dict(date=r.date, side=r.side, kmax=r.kmax, i_break=ib, anchor=r.anchor, mv=r.mv)
        if j is not None: A.append(dict(base, i=j, lag=j - ib, **fwd(Y, dstr, rng, r.date, j, r.side, (5, 15, 30))))
        else: Bv.append(dict(base, i=ib + N, **fwd(Y, dstr, rng, r.date, ib + N, -r.side, (5, 15, 30))))
    A, Bv = pd.DataFrame(A), pd.DataFrame(Bv)
    for t in (A, Bv): t['pm'] = (t.i >= 150).astype(int); t['yr'] = t.date.str[:4]; t['g2'] = (t.kmax >= 2).astype(float)
    a2, b2 = A[A.kmax >= 2].reset_index(drop=True), Bv[Bv.kmax >= 2].reset_index(drop=True)
    print(f'\nF-0071: 破位 (i_b<=350) {len(b)}; 10 分钟内收回锚 {len(A)} (k>=2: {len(a2)} / {a2.date.nunique()} 天), 未收回 {len(Bv)} (k>=2: {len(b2)} / {b2.date.nunique()} 天)')
    for nm, g, txt in (('F-0071a', a2, '收回锚后, 反转方向'), ('F-0071b', b2, '10 分钟未收回, 延续方向')):
        if nm not in want: continue
        print(f'\n##### {nm}  {txt}, x15 (主)')
        r = ev1(g, ['x15', 'f15', 'b15', 'x5', 'x30']); print(report(r)); res[nm] = r
        print('分侧 x15:', {int(s): mean_t(q.x15, q.date) for s, q in g.groupby('side')}, ' 分年 n:', g.groupby('yr').size().to_dict(), ' 分年 x15:', g.groupby('yr').x15.mean().round(2).to_dict())
        print('难受在哪 (f15):', hard(g, 'f15'), (' 收回用时中位 %d 分钟' % g.lag.median()) if nm == 'F-0071a' else ''); res[nm + '_hard'] = hard(g, 'f15')
    if 'F-0071c' in want:
        print('\n##### F-0071c  收回事件 x15: k>=2 − k<=1')
        d = gdiff(A.x15, A.g2, A.date); print(json.dumps(d, default=float)); res['F-0071c'] = d
        print('  分年差:', {y: round(gdiff(q.x15, q.g2, q.date)['diff'], 2) for y, q in A.groupby('yr')})
    return A, Bv


# ---------------- F-0072 ----------------
def rule_short(y, ie, lo, hi):
    """y = dir·ln P; 持仓方向 −dir。止盈: y < lo 按 lo (限价); 止损: y >= hi 按观察价; 到时按当时价。返回 (盈亏对数, 出场下标, 方式)。"""
    end = min(ie + HOLD, 390)
    for j in range(ie + 1, end + 1):
        if y[j] < lo: return y[ie] - lo, j, 'tp'
        if y[j] >= hi: return y[ie] - y[j], j, 'stop'
    return y[ie] - y[end], end, 'time'


def rule_short_b(y, ie, lo, hi, b5, side):
    end = min(ie + HOLD, 390)
    if b5 is None: return np.nan, -1, 'nobar'
    s0 = -(-(ie + 570) // 5) * 5
    for s in range(s0, end + 570 - 4, 5):
        if s not in b5: return np.nan, -1, 'nobar'
        h, l = b5[s]; ylo, yhi = (np.log(l), np.log(h)) if side == 1 else (-np.log(h), -np.log(l))
        if yhi >= hi: return y[ie] - hi, s - 570 + 5, 'stop'
        if ylo < lo: return y[ie] - lo, s - 570 + 5, 'tp'
    return y[ie] - y[end], end, 'time'


def f72(evs, Y, dstr, lo_, hi_, want, res):
    rng = np.random.default_rng(72)
    ev = evs[evs.in_window & (evs.k >= 2)].reset_index(drop=True)
    b = bars('QQQ'); b = b[(b.index.tz_localize(None) >= lo_) & (b.index.tz_localize(None) < hi_ + pd.Timedelta(days=1))]      # 本段过滤
    b = b[b.exch == 'SMART']; bd = b.index.strftime('%Y%m%d'); bm = b.index.hour * 60 + b.index.minute; B5 = {}
    for dte, m, h, l in zip(bd, bm, b.high.values, b.low.values): B5.setdefault(dte, {})[int(m)] = (h, l)
    rows = []
    for r in ev.itertuples():
        y = r.dir * Y[r.date]; ie = r.i + 1; lo, hi = r.L - r.d, r.L + r.B
        if not (lo < y[ie] < hi): continue
        sa = rule_short(y, ie, lo, hi); sb = rule_short_b(y, ie, lo, hi, B5.get(r.date), r.dir); la = rule_a(y, ie, lo, hi)
        hr = (570 + r.i) // 60; ba, bb = [], []
        for _ in range(NB):
            while True:
                d2 = dstr[rng.integers(len(dstr))]
                if d2 != r.date: break
            j = int(rng.integers(max(hr * 60, 600), min(hr * 60 + 59, 930) + 1)) - 570
            y2 = r.dir * Y[d2]; je = j + 1; l2, h2 = y2[je] - (y[ie] - lo), y2[je] + (hi - y[ie])
            ba.append(rule_short(y2, je, l2, h2)[0]); bb.append(rule_short_b(y2, je, l2, h2, B5.get(d2), r.dir)[0])
        rows.append(dict(date=r.date, dir=r.dir, i=r.i, k=r.k, sa=1e4 * sa[0], sa_exit=sa[1], sa_how=sa[2], sb=1e4 * sb[0], sb_how=sb[2], long_a=1e4 * la[0], long_exit=la[1], long_how=la[2],
                         sa_bench=1e4 * np.nanmean(ba), sb_bench=1e4 * np.nanmean(bb) if np.isfinite(bb).any() else np.nan))
    t = pd.DataFrame(rows); t['yr'] = t.date.str[:4]
    print(f'\nF-0072: k>=2 事件 {len(ev)}, 入场 {len(t)} / {t.date.nunique()} 天')
    if MODE == 'disc':                                              # 已知答案核对 (发现段, 对 d5/trades_disc)
        o = pd.read_parquet(f'{D5}/trades_disc.parquet'); o = o[(o.date >= '20230703') & (o.date <= '20250630')]
        m = t.merge(o[['date', 'dir', 'i', 'ta_bp', 'ta_exit', 'ta_how']], on=['date', 'dir', 'i'], how='outer', indicator=True)
        print('  核对: 行匹配', (m._merge == 'both').sum(), '/', len(o), '; 原规则盈亏一致', bool(np.allclose(m.long_a, m.ta_bp)), '; 出场分钟一致', bool((m.sa_exit == m.ta_exit).all()),
              '; 做多+做空 最大值 %.6f' % (m.long_a + m.sa).max(), '; 到时出场的和 最大绝对值 %.6f' % (m.long_a + m.sa)[m.sa_how == 'time'].abs().max(), '; 做多+做空 均值 %.3f' % (m.long_a + m.sa).mean())
    for v in ('a', 'b'):
        if f'F-0072{v}' not in want: continue
        g = t[t[f's{v}_how'] != 'nobar']; bp, bench = g[f's{v}'], g[f's{v}_bench']
        out = dict(n=len(g), days=g.date.nunique(), win=float((bp > 0).mean()), how=g[f's{v}_how'].value_counts(normalize=True).round(3).to_dict(), bp=mean_t(bp, g.date), net=float(bp.mean() - 0.5),
                   bench_bp=float(bench.mean()), excess=mean_t(bp - bench, g.date), excess_by_dir={int(s): mean_t(q[f's{v}'] - q[f's{v}_bench'], q.date) for s, q in g.groupby('dir')},
                   excess_by_yr=(bp - bench).groupby(g.yr).mean().round(2).to_dict(), raw_by_yr=bp.groupby(g.yr).mean().round(2).to_dict(), raw_by_dir=g.groupby('dir')[f's{v}'].mean().round(2).to_dict(),
                   max_losing_streak=int(streak(g.sort_values(['date', 'i'])[f's{v}'].values)), avg_win=float(bp[bp > 0].mean()), avg_loss=float(bp[bp <= 0].mean()))
        print(f'##### F-0072{v}', json.dumps(out, default=float, ensure_ascii=False)); res[f'F-0072{v}'] = out
    return t


def case():
    c = pd.read_parquet(os.path.join(os.path.dirname(__file__), '../../../qqq_minute_momo/data/case_20261125/qqq_1m.parquet'))
    assert len(c) == 390 and str(c.ts.iloc[0]) == '2026-11-25 09:30:00'
    P = np.append(c.open.values[0], c.close.values).astype(float); eps, evs = tables({pd.Timestamp('2026-11-25'): P})
    print('2026-11-25 段外案例 (只核对定义)。P[0] = 09:30 开盘, P[i] = 第 i−1 根收盘。')
    for side, nm in ((1, '低点区'), (-1, '高点区')):
        e = eps[eps.side == side]; print(f'--- {nm}: L 段 {len(e)}, 其中破位 {int(e.broken.sum())}, F-0070 事件 (kmax>=2 且破位且 10:00–15:30) {int((e.broken & (e.kmax >= 2) & (e.i_break >= T0) & (e.i_break <= T1)).sum())}')
        for r in e.itertuples(): print(f'   锚 {r.anchor:.2f} @ {hm(r.iL)}  确认 {hm(r.i_frozen)}  回踩 {r.kmax} 次  ' + (f'破位 @ {hm(r.i_break)} 价 {P[r.i_break]:.2f}  mv {r.mv:.2f} dep {r.dep:.2f}' if r.broken else '全天未破'))
        t = evs[evs.dir == side]; print('   回踩时刻:', [(hm(i), int(k)) for i, k in zip(t.i, t.k)])


if __name__ == '__main__':
    MODE = sys.argv[1]; locked = '--locked' in sys.argv; only = [a for a in sys.argv[2:] if a.startswith('F-')]
    if MODE == 'case': case(); sys.exit()
    ALL = ['F-0070a', 'F-0070b', 'F-0070c', 'F-0071a', 'F-0071b', 'F-0071c', 'F-0072a', 'F-0072b']
    if MODE == 'conf':
        if not locked or not only: sys.exit('确认段需要 --locked 和已过闸的变体名')
        for v in only:
            mk = f'{D7}/CONF_DONE_{v}'
            if os.path.exists(mk): sys.exit(f'{v} 已在确认段跑过一次')
        want = only
    else: want = ALL
    lo, hi = DISC if MODE == 'disc' else CONF
    days = panel_days(lo, hi); days = {d: P for d, P in days.items() if lo <= d <= hi}                     # 本段 (发现段 / 确认段) 过滤
    dstr = [d.strftime('%Y%m%d') for d in sorted(days)]; Y = {s: np.log(days[d]) for s, d in zip(dstr, sorted(days))}
    eps, evs = tables(days); res = {}
    print(f'[{MODE}] {len(days)} 天 {dstr[0]}..{dstr[-1]}; L 段 {len(eps)}; 回踩事件 {len(evs)}')
    if MODE == 'disc':                                              # 与 d5 的发现段表核对
        o = pd.read_parquet(f'{D5}/episodes_disc.parquet'); o = o[(o.date >= '20230703') & (o.date <= '20250630')]
        same = len(o) == len(eps) and bool((o.date.values == eps.date.values).all() and (o.kmax.values == eps.kmax.values).all() and (o.i_break.values == eps.i_break.values).all() and np.allclose(o.anchor.values, eps.anchor.values))
        print('与 d5/episodes_disc 逐行一致:', same)
        eps.to_parquet(f'{D7}/episodes_disc.parquet')
    if any(v.startswith('F-0070') for v in want):
        x = f70(eps, Y, dstr, want, res)
        if MODE == 'disc': x.to_parquet(f'{D7}/f70_disc.parquet')
    if any(v.startswith('F-0071') for v in want):
        A, Bv = f71(eps, Y, dstr, want, res)
        if MODE == 'disc': A.to_parquet(f'{D7}/f71a_disc.parquet'); Bv.to_parquet(f'{D7}/f71b_disc.parquet')
    if any(v.startswith('F-0072') for v in want):
        t = f72(evs, Y, dstr, lo, hi, want, res)
        if MODE == 'disc': t.to_parquet(f'{D7}/f72_disc.parquet')
    json.dump(res, open(f'{D7}/results_{MODE}{"_" + "_".join(only) if only else ""}.json', 'w'), default=float, ensure_ascii=False, indent=1)
    if MODE == 'conf':
        for v in only: open(f'{D7}/CONF_DONE_{v}', 'w').write(pd.Timestamp.now().isoformat())
