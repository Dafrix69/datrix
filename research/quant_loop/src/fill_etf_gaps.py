"""Fill the day-1 gaps in ~/Data/tws_etf (2026-11-10).

fetch_etf_tws.py / fetch_etf_tws2.py asked for '1 M' ending on the 1st of the next month at 00:00 UTC; TWS treats
'1 M' as 30 days, so in 31-day months the first UTC day (overnight session ending that morning + the SMART day)
is missing or partial. Found by the L-etf session (TQQQ SMART_TRADES) and confirmed on all 80 series.

For each series and each 1st of a 31-day month that is a weekday in 2023-07-17 .. 2026-11-06, request '2 D' of 5-min
bars ending the next day 12:00 UTC and keep only bars whose timestamp is not already in the series.
Output: <SYM>/<EXCH>_<WHAT>/gap_<YYYYMMDD>.parquet (same columns as the month files). readonly=True, no orders.
"""
import os, glob, time, datetime as dt
import pandas as pd
from ib_async import IB, Stock

ROOT = os.path.expanduser('~/Data/tws_etf')
DAYS = [dt.date(y, m, 1) for y in (2023, 2024, 2025, 2026) for m in (3, 5, 7, 8, 10, 12)
        if dt.date(2023, 7, 17) <= dt.date(y, m, 1) <= dt.date(2026, 11, 6) and dt.date(y, m, 1).weekday() < 5]

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

ib = IB(); ib.connect('127.0.0.1', 7496, clientId=9728, readonly=True, timeout=20)
try:
    for d in sorted(glob.glob(os.path.join(ROOT, '*', '*_*'))):
        sym = d.split('/')[-2]; exch, what = os.path.basename(d).split('_', 1)
        parts = [x for x in (pd.read_parquet(f) for f in glob.glob(os.path.join(d, '*.parquet'))) if len(x)]
        have = set(pd.to_datetime(pd.concat(parts).ts, utc=True)) if parts else set()
        c = Stock(sym, exch, 'USD')
        q = ib.qualifyContracts(c)
        if not q or q[0] is None: log('not qualified', sym, exch); continue
        for day in DAYS:
            p = os.path.join(d, f'gap_{day:%Y%m%d}.parquet')
            if os.path.exists(p) or os.path.exists(p + '.none'): continue
            end = (dt.datetime.combine(day + dt.timedelta(days=1), dt.time(12, 0))).strftime('%Y%m%d-12:00:00')
            b = []
            for attempt in range(3):
                b = ib.reqHistoricalData(c, endDateTime=end, durationStr='2 D', barSizeSetting='5 mins',
                                         whatToShow=what, useRTH=False, formatDate=2, timeout=120)
                if b: break
                time.sleep(5)
            df = pd.DataFrame([dict(ts=x.date, open=x.open, high=x.high, low=x.low, close=x.close, volume=x.volume,
                                    wap=x.average, count=x.barCount) for x in b])
            if len(df):
                df = df[~pd.to_datetime(df.ts, utc=True).isin(have)]
            if len(df):
                df.to_parquet(p + '.part', index=False); os.replace(p + '.part', p)
            else:
                open(p + '.none', 'w').close()
            log(sym, exch, what, day, 'new bars', len(df))
            time.sleep(0.3)
finally:
    ib.disconnect()
log('ALL DONE')
