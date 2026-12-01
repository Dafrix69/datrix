"""Step 2 (SPEC change log, frozen 2026-11-25): 15-wide 0DTE fly at 15:30 / 15:40 / 15:50, centre = Datrix wall-strip
max gamma (G1, 31-strike band) vs ATM and R25; exit when executable value >= 3 x entry cost, else settle.

    ../spx_fly/.venv/bin/python -I src/step2_pnl.py [--workers 6]

Writes data/trades.parquet: one row per day x entry x centre x k.
"""
import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import step1_entry as s1  # noqa: E402  (pricing helpers, paths, fee model)
from step1_entry import fills, FCFG  # noqa: E402

W = 15
BAND = 15                      # Datrix walls::kWidth -> nearest strike +- 15 grid strikes
MULT_TRIGGER = 3.0             # value >= 3 x cost
MULT_PROFIT = 4.0              # report-only: profit = 3 x cost
CENTRES = ["G1", "G2", "G3", "G4", "ATM", "R25"]
K_LEVELS = [0.0, 0.2, 0.5, 1.0]


def band_strikes(grid, S):
    g = np.sort(np.unique(grid))
    i = int(np.argmin(np.abs(g - S)))
    return set(g[max(0, i - BAND): i + BAND + 1])


def centres_at(snap, S, F, t, oi, vol):
    T_true = (pd.Timestamp(f"{t.date()} 16:00") - t).total_seconds() / s1.YEAR_SECONDS
    band = band_strikes(snap.strike.values, S)
    good = snap[(snap.bid > 0) & (snap.ask > 0) & (snap.bid <= snap.ask)]
    strikes = np.sort(good.strike.unique())
    atm = float(strikes[np.argmin(np.abs(strikes - S - 1e-9))])
    c = good[(good.strike == atm) & (good.right == "C")]
    p = good[(good.strike == atm) & (good.right == "P")]
    I = float(c.mid.iloc[0] + p.mid.iloc[0]) if len(c) and len(p) else np.nan
    otm = good[(((good.right == "P") & (good.strike < F)) | ((good.right == "C") & (good.strike >= F))) & good.strike.isin(band)]
    iv = s1.implied_vol(otm.mid.values, F, otm.strike.values, T_true, (otm.right == "C").values)
    ivk = pd.Series(iv, index=otm.strike.values).dropna()
    ivk = ivk[~ivk.index.duplicated()]
    K, sig = ivk.index.values.astype(float), ivk.values
    gt = s1.bs_gamma(S, K, T_true, sig)
    gf = s1.bs_gamma(S, K, max(T_true, s1.MIN_T), sig)
    oic = oi.reindex(list(zip(K, ["C"] * len(K)))).fillna(0).values
    oip = oi.reindex(list(zip(K, ["P"] * len(K)))).fillna(0).values
    sc = 100 * S * S * 0.01
    out = {"S": S, "I": I, "ATM": atm, "R25": float(np.floor(S / 25.0 + 0.5) * 25.0),
           "G1": s1.pick_max(K, gt * (oic - oip) * sc, S), "G2": s1.pick_max(K, gf * (oic - oip) * sc, S),
           "G4": s1.pick_max(K, gt * (oic - oip) * sc, S, positive_only=True), "G3": np.nan}
    if vol is not None:
        v = vol[vol.ts < t].groupby(["strike", "right"]).volume.sum()
        vc = v.reindex(list(zip(K, ["C"] * len(K)))).fillna(0).values
        vp = v.reindex(list(zip(K, ["P"] * len(K)))).fillna(0).values
        out["G3"] = s1.pick_max(K, gt * (vc - vp) * sc, S)
    return out


def exit_value(bids, asks, k):
    """USD received for selling the fly (sell wings, buy back 2 centres), exit fees deducted.
    Sold legs may have bid 0; bought-back legs need ask > 0. None if a leg is unusable."""
    sides = [-1, 1, -1]
    qtys = [1, 2, 1]
    for sd, b, a in zip(sides, bids, asks):
        if not (np.isfinite(b) and np.isfinite(a)) or b > a or (sd > 0 and a <= 0):
            return None
    return -fills.combo_cost(sides, qtys, bids, asks, k, FCFG)


