"""Restricted re-run of fill_etf_gaps.py (2026-11-16, L-etf session): only the series P-0058 / P-0061 read.
Differences from the original: symbol list restricted; a failed / empty request writes NOTHING (no .none marker),
so a dead TWS cannot be mistaken for 'no bars'; exits non-zero if any request came back empty.
Read-only historical data, no orders. Output: <SYM>/<EXCH>_<WHAT>/gap_<YYYYMMDD>.parquet (bars not already present).
"""
import os, glob, sys, time, datetime as dt
import pandas as pd
from ib_async import IB, Stock

ROOT = os.path.expanduser('~/Data/tws_etf')
SYMS = ['TQQQ', 'SOXL', 'SOXS', 'QQQ', 'SOXX']
DAYS = [dt.date(y, m, 1) for y in (2023, 2024, 2025, 2026) for m in (3, 5, 7, 8, 10, 12)
        if dt.date(2023, 7, 17) <= dt.date(y, m, 1) <= dt.date(2026, 11, 6) and dt.date(y, m, 1).weekday() < 5]
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
ib = IB(); ib.connect('127.0.0.1', 7496, clientId=9731, readonly=True, timeout=20)
empty = 0
try:
    for sym in SYMS:
        for d in sorted(glob.glob(os.path.join(ROOT, sym, '*_*'))):
            exch, what = os.path.basename(d).split('_', 1)
            parts = [x for x in (pd.read_parquet(f) for f in glob.glob(os.path.join(d, '*.parquet'))) if len(x)]
            have = set(pd.to_datetime(pd.concat(parts).ts, utc=True)) if parts else set()
            c = Stock(sym, exch, 'USD')
            q = ib.qualifyContracts(c)
            if not q or q[0] is None: log('NOT QUALIFIED', sym, exch); empty += 1; continue
            for day in DAYS:
                p = os.path.join(d, f'gap_{day:%Y%m%d}.parquet')
                if os.path.exists(p): continue
                end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(12, 0)).strftime('%Y%m%d-12:00:00')
                b = []
                for attempt in range(3):
                    b = ib.reqHistoricalData(c, endDateTime=end, durationStr='2 D', barSizeSetting='5 mins',
                                             whatToShow=what, useRTH=False, formatDate=2, timeout=60)
                    if b: break
                    time.sleep(5)
                if not b:
                    log(sym, exch, what, day, 'EMPTY REPLY (nothing written)'); empty += 1; continue
                df = pd.DataFrame([dict(ts=x.date, open=x.open, high=x.high, low=x.low, close=x.close, volume=x.volume,
                                        wap=x.average, count=x.barCount) for x in b])
                new = df[~pd.to_datetime(df.ts, utc=True).isin(have)]
                if len(new):
                    new.to_parquet(p + '.part', index=False); os.replace(p + '.part', p)
                log(sym, exch, what, day, 'reply', len(df), 'new bars', len(new))
                time.sleep(0.5)
finally:
    ib.disconnect()
log('CORE DONE, empty replies:', empty)
sys.exit(1 if empty else 0)
