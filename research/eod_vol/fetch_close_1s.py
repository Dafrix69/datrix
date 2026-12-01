"""1-second bars 15:30:00-15:59:59 ET from TWS (read-only), newest day first, back until TWS stops serving.
Streams: SPX TRADES (index, Cboe 1/s dissemination) and ES MIDPOINT (front month, tradable).
Also SPX daily bars (official close) for the same span.
    ../spx_fly/.venv/bin/python fetch_close_1s.py --end 2026-11-24
Resumable; one 1800 S request per stream per day; pause keeps under 60 requests / 10 min."""
import argparse, datetime as dt, os, time
from zoneinfo import ZoneInfo
import pandas as pd
from ib_async import IB, Future, Index

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sec')
NY = ZoneInfo('America/New_York')
ROLLS = [(dt.date(2026, 9, 10), '202612'), (dt.date(2026, 6, 11), '202609'), (dt.date(2026, 3, 12), '202606'),
         (dt.date(2025, 12, 11), '202603'), (dt.date(2025, 9, 11), '202512'), (dt.date(2000, 1, 1), '202509')]
def es_month(d): return next(m for r, m in ROLLS if d >= r)

def main():
    p = argparse.ArgumentParser(); p.add_argument('--end', default='2026-11-24'); p.add_argument('--client-id', type=int, default=9771)
    p.add_argument('--max-days', type=int, default=200); p.add_argument('--pause', type=float, default=10.5); p.add_argument('--streams', default='SPX_TRADES,ES_MIDPOINT')
    a = p.parse_args()
    ib = IB(); ib.connect('127.0.0.1', 7496, clientId=a.client_id, readonly=True, timeout=20)
    errs = []; ib.errorEvent += lambda reqId, code, msg, c: errs.append((code, msg))
    spx = Index('SPX', 'CBOE'); ib.qualifyContracts(spx)
    es = {}
    daily = [] if 'SPX_TRADES' not in a.streams else ib.reqHistoricalData(spx, endDateTime='', durationStr='1 Y', barSizeSetting='1 day', whatToShow='TRADES', useRTH=True, formatDate=1)
    if daily: pd.DataFrame([(b.date, b.close) for b in daily], columns=['date', 'close']).to_parquet(os.path.join(OUT, 'spx_daily.parquet'))
    d, n, empty_run = dt.date.fromisoformat(a.end), 0, 0
    while n < a.max_days and empty_run < 4:
        if d.weekday() >= 5: d -= dt.timedelta(days=1); continue
        end_ts = dt.datetime.combine(d, dt.time(16, 0), NY).astimezone(dt.timezone.utc).strftime('%Y%m%d-%H:%M:%S')
        got_any = False
        for name, what in [tuple(x.split('_', 1)) for x in a.streams.split(',')]:
            path = os.path.join(OUT, (f'{name}_{d:%Y%m%d}' if what in ('TRADES', 'MIDPOINT') else f'{name}{what}_{d:%Y%m%d}') + '.parquet')
            if os.path.exists(path): got_any = True; continue
            if name == 'ES':
                mth = es_month(d)
                if mth not in es:
                    c = Future('ES', mth, 'CME', includeExpired=True); ib.qualifyContracts(c); es[mth] = c
                con = es[mth]
            else: con = spx
            for attempt in range(6):
                errs.clear()
                bars = ib.reqHistoricalData(con, endDateTime=end_ts, durationStr='1800 S', barSizeSetting='1 secs',
                                            whatToShow=what, useRTH=True, formatDate=2, timeout=90)
                pacing = any('pacing' in m.lower() for _, m in errs)
                if bars or not pacing: break
                print(d, name, 'pacing, wait 60s', flush=True); time.sleep(60)
            lo = dt.datetime.combine(d, dt.time(15, 30), NY)
            rows = [(b.date, b.open, b.high, b.low, b.close) for b in bars or [] if b.date >= lo]
            if len(rows) >= 1500:
                df = pd.DataFrame(rows, columns=['ts', 'open', 'high', 'low', 'close']).drop_duplicates('ts')
                df['ts'] = pd.to_datetime(df.ts, utc=True); df.to_parquet(path); got_any = True
                print(d, name, len(df), flush=True)
            else:
                print(d, name, 'EMPTY/short', len(rows), errs[-1:] if errs else '', flush=True)
            time.sleep(a.pause)
        empty_run = 0 if got_any else empty_run + 1
        n += 1; d -= dt.timedelta(days=1)
    ib.disconnect(); print('DONE', d, flush=True)

if __name__ == '__main__': main()