def one_day(day):
    chain = pd.read_parquet(os.path.join(s1.CLEAN, f"chain_{day}.parquet"))
    spot = SPOT[day]
    settle = SETTLE[day]
    oi = s1.read_oi(day)
    vol = s1.read_volume(day)
    late = chain[chain.ts.dt.strftime("%H:%M") >= "15:30"]
    books = {t: {(float(r.strike), r.right): (float(r.bid), float(r.ask)) for r in g.itertuples()} for t, g in late.groupby("ts")}
    times = sorted(books)
    rows = []
    for hhmm in s1.ENTRIES:
        t = pd.Timestamp(f"{day[:4]}-{day[4:6]}-{day[6:]} {hhmm}")
        if t not in books or t not in spot.index:
            continue
        snap = late[late.ts == t]
        S, F = float(spot.at[t, "spot"]), float(spot.at[t, "parity_F"])
        cen = centres_at(snap, S, F, t, oi, vol)
        later = [u for u in times if u > t]
        for cname in CENTRES:
            ctr = cen[cname]
            if not np.isfinite(ctr):
                continue
            right = "C" if ctr >= S else "P"
            legs = [(ctr - W, right), (ctr, right), (ctr + W, right)]
            entry = [books[t].get(l) for l in legs]
            if any(x is None for x in entry):
                continue
            eb, ea = [x[0] for x in entry], [x[1] for x in entry]
            if not all(s1.leg_valid(sd, b, a) for sd, b, a in zip([1, -1, 1], eb, ea)):
                continue
            mid_pts = (eb[0] + ea[0]) / 2 - (eb[1] + ea[1]) + (eb[2] + ea[2]) / 2
            settle_usd = max(0.0, W - abs(settle - ctr)) * 100
            for k in K_LEVELS:
                cost = fills.combo_cost([1, -1, 1], [1, 2, 1], eb, ea, k, FCFG)
                r = {"date": day, "entry": hhmm, "centre": cname, "center": ctr, "S": S, "I": cen["I"], "right": right,
                     "k": k, "mid_pts": mid_pts, "cost": cost, "settle": settle, "settle_usd": settle_usd,
                     "pnl_hold": settle_usd - cost, "same_G1": ctr == cen["G1"], "is_ATM": ctr == cen["ATM"],
                     "is_R25": ctr == cen["R25"]}
                for tag, mult in (("x3", MULT_TRIGGER), ("x4", MULT_PROFIT)):
                    hit, val = None, None
                    if cost > 0:
                        for u in later:
                            q = [books[u].get(l) for l in legs]
                            if any(x is None for x in q):
                                continue
                            v = exit_value([x[0] for x in q], [x[1] for x in q], k)
                            if v is not None and v >= mult * cost:
                                hit, val = u, v
                                break
                    r[f"exit_{tag}"] = hit.strftime("%H:%M") if hit is not None else ""
                    r[f"pnl_{tag}"] = (val - cost) if hit is not None else settle_usd - cost
                rows.append(r)
    return rows


def init(spot, settle):
    global SPOT, SETTLE
    SPOT, SETTLE = spot, settle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    cal = pd.read_parquet(os.path.join(s1.CLEAN, "calendar.parquet"))
    cal.index = pd.to_datetime(cal.index)
    cal = cal[(cal.index >= s1.FIRST_DAY) & (cal.index <= s1.LAST_DAY)]          # date filter first
    cal = cal[cal.has_0dte & ~cal.half_day]
    days = list(cal.index.strftime("%Y%m%d"))
    settle = dict(zip(days, cal.settle.astype(float)))
    sp = pd.read_parquet(os.path.join(s1.CLEAN, "spot.parquet"))
    sp = sp[(sp.ts >= s1.FIRST_DAY) & (sp.ts < s1.LAST_DAY + pd.Timedelta(days=1))]
    sp = sp[sp.ts.dt.strftime("%H:%M").isin(s1.ENTRIES)]
    spot = {d.strftime("%Y%m%d"): g.set_index("ts")[["spot", "parity_F"]] for d, g in sp.groupby(sp.ts.dt.normalize())}
    rows = []
    with ProcessPoolExecutor(args.workers, initializer=init, initargs=(spot, settle)) as ex:
        for r in ex.map(one_day, days, chunksize=8):
            rows += r
    df = pd.DataFrame(rows)
    df.to_parquet(os.path.join(s1.OUT, "trades.parquet"))
    print(f"days {len(days)}, rows {len(df)}")


if __name__ == "__main__":
    main()
