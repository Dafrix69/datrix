"""P-0043 data-availability check, run BEFORE the spec was frozen. No returns of any rule, no deviation is computed here.
Only: (1) share of 5-min bars per session in which the underlying has TRADES count >= N; (2) ETF BID_ASK bar coverage
per session (NOT spreads conditional on anything); (3) leverage switch date for NVDL / CONL / TSLL from RTH
close-to-close daily return ratio (15:55 TRADES close), needed to write L(D) into the spec.
Time wall: levetf_common.load_bars returns only bars < 2025-11-03 20:00 ET (first step after reading)."""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from levetf_common import load_bars, WALL
PAIRS = [('TQQQ', 'QQQ'), ('SOXL', 'SOXX'), ('TSLL', 'TSLA'), ('NVDL', 'NVDA'), ('CONL', 'COIN'), ('BITX', 'IBIT'), ('MSTU', 'MSTR')]
pd.set_option('display.width', 250)
rows = []
for etf, und in PAIRS:
    u = load_bars(und, 'TRADES'); u = u[u.index < WALL]            # time wall (loader already applies it)
    b = load_bars(etf, 'BID_ASK'); b = b[b.index < WALL]
    e = load_bars(etf, 'TRADES'); e = e[e.index < WALL]
    for s in ('POST', 'ON', 'PRE'):
        us = u[u.sess == s]; bs = b[b.sess == s]
        ncyc = b[b.sess == 'RTH'].cycle.nunique()
        rows.append(dict(etf=etf, und=und, sess=s, und_bars=len(us), und_bars_per_cycle=len(us) / max(ncyc, 1),
                         c_med=us['count'].median(), share_c5=(us['count'] >= 5).mean(), share_c10=(us['count'] >= 10).mean(),
                         share_c20=(us['count'] >= 20).mean(), wap_na=us['wap'].isna().mean(), wap_le0=(us['wap'] <= 0).mean(),
                         etf_ba_bars_per_cycle=len(bs) / max(ncyc, 1), first=str(us.index.min())[:10]))
    if etf in ('NVDL', 'CONL', 'TSLL'):
        ce = e[(e.index.hour == 15) & (e.index.minute == 55)]['close']; cu = u[(u.index.hour == 15) & (u.index.minute == 55)]['close']
        d = pd.concat([ce.rename('e'), cu.rename('u')], axis=1).dropna()
        d.index = d.index.normalize().tz_localize(None)
        r = d.pct_change().dropna(); r = r[r.u.abs() > 0.01]; r['ratio'] = r.e / r.u
        print(etf, 'daily ratio ETF/underlying on |underlying| > 1 % days, monthly median:')
        print(r['ratio'].groupby(r.index.to_period('M')).median().loc['2023-11':'2024-06'].round(2).to_string())
        lo = {'NVDL': '2024-01-15', 'CONL': '2024-01-15', 'TSLL': '2024-03-20'}[etf]; hi = {'NVDL': '2024-03-05', 'CONL': '2024-03-05', 'TSLL': '2024-04-12'}[etf]
        print(r.loc[lo:hi, 'ratio'].round(2).to_string())
print(pd.DataFrame(rows).round(3).to_string(index=False))
