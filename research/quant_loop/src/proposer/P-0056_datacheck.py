"""P-0056 stage A: build signal / leg table for venue-handoff jumps and print DATA CHECKS ONLY
(bar existence, signal distribution, trigger rates, spreads). Computes NO post-entry returns.
Spec: proposals/P-0056.md sections 1-7 (frozen before this ran). BID_ASK only (one caliber).
Output: P-0056_tables/legs.parquet, P-0056_tables/datacheck.txt
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL

OUT = os.path.join(HERE, 'P-0056_tables')
os.makedirs(OUT, exist_ok=True)
SYMS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL', 'SOXS']
# group: (signal bar a, signal bar b, entry, exit, {extra legs: (hh:mm, day offset)})
GROUPS = {
    'H04': ('03:45', '04:00', '04:05', '04:30', {'xl': ('09:30', 0)}),
    'P04a': ('02:45', '03:00', '03:05', '03:30', {}),
    'P04b': ('04:45', '05:00', '05:05', '05:30', {}),
    'H20': ('19:55', '20:00', '20:05', '20:30', {'xl': ('04:00', 1), 'x3': ('03:45', 1)}),
    'P20a': ('18:55', '19:00', '19:05', '19:30', {}),
    'P20b': ('20:55', '21:00', '21:05', '21:30', {}),
}


def at(ba, days, hhmm, off=0):
    h, m = map(int, hhmm.split(':'))
    ts = (days + pd.Timedelta(days=off)).tz_localize(None) + pd.Timedelta(hours=h, minutes=m)
    ts = ts.tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT')
    return ba[['bid', 'ask', 'mid', 'half']].reindex(ts).set_axis(days)


def valid(q):
    return (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)


rows = []
for sym in SYMS:
    ba = load_bars(sym, 'BID_ASK')
    ba = ba[ba.index < WALL]                                   # time wall (explicit; loader already applied it)
    days = pd.DatetimeIndex(sorted(set(ba.index.normalize())))
    for g, (ta, tb, te, tx, extra) in GROUPS.items():
        A, Bq, E, X = at(ba, days, ta), at(ba, days, tb), at(ba, days, te), at(ba, days, tx)
        d = pd.DataFrame({'sym': sym, 'grp': g, 'day': days.tz_localize(None)})
        for nm, q in (('a', A), ('b', Bq), ('e', E), ('x', X)):
            for c in ('bid', 'ask', 'mid', 'half'):
                d[f'{nm}_{c}'] = q[c].values
        for nm, (hhmm, off) in extra.items():
            q = at(ba, days, hhmm, off)
            for c in ('bid', 'ask', 'mid', 'half'):
                d[f'{nm}_{c}'] = q[c].values
        d['sig_ok'] = (valid(A) & valid(Bq)).values
        d['J'] = d['b_mid'] / d['a_mid'] - 1
        d['hsum'] = d['a_half'] / d['a_mid'] + d['b_half'] / d['b_mid']
        d['bad'] = d['sig_ok'] & (d['J'].abs() > 0.15)
        d['elig'] = d['sig_ok'] & ~d['bad']
        el = d[d['elig']]
        aj = el['J'].abs()
        for q in (80, 90):
            d[f'q{q}'] = aj.rolling(60, min_periods=40).quantile(q / 100).shift(1).reindex(d.index)
        rows.append(d)
legs = pd.concat(rows, ignore_index=True)
legs.to_parquet(os.path.join(OUT, 'legs.parquet'))

lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

bp = 1e4
for g in GROUPS:
    P(f'==== {g} {GROUPS[g][:4]}')
    for sym in SYMS:
        d = legs[(legs.grp == g) & (legs.sym == sym)]
        nb = d['b_mid'].notna().sum(); na = d['a_mid'].notna().sum()
        el = d[d['elig'] & d['q80'].notna()]
        if el.empty:
            P(sym, 'no eligible'); continue
        thr = np.maximum(el['q80'], el['hsum'])
        trg = el['J'].abs() >= thr
        floor_binds = (el['hsum'] > el['q80'])
        q = el['J'].abs().quantile([.5, .8, .9, .99]) * bp
        ev = valid(el[['e_bid', 'e_mid', 'e_half']].rename(columns=lambda c: c[2:])) & valid(el[['x_bid', 'x_mid', 'x_half']].rename(columns=lambda c: c[2:]))
        rel = lambda n, m: (el.loc[m, f'{n}_half'] / el.loc[m, f'{n}_mid'] * bp)
        P(f'{sym}: days a {na} b {nb} sig_ok {int(d.sig_ok.sum())} bad {int(d.bad.sum())} elig+thr {len(el)} {el.day.min().date()}..{el.day.max().date()} | |J| bp q50 {q[.5]:.1f} q80 {q[.8]:.1f} q90 {q[.9]:.1f} q99 {q[.99]:.1f} | thr80 med {el.q80.median()*bp:.1f} | trig {int(trg.sum())} ({trg.mean():.3f}) up {int((trg & (el.J > 0)).sum())} dn {int((trg & (el.J < 0)).sum())} | floor binds on {floor_binds.mean():.3f} of days, kills {int(((el.J.abs() >= el.q80) & ~trg).sum())} | unfillable among trig {int((trg & ~ev).sum())}')
        for lab, m in (('trig', trg), ('rest', ~trg)):
            P(f'    {lab}: half bp mean/med  a {rel("a", m).mean():.2f}/{rel("a", m).median():.2f}  b {rel("b", m).mean():.2f}/{rel("b", m).median():.2f}  e {rel("e", m).mean():.2f}/{rel("e", m).median():.2f}  x {rel("x", m).mean():.2f}/{rel("x", m).median():.2f}')
    for mem in (['TQQQ', 'SOXL'],):
        d = legs[(legs.grp == g) & legs.sym.isin(mem) & legs.elig & legs.q80.notna()]
        trg = d[d.J.abs() >= np.maximum(d.q80, d.hsum)]
        P(f'  {mem}: eligible cycles {d.day.nunique()} trig cycles {trg.day.nunique()} ({trg.day.nunique() / max(d.day.nunique(), 1):.3f}) member-days {len(trg)}')
    b = legs[(legs.grp == g) & legs.bad]
    if len(b):
        P('  bad |J|>15%:', b[['sym', 'day', 'J']].to_string(index=False))
open(os.path.join(OUT, 'datacheck.txt'), 'w').write('\n'.join(lines))
