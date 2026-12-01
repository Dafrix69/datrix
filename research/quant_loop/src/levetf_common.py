"""L-etf scope shared loader for PROPOSERS (validators re-implement their own; do not import this there).
Pure I/O: stitches ~/Data/tws_etf/<SYM>/{SMART,OVERNIGHT}_{TRADES,BID_ASK}/*.parquet into one 5-min frame,
applies the L-etf time wall as the FIRST step after reading (PROTOCOL.md, 补充 2026-11-10).

    from levetf_common import load_bars
    px = load_bars('TQQQ', 'TRADES')    # train only; columns open high low close volume wap count sess
    ba = load_bars('TQQQ', 'BID_ASK')   # bid = time-avg bid, ask = time-avg ask, mid, half (half-spread), max_ask, min_bid

Index = bar START, tz America/New_York. sess: 'ON' 20:00-03:50, 'PRE' 04:00-09:25, 'RTH' 09:30-15:55, 'POST' 16:00-19:55.
cycle = the 24 h cycle label (date of the RTH session the bar belongs to; bars >= 20:00 ET belong to the NEXT calendar day).
"""
import os, glob
import pandas as pd

ROOT = os.path.expanduser('~/Data/tws_etf')
WALL = pd.Timestamp('2025-11-03 20:00', tz='America/New_York')   # entry < WALL = train
END = pd.Timestamp('2026-11-07 00:00', tz='America/New_York')


def _read(sym, exch, what):
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'{exch}_{what}', '*.parquet')))
    if not fs:
        return pd.DataFrame()
    d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
    if d.empty:
        return d
    d['ts'] = pd.to_datetime(d['ts'], utc=True)
    return d.drop_duplicates('ts').sort_values('ts')


def load_bars(sym, what='TRADES', split='train'):
    """split: 'train' (default) keeps bars with start < WALL. 'test' is for the validator's own code only;
    this loader refuses it so a proposer cannot read the test period by accident."""
    if split != 'train':
        raise ValueError('levetf_common is train-only; validators write their own loader')
    parts = []
    for exch in ('SMART', 'OVERNIGHT'):
        d = _read(sym, exch, what)
        if d.empty:
            continue
        d = d[d['ts'] < WALL.tz_convert('UTC')]            # time wall: first step after reading
        d['exch'] = exch
        parts.append(d)
    if not parts:
        raise FileNotFoundError(f'{sym} {what}: no data')
    d = pd.concat(parts, ignore_index=True)
    d['ts'] = d['ts'].dt.tz_convert('America/New_York')
    t = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    # keep each venue only in its own window (SMART 04:00-20:00, OVERNIGHT 20:00-03:50)
    in_smart = (t >= 240) & (t < 1200)
    d = d[((d['exch'] == 'SMART') & in_smart) | ((d['exch'] == 'OVERNIGHT') & ~in_smart)].copy()
    t = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    d['sess'] = 'ON'
    d.loc[(t >= 240) & (t < 570), 'sess'] = 'PRE'
    d.loc[(t >= 570) & (t < 960), 'sess'] = 'RTH'
    d.loc[(t >= 960) & (t < 1200), 'sess'] = 'POST'
    d['cycle'] = (d['ts'] + pd.Timedelta(hours=4)).dt.normalize().dt.tz_localize(None)
    d = d.drop_duplicates('ts').sort_values('ts').set_index('ts')
    if what == 'BID_ASK':
        d = d.rename(columns={'open': 'bid', 'close': 'ask', 'high': 'max_ask', 'low': 'min_bid'})
        d['mid'] = (d['bid'] + d['ask']) / 2
        d['half'] = (d['ask'] - d['bid']) / 2
        return d[['bid', 'ask', 'mid', 'half', 'max_ask', 'min_bid', 'sess', 'cycle', 'exch']]
    return d[['open', 'high', 'low', 'close', 'volume', 'wap', 'count', 'sess', 'cycle', 'exch']]


if __name__ == '__main__':
    import sys
    for s in sys.argv[1:] or ['TQQQ']:
        for w in ('TRADES', 'BID_ASK'):
            try:
                d = load_bars(s, w)
            except FileNotFoundError as e:
                print(e); continue
            print(s, w, len(d), d.index.min(), d.index.max(), d.groupby('sess').size().to_dict(), 'cycles', d['cycle'].nunique())
