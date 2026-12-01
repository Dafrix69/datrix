"""P-0056 POST-HOC (after the frozen main run; not part of any gate): is the 'up-jump at 04:00 -> long to 09:30' report reading
specific to the venue handoff, or does any large 15-minute mid move before the open 'continue' to 09:30?
Same rule (own rolling q80 of |J|, floor = sum of half-spreads), same exit bar 09:30, signal moved to other clock times.
Train only (loader wall + explicit filter). BID_ASK caliber only. Output: P-0056_tables/posthoc.txt
"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL
BP = 1e4
SIG = {'H04 03:45/04:00->04:05': ('03:45', '04:00', '04:05'), 'ON 01:45/02:00->02:05': ('01:45', '02:00', '02:05'),
       'ON 02:45/03:00->03:05': ('02:45', '03:00', '03:05'), 'PRE 04:45/05:00->05:05': ('04:45', '05:00', '05:05'),
       'PRE 05:45/06:00->06:05': ('05:45', '06:00', '06:05'), 'PRE 06:45/07:00->07:05': ('06:45', '07:00', '07:05')}
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

def at(ba, days, hhmm):
    h, m = map(int, hhmm.split(':'))
    ts = (days.tz_localize(None) + pd.Timedelta(hours=h, minutes=m)).tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT')
    return ba[['bid', 'ask', 'mid', 'half']].reindex(ts).set_axis(days.tz_localize(None))

def ok(q):
    return (q.bid > 0) & (q.half >= 0) & (q.half / q.mid <= 0.02)

def boot(cy, alld, B=10000, seed=56):
    iso = alld.isocalendar(); wk = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=alld)
    allw = sorted(wk.unique()); nw = len(allw)
    rng = np.random.default_rng(seed); idx = np.empty((B, nw), dtype=np.int64); idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        new = rng.random(B) < 0.25; idx[:, j] = np.where(new, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    def wkagg(s):
        v = s.dropna(); w = wk.reindex(v.index).values
        return v.groupby(w).sum().reindex(allw, fill_value=0.0).values, v.groupby(w).count().reindex(allw, fill_value=0).values
    return idx, wkagg

for name, (ta, tb, te) in SIG.items():
    fr = []
    for sym in ('TQQQ', 'SOXL'):
        ba = load_bars(sym, 'BID_ASK'); ba = ba[ba.index < WALL]          # time wall
        days = pd.DatetimeIndex(sorted(set(ba.index.normalize())))
        A, Bq, E, X = at(ba, days, ta), at(ba, days, tb), at(ba, days, te), at(ba, days, '09:30')
        d = pd.DataFrame({'sym': sym, 'J': Bq.mid / A.mid - 1, 'hs': A.half / A.mid + Bq.half / Bq.mid})
        d['elig'] = ok(A) & ok(Bq) & (d.J.abs() <= 0.15)
        d['q80'] = d.loc[d.elig, 'J'].abs().rolling(60, min_periods=40).quantile(0.8).shift(1).reindex(d.index)
        fill = ok(E) & ok(X)
        for k in (0.0, 0.5):
            pin, pout = E.mid + k * E.half, X.mid - k * X.half
            comm = 0 if k == 0 else (np.maximum(1, 50 / pin) + np.maximum(1, 50 / pout)) / 1e4
            d[f'L{k}'] = (pout / pin - 1 - comm).where(fill)
        d = d[d.elig & d.q80.notna()].copy()
        d['s'] = np.where(d.J.abs() >= np.maximum(d.q80, d.hs), np.sign(d.J), 0)
        d['day'] = d.index
        fr.append(d)
    L = pd.concat(fr)
    alld = pd.DatetimeIndex(sorted(L.day.unique())); idx, wkagg = boot(None, alld)
    P(f'\n{name} -> exit 09:30 | cycles {len(alld)}')
    for lab, sg in (('up-jump, long', 1), ('down-jump, long', -1)):
        T = L[L.s == sg]
        for k in (0.0, 0.5):
            cy = T.groupby('day')[f'L{k}'].mean(); un = L.groupby('day')[f'L{k}'].mean()
            s1, c1 = wkagg(cy); s0, c0 = wkagg(un)
            b1 = s1[idx].sum(1) / np.maximum(c1[idx].sum(1), 1); b0 = s0[idx].sum(1) / np.maximum(c0[idx].sum(1), 1)
            m1, m0 = cy.mean(), un.mean()
            yrs = ' '.join(f'{y} {v * BP:+.0f}' for y, v in cy.groupby(cy.index.year).mean().items())
            P(f'  {lab} k{k}: n {cy.notna().sum()} mean {m1 * BP:+.1f} [{np.percentile(b1, 2.5) * BP:+.1f},{np.percentile(b1, 97.5) * BP:+.1f}] | uncond long {m0 * BP:+.1f} | diff {(m1 - m0) * BP:+.1f} [{np.percentile(b1 - b0, 2.5) * BP:+.1f},{np.percentile(b1 - b0, 97.5) * BP:+.1f}] p {((b1 - b0) <= 0).mean():.4f} | drop5 {cy.sort_values().iloc[:-5].mean() * BP:+.1f} | TQQQ {T[T.sym == "TQQQ"][f"L{k}"].mean() * BP:+.1f} SOXL {T[T.sym == "SOXL"][f"L{k}"].mean() * BP:+.1f} | {yrs}')
open(os.path.join(HERE, 'P-0056_tables', 'posthoc.txt'), 'w').write('\n'.join(lines))
