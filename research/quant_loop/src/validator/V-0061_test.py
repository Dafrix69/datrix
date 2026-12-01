"""V-0061 TEST PERIOD - RUN ONCE. Main = gap files merged; sensitivity = without gap files.
Metrics frozen in validations/V-0061.md section 0 before this ran.
"""
import os, sys, importlib.util, datetime
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('v61', os.path.join(HERE, 'V-0061_common.py')); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
OUT = os.path.join(HERE, 'V-0061_tables'); os.makedirs(OUT, exist_ok=True)
GUARD = os.path.join(OUT, 'TEST_ALREADY_RUN')
if os.path.exists(GUARD):
    sys.exit('test period already run once: ' + open(GUARD).read())
open(GUARD, 'w').write(datetime.datetime.now().isoformat())
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

T0, T1d = pd.Timestamp('2025-11-04'), pd.Timestamp('2026-11-06')
R, LL = {}, {}
for gap in (True, False):
    P(f'\n######## TEST, include_gap={gap} ########')
    fr = []
    for s in C.SYMS:
        d, info = C.build(s, gap, C.TEST_END)          # rolling history continues from train (signal only)
        P(f'{s} read info: {info}')
        t = d[(d.day >= T0) & (d.day <= T1d)]
        tr = t[t.has_b | t.has_x]
        inv = tr[~tr.elig]
        P(f'{s}: test trading days {len(tr)} | elig {int(t.elig.sum())} hasthr {int(t.hasthr.sum())} up {int(t.up.sum())} dn {int(t.dn.sum())} badJ {int(t.badJ.sum())} | up&unfillable {int((t.up & ~t.fill).sum())}')
        P(f'   invalid ({len(inv)}): ' + ' '.join(f"{x.date()}{'' if a else '(a-)'}{'' if b else '(b-)'}" for x, a, b in zip(inv.day, inv.has_a, inv.has_b)))
        miss = tr[~tr.has_a | ~tr.has_b]
        P(f'   signal bar missing on trading days: {len(miss)} ' + ' '.join(str(x.date()) for x in miss.day))
        # Monday / post-holiday / DST-week classification of 03:45 bar existence
        prev = tr.day.shift(1); gapd = (tr.day - prev).dt.days
        mon = tr.day.dt.day_of_week == 0; ph = ((gapd > 1) & ~mon) | (gapd > 3)
        dst = tr.day.apply(lambda x: x.tz_localize(C.NY).utcoffset() != (x - pd.Timedelta(days=3)).tz_localize(C.NY).utcoffset())
        for lab, m in (('monday', mon), ('post_hol', ph), ('dst_week', dst)):
            sub = tr[m]
            P(f'   {lab}: {len(sub)} days, 03:45 present {int(sub.has_a.sum())}, elig {int(sub.elig.sum())}; invalid ' + ' '.join(str(x.date()) for x in sub.loc[~sub.elig, 'day']))
        fr.append(d)
    A = pd.concat(fr, ignore_index=True)
    L = A[A.hasthr & (A.day >= T0) & (A.day <= T1d)].copy()
    L.to_csv(os.path.join(OUT, f'test_legs_gap{int(gap)}.csv'), index=False)
    LL[gap] = L
    R[gap] = C.summarize(L, 61, P=P, full=True, split_day='2026-05-06')

# ---- criteria ----
def crit(r):
    k5, k1, c1, c11 = r['k0.5'], r['k1'], r['k0.5$1'], r['k1$1']
    T = {}
    T['T1'] = k5['mean'] > 0 and k5['lo'] > 0
    T['T2'] = k5['d1'] > 0 and k5['d1lo'] > 0
    T['T3'] = k5['d3'] > 0
    T['T4'] = k1['mean'] > 0
    T['T5'] = r['TQQQ']['mean'] > 0 and r['SOXL']['mean'] > 0
    T['T6'] = r['h1'] > 0 and r['h2'] > 0
    T['T7'] = k5['drop'][2] > 0
    T1c = c1['mean'] > 0 and c1['lo'] > 0; T4c = c11['mean'] > 0; T7c = c1['drop'][2] > 0
    T['T8'] = (T1c == T['T1']) and (T4c == T['T4']) and (T7c == T['T7'])
    T['T8_detail'] = f'$1: T1 {T1c} T4 {T4c} T7 {T7c}'
    return T
for gap in (True, False):
    r = R[gap]; T = crit(r)
    allp = all(T[k] for k in ('T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8'))
    n = r['trig_cycles']
    k5 = r['k0.5']
    signs = (k5['mean'] > 0, k5['d1'] > 0, k5['d3'] > 0)
    reading = 'UNDERPOWERED' if n < 30 else ('PASS' if allp else ('FAIL-unproven' if all(signs) else 'FAIL-refuted'))
    bf, post = C.bf_post(k5['p'])
    P(f'\n[criteria include_gap={gap}] n {n} | ' + ' '.join(f'{k} {v}' for k, v in T.items()) + f' | ALL {allp} | reading {reading} | p {k5["p"]:.4f} BF<= {bf:.2f} post<= {post:.3f}')

# ---- gap vs no-gap differences ----
g1, g0 = LL[True], LL[False]
s1 = set(zip(g1.loc[g1.up, 'sym'], g1.loc[g1.up, 'day'])); s0 = set(zip(g0.loc[g0.up, 'sym'], g0.loc[g0.up, 'day']))
P(f'\ntriggered member-days only with gap {sorted((a, b.date()) for a, b in s1 - s0)} | only without gap {sorted((a, b.date()) for a, b in s0 - s1)}')
G = g1[g1.day.isin(pd.to_datetime(['2025-12-01', '2026-07-01']))]
P('test gap days (merged):\n' + G[['sym', 'day', 'J', 'thr', 'hsum', 'up', 'dn', 'r0.0', 'r0.5', 'r1.0']].assign(J=lambda x: x.J * 1e4, thr=lambda x: x.thr * 1e4, hsum=lambda x: x.hsum * 1e4).to_string())
cy1 = R[True]['k0.5']['cy']
for dd in ('2025-12-01', '2026-07-01'):
    P(f'  {dd} in trigger cycles: {pd.Timestamp(dd) in cy1.index}' + (f' k0.5 {cy1[pd.Timestamp(dd)]*1e4:+.1f}' if pd.Timestamp(dd) in cy1.index else ''))
open(os.path.join(OUT, 'test.txt'), 'w').write('\n'.join(lines))
