"""P-0035 post-run diagnostics on the gate-passing cell C1 (E-brk, long+short). Reads only the train-period trade table
written by P-0035_orb.py. No rule is changed here; outputs are appended to the spec as evidence."""
import os, sys, importlib.util
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
T = pd.read_parquet(os.path.join(HERE, 'P-0035_tables', 'trades.parquet'))
T = T[T['cycle'] < pd.Timestamp('2025-11-04')]            # time wall (train only) - first step after reading
U = pd.read_parquet(os.path.join(HERE, 'P-0035_tables', 'uncond.parquet'))
U = U[U['cycle'] < pd.Timestamp('2025-11-04')]            # time wall (train only) - first step after reading
spec = importlib.util.spec_from_file_location('orb', os.path.join(HERE, 'P-0035_orb.py')); orb = importlib.util.module_from_spec(spec); spec.loader.exec_module(orb)
elig = sorted(set(U['cycle']))
t = T[T['rule'] == 'brk']
d = t.groupby('cycle')['r0.5'].mean() * 1e4
print('C1 daily: n %d mean %.2f median %.2f sd %.1f skew %.2f  win %.3f' % (len(d), d.mean(), d.median(), d.std(), d.skew(), (d > 0).mean()))
s = d.sort_values(ascending=False)
for n in (5, 10, 20):
    x = s.iloc[n:]
    m, ci, _, p = orb.boot([x / 1e4], [1.0], elig)
    print('drop best %2d: mean %.2f  CI [%.2f, %.2f] p %.3f' % (n, m * 1e4, ci[0] * 1e4, ci[1] * 1e4, p))
print('best 10 cycles:'); print(s.head(10).round(0).to_string())
print('worst 5 cycles:'); print(s.tail(5).round(0).to_string())
q = d.groupby(pd.PeriodIndex(d.index, freq='Q')).agg(['mean', 'count']).round(1)
print('by quarter:'); print(q.to_string()); print('quarters > 0: %d / %d' % ((q['mean'] > 0).sum(), len(q)))
# seed sensitivity of the G1 lower bound
for seed in (35, 1, 2, 3, 4, 5):
    orb.SEED = seed
    m, ci, cib, p = orb.boot([d / 1e4], [1.0], elig)
    print('seed %d: CI95 [%.2f, %.2f]  p %.4f' % (seed, ci[0] * 1e4, ci[1] * 1e4, p))
orb.SEED = 35
# iid day bootstrap & t for reference
se = d.std() / np.sqrt(len(d)); print('iid: mean %.2f se %.2f t %.2f' % (d.mean(), se, d.mean() / se))
# by exit reason / by entry time bucket (decomposition of the same trades)
t = t.assign(bp=t['r0.5'] * 1e4, em=t['entry_ts'].dt.hour * 60 + t['entry_ts'].dt.minute)
print(t.groupby('why')['bp'].agg(['mean', 'count']).round(1).to_string())
print(t.groupby(pd.cut(t['em'], [0, 580, 600, 660, 960], labels=['09:40', '09:45-10:00', '10:05-11:00', 'later']), observed=True)['bp'].agg(['mean', 'count']).round(1).to_string())
# first-bar range size terciles (signal-time known) - decomposition only
t['rng'] = (t['e_mid'] - t['stop']).abs() / t['e_mid']
for sym, g in t.groupby('sym'):
    print(sym, g.groupby(pd.qcut(g['rng'], 3, labels=['narrow', 'mid', 'wide']), observed=True)['bp'].agg(['mean', 'count']).round(1).to_dict())
# hand check: print 6 trades in full
print(t.sort_values('cycle').iloc[[0, 1, 200, 201, 700, 701]][['cycle', 'sym', 'side', 'entry_ts', 'exit_ts', 'why', 'stop', 'e_mid', 'x_mid', 'bp']].to_string())
