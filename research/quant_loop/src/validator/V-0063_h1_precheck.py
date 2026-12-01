"""V-0063 H1 data-integrity pre-check (run before the single scoring run; declared in V-0063.md section 0).
No strategy return or window return is computed. Reads only:
  - duplicate / conflicting ts across overlapping chunks;
  - availability of the fill bars (12:00, 14:00, 16:00, 16:05, 19:55) by symbol x year: missing, bid <= 0, half/mid > 2 %;
  - same-bar TRADES close / BID_ASK mid at 11:55 and 15:55 (split-adjustment consistency between the two series);
  - split-like discontinuities: previous RTH last close -> next RTH first open ratio outside [0.5, 2.0] (prints date + ratio only);
  - share of RTH TRADES volume after 13:00 per day (off-calendar early closes) and on the HALF days.
"""
import os, glob, re
import numpy as np, pandas as pd
ROOT = os.path.expanduser('~/Data/tws_etf_hist'); TZ = 'America/New_York'
QL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
blk = open(os.path.join(QL, 'data', 'lhist_calendar.md'), encoding='utf-8').read().split('## §4')[1]
ns = {}; exec(re.search(r'```python\n(.*?)```', blk, re.S).group(1), {}, ns)
HALF = pd.to_datetime(ns['HALF'])
T_LO, T_HI = pd.Timestamp('2018-01-02', tz=TZ), pd.Timestamp('2023-07-01', tz=TZ)


def load(sym, what):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'SMART_{what}', '*.parquet')))
    d = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(TZ)
    d = d[(d['ts'] >= T_LO) & (d['ts'] < T_HI)]
    dup = int(d.duplicated('ts').sum())
    conf = int((d.groupby('ts')[['open', 'high', 'low', 'close']].nunique() > 1).any(axis=1).sum())
    d = d.drop_duplicates('ts', keep='last').sort_values('ts')
    d['mins'] = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    d = d[(d['mins'] >= 240) & (d['mins'] < 1200)].copy()
    d['day'] = d['ts'].dt.tz_localize(None).dt.normalize(); d['hm'] = d['ts'].dt.strftime('%H:%M')
    return d, dup, conf


for s in ['TQQQ', 'SOXL', 'SOXS']:
    tr, d1, c1 = load(s, 'TRADES'); ba, d2, c2 = load(s, 'BID_ASK')
    print(f'\n### {s}: TRADES bars {len(tr)} dup {d1} conflicting {c1} | BID_ASK bars {len(ba)} dup {d2} conflicting {c2}')
    rth = tr[(tr['mins'] >= 570) & (tr['mins'] < 960)]
    days = pd.DatetimeIndex(sorted(rth['day'].unique()))
    bid = ba.pivot_table(index='day', columns='hm', values='open', aggfunc='first').reindex(days)
    ask = ba.pivot_table(index='day', columns='hm', values='close', aggfunc='first').reindex(days)
    rows = []
    for hm in ('12:00', '14:00', '16:00', '16:05', '19:55'):
        b, a = bid.get(hm, pd.Series(np.nan, index=days)), ask.get(hm, pd.Series(np.nan, index=days))
        mid = (a + b) / 2; hf = (a - b) / 2
        for y in sorted(set(days.year)):
            m = days.year == y
            rows.append(dict(hm=hm, year=y, days=int(m.sum()), missing=int(b[m].isna().sum()), bid_le0=int((b[m] <= 0).sum()),
                             wide=int((hf[m] / mid[m] > 0.02).sum()), neg=int((hf[m] < 0).sum()),
                             half_bp_med=round(float((hf[m] / mid[m]).median() * 1e4), 2)))
    print(pd.DataFrame(rows).pivot_table(index='year', columns='hm', values=['missing', 'bid_le0', 'wide', 'neg', 'half_bp_med']).to_string())
    cl = rth.pivot_table(index='day', columns='hm', values='close', aggfunc='first')
    for hm in ('11:55', '15:55'):
        mid = (bid[hm] + ask[hm]) / 2; r = (cl[hm] / mid).dropna()
        print(f'  same-bar {hm} TRADES close / BID_ASK mid: min {r.min():.4f} max {r.max():.4f} n {len(r)} >2% off {int(((r - 1).abs() > 0.02).sum())}')
    first_open = rth.groupby('day')['open'].first(); last_close = rth.groupby('day')['close'].last()
    j = (first_open / last_close.shift(1)).dropna()
    sp = j[(j < 0.5) | (j > 2.0)]
    print('  split-like overnight discontinuities (ratio outside [0.5, 2]):', {str(k.date()): round(v, 3) for k, v in sp.items()} or 'none')
    rv = rth.groupby('day')['volume'].sum(); av = rth[rth['mins'] >= 780].groupby('day')['volume'].sum().reindex(rv.index).fillna(0)
    sh = (av / rv)
    print('  after-13:00 volume share: median %.3f; HALF days %s' % (sh.median(), {str(k.date()): round(v, 3) for k, v in sh.reindex(HALF).items()}))
    lo = sh[(sh < 0.15) & ~sh.index.isin(HALF)]
    print('  non-HALF days with after-13:00 share < 0.15:', {str(k.date()): round(v, 3) for k, v in lo.items()} or 'none')
    nrth = rth.groupby('day').size(); print('  RTH TRADES bars/day != 78:', int((nrth != 78).sum()), '| days', len(days))
