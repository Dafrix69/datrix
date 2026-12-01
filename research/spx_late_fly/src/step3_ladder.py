"""Step 3 (SPEC §第 3 步): sell a ladder of five 15-wide flies centred G1-10..G1+10 when the wall-strip max gamma is
>= 15 pts from spot; mirror control on the other side of spot. Hold to settlement. Net position traded.

    ../spx_fly/.venv/bin/python -I src/step3_ladder.py [--workers 6]
"""
import argparse
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import step1_entry as s1  # noqa: E402
import step2_pnl as s2  # noqa: E402
from step1_entry import fills, FCFG  # noqa: E402

W = 15
OFFSETS = [-10, -5, 0, 5, 10]
MIN_DIST = 15
K_LEVELS = [0.0, 0.2, 0.5, 1.0]


def ladder_position(g):
    """Seller of a 1:2:1 fly: -1 wing, +2 body, -1 wing. Returns {strike: net qty} (non-zero only)."""
    pos = defaultdict(int)
    for off in OFFSETS:
        c = g + off
        pos[c - W] -= 1
        pos[c] += 2
        pos[c + W] -= 1
    return {k: q for k, q in pos.items() if q != 0}


def payoff_pts(settle, g):
    return sum(max(0.0, W - abs(settle - (g + off))) for off in OFFSETS)


def one_day(day):
    chain = pd.read_parquet(os.path.join(s1.CLEAN, f"chain_{day}.parquet"))
    spot, settle = s2.SPOT[day], s2.SETTLE[day]
    oi, vol = s1.read_oi(day), s1.read_volume(day)
    rows = []
    for hhmm in s1.ENTRIES:
        t = pd.Timestamp(f"{day[:4]}-{day[4:6]}-{day[6:]} {hhmm}")
        snap = chain[chain.ts == t]
        if snap.empty or t not in spot.index:
            continue
        S, F = float(spot.at[t, "spot"]), float(spot.at[t, "parity_F"])
        cen = s2.centres_at(snap, S, F, t, oi, vol)
        g1 = cen["G1"]
        if not np.isfinite(g1) or abs(g1 - S) < MIN_DIST:
            continue
        mirror = float(np.floor((2 * S - g1) / 5 + 0.5) * 5)
        book = {(float(r.strike), r.right): (float(r.bid), float(r.ask)) for r in snap.itertuples()}
        for arm, g in (("ladder", g1), ("mirror", mirror)):
            right = "C" if g >= S else "P"
            pos = ladder_position(g)
            quotes = [book.get((k, right)) for k in pos]
            rec = {"date": day, "entry": hhmm, "arm": arm, "centre": g, "S": S, "dist": abs(g1 - S), "settle": settle,
                   "right": right, "n_strikes": len(pos)}
            if any(q is None for q in quotes):
                rec["skip"] = "missing_strike"
                rows.append(rec)
                continue
            sides = [1 if q > 0 else -1 for q in pos.values()]
            qtys = [abs(q) for q in pos.values()]
            bids, asks = [q[0] for q in quotes], [q[1] for q in quotes]
            if not all(s1.leg_valid(sd, b, a) for sd, b, a in zip(sides, bids, asks)):
                rec["skip"] = "bad_leg"
                rows.append(rec)
                continue
            pay = payoff_pts(settle, g) * 100
            mid_credit = -sum(sd * q * (b + a) / 2 for sd, q, b, a in zip(sides, qtys, bids, asks))
            rec.update({"skip": "", "credit_mid_pts": mid_credit, "payoff_usd": pay,
                        "max_loss_pts": payoff_pts(g, g) - mid_credit})
            for k in K_LEVELS:
                credit = -fills.combo_cost(sides, qtys, bids, asks, k, FCFG)
                rec[f"pnl_k{k}"] = credit - pay
            rows.append(rec)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    cal = pd.read_parquet(os.path.join(s1.CLEAN, "calendar.parquet"))
    cal.index = pd.to_datetime(cal.index)
    cal = cal[(cal.index >= s1.FIRST_DAY) & (cal.index <= s1.LAST_DAY) & cal.has_0dte & ~cal.half_day]   # date filter first
    days = list(cal.index.strftime("%Y%m%d"))
    settle = dict(zip(days, cal.settle.astype(float)))
    sp = pd.read_parquet(os.path.join(s1.CLEAN, "spot.parquet"))
    sp = sp[(sp.ts >= s1.FIRST_DAY) & (sp.ts < s1.LAST_DAY + pd.Timedelta(days=1)) & sp.ts.dt.strftime("%H:%M").isin(s1.ENTRIES)]
    spot = {d.strftime("%Y%m%d"): g.set_index("ts")[["spot", "parity_F"]] for d, g in sp.groupby(sp.ts.dt.normalize())}
    rows = []
    with ProcessPoolExecutor(args.workers, initializer=s2.init, initargs=(spot, settle)) as ex:
        for r in ex.map(one_day, days, chunksize=8):
            rows += r
    df = pd.DataFrame(rows)
    df.to_parquet(os.path.join(s1.OUT, "ladder.parquet"))
    print(f"days {len(days)}, rows {len(df)}, traded {int((df.skip == '').sum())}")


if __name__ == "__main__":
    main()
