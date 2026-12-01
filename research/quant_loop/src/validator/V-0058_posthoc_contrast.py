"""V-0058 post-hoc (not a criterion): triggered-day basket vs below-threshold follow-m basket, k0.5, from saved test legs.
ISO-week stationary block bootstrap (mean 4 weeks, 10 000), seed 20261111. No market data is re-read."""
import os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
l = pd.read_csv(os.path.join(HERE, 'V-0058_tables', 'test_legs_k05.csv'), parse_dates=['day'])
l['f'] = np.where(l['d'] > 0, l['L'], l['S'])
T = l[l['trig']].groupby('day')['f'].mean(); B = l[~l['trig'] & (l['m'] != 0)].groupby('day')['f'].mean()
wk = lambda idx: (pd.DatetimeIndex(idx).isocalendar()['year'].astype(int) * 100 + pd.DatetimeIndex(idx).isocalendar()['week'].astype(int)).values
W = np.array(sorted(set(wk(l['day'].unique())))); NW = len(W); P = {w: i for i, w in enumerate(W)}
rng = np.random.default_rng(20261111); NB = 10000
I = np.empty((NB, NW), dtype=int); I[:, 0] = rng.integers(0, NW, NB); r = rng.random((NB, NW)) < .25; z = rng.integers(0, NW, (NB, NW))
for j in range(1, NW): I[:, j] = np.where(r[:, j], z[:, j], (I[:, j - 1] + 1) % NW)
def bm(s):
    num = np.zeros(NW); den = np.zeros(NW); p = np.array([P[w] for w in wk(s.index)])
    np.add.at(num, p, s.values); np.add.at(den, p, 1); return num[I].sum(1) / den[I].sum(1)
b = bm(T) - bm(B); d = T.mean() - B.mean()
print('triggered k0.5 %+.2f (n %d) | below-threshold follow-m k0.5 %+.2f (n %d) | diff %+.2f [%+.2f, %+.2f] P(diff<=0) %.4f' % (
    T.mean() * 1e4, len(T), B.mean() * 1e4, len(B), d * 1e4, np.percentile(b, 2.5) * 1e4, np.percentile(b, 97.5) * 1e4, (b <= 0).mean()))
