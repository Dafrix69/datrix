"""F-opt band factors G6/G7: signed delta flow in 5-min buckets from trade_quote_w7 (DTE 1-7, main) and
trade_quote_dte0 (report only). Sign = trade price vs its own same-record NBBO mid. Delta = BS (r=0) with the
contract's D-1 EOD implied vol and the QQQ price of the trade's minute. Spec: proposals/F-opt_train.md §3 G6/G7.
Output ~/Data/fopt_cache/flow_5m.parquet"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from collections import defaultdict
from multiprocessing import Pool
from scipy.special import ndtr
from fopt_common import opt_files, read_opt, LO, HI, CACHE

FG = dict(opt_files('greeks_eod')); FU = dict(opt_files('underlying_1m'))
W7 = defaultdict(list)
for d, e, f in opt_files('trade_quote_w7'):
    W7[d].append(f)
D0 = dict(opt_files('trade_quote_dte0'))
DAYS = sorted(FG)
DAYS = [d for d in DAYS if LO <= d <= HI]          # time wall: train = 2023-07-03 .. 2026-11-05
COLS = ['expiration', 'strike', 'right', 'trade_timestamp', 'condition', 'size', 'price', 'bid', 'ask']
HOUR = 1 / (365 * 24)


def one(i):
    D = DAYS[i]
    if i == 0:
        return None
    g = read_opt(FG[DAYS[i - 1]], usecols=['expiration', 'strike', 'right', 'implied_vol'])
    g = g[(g.implied_vol > 0.01) & (g.implied_vol <= 3)]
    u = read_opt(FU[D], usecols=['timestamp', 'underlying_price'])
    u = u[u.underlying_price > 0]
    um = pd.Series(u.underlying_price.values, index=(u.timestamp.str[11:13].astype(int) * 60 + u.timestamp.str[14:16].astype(int)).values)
    um = um.reindex(range(570, 961)).ffill().bfill()
    parts = []
    for band, files in (('w7', W7.get(D, [])), ('dte0', [D0[D]] if D in D0 else [])):
        for f in files:
            t = read_opt(f, usecols=COLS, engine='pyarrow')
            if not len(t):
                continue
            t['expiration'] = t.expiration.astype(str); t['right'] = t.right.astype(str)
            ts = pd.to_datetime(t.trade_timestamp)
            assert (ts.dt.normalize() == D).all()
            t['sec'] = (ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second).values
            t = t[(t.sec >= 34200) & (t.sec < 57600) & (t['size'] > 0)]
            n_all = len(t)
            t = t[(t.bid > 0) & (t.ask > t.bid)].copy()
            t['n_badq'] = 0
            mid = (t.bid + t.ask) / 2
            t['q'] = np.sign(t.price - mid)
            # sigma: own contract D-1 IV, else nearest strike same expiry & right
            t = t.merge(g, on=['expiration', 'strike', 'right'], how='left')
            miss = t.implied_vol.isna()
            if miss.any():
                for (e, r), idx in t[miss].groupby(['expiration', 'right']).groups.items():
                    ge = g[(g.expiration == e) & (g.right == r)].sort_values('strike')
                    if len(ge):
                        j = np.abs(ge.strike.values[None, :] - t.loc[idx, 'strike'].values[:, None]).argmin(1)
                        t.loc[idx, 'implied_vol'] = ge.implied_vol.values[j]
            n_nosig = int(t.implied_vol.isna().sum())
            t = t[t.implied_vol.notna()]
            S = um.reindex(t.sec.values // 60).values
            exp = pd.to_datetime(t.expiration.astype(str))
            T = np.maximum(((exp - D).dt.days.values * 86400 + 57600 - t.sec.values) / (365 * 86400.0), HOUR)
            s = t.implied_vol.values
            d1 = (np.log(S / t.strike.values) + 0.5 * s * s * T) / (s * np.sqrt(T))
            delta = np.where(t.right.values == 'CALL', ndtr(d1), ndtr(d1) - 1)
            t['fd'] = t.q.values * delta * t['size'].values * 100
            t['absd'] = np.abs(delta) * t['size'].values * 100
            t['signed'] = t.q.values != 0
            t['multi'] = (t.condition >= 130) & (t.condition <= 145)
            t['b5'] = (t.sec // 300) * 5
            a = t.groupby(['b5', 'multi']).agg(F=('fd', 'sum'), absd=('absd', 'sum'), vol=('size', 'sum'), n=('size', 'size'),
                                               vol_signed=('size', lambda x: x[t.loc[x.index, 'signed']].sum())).reset_index()
            a['band'] = band; a['date'] = D; a['n_all'] = n_all; a['n_nosig'] = n_nosig
            parts.append(a)
    if not parts:
        return None
    x = pd.concat(parts)
    return x.groupby(['date', 'band', 'multi', 'b5'], as_index=False).agg(F=('F', 'sum'), absd=('absd', 'sum'), vol=('vol', 'sum'), n=('n', 'sum'),
                                                                        vol_signed=('vol_signed', 'sum'), n_all=('n_all', 'sum'), n_nosig=('n_nosig', 'sum'))


if __name__ == '__main__':
    if len(sys.argv) > 1:
        print(one(DAYS.index(pd.Timestamp(sys.argv[1]))).head(20).to_string()); sys.exit()
    with Pool(9) as p:
        rows = [r for r in p.imap_unordered(one, range(len(DAYS)), chunksize=4) if r is not None]
    df = pd.concat(rows).sort_values(['date', 'band', 'multi', 'b5'])
    df.to_parquet(os.path.join(CACHE, 'flow_5m.parquet'))
    print(len(df), df.date.nunique()); print(df.groupby(['band', 'multi'])[['vol', 'vol_signed', 'n', 'n_nosig']].sum())
