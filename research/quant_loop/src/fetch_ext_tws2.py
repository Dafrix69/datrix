"""Read-only TWS pull for the E-ext study (P-0031), second method (2026-11-10).

Why: the first method (fetch_ext_tws.py, 6-month 5-min requests for every name-year) runs at ~80 s per request
(~1600 requests, ~35 h). This one gets the same trigger set from far fewer bars:

  A. per name and pool span: daily RTH TRADES bars (prefilter close) and 30-min TRADES bars, useRTH=0 (04:00-20:00 ET);
  B. candidate day t = some extended-hours 30-min bar after t's close (t 16:00-20:00, or next trading day t1 04:00-09:30)
     has high >= 1.045 x t's TWS daily close;
  C1. for each candidate: 5-min TRADES, '2 D' ending t1 20:00 ET (covers t and t1, 04:00-20:00);
  C2. 5-min BID_ASK for the same window only where some ext 5-min close >= 1.045 x TWS close.
  (First run 14:50-15:20 used 1.03 and fetched BID_ASK for every candidate: those extra files are kept, unused.)

Trigger rule (PROTOCOL E-ext): first ext 5-min bar whose CLOSE >= 1.05 x official close. That bar's close <= the high of
the 30-min bar holding it, so every trigger day is a candidate as long as the TWS daily close is within ~0.45 % of the
official close (checked afterwards against greeks_eod; mismatches listed in candidates.csv by the proposer/validator).

Output ~/Data/tws_ext/<SYM>/{D1_RTH,M30_TRADES}/<chunk end>.parquet, ~/Data/tws_ext/<SYM>/EVT_{TRADES,BID_ASK}/<t1>.parquet,
~/Data/tws_ext/candidates.csv, ~/Data/tws_ext/unavailable.csv. Resumable. readonly=True, no orders. No bar is analysed here.
"""
import os, asyncio, time, datetime as dt
import pandas as pd
from zoneinfo import ZoneInfo
from ib_async import IB, Stock

ET = ZoneInfo('America/New_York')
OUT = os.path.expanduser('~/Data/tws_ext')
U = os.path.expanduser('~/Developer/ibkr/work/datrix-qt/research/call_spread_edge/universe')
POOLS = [('20181031', 'UNIVERSE_20181031.txt'), ('20191031', 'UNIVERSE_20191031.txt'), ('20201030', 'UNIVERSE_20201030.txt'),
         ('20211029', 'UNIVERSE_20211029.txt'), ('20221031', 'UNIVERSE_20221031.txt'), ('20231031', 'UNIVERSE_20231031.txt'),
         ('20241031', 'UNIVERSE.txt')]
ENDS = [p[0] for p in POOLS[1:]] + ['20261107']
ALIAS = {'SQ': 'XYZ', 'OSTK': 'BYON'}
PREF = 1.045
CONC = 4

def d8(s): return dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))

spans = {}
for (d, f), e in zip(POOLS, ENDS):
    for s in open(os.path.join(U, f)).read().replace('\n', ',').split(','):
        s = s.strip()
        if s: spans.setdefault(s, []).append((d8(d) - dt.timedelta(days=5), d8(e)))

def log(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)

def utc_end(day, hour=0):
    return dt.datetime.combine(day, dt.time(hour, 0), ET).astimezone(dt.timezone.utc).strftime('%Y%m%d-%H:%M:%S')

async def hist(ib, sem, c, end, dur, bs, what, rth):
    async with sem:
        for attempt in range(4):
            try:
                b = await ib.reqHistoricalDataAsync(c, endDateTime=end, durationStr=dur, barSizeSetting=bs, whatToShow=what,
                                                   useRTH=rth, formatDate=2, timeout=300)
            except Exception as ex:
                log('EXC', c.symbol, bs, what, end, repr(ex)); b = None
            if b: return b
            await asyncio.sleep(15 * (attempt + 1))
        return []

def save(bars, p, cols=('open', 'high', 'low', 'close', 'volume')):
    df = pd.DataFrame([dict(ts=x.date, **{k: getattr(x, k) for k in cols}, count=x.barCount) for x in bars])
    df.to_parquet(p + '.part', index=False); os.replace(p + '.part', p)
    return df

