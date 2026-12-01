"""L-hist completeness check: bar COUNTS only (no prices read into any statistic).
Per symbol/what: RTH (09:30-15:55 ET) bars per ET date; report days != 78, missing weekdays, ext-hours counts."""
import glob, os, pandas as pd
R = os.path.expanduser('~/Data/tws_etf_hist')
for sym in ['TQQQ', 'SOXL', 'SOXS']:
    for what in ['TRADES', 'BID_ASK']:
        fs = sorted(glob.glob(f'{R}/{sym}/SMART_{what}/*.parquet'))
        ts = pd.concat([pd.read_parquet(f, columns=['ts']) for f in fs]).ts
        t = pd.to_datetime(ts, utc=True).drop_duplicates().dt.tz_convert('America/New_York').sort_values()
        d = t.dt.date; m = t.dt.hour * 60 + t.dt.minute
        rth = t[(m >= 570) & (m < 960)]
        c = rth.groupby(rth.dt.date).size()
        allc = t.groupby(d).size()
        wk = [x.date() for x in pd.bdate_range('2018-01-02', '2023-06-30')]
        miss = [x for x in wk if x not in c.index]
        odd = c[c != 78]
        print(f'{sym} {what}: files {len(fs)} bars {len(t)} days {len(c)} first {t.iloc[0]} last {t.iloc[-1]}')
        print('  weekdays without RTH bars:', len(miss), [str(x) for x in miss])
        print('  days with RTH != 78:', len(odd), {str(k): int(v) for k, v in odd.items()})
        print('  all-session bars/day quantiles:', allc.quantile([0, .01, .5, 1]).tolist())
