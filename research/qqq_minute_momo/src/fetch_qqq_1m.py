"""QQQ 1 分钟 RTH K 线 (TRADES), 从 TWS 只读拉取。时间戳 = K 线开始时间 (ET, 不带时区)。
    ../spx_fly/.venv/bin/python src/fetch_qqq_1m.py 2022-11-01 2024-10-31
"""
import sys, os, datetime as dt, time
import pandas as pd
from ib_async import IB, Stock

lo, hi = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2])
ib = IB(); ib.connect('127.0.0.1', 7496, clientId=9771, readonly=True, timeout=20)
c = Stock('QQQ', 'SMART', 'USD'); ib.qualifyContracts(c)
end, parts = hi + dt.timedelta(days=1), []
while end > lo:
    bars = ib.reqHistoricalData(c, endDateTime=end.strftime('%Y%m%d 00:00:00 US/Eastern'), durationStr='10 D',
                                barSizeSetting='1 min', whatToShow='TRADES', useRTH=True, formatDate=1, timeout=120)
    if not bars: print('empty', end); break
    df = pd.DataFrame([(b.date, b.open, b.high, b.low, b.close, b.volume) for b in bars],
                      columns=['ts', 'open', 'high', 'low', 'close', 'volume'])
    df['ts'] = pd.to_datetime(df.ts).dt.tz_localize(None) if getattr(df.ts.dt, 'tz', None) is not None else pd.to_datetime(df.ts)
    parts.append(df); end = df.ts.min().date(); print(end, len(df), file=sys.stderr, flush=True); time.sleep(1)
ib.disconnect()
out = pd.concat(parts).drop_duplicates('ts').sort_values('ts')
out = out[(out.ts.dt.date >= lo) & (out.ts.dt.date <= hi)]
out.to_parquet(sys.argv[3] if len(sys.argv) > 3 else 'data/qqq_1m.parquet'); print('rows', len(out), 'days', out.ts.dt.date.nunique(), out.ts.min(), out.ts.max())
