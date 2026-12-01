"""Step 1 (SPEC §8.1): centres and entry prices only. Reads nothing after the entry minute:
chain rows at ts == t, 0DTE volume from 1-min bars that START before t, OI = the day's file (prior close).
No settlement, no later quotes, no P&L.

    ../spx_fly/.venv/bin/python -I src/step1_entry.py [--workers 6]

Writes data/entry.parquet (one row per day x entry x centre x width) and data/centres.parquet.
"""
import argparse
import gzip
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import yaml
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FLY = os.path.join(os.path.dirname(ROOT), "spx_fly")
sys.path.insert(0, os.path.join(FLY, "src"))
import fills  # noqa: E402  (spx_fly fee model, unchanged)

CFG = yaml.safe_load(open(os.path.join(FLY, "config.yaml")))
FCFG = CFG["fills"]
CLEAN = os.path.join(FLY, "data", "clean")
RAW = os.path.join(FLY, "data", "raw")
OUT = os.path.join(ROOT, "data")

FIRST_DAY = pd.Timestamp("2022-05-02")          # SPEC §1: never touch earlier data
LAST_DAY = pd.Timestamp("2026-10-29")
ENTRIES = ["15:30", "15:40", "15:50"]
WIDTHS_FIXED = [5, 10, 15, 20, 25]
M_GRID = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
K_LEVELS = [0.0, 0.2, 0.5, 1.0]
YEAR_SECONDS = 365.0 * 24 * 3600
MIN_T = 1.0 / (365.0 * 24.0)                     # Datrix kMinT (1 hour)


# ---------------------------------------------------------------- pricing helpers

def black(F, K, T, sig, is_call):
    s = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * s * s) / s
    d2 = d1 - s
    c = F * norm.cdf(d1) - K * norm.cdf(d2)
    return np.where(is_call, c, c - F + K)


def implied_vol(price, F, K, T, is_call, lo=0.005, hi=8.0, n=80):
    """Vectorised bisection on Black-76 (r = 0). NaN where price is outside the no-arbitrage band."""
    price, K, is_call = map(np.asarray, (price, K, is_call))
    intrinsic = np.where(is_call, np.maximum(F - K, 0), np.maximum(K - F, 0))
    ok = (price > intrinsic + 1e-9) & (price < np.where(is_call, F, K))
    a = np.full(price.shape, lo)
    b = np.full(price.shape, hi)
    for _ in range(n):
        m = 0.5 * (a + b)
        too_high = black(F, K, T, m, is_call) > price
        b = np.where(too_high, m, b)
        a = np.where(too_high, a, m)
    iv = 0.5 * (a + b)
    iv[~ok | (iv >= hi * 0.999)] = np.nan
    return iv


def bs_gamma(S, K, T, sig):
    """Same formula as Datrix optionwall.cpp bsGamma (spot-based, no rate)."""
    s = sig * np.sqrt(T)
    d1 = (np.log(S / K) + 0.5 * s * s) / s
    return norm.pdf(d1) / (S * s)


def pick_max(strikes, values, spot, positive_only=False):
    """Largest |value| (or largest value), ties -> closer to spot. Mirrors gexWalls pick()."""
    v = np.asarray(values, dtype=float)
    k = np.asarray(strikes, dtype=float)
    keep = np.isfinite(v) & ((v > 0) if positive_only else (np.abs(v) > 0))
    if not keep.any():
        return np.nan
    v, k = v[keep], k[keep]
    score = v if positive_only else np.abs(v)
    best = score.max()
    cand = k[score == best]
    return float(cand[np.argmin(np.abs(cand - spot))])


# ---------------------------------------------------------------- per-day inputs

def read_oi(day):
    p = os.path.join(RAW, "SPXW", "oi", day[:4], day + ".csv.gz")
    df = pd.read_csv(p, usecols=["expiration", "strike", "right", "open_interest"])
    df = df[df.expiration == f"{day[:4]}-{day[4:6]}-{day[6:]}"]
    df["right"] = df.right.str[0]
    return df.groupby(["strike", "right"]).open_interest.sum()


