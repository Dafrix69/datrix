"""XAUUSD (IBKR CMDTY, London Gold) 1-min MIDPOINT bars from TWS, read-only.

Walks back one week per request from now to IB's earliest bar (2010-06-08),
one parquet per chunk so it can be stopped and resumed; then merge.py combines.
Timestamps are bar start in UTC.

    ../spx_fly/.venv/bin/python -I src/fetch_xauusd_1min.py --port 7496
"""
import argparse
import os
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
from ib_async import IB, Contract

OUT = os.path.expanduser("~/Data/tws_gold/XAUUSD_1min_MIDPOINT/chunks")
EARLIEST = datetime(2010, 6, 1, tzinfo=timezone.utc)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--client-id", type=int, default=9742)
    p.add_argument("--what", default="MIDPOINT")
    a = p.parse_args()
    os.makedirs(OUT, exist_ok=True)
    ib = IB()
    ib.connect("127.0.0.1", a.port, clientId=a.client_id, readonly=True, timeout=20)
    c = Contract(symbol="XAUUSD", secType="CMDTY", exchange="SMART", currency="USD")
    ib.qualifyContracts(c)
    # Anchor chunk ends on Saturday 00:00 UTC (market closed) so files are stable across runs.
    now = datetime.now(timezone.utc)
    end = (now + timedelta(days=(5 - now.weekday()) % 7 or 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    empty_streak = 0
    while end > EARLIEST:
        fn = os.path.join(OUT, f"{end:%Y%m%d}.parquet")
        if os.path.exists(fn):
            end -= timedelta(days=7)
            continue
        req_end = "" if end > now else end.strftime("%Y%m%d-%H:%M:%S")
        t0 = time.time()
        bars = ib.reqHistoricalData(c, endDateTime=req_end, durationStr="1 W", barSizeSetting="1 min",
                                    whatToShow=a.what, useRTH=False, formatDate=2, timeout=300)
        df = pd.DataFrame([{"ts": pd.Timestamp(b.date), "open": b.open, "high": b.high,
                            "low": b.low, "close": b.close} for b in bars])
        if req_end == "":  # partial current week: don't save, it would freeze an incomplete chunk
            print(f"{end:%Y-%m-%d} current week {len(df)} bars (not saved)", flush=True)
        else:
            df.to_parquet(fn, index=False)
            print(f"{end:%Y-%m-%d} {len(df)} bars {time.time()-t0:.1f}s", flush=True)
        empty_streak = empty_streak + 1 if df.empty else 0
        if empty_streak >= 6:
            print("6 empty weeks in a row, stopping", flush=True)
            break
        end -= timedelta(days=7)
        time.sleep(1)
    ib.disconnect()


if __name__ == "__main__":
    main()
