"""F-opt scope: TRAIN-ONLY readers (PROTOCOL 补充 2026-11-16). Proposers / panel builders use ONLY these.
Train = 2023-07-03 .. 2026-11-05 (inclusive). Everything before 2023-07-03 is the sealed test period: these
helpers refuse it. Validators write their own readers.

    from fopt_common import opt_files, read_opt, bars
    for day, path in opt_files('oi'): ...                 # daily kinds: 'oi', 'greeks_eod', 'underlying_1m', 'quote_1m_dte0', 'trade_quote_dte0'
    for day, exp, path in opt_files('trade_quote_w7'): ...  # windowed kinds: file name <tradeDate>_<expiration>
    df = read_opt(path)                                   # pandas, gz csv
    px = bars('TQQQ', 'BID_ASK')                          # 5-min bars from ~/Data/tws_etf incl. gap files, ET index (bar START)
Timing reminders: oi file of day D = OI at the D-1 close; greeks_eod of day D is stamped after D's close (use D-1 for
anything decided intraday on D). Underlying prices in ThetaData and bars are unadjusted for dividends; TWS bars are
split-adjusted.
"""
import os, glob
import pandas as pd

_ROOT = os.environ.get('MARKETDATA_DIR') or (
    r'G:\marketdata' if os.path.isdir(r'G:\marketdata\thetadata') else os.path.expanduser('~/Data')
)
TD = os.path.join(_ROOT, 'thetadata')
BARS = os.path.join(_ROOT, 'tws_etf')
LO, HI = pd.Timestamp('2023-07-03'), pd.Timestamp('2026-11-05')
CACHE = os.path.join(_ROOT, 'fopt_cache')                # derived panels go here (ThetaData licence: not in the repo)


def opt_files(kind, root='QQQ'):
    out = []
    for f in sorted(glob.glob(os.path.join(TD, root, kind, '*', '*.csv.gz'))):
        stem = os.path.basename(f)[:-7].split('_')
        day = pd.Timestamp(stem[0])
        if day < LO or day > HI:                          # time wall, both ends
            continue
        out.append((day, f) if len(stem) == 1 else (day, pd.Timestamp(stem[1]), f))
    return out


def read_opt(path, **kw):
    day = pd.Timestamp(os.path.basename(path)[:8])
    if day < LO or day > HI:
        raise ValueError('outside the F-opt training period')
    return pd.read_csv(path, **kw)


def bars(sym, what='TRADES'):
    parts = []
    for exch in ('SMART', 'OVERNIGHT'):
        fs = sorted(glob.glob(os.path.join(BARS, sym, f'{exch}_{what}', '*.parquet')))
        if not fs:
            continue
        d = pd.concat([pd.read_parquet(f) for f in fs if os.path.getsize(f) > 0], ignore_index=True)
        d['ts'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert('America/New_York')
        t = d['ts'].dt.hour * 60 + d['ts'].dt.minute
        ins = (t >= 240) & (t < 1200)
        d = d[ins] if exch == 'SMART' else d[~ins]
        d = d[(d['ts'].dt.tz_localize(None) >= LO) & (d['ts'].dt.tz_localize(None) < HI + pd.Timedelta(days=1))]
        d['exch'] = exch
        parts.append(d)
    d = pd.concat(parts).drop_duplicates('ts').sort_values('ts').set_index('ts')
    if what == 'BID_ASK':
        d = d.rename(columns={'open': 'bid', 'close': 'ask', 'high': 'max_ask', 'low': 'min_bid'})
        d['mid'] = (d['bid'] + d['ask']) / 2; d['half'] = (d['ask'] - d['bid']) / 2
    return d


if __name__ == '__main__':
    for k in ('oi', 'greeks_eod', 'underlying_1m', 'trade_quote_w7', 'quote_1m_w7', 'trade_quote_dte0'):
        fs = opt_files(k); print(k, len(fs), fs[0][0].date(), fs[-1][0].date())
    b = bars('TQQQ', 'BID_ASK'); print('TQQQ BID_ASK', len(b), b.index.min(), b.index.max())
