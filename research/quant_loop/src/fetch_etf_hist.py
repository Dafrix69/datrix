"""L-hist pull (2026-11-16): TQQQ SOXL SOXS, SMART (useRTH=0, 04:00-20:00 ET), 5-min TRADES + BID_ASK,
2018-01-02 .. 2023-06-30 ONLY (PROTOCOL 补充 2026-11-16; the 2010-2017 block stays sealed: do not widen START).
Output ~/Data/tws_etf_hist/<SYM>/SMART_<WHAT>/<chunk-end YYYYMMDD>.parquet  -- NOT under ~/Data/tws_etf.
Chunks: '1 M' (= 30 days in TWS) ending every 28 days -> 2-day overlap, dedupe on ts when reading.
A failed / empty request writes nothing. Resumable. Read-only, no orders.
"""
import os, sys, time, datetime as dt
import pandas as pd
from ib_async import IB, Stock
OUT = os.path.expanduser('~/Data/tws_etf_hist')
SYMS = ['TQQQ', 'SOXL', 'SOXS']
START, END = dt.date(2018, 1, 1), dt.date(2023, 7, 1)          # bars kept: START <= ET date < END
def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
ends = []
e = END
while e > START:
    ends.append(e); e -= dt.timedelta(days=28)
ib = IB(); ib.connect('127.0.0.1', 7496, clientId=9733, readonly=True, timeout=20)
empty = 0
try:
    for what in ('TRADES', 'BID_ASK'):
        for sym in SYMS:
            c = Stock(sym, 'SMART', 'USD')
            if not ib.qualifyContracts(c): log('NOT QUALIFIED', sym); empty += 1; continue
            d = os.path.join(OUT, sym, 'SMART_' + what); os.makedirs(d, exist_ok=True)
            for e in ends:
                p = os.path.join(d, e.strftime('%Y%m%d') + '.parquet')
                if os.path.exists(p): continue
                end = dt.datetime.combine(e, dt.time(12, 0)).strftime('%Y%m%d-12:00:00')     # 12:00 UTC of chunk end
                b = []
                for attempt in range(3):
                    b = ib.reqHistoricalData(c, endDateTime=end, durationStr='1 M', barSizeSetting='5 mins',
                                             whatToShow=what, useRTH=False, formatDate=2, timeout=120)
                    if b: break
                    time.sleep(11)
                if not b: log(sym, what, e, 'EMPTY REPLY (nothing written)'); empty += 1; continue
                df = pd.DataFrame([dict(ts=x.date, open=x.open, high=x.high, low=x.low, close=x.close, volume=x.volume,
                                        wap=x.average, count=x.barCount) for x in b])
                t = pd.to_datetime(df.ts, utc=True).dt.tz_convert('America/New_York')
                df = df[(t.dt.date >= START) & (t.dt.date < END)]
                df.to_parquet(p + '.part', index=False); os.replace(p + '.part', p)
                log(sym, what, e, len(df), str(df.ts.iloc[0])[:16] if len(df) else '-')
                time.sleep(10.5)
finally:
    ib.disconnect()
log('HIST DONE, empty replies:', empty)
sys.exit(1 if empty else 0)
