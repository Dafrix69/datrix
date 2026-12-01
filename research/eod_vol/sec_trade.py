"""Can the 15:50:00 (and 15:55:00) burst be traded in ES?  Spec fixed before looking at results (2026-11-25).
Signal: imp = ES mid(T+s_imp) - mid(T-1), T = burst second (bar label = start; close(T) = price ~T+1).
Trade: enter at ES mid close(T+k) in direction d*sign(imp) (d=+1 follow, -1 fade), k in {1,2,3,5};
exit at close of 15:51:00 / 15:52:00 / 15:54:59 / 15:59:59 (for T=15:55: 15:56:00 / 15:57:00 / 15:59:59).
Filter: |imp| >= q-quantile of |imp| on TRAIN days, q in {0, .5, .75}.
Cost: 0.35 ES pt round trip (1 tick spread crossed half each side + ~$2.25/side commission); stress 0.70.
Split: earlier half of days = train (choose best config by mean net), later half = test, scored once.
Test stats: mean net pts/trade, day-bootstrap 95% CI, hit rate; plus all-config test grid for transparency."""
import itertools, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore'); rng = np.random.default_rng(4)
es = pd.read_parquet('sec_es_wide.parquet').sort_index()
n = len(es); tr, te = es.index[: n // 2], es.index[n // 2:]
print(f'ES 天数 {n}: 训练 {tr.min().date()}..{tr.max().date()} ({len(tr)})  测试 {te.min().date()}..{te.max().date()} ({len(te)})')
def sec(t, k): return (pd.Timestamp('2000-01-01 ' + t) + pd.Timedelta(seconds=k)).strftime('%H:%M:%S')
BURSTS = {'15:50': ('15:50:00', ['15:51:00', '15:52:00', '15:54:59', '15:59:59']),
          '15:55': ('15:55:00', ['15:56:00', '15:57:00', '15:59:59'])}
def trades(df, T, s_imp, k, exit_, d):
    imp = df[sec(T, s_imp)] - df[sec(T, -1)]
    entry = df[sec(T, k)]; pnl = d * np.sign(imp) * (df[exit_] - entry)
    return imp, pnl
def boot(x):
    x = np.asarray(x); B = [rng.choice(x, len(x)).mean() for _ in range(4000)]
    return np.percentile(B, [2.5, 97.5])
for name, (T, exits) in BURSTS.items():
    print(f'\n===== {name} 冲击')
    grid = []
    for s_imp, k, ex, d, q in itertools.product([0, 1], [1, 2, 3, 5], exits, [1, -1], [0, .5, .75]):
        if k <= s_imp: continue
        imp_tr, p_tr = trades(es.loc[tr], T, s_imp, k, ex, d)
        thr = imp_tr.abs().quantile(q)
        imp_te, p_te = trades(es.loc[te], T, s_imp, k, ex, d)
        mtr, mte = imp_tr.abs() >= max(thr, 0.25), imp_te.abs() >= max(thr, 0.25)
        grid.append(dict(s_imp=s_imp, k=k, exit=ex, dir='顺' if d > 0 else '逆', q=q, thr=thr,
                         n_tr=int(mtr.sum()), gross_tr=p_tr[mtr].mean(), n_te=int(mte.sum()), gross_te=p_te[mte].mean(),
                         _p_te=p_te[mte].values))
    g = pd.DataFrame(grid)
    print(f'配置数 {len(g)};训练期毛收益(点/笔)分布: 中位 {g.gross_tr.median():+.3f}  最好 {g.gross_tr.max():+.3f}  最差 {g.gross_tr.min():+.3f}')
    best = g.loc[(g.gross_tr - 0.35).idxmax()]
    print(f'训练期选出: 冲击窗 {best.s_imp}s, 入场 +{best.k}s, 出场 {best.exit}, {best.dir}冲击, 门槛 |imp|≥{best.thr:.2f} 点 (q={best.q})')
    print(f'  训练: n={best.n_tr}  毛 {best.gross_tr:+.3f}  净 {best.gross_tr-0.35:+.3f}')
    x = best._p_te
    for c in [0.35, 0.70]:
        lo, hi = boot(x - c)
        print(f'  测试(成本{c}): n={len(x)}  净 {np.mean(x)-c:+.3f} 点/笔 [{lo:+.3f},{hi:+.3f}]  胜率 {(x-c>0).mean():.0%}  ≈ ${50*(np.mean(x)-c):+.0f}/张')
    lo, hi = boot(x); print(f'  测试毛收益 {np.mean(x):+.3f} [{lo:+.3f},{hi:+.3f}]')
    # transparency: simple follow/fade, no filter, each exit, k=1
    print('  不过滤、+1s 入场、全样本(训练+测试)毛收益:')
    for ex in exits:
        for d in [1, -1]:
            _, p = trades(es, T, 0, 1, ex, d); lo, hi = boot(p)
            print(f'    {"顺" if d>0 else "逆"} → {ex}: {p.mean():+.3f} [{lo:+.3f},{hi:+.3f}]')
    g.drop(columns='_p_te').to_csv(f'sec_trade_grid_{name.replace(":","")}.csv', index=False)
