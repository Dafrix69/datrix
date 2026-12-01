"""V-0061 TRAIN ONLY: reconcile with P-0061 sec 8 (no gap files), then the gap-merged training numbers.
Every read is cut at WALL (2025-11-03 20:00 ET) as the first step.  Output: V-0061_tables/train.txt, train_legs_*.csv
"""
import os, sys, importlib.util
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('v61', os.path.join(HERE, 'V-0061_common.py')); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
OUT = os.path.join(HERE, 'V-0061_tables'); os.makedirs(OUT, exist_ok=True)
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

res = {}
for gap in (False, True):
    P(f'\n######## TRAIN, include_gap={gap} ########')
    fr = []
    for s in C.SYMS:
        d, info = C.build(s, gap, C.WALL)
        assert d['day'].max() <= pd.Timestamp('2025-11-03')
        P(f'{s} read info: {info}')
        tr = d[d['has_x'] | d['has_b']]
        first = d.loc[d['elig'], 'day'].min()
        inv = tr[~tr['elig'] & (tr['day'] >= first)]
        P(f'{s}: trading days (has 04:00 or 09:30 SMART bar) {len(tr)} | elig {int(d.elig.sum())} | hasthr {int(d.hasthr.sum())} | up {int(d.up.sum())} dn {int(d.dn.sum())} | badJ {int(d.badJ.sum())} | up&unfillable {int((d.up & ~d.fill).sum())}')
        P(f'   invalid after first elig ({len(inv)}): a missing {int((~inv.has_a).sum())}, b missing {int((~inv.has_b).sum())}: ' + ' '.join(f"{x.date()}{'' if a else '(a-)'}{'' if b else '(b-)'}" for x, a, b in zip(inv.day, inv.has_a, inv.has_b)))
        g = d.set_index('day')
        P('   gap days: ' + ' '.join(f"{x.date()}:{'elig' if x in g.index and g.loc[x,'elig'] else 'INVALID'}{'/UP' if x in g.index and g.loc[x,'up'] else ''}" for x in C.GAP_DAYS if x <= pd.Timestamp('2025-11-03')))
        fr.append(d)
    A = pd.concat(fr, ignore_index=True)
    L = A[A['hasthr']].copy()
    L.to_csv(os.path.join(OUT, f'train_legs_gap{int(gap)}.csv'), index=False)
    for seed in ((56, 61) if not gap else (61,)):
        P(f'--- seed {seed} ---')
        res[(gap, seed)] = C.summarize(L, seed, P=P, full=(seed == 61), split_day='2024-10-03')
    res[gap] = L

# ---- leg-level diff vs proposer's legs.csv (train-only audit object) ----
pl = pd.read_csv(os.path.join(HERE, '..', 'proposer', 'P-0061_tables', 'legs.csv'), parse_dates=['day'])
mine = res[False]
a = set(zip(pl.loc[pl.up, 'sym'], pl.loc[pl.up, 'day'])); b = set(zip(mine.loc[mine.up, 'sym'], mine.loc[mine.up, 'day']))
P(f'\nproposer up member-days {len(a)} | mine (no gap) {len(b)} | only proposer {sorted(a-b)} | only mine {sorted(b-a)}')
m = pl.merge(mine, on=['sym', 'day'], suffixes=('_p', '_v'))
P(f'universe rows proposer {len(pl)} mine {len(mine)} merged {len(m)}; max |dJ| {np.nanmax(abs(m.J_p-m.J_v)):.2e}; max |d r0.5| {np.nanmax(abs(m["r0.5_p"]-m["r0.5_v"])):.2e}; max |d q80| {np.nanmax(abs(m.q80_p-m.q80_v)):.2e}')

# ---- gap-merged vs not: which triggered member-days differ ----
g0, g1 = res[False], res[True]
s0 = set(zip(g0.loc[g0.up, 'sym'], g0.loc[g0.up, 'day'])); s1 = set(zip(g1.loc[g1.up, 'sym'], g1.loc[g1.up, 'day']))
P(f'gap-merged train: up member-days added {sorted((x, y.date()) for x, y in s1 - s0)} removed {sorted((x, y.date()) for x, y in s0 - s1)}')
G = g1[g1.day.isin(C.GAP_DAYS)]
P('gap days in merged universe:\n' + G[['sym', 'day', 'J', 'thr', 'up', 'dn', 'r0.5']].assign(J=lambda x: x.J*1e4, thr=lambda x: x.thr*1e4, r=lambda x: x['r0.5']*1e4).to_string())

# ---- bar-start check with TRADES (train only): 09:30 bar should carry the open volume; 15:55 last RTH bar ----
for s in C.SYMS:
    import glob
    fs = sorted(glob.glob(os.path.join(C.ROOT, s, 'SMART_TRADES', '2025*.parquet')))
    t = pd.concat([pd.read_parquet(f) for f in fs]); t = t[t.ts < C.WALL.tz_convert('UTC')]
    t['ts'] = t.ts.dt.tz_convert(C.NY); hm = t.ts.dt.strftime('%H:%M')
    v = t.groupby(hm)['volume'].mean()
    P(f'{s} TRADES 2025 train mean volume: 09:25 {v.get("09:25"):.0f} 09:30 {v.get("09:30"):.0f} 09:35 {v.get("09:35"):.0f} | 15:55 {v.get("15:55"):.0f} 16:00 {v.get("16:00"):.0f} 16:05 {v.get("16:05"):.0f}')

# ---- invalid-cycle classification (train, merged): Monday / post-holiday / DST-change weeks ----
for s in C.SYMS:
    d = g1[g1.sym == s]  # universe only has hasthr; rebuild from full
for s in C.SYMS:
    d, _ = C.build(s, True, C.WALL)
    tr = d[d['has_b']].copy()
    tr = tr[tr.day >= d.loc[d.elig, 'day'].min()]
    prev = tr['day'].shift(1)
    tr['monday'] = tr.day.dt.dayofweek == 0
    tr['post_hol'] = ((tr.day - prev).dt.days > 1) & ~tr['monday'] | ((tr.day - prev).dt.days > 3)
    dst = []
    for y in range(2023, 2026):
        dst += [pd.Timestamp(f'{y}-03-01') + pd.offsets.Week(weekday=6) * 2 - pd.Timedelta(days=7) + pd.Timedelta(days=0)]
    off = tr.day.apply(lambda x: (x.tz_localize(C.NY).utcoffset() != (x - pd.Timedelta(days=3)).tz_localize(C.NY).utcoffset()))
    tr['dst_week'] = off
    for lab in ('monday', 'post_hol', 'dst_week'):
        sub = tr[tr[lab]]
        P(f'{s} {lab}: days {len(sub)} with 03:45 bar {int(sub.has_a.sum())} elig {int(sub.elig.sum())} | invalid: ' + ' '.join(str(x.date()) for x in sub.loc[~sub.elig, 'day']))
    rest = tr[~tr.monday & ~tr.post_hol & ~tr.dst_week]
    P(f'{s} other days: {len(rest)} elig {int(rest.elig.sum())}')

open(os.path.join(OUT, 'train.txt'), 'w').write('\n'.join(lines))
