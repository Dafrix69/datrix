"""P-0052 post-hoc description (after the main run; not part of the gate): which days carry the C-LS basket mean.
Imports the main script's functions; data still only via levetf_common (train only)."""
import os, sys, io, contextlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import importlib.util
spec = importlib.util.spec_from_file_location('m', os.path.join(HERE, 'P-0052_analyze.py'))
m = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(m)
r0, d, u0 = m.basket(m.MAIN, 'C-LS', 0.0); r05, _, _ = m.basket(m.MAIN, 'C-LS', 0.5)
v = r05.dropna().sort_values()
print('C-LS basket k0.5: best 8 days'); print((v.tail(8) * 1e4).round(0).to_string())
print('worst 8 days'); print((v.head(8) * 1e4).round(0).to_string())
for nd in (1, 3, 5, 10):
    print('drop best %d: %.2f | drop best and worst %d: %.2f' % (nd, v.iloc[:-nd].mean() * 1e4, nd, v.iloc[nd:-nd].mean() * 1e4))
print('median %.2f  win %.1f%%' % (v.median() * 1e4, (v > 0).mean() * 100))
apr = (v.index >= '2025-04-03') & (v.index <= '2025-04-11')
print('excluding 2025-04-03..04-11 (n removed %d): %.2f' % (apr.sum(), v[~apr].mean() * 1e4))
b = m.boot(v[~apr]); print('  boot [%.2f, %.2f] p1 %.3f' % (b['lo'], b['hi'], b['p1']))
q = pd.Series(v.index.to_period('Q'), index=v.index)
print((v.groupby(q.values).agg(['size', 'mean']) * [1, 1e4]).round(1).to_string())
