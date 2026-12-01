"""P-0053 post-hoc diagnostics, written AFTER seeing train_main.txt (not criteria):
 (a) overlap of the down-shock days with P-0048's LD set for TQQQ (gap down + pre-market volume), signal only;
 (b) C2 (fade 08:35 -> 10:30, k0.5 incl. commission) without 2024-08-05, and down-side split by LD membership."""
import os
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'P-0053_tables')
NY = 'America/New_York'; WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
d = pd.read_parquet(os.path.join(OUT, 'days.parquet'))
d['entry_ts'] = pd.to_datetime(d['entry_ts'], utc=True).dt.tz_convert(NY)
d = d[d['entry_ts'] < WALL].copy()                               # time wall: first step after reading
P = int(open(os.path.join(OUT, 'p_selected.txt')).read())
d = d[d[f'Qr_0830_{P}'].notna()].copy()
sh = (d['r_0830'].abs() >= d[f'Qr_0830_{P}']) & (d['v_0830'] >= d[f'Qv_0830_{P}']); s = np.sign(d['r_0830'])
l = pd.read_parquet(os.path.join(HERE, 'P-0048_tables', 'legs.parquet'))
l['entry_ts'] = pd.to_datetime(l['entry_ts'], utc=True).dt.tz_convert(NY)
l = l[l['entry_ts'] < WALL]                                      # time wall: first step after reading
l = l[(l['sym'] == 'TQQQ')].set_index('D')
LD = (l['dn'] & (l['A'] >= 1.5)).reindex(d.index).fillna(False).astype(bool)
HU = (l['up'] & (l['A'] >= 1.5)).reindex(d.index).fillna(False).astype(bool)
dn = sh & (s < 0); up = sh & (s > 0)
print('dn shocks', int(dn.sum()), ' of which TQQQ in P-0048 LD', int((dn & LD).sum()), ' | up shocks', int(up.sum()), ' of which in P-0048 HU', int((up & HU).sum()))
em, eh, xm, xh = d['TQQQ_0835_mid'], d['TQQQ_0835_half'], d['TQQQ_1030_mid'], d['TQQQ_1030_half']
c = lambda px: np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0
lg = (xm - .5 * xh) / (em + .5 * eh) - 1 - c(em) - c(xm); st = 1 - (xm + .5 * xh) / (em - .5 * eh) - c(em) - c(xm)
fade = pd.Series(np.where(s > 0, st, lg), index=d.index)[sh] * 1e4
print(f"C2 k0.5 all {fade.mean():.1f} (n {len(fade)});  without 2024-08-05 {fade.drop(pd.Timestamp('2024-08-05')).mean():.1f}")
print(f"dn side fade (long): in LD {fade[(dn & LD)[sh]].mean():.1f} (n {int((dn & LD).sum())})  not in LD {fade[(dn & ~LD)[sh]].mean():.1f} (n {int((dn & ~LD).sum())})")
print(f"up side fade (short): {fade[up[sh]].mean():.1f} (n {int(up.sum())})")
