"""Pipeline check: 25-wide ATM put fly at 15:30 held to settle, k 0.25 / 0.5; compare with spx_fly winrate_study (59.1 %, +13, 0)."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import step1_entry as s1
from step1_entry import fills, FCFG
cal = pd.read_parquet(os.path.join(s1.CLEAN, "calendar.parquet")); cal.index = pd.to_datetime(cal.index)
cal = cal[(cal.index >= s1.FIRST_DAY) & (cal.index <= s1.LAST_DAY) & cal.has_0dte & ~cal.half_day]
sp = pd.read_parquet(os.path.join(s1.CLEAN, "spot.parquet")).set_index("ts")
res = {0.25: [], 0.5: []}
for d, row in cal.iterrows():
    t = d + pd.Timedelta(hours=15, minutes=30)
    ch = pd.read_parquet(os.path.join(s1.CLEAN, f"chain_{d:%Y%m%d}.parquet"), filters=[("ts", "==", t)])
    if ch.empty or t not in sp.index: continue
    S = sp.at[t, "spot"]; ks = np.sort(ch.strike.unique()); c = float(ks[np.argmin(np.abs(ks - S - 1e-9))])
    b = {(r.strike, r.right): (r.bid, r.ask) for r in ch.itertuples()}
    legs = [b.get((c - 25, "P")), b.get((c, "P")), b.get((c + 25, "P"))]
    if any(x is None for x in legs): continue
    for k in res:
        cost = fills.combo_cost([1, -1, 1], [1, 2, 1], [x[0] for x in legs], [x[1] for x in legs], k, FCFG)
        res[k].append(max(0, 25 - abs(row.settle - c)) * 100 - cost)
for k, v in res.items():
    v = np.array(v); print(f"k {k}: n {len(v)}, win {np.mean(v > 0):.1%}, mean {v.mean():.1f}")
