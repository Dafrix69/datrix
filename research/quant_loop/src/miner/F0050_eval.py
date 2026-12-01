"""F-0050 … F-0054: 未来收益、随机基准、规则版、破位率、事后偏差, 并用 factor_eval.evaluate() 出表。

用法:  python F0050_eval.py disc
       python F0050_eval.py conf --locked F-0050 ...   # 只打印列出的 (已过发现段闸门并定型的) 因子
口径见 factors/F-0050.md。收益一律从 P(t+1) 起算。输出 ~/Data/fopt_cache/miner/d5/{evx,trades}_<mode>.parquet 与 results_<mode>.json。
"""
import os, sys, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
from factor_eval import evaluate, report, incremental, _cluster
from fopt_common import bars
from F0050_events import panel_days, DISC, CONF, OUT

NB, SEED, HOLD = 5, 50, 30
pd.set_option('display.width', 250)


def rule_a(y, ie, stop, tgt):
    """y = dir·ln P; ie = 入场下标。返回 (盈亏对数, 出场下标, 方式)。止损按观察价, 止盈按止盈位。"""
    end = min(ie + HOLD, 390)
    for j in range(ie + 1, end + 1):
        if y[j] < stop: return y[j] - y[ie], j, 'stop'
        if y[j] >= tgt: return tgt - y[ie], j, 'tp'
    return y[end] - y[ie], end, 'time'