def read_volume(day):
    p = os.path.join(RAW, "SPXW", "ohlc_1m_w7", day[:4], f"{day}_{day}.csv.gz")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, usecols=["strike", "right", "timestamp", "volume"])
    df["right"] = df.right.str[0]
    df["ts"] = pd.to_datetime(df.timestamp)
    return df[df.volume > 0][["strike", "right", "ts", "volume"]]


# ---------------------------------------------------------------- fly pricing at entry

def leg_valid(side, bid, ask):
    """SPEC §5: a bought leg needs ask > 0, a sold leg needs bid > 0; crossed is invalid."""
    if not (np.isfinite(bid) and np.isfinite(ask)) or bid > ask:
        return False
    return ask > 0 if side > 0 else bid > 0


def price_fly(book, center, w, spot):
    right = "C" if center >= spot else "P"
    strikes = [center - w, center, center + w]
    sides, qtys = [1, -1, 1], [1, 2, 1]
    bids, asks = [], []
    for k in strikes:
        row = book.get((k, right))
        if row is None:
            return {"right": right, "valid": False, "why": "missing_strike"}
        bids.append(row[0])
        asks.append(row[1])
    if not all(leg_valid(s, b, a) for s, b, a in zip(sides, bids, asks)):
        return {"right": right, "valid": False, "why": "bad_leg"}
    out = {"right": right, "valid": True, "why": ""}
    mids = [(b + a) / 2 for b, a in zip(bids, asks)]
    out["mid_pts"] = mids[0] - 2 * mids[1] + mids[2]
    out["half_spread_pts"] = sum(q * (a - b) / 2 for q, b, a in zip(qtys, bids, asks))
    for k in K_LEVELS:
        out[f"cost_k{k}"] = fills.combo_cost(sides, qtys, bids, asks, k, FCFG)   # USD incl. opening fees
    return out


