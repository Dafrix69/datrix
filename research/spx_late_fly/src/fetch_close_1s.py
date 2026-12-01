"""SPX index 1-second TRADES bars for the last 30 minutes of each session, from TWS (read-only), plus SPX daily bars
(official close, = greeks_eod underlying_price on 1129/1129 checked days).

    ../spx_fly/.venv/bin/python -I src/fetch_close_1s.py [--end 2026-11-24] [--max-days 260] [--port 7496]

One request per day (endDateTime = session close, 1800 S). Paced at one request per 10.5 s (IB: 60 per 10 min).
Resumable: data/spx_1s_close/<YYYYMMDD>.parquet already present is skipped. Stops after 8 consecutive weekdays with
no data (beyond IB's history for second bars). Timestamps: bar START, UTC. Raw data stays out of git (data/ ignored).
"""
import argparse
import datetime as dt
import os
import time
from zoneinfo import ZoneInfo

import pandas as pd
from ib_async import IB, Index

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "spx_1s_close")
NY = ZoneInfo("America/New_York")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=7496)
    p.add_argument("--client-id", type=int, default=9771)
    p.add_argument("--end", default="2026-11-24")
    p.add_argument("--max-days", type=int, default=260)
    p.add_argument("--pause", type=float, default=10.5)
    a = p.parse_args()
    os.makedirs(OUT, exist_ok=True)
    ib = IB()
    ib.connect("127.0.0.1", a.port, clientId=a.client_id, readonly=True, timeout=20)
    errs = []
    ib.errorEvent += lambda reqId, code, msg, c: errs.append((code, msg))
    spx = Index("SPX", "CBOE")
    ib.qualifyContracts(spx)

    daily = ib.reqHistoricalData(spx, endDateTime="", durationStr="2 Y", barSizeSetting="1 day", whatToShow="TRADES",
                                 useRTH=True, formatDate=1, timeout=120)
    pd.DataFrame([(b.date, b.open, b.high, b.low, b.close) for b in daily],
                 columns=["date", "open", "high", "low", "close"]).to_parquet(os.path.join(ROOT, "data", "spx_daily_tws.parquet"))
    print("daily bars", len(daily), flush=True)
    closes = {pd.Timestamp(b.date).date() for b in daily}
    time.sleep(a.pause)

    d, got, misses = dt.date.fromisoformat(a.end), 0, 0
    try:
        while got < a.max_days and misses < 8:
            if d.weekday() >= 5 or (closes and d not in closes and d >= min(closes)):
                d -= dt.timedelta(days=1)          # weekend or exchange holiday per the daily bars
                continue
            path = os.path.join(OUT, d.strftime("%Y%m%d") + ".parquet")
            if os.path.exists(path):
                got += 1
                d -= dt.timedelta(days=1)
                continue
            rows = []
            for close_t in (dt.time(16, 0), dt.time(13, 0)):      # full day, then half day
                end_ny = dt.datetime.combine(d, close_t, NY)
                end_ts = end_ny.astimezone(dt.timezone.utc).strftime("%Y%m%d-%H:%M:%S")
                while True:
                    errs.clear()
                    bars = ib.reqHistoricalData(spx, endDateTime=end_ts, durationStr="1800 S", barSizeSetting="1 secs",
                                                whatToShow="TRADES", useRTH=True, formatDate=2, timeout=90)
                    time.sleep(a.pause)
                    if bars or not any("pacing" in m.lower() for _, m in errs):
                        break
                    print(d, "pacing, waiting", flush=True)
                    time.sleep(60)
                lo = end_ny - dt.timedelta(minutes=30)
                rows = [(b.date, b.open, b.high, b.low, b.close) for b in bars or [] if lo <= b.date < end_ny]
                if len(rows) > 1500:
                    break
            if len(rows) > 1500:
                df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close"]).drop_duplicates("ts")
                df["ts"] = pd.to_datetime(df.ts, utc=True)
                df.to_parquet(path + ".part", index=False)
                os.replace(path + ".part", path)
                print(d, len(df), "bars", flush=True)
                got, misses = got + 1, 0
            else:
                misses += 1
                print(d, "no data", len(rows), errs[-1:] if errs else "", flush=True)
            d -= dt.timedelta(days=1)
    finally:
        ib.disconnect()
    print("FETCH DONE", got, "days", flush=True)


if __name__ == "__main__":
    main()