def rule_b(y, ie, stop, tgt, b5, side):
    """5 分钟 K 线高低判断 (入场后第一根完整 K 线起); 同一根两者都到按止损; 到期按 a 的价。"""
    end = min(ie + HOLD, 390)
    if b5 is not None:
        s0 = -(-(ie + 570) // 5) * 5
        for s in range(s0, end + 570 - 4, 5):
            if s not in b5: return np.nan, -1, 'nobar'
            hi, lo = b5[s]
            ylo, yhi = (np.log(lo), np.log(hi)) if side == 1 else (-np.log(hi), -np.log(lo))
            if ylo < stop: return stop - y[ie], s - 570 + 5, 'stop'
            if yhi >= tgt: return tgt - y[ie], s - 570 + 5, 'tp'
    else: return np.nan, -1, 'nobar'
    return y[end] - y[ie], end, 'time'


def gdiff(x, g, date):
    """两组 (g==1 / g==0) 均值之差, 按天聚类 (影响函数)。返回 diff, t, p, n1, n0, m1, m0。"""
    from math import erfc, sqrt
    x, g, date = np.asarray(x, float), np.asarray(g, float), np.asarray(date)
    ok = np.isfinite(x) & np.isfinite(g); x, g, date = x[ok], g[ok], date[ok]
    a, b = g == 1, g == 0; n1, n0 = a.sum(), b.sum()
    if n1 < 5 or n0 < 5: return dict(diff=np.nan, t=np.nan, p=np.nan, n1=int(n1), n0=int(n0), m1=np.nan, m0=np.nan)
    m1, m0 = x[a].mean(), x[b].mean()
    infl = np.where(a, (x - m1) / n1, 0.0) - np.where(b, (x - m0) / n0, 0.0)
    se = np.sqrt((pd.Series(infl).groupby(date).sum() ** 2).sum()); t = (m1 - m0) / se
    return dict(diff=m1 - m0, t=t, p=erfc(abs(t) / sqrt(2)), n1=int(n1), n0=int(n0), m1=m1, m0=m0)


def mean_t(x, date):
    from math import erfc, sqrt
    m, se, t, n = _cluster(x, date); return dict(mean=m, t=t, p=(erfc(abs(t) / sqrt(2)) if np.isfinite(t) else np.nan), n=int(n))


def build(mode):
    lo, hi = DISC if mode == 'disc' else CONF
    ev = pd.read_parquet(f'{OUT}/events_{mode}.parquet')
    ev = ev[(ev.date >= lo.strftime('%Y%m%d')) & (ev.date <= hi.strftime('%Y%m%d')) & ev.in_window].reset_index(drop=True)   # 本段过滤
    days = panel_days(lo, hi); dl = sorted(days); dstr = [d.strftime('%Y%m%d') for d in dl]
    Y = {s: np.log(days[d]) for s, d in zip(dstr, dl)}
    b = bars('QQQ'); b = b[(b.index.tz_localize(None) >= lo) & (b.index.tz_localize(None) < hi + pd.Timedelta(days=1))]      # 本段过滤
    b = b[b.exch == 'SMART']; bd = b.index.strftime('%Y%m%d'); bm = b.index.hour * 60 + b.index.minute
    B5 = {}
    for dte, m, h, l in zip(bd, bm, b.high.values, b.low.values): B5.setdefault(dte, {})[int(m)] = (h, l)
    rng = np.random.default_rng(SEED); rows, tr = [], []
    for r in ev.itertuples():
        y = r.dir * Y[r.date]; i = r.i; L = r.dir * np.log(r.anchor); ie = i + 1
        f = {h: (1e4 * (y[ie + h] - y[ie]) if ie + h <= 390 else np.nan) for h in (5, 15, 30)}
        rec = dict(f5=f[5], f15=f[15], f30=f[30], f15_t0=1e4 * (y[i + 15] - y[i]),
                   brk15=float((y[i + 1:i + 16] < L - r.d).any()), brk30=float((y[i + 1:min(i + 31, 391)] < L - r.d).any()))
        stop, tgt = L - r.d, L + r.B; ok = stop < y[ie] < tgt
        ta = rule_a(y, ie, stop, tgt) if ok else (np.nan, -1, 'skip')
        tb = rule_b(y, ie, stop, tgt, B5.get(r.date), r.dir) if ok else (np.nan, -1, 'skip')
        hr = (570 + i) // 60; bf = {5: [], 15: [], 30: []}; ba, bb = [], []
        for _ in range(NB):
            while True:
                d2 = dstr[rng.integers(len(dstr))]
                if d2 != r.date: break
            j = int(rng.integers(max(hr * 60, 600), min(hr * 60 + 59, 930) + 1)) - 570
            y2 = r.dir * Y[d2]; je = j + 1
            for h in (5, 15, 30): bf[h].append(1e4 * (y2[je + h] - y2[je]) if je + h <= 390 else np.nan)
            if ok:
                s2, t2 = y2[je] - (y[ie] - stop), y2[je] + (tgt - y[ie])
                ba.append(rule_a(y2, je, s2, t2)[0]); bb.append(rule_b(y2, je, s2, t2, B5.get(d2), r.dir)[0])
        for h in (5, 15, 30): rec[f'b{h}'] = np.nanmean(bf[h]) if np.isfinite(bf[h]).any() else np.nan; rec[f'x{h}'] = rec[f'f{h}'] - rec[f'b{h}']
        rec.update(ta_bp=1e4 * ta[0], ta_exit=ta[1], ta_how=ta[2], tb_bp=1e4 * tb[0], tb_how=tb[2],
                   ta_bench=1e4 * np.nanmean(ba) if ok else np.nan, tb_bench=1e4 * np.nanmean(bb) if ok and np.isfinite(bb).any() else np.nan,
                   R_bp=1e4 * r.d, entry=float(np.exp(r.dir * y[ie])))
        rows.append(rec)
    x = pd.concat([ev, pd.DataFrame(rows)], axis=1)
    x['pm'] = (x.t >= 720).astype(int); x['one'] = 1.0; x['kc'] = x.k.clip(upper=4).astype(float); x['yr'] = x.date.str[:4]
    x['big'] = np.where(x.drop_n.notna(), (x.drop_n >= 1.5).astype(float), np.nan)
    x.to_parquet(f'{OUT}/evx_{mode}.parquet')
    return x


def yrs(fn, d):
    return {y: fn(g) for y, g in d.groupby('yr')}


def main(mode, locked, only):
    if mode == 'conf' and not locked: sys.exit('确认段需要 --locked')
    x = build(mode); res = {}; show = (lambda fid: mode == 'disc' or fid in only)
    k2 = x[x.k >= 2].reset_index(drop=True)
    print(f'[{mode}] 入场事件 {len(x)} / {x.date.nunique()} 天; k>=2: {len(k2)} / {k2.date.nunique()} 天')
    if show('F-0050'):
        print('\n##### F-0050  k>=2, x15 = f15 − 基准')
        r = evaluate(k2, 'one', ['x15', 'f15', 'b15', 'x5', 'x30', 'f15_t0'], cost=0.5, part_cols=['dir', 'pm']); print(report(r)); res['F-0050'] = r
        print('做多 / 做空分开 (x15):', {s: mean_t(g.x15, g.date) for s, g in k2.groupby('dir')})
        print('分年 n:', k2.groupby('yr').size().to_dict(), ' 分年 x15:', k2.groupby('yr').x15.mean().round(2).to_dict())
        print('全部 k>=1 的 x15:', mean_t(x.x15, x.date), ' 只 k=1:', mean_t(x[x.k == 1].x15, x[x.k == 1].date))
    if show('F-0051'):
        print('\n##### F-0051  kc = min(k,4) 对 x15')
        r = evaluate(x, 'kc', ['x15', 'f15', 'x30'], cost=0.5, part_cols=['dir', 'pm']); print(report(r)); res['F-0051'] = r
        def ic(g):
            rx, ry = g.kc.rank(), g.x15.rank(); z = ((rx - rx.mean()) / rx.std()) * ((ry - ry.mean()) / ry.std()); m, se, t, n = _cluster(z, g.date); return round(m, 4), round(t, 2), n
        xx = x.dropna(subset=['x15']); print('ic 全样本 (含头 20 天):', ic(xx), ' 分年:', yrs(ic, xx), ' 分方向:', {s: ic(g) for s, g in xx.groupby('dir')})
        t = x.groupby(['dir', 'kc']).agg(n=('x15', 'size'), x15=('x15', 'mean'), f15=('f15', 'mean'), x30=('x30', 'mean'), brk15=('brk15', 'mean'), brk30=('brk30', 'mean')).round(3)
        print(t); t2 = x.groupby('kc').agg(n=('x15', 'size'), x15=('x15', 'mean'), brk15=('brk15', 'mean'), brk30=('brk30', 'mean')).round(3); print(t2)
        print('各 k 的 x15 t:', {k: mean_t(g.x15, g.date) for k, g in x.groupby('kc')})
        res['F-0051_tab'] = t.reset_index().to_dict('records')
    if show('F-0052'):
        print('\n##### F-0052  规则版 (k>=2)')
        tr = k2[k2.ta_how != 'skip'].copy(); print('不入场 (t+1 已出区):', (k2.ta_how == 'skip').sum(), ' 入场:', len(tr))
        for v in ('a', 'b'):
            g = tr[tr[f't{v}_how'] != 'nobar'] if v == 'b' else tr
            bp, bench = g[f't{v}_bp'], g[f't{v}_bench']
            out = dict(n=len(g), days=g.date.nunique(), win=float((bp > 0).mean()), how=g[f't{v}_how'].value_counts(normalize=True).round(3).to_dict(),
                       bp=mean_t(bp, g.date), net=float(bp.mean() - 0.5), R=float((bp / g.R_bp).mean()), bench_bp=float(bench.mean()),
                       excess=mean_t(bp - bench, g.date), by_dir={int(s): mean_t(q[f't{v}_bp'] - q[f't{v}_bench'], q.date) for s, q in g.groupby('dir')},
                       by_yr=(g[f't{v}_bp'] - g[f't{v}_bench']).groupby(g.yr).mean().round(2).to_dict(), raw_by_dir=g.groupby('dir')[f't{v}_bp'].mean().round(2).to_dict())
            print(v, json.dumps(out, default=float, ensure_ascii=False)); res[f'F-0052{v}'] = out
        tr.to_parquet(f'{OUT}/trades_{mode}.parquet')
    for fid, col in (('F-0053', 'big'), ('F-0054a', 'round5'), ('F-0054b', 'oi')):
        if not show(fid): continue
        print(f'\n##### {fid}  {col}=1 vs 0 (k>=2), x15')
        g = k2.dropna(subset=[col]); d = gdiff(g.x15, g[col], g.date); print(json.dumps(d, default=float))
        print('  分年差:', {y: round(gdiff(q.x15, q[col], q.date)['diff'], 2) for y, q in g.groupby('yr')}, ' 分年标签组 n:', g[g[col] == 1].groupby('yr').size().to_dict())
        print('  分方向:', {int(s): {k: round(v, 3) for k, v in gdiff(q.x15, q[col], q.date).items()} for s, q in g.groupby('dir')})
        print('  破位率 30 分钟: 标签组', round(g[g[col] == 1].brk30.mean(), 3), ' 其余', round(g[g[col] == 0].brk30.mean(), 3), ' x30 差:', round(gdiff(g.x30, g[col], g.date)['diff'], 2))
        r = evaluate(g, col, ['x15', 'f15'], cost=0.5, part_cols=['dir']); print(report(r)); res[fid] = dict(diff=d, ev=r)
        if fid == 'F-0053': print('  对 z 的增量 (残差秩相关):', incremental(g.dropna(subset=['z']), 'big', ['z'], 'x15'))
    if mode == 'disc':
        print('\n##### 事后看图偏差 (L 段)')
        ep = pd.read_parquet(f'{OUT}/episodes_{mode}.parquet'); dd = pd.read_parquet(f'{OUT}/days_{mode}.parquet').set_index('date')
        ep = ep[(ep.date >= DISC[0].strftime('%Y%m%d')) & (ep.date <= DISC[1].strftime('%Y%m%d'))]                        # 发现段
        ep['up'] = ep.side * np.log(ep.date.map(dd.close) / ep.anchor)
        for side in (1, -1):
            e = ep[ep.side == side]; rowsx = []
            for kk in (1, 2, 3, 4, 5):
                q = e[e.kmax >= kk]; n = len(q); held = ~q.broken
                rowsx.append(dict(k_ge=kk, n=n, days=q.date.nunique(), broken=round(q.broken.mean(), 3), held_up2B=round((held & (q.up >= 2 * q.B0)).mean(), 3),
                                  held_flat=round((held & (q.up < 2 * q.B0)).mean(), 3), held_up5B=round((held & (q.up >= 5 * q.B0)).mean(), 3)))
            print('side', side); print(pd.DataFrame(rowsx).to_string(index=False)); res[f'hindsight_{side}'] = rowsx
            q = e[(e.kmax >= 5) & (e.drop_n >= 1.5)]; held = ~q.broken
            print(f'  大跌(涨)日且 k>=5: {len(q)} 段; 破位 {int(q.broken.sum())}; 守住且 >=2B {int((held & (q.up >= 2 * q.B0)).sum())}; 守住且 >=5B {int((held & (q.up >= 5 * q.B0)).sum())}')
            q = e[(e.kmax >= 3) & (e.drop_n >= 1.5)]; held = ~q.broken
            print(f'  大跌(涨)日且 k>=3: {len(q)} 段; 破位 {int(q.broken.sum())}; 守住且 >=2B {int((held & (q.up >= 2 * q.B0)).sum())}; 守住且 >=5B {int((held & (q.up >= 5 * q.B0)).sum())}')
    json.dump(res, open(f'{OUT}/results_{mode}{"_" + "_".join(only) if only else ""}.json', 'w'), default=float, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1], '--locked' in sys.argv, [a for a in sys.argv[2:] if a.startswith('F-')])