async def one(ib, sem, sym, sp, cand_rows, bad):
    tws = ALIAS.get(sym, sym)
    c = Stock(tws, 'SMART', 'USD')
    q = await ib.qualifyContractsAsync(c)
    if not q or q[0] is None:
        bad.append(dict(sym=sym, tws=tws, why='not qualified')); log('UNAVAILABLE', sym); return
    base = os.path.join(OUT, sym)
    for sub in ('D1_RTH', 'M30_TRADES', 'EVT_TRADES', 'EVT_BID_ASK'): os.makedirs(os.path.join(base, sub), exist_ok=True)
    for a, b in sp:
        # A1 daily RTH closes, span + 10 days so t1 exists for the last day
        bend = b + dt.timedelta(days=10)
        p = os.path.join(base, 'D1_RTH', bend.strftime('%Y%m%d') + '.parquet')
        if os.path.exists(p): d1 = pd.read_parquet(p)
        else:
            yrs = (bend - a).days // 365 + 1
            d1 = save(await hist(ib, sem, c, utc_end(bend), f'{yrs} Y', '1 day', 'TRADES', True), p)
        if d1.empty: bad.append(dict(sym=sym, tws=tws, why=f'no daily bars {a}..{b}')); log('NO DAILY', sym, a, b); continue
        d1['day'] = pd.to_datetime(d1.ts).dt.date
        d1 = d1[(d1.day >= a)].sort_values('day').reset_index(drop=True)
        # A2 30-min ext bars in 360-day chunks
        m30 = []
        end = bend
        while end > a:
            p = os.path.join(base, 'M30_TRADES', end.strftime('%Y%m%d') + '.parquet')
            if os.path.exists(p): m30.append(pd.read_parquet(p))
            else:
                df = save(await hist(ib, sem, c, utc_end(end), '1 Y', '30 mins', 'TRADES', False), p)
                log(sym, 'M30', end, len(df)); m30.append(df)
            end = end - dt.timedelta(days=360)
        m = pd.concat(m30, ignore_index=True) if m30 else pd.DataFrame()
        if m.empty: bad.append(dict(sym=sym, tws=tws, why=f'no 30-min bars {a}..{b}')); continue
        m['et'] = pd.to_datetime(m.ts, utc=True).dt.tz_convert(ET)
        m = m.drop_duplicates('et')
        m['day'] = m.et.dt.date; m['hm'] = m.et.dt.hour * 100 + m.et.dt.minute
        post = m[m.hm >= 1600].groupby('day').high.max()
        pre = m[m.hm < 930].groupby('day').high.max()
        days = list(d1.day)
        for i in range(len(days) - 1):
            t, t1 = days[i], days[i + 1]
            if t > b: break
            C = d1.close.iat[i]
            hs = [h for h in (post.get(t), pre.get(t1)) if h is not None and h == h]
            hi = max(hs) if hs else None
            if hi is None or not (hi >= PREF * C): continue
            # stage C1: 5-min TRADES for every 30-min candidate
            p = os.path.join(base, 'EVT_TRADES', t1.strftime('%Y%m%d') + '.parquet')
            if os.path.exists(p): ev = pd.read_parquet(p)
            else:
                ev = save(await hist(ib, sem, c, utc_end(t1, 20), '2 D', '5 mins', 'TRADES', False), p)
                await asyncio.sleep(0.5)
            # stage C2: BID_ASK only where some ext 5-min CLOSE reaches PREF x TWS close (superset of the 1.05 x official trigger)
            mx5 = None
            if not ev.empty:
                e = ev.assign(et=pd.to_datetime(ev.ts, utc=True).dt.tz_convert(ET))
                e['day'] = e.et.dt.date; e['hm'] = e.et.dt.hour * 100 + e.et.dt.minute
                x = e[((e.day == t) & (e.hm >= 1600)) | ((e.day == t1) & (e.hm < 930))]
                mx5 = x.close.max() if len(x) else None
            trig = mx5 is not None and mx5 >= PREF * C
            cand_rows.append(dict(sym=sym, t=t, t1=t1, close_tws=C, ext_high30=hi, ext_close5_max=mx5, bidask=trig, pool_span=f'{a}..{b}'))
            if trig:
                p = os.path.join(base, 'EVT_BID_ASK', t1.strftime('%Y%m%d') + '.parquet')
                if not os.path.exists(p):
                    save(await hist(ib, sem, c, utc_end(t1, 20), '2 D', '5 mins', 'BID_ASK', False), p)
                    await asyncio.sleep(0.5)
        log(sym, 'span', a, b, 'candidates so far', len(cand_rows))

async def main():
    ib = IB(); await ib.connectAsync('127.0.0.1', 7496, clientId=9729, readonly=True, timeout=20)
    sem = asyncio.Semaphore(CONC)
    cand_rows, bad = [], []
    try:
        names = sorted(spans)
        for i in range(0, len(names), CONC):
            await asyncio.gather(*[one(ib, sem, s, spans[s], cand_rows, bad) for s in names[i:i + CONC]])
            pd.DataFrame(cand_rows).to_csv(os.path.join(OUT, 'candidates.csv'), index=False)
            log('names done', min(i + CONC, len(names)), '/', len(names))
    finally:
        ib.disconnect()
        pd.DataFrame(cand_rows).to_csv(os.path.join(OUT, 'candidates.csv'), index=False)
        pd.DataFrame(bad).to_csv(os.path.join(OUT, 'unavailable.csv'), index=False)
    log('ALL DONE')

asyncio.run(main())
