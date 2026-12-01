"""F-opt G9: ATM straddle IV at 09:35 and 11:55 from quote_1m_w7, furthest expiry in the w7 band (DTE 1-7).
Spec: proposals/F-opt_train.md §3 G9. Output ~/Data/fopt_cache/iv_am.parquet"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from multiprocessing import Pool
from scipy.special import ndtr
from scipy.optimize import brentq
from fopt_common import opt_files, read_opt, LO, HI, CACHE

FU = dict(opt_files('underlying_1m'))
FQ = {}
for d, e, f in opt_files('quote_1m_w7'):
    if d not in FQ or e > FQ[d][0]:
        FQ[d] = (e, f)
DAYS = sorted(FQ)
DAYS = [d for d in DAYS if LO <= d <= HI]          # time wall: train = 2023-07-03 .. 2026-11-05


def straddle(S, K, T, s):
    d1 = (np.log(S / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    c = S * ndtr(d1) - K * ndtr(d2)
    return 2 * c - S + K


def one(D):
    E, f = FQ[D]; out = {'date': D, 'iv_exp': E, 'iv_dte': (E - D).days}
    u = read_opt(FU[D], usecols=['timestamp', 'underlying_price'])
    q = read_opt(f, usecols=['strike', 'right', 'timestamp', 'bid', 'ask'], engine='pyarrow')
    ts = pd.to_datetime(q.timestamp); q['hm'] = ts.dt.strftime('%H:%M'); q['right'] = q.right.astype(str)
    for hm, tag, secs in (('09:35', '0935', 9 * 3600 + 35 * 60), ('11:55', '1155', 11 * 3600 + 55 * 60)):
        r = u[u.timestamp.str[11:16] == hm]
        if not len(r) or not r.underlying_price.iloc[0] > 0:
            continue
        S = float(r.underlying_price.iloc[0]); out['S_' + tag] = S
        x = q[(q.hm == hm) & (q.bid > 0) & (q.ask > q.bid)]
        x = x.assign(mid=(x.bid + x.ask) / 2).pivot_table(index='strike', columns='right', values='mid').dropna()
        if 'CALL' not in x or 'PUT' not in x:
            continue
        lo = x.index[x.index <= S]; hi = x.index[x.index > S]
        if not len(lo) or not len(hi):
            continue
        k1, k2 = lo.max(), hi.min()
        T = ((E - D).days * 86400 + 57600 - secs) / (365 * 86400.0)
        ivs = []
        for k in (k1, k2):
            p = x.loc[k, 'CALL'] + x.loc[k, 'PUT']
            try:
                ivs.append(brentq(lambda s: straddle(S, k, T, s) - p, 0.01, 3.0))
            except ValueError:
                ivs.append(np.nan)
        w = (S - k1) / (k2 - k1)
        out['iv_' + tag] = ivs[0] * (1 - w) + ivs[1] * w; out['k1_' + tag] = k1; out['k2_' + tag] = k2
    return out


if __name__ == '__main__':
    if len(sys.argv) > 1:
        print(one(pd.Timestamp(sys.argv[1]))); sys.exit()
    with Pool(5) as p:
        rows = p.map(one, DAYS, chunksize=4)
    df = pd.DataFrame(rows).set_index('date').sort_index()
    df.to_parquet(os.path.join(CACHE, 'iv_am.parquet'))
    print(df.describe().T.to_string())
