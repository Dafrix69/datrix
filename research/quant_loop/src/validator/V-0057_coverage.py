"""V-0057 check (test period, counts only; no prices printed, no returns): TRADES 09:25 and BID_ASK 09:30/10:00/15:55 coverage."""
import glob, os, pandas as pd
NY = 'America/New_York'; WALL = pd.Timestamp('2025-11-03 20:00', tz=NY); END = pd.Timestamp('2026-11-07', tz=NY)
for s in ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']:
    out = []
    for w in ['TRADES', 'BID_ASK']:
        fs = sorted(glob.glob(os.path.expanduser(f'~/Data/tws_etf/{s}/SMART_{w}/*.parquet')))
        d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0]).drop_duplicates('ts')
        d['ts'] = pd.to_datetime(d.ts, utc=True).dt.tz_convert(NY); d = d[(d.ts >= WALL) & (d.ts < END)]
        hm = d.ts.dt.strftime('%H:%M'); day = d.ts.dt.tz_localize(None).dt.normalize()
        if w == 'TRADES':
            out.append(f'TRADES rth days {day[(hm >= "09:30") & (hm < "16:00")].nunique()}, with 09:25 bar {int((hm == "09:25").sum())}')
        else:
            row = []
            for t in ['09:30', '10:00', '15:55']:
                x = d[hm == t]; ok = (x.open > 0) & (x.close >= x.open) & ((x.close - x.open) / (x.close + x.open) <= 0.02)
                row.append(f'{t}: {len(x)} bars, ok {int(ok.sum())}')
            out.append('BID_ASK ' + '; '.join(row))
    print(s, ' | '.join(out))