def one_day(day):
    try:
        chain = pd.read_parquet(os.path.join(CLEAN, f"chain_{day}.parquet"))
    except FileNotFoundError:
        return [], [{"date": day, "skip": "no_chain"}]
    spot = SPOT.get(day)
    oi = read_oi(day)
    vol = read_volume(day)
    centres, rows = [], []
    for hhmm in ENTRIES:
        t = pd.Timestamp(f"{day[:4]}-{day[4:6]}-{day[6:]} {hhmm}")
        snap = chain[chain.ts == t]
        rec = {"date": day, "entry": hhmm}
        if snap.empty or spot is None or t not in spot.index:
            rec["skip"] = "no_snapshot"
            centres.append(rec)
            continue
        S, F = float(spot.at[t, "spot"]), float(spot.at[t, "parity_F"])
        T_true = (pd.Timestamp(f"{t.date()} 16:00") - t).total_seconds() / YEAR_SECONDS
        good = snap[(snap.bid > 0) & (snap.ask > 0) & (snap.bid <= snap.ask)]
        # ATM straddle mid -> implied move to the close
        strikes = np.sort(good.strike.unique())
        atm = float(strikes[np.argmin(np.abs(strikes - S - 1e-9))]) if len(strikes) else np.nan   # tie -> upper (SPEC §3)
        c = good[(good.strike == atm) & (good.right == "C")]
        p = good[(good.strike == atm) & (good.right == "P")]
        I = float(c.mid.iloc[0] + p.mid.iloc[0]) if len(c) and len(p) else np.nan
        # IV from the out-of-the-money side mid, one IV per strike
        otm = good[((good.right == "P") & (good.strike < F)) | ((good.right == "C") & (good.strike >= F))]
        iv = implied_vol(otm.mid.values, F, otm.strike.values, T_true, (otm.right == "C").values)
        ivk = pd.Series(iv, index=otm.strike.values).dropna()
        ivk = ivk[~ivk.index.duplicated()]
        K = ivk.index.values.astype(float)
        sig = ivk.values
        g_true = bs_gamma(S, K, T_true, sig)
        g_floor = bs_gamma(S, K, max(T_true, MIN_T), sig)
        oic = oi.reindex(list(zip(K, ["C"] * len(K)))).fillna(0).values
        oip = oi.reindex(list(zip(K, ["P"] * len(K)))).fillna(0).values
        scale = 100 * S * S * 0.01
        net_true = g_true * (oic - oip) * scale
        net_floor = g_floor * (oic - oip) * scale
        rec.update({"S": S, "F": F, "I": I, "atm": atm, "T_min": T_true * 365 * 24 * 60, "n_iv": len(K)})
        rec["G1"] = pick_max(K, net_true, S)
        rec["G2"] = pick_max(K, net_floor, S)
        rec["G4"] = pick_max(K, net_true, S, positive_only=True)
        if vol is not None:
            v = vol[vol.ts < t].groupby(["strike", "right"]).volume.sum()
            vc = v.reindex(list(zip(K, ["C"] * len(K)))).fillna(0).values
            vp = v.reindex(list(zip(K, ["P"] * len(K)))).fillna(0).values
            rec["G3"] = pick_max(K, g_true * (vc - vp) * scale, S)
        else:
            rec["G3"] = np.nan
        rec["ATM"] = atm
        rec["R25"] = float(np.floor(S / 25.0 + 0.5) * 25.0)
        centres.append(rec)

        book = {(float(r.strike), r.right): (float(r.bid), float(r.ask)) for r in snap.itertuples()}
        widths = [("w", w, w) for w in WIDTHS_FIXED]
        if np.isfinite(I):
            widths += [("m", m, max(5, int(5 * np.floor(m * I / 5 + 0.5)))) for m in M_GRID]
        for cname in ("G1", "G2", "G3", "G4", "ATM", "R25"):
            ctr = rec[cname]
            if not np.isfinite(ctr):
                continue
            for kind, param, w in widths:
                r = {"date": day, "entry": hhmm, "centre": cname, "center": ctr, "rule": kind, "param": param,
                     "w": w, "S": S, "I": I, "dist": ctr - S}
                r.update(price_fly(book, ctr, w, S))
                rows.append(r)
    return rows, centres


def init(spot_by_day):
    global SPOT
    SPOT = spot_by_day


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    cal = pd.read_parquet(os.path.join(CLEAN, "calendar.parquet"))
    cal.index = pd.to_datetime(cal.index if "date" not in cal.columns else cal.date)
    cal = cal[(cal.index >= FIRST_DAY) & (cal.index <= LAST_DAY)]          # date filter first
    half = set(cal.index[cal.half_day].strftime("%Y%m%d"))
    days = [d for d in cal.index[cal.has_0dte & ~cal.half_day].strftime("%Y%m%d")]
    spot = pd.read_parquet(os.path.join(CLEAN, "spot.parquet"))
    spot = spot[(spot.ts >= FIRST_DAY) & (spot.ts < LAST_DAY + pd.Timedelta(days=1))]
    spot = spot[spot.ts.dt.strftime("%H:%M").isin(ENTRIES)]                 # entry minutes only
    spot_by_day = {d.strftime("%Y%m%d"): g.set_index("ts")[["spot", "parity_F"]] for d, g in spot.groupby(spot.ts.dt.normalize())}
    rows, centres = [], []
    with ProcessPoolExecutor(args.workers, initializer=init, initargs=(spot_by_day,)) as ex:
        for r, c in ex.map(one_day, days, chunksize=8):
            rows += r
            centres += c
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(rows).to_parquet(os.path.join(OUT, "entry.parquet"))
    pd.DataFrame(centres).to_parquet(os.path.join(OUT, "centres.parquet"))
    print(f"days {len(days)} (half days excluded: {len(half)}), centre rows {len(centres)}, fly rows {len(rows)}")


if __name__ == "__main__":
    main()
