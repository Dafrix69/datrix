"""F-opt training panel: one row per trading day. Spec: proposals/F-opt_train.md §2-3.
Output ~/Data/fopt_cache/panel_train.parquet (+ qqq_30m.parquet for the mechanism checks)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import numpy as np, pandas as pd
from fopt_common import opt_files, read_opt, bars, LO, HI, CACHE

HALF = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03', '2025-11-28', '2025-12-24'])
tr = bars('TQQQ', 'TRADES'); ba = bars('TQQQ', 'BID_ASK'); qq = bars('QQQ', 'TRADES')
tr, ba, qq = [d[(d.index.tz_localize(None) >= LO) & (d.index.tz_localize(None) < HI + pd.Timedelta(days=1))] for d in (tr, ba, qq)]  # time wall: train only
daily = pd.read_parquet(os.path.join(CACHE, 'daily.parquet'))
daily = daily[(daily.index >= LO) & (daily.index <= HI)]
flow = pd.read_parquet(os.path.join(CACHE, 'flow_5m.parquet')); iv = pd.read_parquet(os.path.join(CACHE, 'iv_am.parquet'))


def at(d, hhmm, col):
    x = d.between_time(hhmm, hhmm)[col]
    return pd.Series(x.values, index=x.index.tz_localize(None).normalize())


P = pd.DataFrame(index=daily.index)
P['half_day'] = P.index.isin(HALF)
prev_half = pd.Series(P.half_day.values, index=P.index).shift(1, fill_value=True)   # first day: no prior close inside the wall
c1555 = at(tr, '15:55', 'close').reindex(P.index)
P['c_prev'] = c1555.shift(1).where(~prev_half.values)
P['m_gap'] = at(tr, '09:25', 'close').reindex(P.index) / P.c_prev - 1
P['m_am'] = at(tr, '11:50', 'close').reindex(P.index) / P.c_prev - 1
P['m_pm'] = at(tr, '15:20', 'close').reindex(P.index) / P.c_prev - 1
# ---- windows
WIN = {'W1': ('09:35', '10:30'), 'W2': ('12:00', '14:00'), 'W3': ('15:30', '15:55'), 'W4': ('09:35', '15:55')}
bad = pd.Series(False, index=P.index)
for w, (a, b) in WIN.items():
    me, he = at(ba, a, 'mid').reindex(P.index), at(ba, a, 'half').reindex(P.index)
    mx, hx = at(ba, b, 'mid').reindex(P.index), at(ba, b, 'half').reindex(P.index)
    be, bx = at(ba, a, 'bid').reindex(P.index), at(ba, b, 'bid').reindex(P.index)
    ok = me.notna() & mx.notna() & (be > 0) & (bx > 0) & (he / me <= 0.02) & (hx / mx <= 0.02) & (he >= 0) & (hx >= 0)
    P[f'ok_{w}'] = ok
    for k, tag in ((0, 'k0'), (0.5, 'k05'), (1, 'k1')):
        P[f'rl_{w}_{tag}'] = ((mx - k * hx) / (me + k * he) - 1 - 2e-4).where(ok)       # long
        P[f'rs_{w}_{tag}'] = (1 - (mx + k * hx) / (me - k * he) - 2e-4).where(ok)       # short
    P[f'hs_{w}'] = ((he / me + hx / mx) / 2 * 1e4).where(ok)                              # avg half-spread, bp
# ---- liquidity normalisers and realised vol
t = qq.index.hour * 60 + qq.index.minute; r = qq[(t >= 570) & (t < 960)]
dv = (r.volume * r.wap).groupby(r.index.tz_localize(None).normalize()).sum().reindex(P.index)
P['adv20_qqq'] = dv.rolling(20).mean().shift(1)
t = tr.index.hour * 60 + tr.index.minute; r = tr[(t >= 570) & (t < 960)]
dvt = (r.volume * r.wap).groupby(r.index.tz_localize(None).normalize()).sum().reindex(P.index)
P['adv20_tqqq'] = dvt.rolling(20).mean().shift(1)
lr = np.log(daily.S_prev).diff()                      # S_prev(D) = official close of D-1 -> return of D-1
P['rv20'] = lr.rolling(20).std() * np.sqrt(252)       # known before D's open
P = P.join(daily)
P['g_norm'] = P.gex / P.adv20_qqq; P['g_norm_tqqq'] = P.gex / P.adv20_tqqq
sig_d = P.iv30 / np.sqrt(252)
P['d_put'] = (P.S_1155 - P.put_wall) / (P.S_1155 * sig_d); P['d_call'] = (P.call_wall - P.S_1155) / (P.S_1155 * sig_d)
P['above_flip'] = np.sign(P.gex_bs_1155)
P['kdist'] = (P.kstar - P.S_1525) / P.S_1525; P['kdist_pl'] = (P.kstar_pl - P.S_1525) / P.S_1525
# ---- flows
f = flow[flow.date.between(LO, HI)]
def fsum(band, multi, lo, hi):
    x = f[(f.b5 >= lo) & (f.b5 < hi) & f.band.isin(band) & f.multi.isin(multi)]
    return x.groupby('date').F.sum().reindex(P.index)
P['F_am'] = fsum(['w7'], [False], 570, 715)            # 09:30:00 <= t < 11:55:00
P['F_am_all'] = fsum(['w7'], [False, True], 570, 715)
P['F_am_d0'] = fsum(['w7', 'dte0'], [False], 570, 715)
P['F5'] = fsum(['w7'], [False], 570, 575)              # 09:30:00 <= t < 09:35:00
x = f[(f.band == 'w7') & (f.b5 < 715)].groupby('date')[['vol', 'vol_signed']].sum().reindex(P.index)
P['w7_am_vol'] = x.vol; P['w7_am_signed_share'] = x.vol_signed / x.vol
x = f[(f.band == 'w7') & (f.b5 < 715)]; P['w7_am_multi_share'] = (x[x.multi].groupby('date').vol.sum() / x.groupby('date').vol.sum()).reindex(P.index)
# ---- G9
P = P.join(iv[['iv_0935', 'iv_1155', 'iv_dte']])
P['div_am'] = P.iv_1155 - P.iv_0935; P['r_am_qqq'] = np.log(P.S_1155 / P.S_0935)
el = ~P.half_day
e = pd.Series(np.nan, index=P.index); idx = np.where(el.values)[0]
X = P[['r_am_qqq', 'div_am']].values
for j, i in enumerate(idx):
    h = idx[max(0, j - 60):j]; h = h[np.isfinite(X[h]).all(1)]
    if j >= 60 and len(h) >= 50 and np.isfinite(X[i]).all():
        b, a = np.polyfit(X[h, 0], X[h, 1], 1); e.iloc[i] = X[i, 1] - (a + b * X[i, 0])
P['e_iv'] = e


# ---- rolling thresholds over prior eligible days (excluding D)
def roll_q(x, N, minp, qs):
    """threshold for D = quantile of the last N VALID eligible-day observations strictly before D (>= minp of them)"""
    xe = x[el]; xv = xe.dropna(); out = {}
    for q in qs:
        r = xv.rolling(N, min_periods=minp).quantile(q)            # includes own day -> shift by one valid obs below
        nxt = r.reindex(xe.index).ffill().shift(1)                 # last valid-day value known before D
        out[q] = nxt.reindex(x.index)
    return out
def roll_rank(x, N, minp):
    xe = x[el]; v = xe.values; o = np.full(len(v), np.nan)
    for i in range(len(v)):
        h = v[:i]; h = h[np.isfinite(h)][-N:]
        if len(h) >= minp and np.isfinite(v[i]): o[i] = (h <= v[i]).mean()
    return pd.Series(o, index=xe.index).reindex(x.index)
for col, N, minp in (('g_norm', 252, 60), ('g_norm_tqqq', 252, 60), ('d_put', 252, 60), ('d_call', 252, 60), ('skew25', 252, 60), ('rv20', 252, 60),
                     ('h_w7', 60, 60), ('gex', 252, 60), ('iv30', 252, 60)):
    P[col + '_pct'] = roll_rank(P[col], N, minp)
    for q, v in roll_q(P[col], N, minp, (1 / 3, 2 / 3, 0.2, 0.8, 0.5)).items():
        P[f'{col}_q{int(round(q * 100))}'] = v
for col in ('F_am', 'F_am_all', 'F_am_d0', 'm_pm'):
    a = P[col].abs(); P[f'abs_{col}_q80'] = roll_q(a, 60, 60, (0.8,))[0.8]; P[f'abs_{col}_pct'] = roll_rank(a, 60, 60)
P['seg'] = np.select([P.index < '2024-01-01', P.index < '2025-01-01', P.index < '2026-01-01'], ['2023H2', '2024', '2025'], '2026')
P['isoweek'] = [f'{y}-{w:02d}' for y, w, _ in P.index.isocalendar().itertuples(index=False)]
P.to_parquet(os.path.join(CACHE, 'panel_train.parquet'))
# ---- QQQ 30-min grid for mechanism checks (underlying_1m)
rows = []
for d, fpath in opt_files('underlying_1m'):
    u = read_opt(fpath, usecols=['timestamp', 'underlying_price'])
    u = u[u.timestamp.str[14:16].isin(['00', '30']) & (u.underlying_price > 0)]
    rows.append(pd.Series(u.underlying_price.values, index=u.timestamp.str[11:16].values, name=d))
pd.DataFrame(rows).to_parquet(os.path.join(CACHE, 'qqq_30m.parquet'))
print(P.shape, 'eligible', int(el.sum())); print(P[[c for c in P.columns if c.startswith('ok_')]].sum().to_string())
print(P.notna().sum().to_string())
