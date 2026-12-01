"""F-opt daily factors (OI + D-1 EOD greeks): G1 GEX, G4 flip state @11:55, G5 walls @11:55, G8 w7 share,
G10 skew, G11 K* @15:25, IV30. Spec: proposals/F-opt_train.md §3. Output ~/Data/fopt_cache/daily.parquet"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from multiprocessing import Pool
from scipy.stats import norm
from fopt_common import opt_files, read_opt, LO, HI, CACHE

FO = dict(opt_files('oi')); FG = dict(opt_files('greeks_eod')); FU = dict(opt_files('underlying_1m'))
DAYS = sorted(FO)
DAYS = [d for d in DAYS if LO <= d <= HI]          # time wall: train = 2023-07-03 .. 2026-11-05
HOUR = 1 / (365 * 24)


def bs_gamma(x, K, T, s):
    d1 = (np.log(x / K) + 0.5 * s * s * T) / (s * np.sqrt(T))
    return norm.pdf(d1) / (x * s * np.sqrt(T))


def spot_at(u, hhmm):
    r = u[u.timestamp.str[11:16] == hhmm]
    return float(r.underlying_price.iloc[0]) if len(r) and r.underlying_price.iloc[0] > 0 else np.nan


def one(i):
    D = DAYS[i]; out = {'date': D}
    if i == 0:
        return out
    P = DAYS[i - 1]
    oi = read_opt(FO[D]); g = read_opt(FG[P]); u = read_opt(FU[D], usecols=['timestamp', 'underlying_price'])
    oi = oi[oi.expiration >= D.strftime('%Y-%m-%d')]
    S0 = float(g.underlying_price.iloc[0]); out['S_prev'] = S0
    # ---- G8: share of volume in contracts expiring within 7 calendar days of D-1 (incl. same day)
    dte_p = (pd.to_datetime(g.expiration) - P).dt.days
    out['h_w7'] = g.volume[(dte_p >= 0) & (dte_p <= 7)].sum() / max(g.volume.sum(), 1)
    out['opt_vol'] = g.volume.sum()
    # ---- IV30 and G10 skew on the expiry closest to 30 calendar days from D-1 (ties -> later)
    exps = pd.Series(sorted(g.expiration[dte_p >= 1].unique())); ed = (pd.to_datetime(exps) - P).dt.days
    e30 = exps[((ed - 30).abs() + np.where(ed >= 30, 0, 1e-6)).idxmin()]
    ge = g[(g.expiration == e30) & (g.implied_vol > 0.01) & (g.implied_vol <= 3)]
    k_atm = ge.strike.iloc[(ge.strike - S0).abs().argmin()] if len(ge) else np.nan
    a = ge[ge.strike == k_atm]
    out['iv30'] = a.implied_vol.mean() if a.right.nunique() == 2 else np.nan
    out['e30_dte'] = (pd.Timestamp(e30) - P).days

    def iv_at(side, target):
        x = ge[ge.right == side].sort_values('delta')
        x = x[(x.delta.abs() > 0.02) & (x.delta.abs() < 0.98)]
        if len(x) < 2 or not (x.delta.min() <= target <= x.delta.max()):
            return np.nan
        return float(np.interp(target, x.delta.values, x.implied_vol.values))
    out['skew25'] = iv_at('PUT', -0.25) - iv_at('CALL', 0.25)
    # ---- merge OI(D-1 close) with D-1 greeks
    m = oi.merge(g[['expiration', 'strike', 'right', 'gamma', 'implied_vol']], on=['expiration', 'strike', 'right'], how='left')
    m['sgn'] = np.where(m.right == 'CALL', 1.0, -1.0)
    m['dte'] = (pd.to_datetime(m.expiration) - D).dt.days
    ok = m.gamma.notna() & (m.open_interest > 0)
    out['oi_total'] = m.open_interest.sum(); out['oi_unmatched'] = m.open_interest[m.gamma.isna()].sum()
    gx = m.sgn * m.gamma * m.open_interest * 100 * S0 * S0 * 0.01
    out['gex'] = gx[ok].sum(); out['gex_call'] = gx[ok & (m.sgn > 0)].sum(); out['gex_put'] = gx[ok & (m.sgn < 0)].sum()
    out['gex_dte0'] = gx[ok & (m.dte == 0)].sum()
    out['has_exp'] = bool((m.dte == 0).any())
    # ---- G4 flip @11:55 (BS-repriced curve, D-1 OI and IV)
    S1 = spot_at(u, '11:55'); out['S_1155'] = S1
    out['S_0935'] = spot_at(u, '09:35'); S3 = spot_at(u, '15:25'); out['S_1525'] = S3
    r = m[(m.open_interest > 0) & (m.implied_vol > 0.01) & (m.implied_vol <= 3)]
    if np.isfinite(S1) and len(r):
        now = D + pd.Timedelta(hours=11, minutes=55)
        T = np.maximum(((pd.to_datetime(r.expiration) + pd.Timedelta(hours=16)) - now).dt.total_seconds().values / (365 * 86400), HOUR)
        K = r.strike.values; s = r.implied_vol.values; w = (r.sgn * r.open_interest).values * 100 * 0.01
        xs = S1 * (0.85 + 0.0025 * np.arange(121))
        N = np.array([(w * bs_gamma(x, K, T, s)).sum() * x * x for x in xs])
        out['gex_bs_1155'] = float(N[60])
        ch = np.where(np.sign(N[:-1]) * np.sign(N[1:]) < 0)[0]
        if len(ch):
            roots = xs[ch] - N[ch] * (xs[ch + 1] - xs[ch]) / (N[ch + 1] - N[ch])
            out['flip'] = float(roots[np.abs(roots - S1).argmin()])
        # ---- G5 walls @11:55: per-strike net GEX, expiries within 35 calendar days
        nm = m[ok & (m.dte <= 35)]
        ks = (nm.sgn * nm.gamma * nm.open_interest * 100 * S0 * S0 * 0.01).groupby(nm.strike).sum()
        up = ks[(ks.index > S1) & (ks.index <= 1.10 * S1)]; dn = ks[(ks.index < S1) & (ks.index >= 0.90 * S1)]
        if len(up) and up.max() > 0: out['call_wall'] = float(up.idxmax())
        if len(dn) and dn.min() < 0: out['put_wall'] = float(dn.idxmin())
    # ---- G11 K* @15:25: expiring today, |K-S| <= 1%, max call+put OI; placebo = next expiry
    if np.isfinite(S3):
        for nm_, sel in (('kstar', m.dte == 0), ('kstar_pl', m.dte == (m.dte[m.dte >= 1].min() if (m.dte >= 1).any() else -9))):
            x = m[sel & ((m.strike - S3).abs() <= 0.01 * S3)]
            if len(x):
                t = x.groupby('strike').open_interest.sum()
                best = t[t == t.max()].index.values
                out[nm_] = float(best[np.abs(best - S3).argmin()]); out[nm_ + '_oi'] = float(t.max())
    return out


if __name__ == '__main__':
    if len(sys.argv) > 1:      # hand check: one contract's OI x gamma
        D = pd.Timestamp(sys.argv[1]); i = DAYS.index(D); print(one(i))
        oi = read_opt(FO[D]); g = read_opt(FG[DAYS[i - 1]])
        x = oi.merge(g[['expiration', 'strike', 'right', 'gamma', 'implied_vol', 'underlying_price']], on=['expiration', 'strike', 'right'])
        print(x[(x.expiration == sys.argv[2]) & (x.strike == float(sys.argv[3]))].to_string())
        sys.exit()
    with Pool(9) as p:
        rows = p.map(one, range(len(DAYS)), chunksize=8)
    df = pd.DataFrame(rows).set_index('date').sort_index()
    df.to_parquet(os.path.join(CACHE, 'daily.parquet'))
    print(df.describe().T.to_string()); print(df.notna().sum().to_string())
