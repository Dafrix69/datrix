"""P-0055 post-hoc diagnostics for the cell that passed the pre-written gates (CL). Run AFTER the main analysis; nothing here
changes the verdict or the frozen spec. Train only (wall re-applied as the first step after reading)."""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..'))
import importlib
A = importlib.import_module('P-0055_analyze')
from levetf_common import load_bars, WALL

legs = pd.read_parquet(os.path.join(A.OUT, 'legs.parquet'))
legs = legs[legs['day'] <= A.WALL_DAY]          # TIME WALL (train only): first step after reading
L = legs[legs['sym'].isin(A.CARRIERS) & legs['elig_rcc'] & legs['thr_rcc_80'].notna()].copy()
L['s'] = np.where(L['rcc'] >= L['thr_rcc_80'], 1, np.where(L['rcc'] <= -L['thr_rcc_80'], -1, 0))
for k in A.KS:
    L[f'ul_k{k}'] = A.rets(L, 1, k)
T = L[L['s'] == 1]
cy = T.groupby('day')['ul_k0.5'].mean().dropna() * 1e4
S = A.Stat(pd.DatetimeIndex(sorted(L['day'].unique())))
m, b, n = S.bm(cy / 1e4)
print('CL k0.5: n', n, 'mean %.2f' % (m * 1e4), 'median %.2f' % cy.median(), 'win rate %.3f' % (cy > 0).mean(), 'sd %.1f' % cy.std(),
      'one-sided p = %d / 10000' % int((b <= 0).sum()))
print('top 8:\n', cy.sort_values().tail(8).round(1).to_string()); print('bottom 8:\n', cy.sort_values().head(8).round(1).to_string())
for drop in (1, 3, 5, 10):
    c2 = cy.sort_values().iloc[:-drop]; st = S.one(c2 / 1e4)
    print(f'drop best {drop}: mean {c2.mean():.2f} [{st["lo95"]*1e4:.1f}, {st["hi95"]*1e4:.1f}]')
print('by year n / mean / median / win:\n', cy.groupby(cy.index.year).agg(['count', 'mean', 'median', lambda x: (x > 0).mean()]).round(2).to_string())
q = pd.qcut(np.arange(len(cy)), 4, labels=False)
print('by time quarter of the trigger sample:', cy.groupby(q).mean().round(1).to_dict())
print('by weekday:', cy.groupby(cy.index.dayofweek).agg(['count', 'mean']).round(1).to_dict())
# mechanism check: is it the underlying moving after hours (TRADES closes, 16:05 bar -> 19:55 bar), or the ETF alone?
for etf, und in (('TQQQ', 'QQQ'), ('SOXL', 'SOXX')):
    u = load_bars(und, 'TRADES'); u = u[u.index < WALL]          # TIME WALL
    g = T[T['sym'] == etf]
    def px(h, mi):
        idx = pd.DatetimeIndex([pd.Timestamp(d.strftime('%Y-%m-%d') + f' {h:02d}:{mi:02d}', tz='America/New_York') for d in g['day']])
        return u['close'].reindex(idx).values
    ur = px(19, 55) / px(16, 5) - 1
    er = (g['x_mid'] / g['e05_mid'] - 1).values
    ok = ~np.isnan(ur) & ~np.isnan(er)
    print(f'{etf} up-trigger member-days {ok.sum()} (of {len(g)}): ETF mid 16:05->19:55 {er[ok].mean()*1e4:.1f} bp ; 3 x {und} trades close-to-close same bars {3*ur[ok].mean()*1e4:.1f} bp ;'
          f' corr {np.corrcoef(er[ok], ur[ok])[0,1]:.2f}')
# gap vs intraday composition of the signal on trigger days
T2 = T.assign(gap=(1 + T['rcc']) / (1 + T['roc']) - 1)
print('up-trigger member-days: mean rcc %.2f%% roc %.2f%% gap %.2f%%' % (T2['rcc'].mean() * 100, T2['roc'].mean() * 100, T2['gap'].mean() * 100))
