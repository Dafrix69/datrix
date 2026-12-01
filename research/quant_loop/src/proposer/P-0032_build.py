"""P-0032 build: one row per (symbol, cycle) with the signal and the entry / exit quote bars.
Spec: proposals/P-0032.md sections 2-4. Reads only through levetf_common.load_bars (train only).
This script computes NO returns of the 15:30-16:00 window; with --prelook it prints signal / cost / calendar
statistics only (allowed before the spec is frozen). Returns are computed in P-0032_analyze.py.
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from levetf_common import load_bars  # noqa: E402

OUT = os.path.join(HERE, 'P-0032_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
SYMS = ['TQQQ', 'SOXL', 'SOXS']
UNDER = {'TQQQ': 'QQQ', 'SOXL': 'SOXX'}
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)


def hm(idx):
    return idx.hour * 60 + idx.minute


def at(df, minute, cols, prefix):
    """rows of df at a given minute-of-day, indexed by cycle"""
    x = df[hm(df.index) == minute]
    x = x.set_index('cycle')[cols]
    x.columns = [prefix + c for c in cols]
    return x


def build(sym, half_cycles=None):
    tr = load_bars(sym, 'TRADES'); tr = tr[tr.index < WALL]          # time wall: first step after reading
    ba = load_bars(sym, 'BID_ASK'); ba = ba[ba.index < WALL]         # time wall: first step after reading
    m = hm(tr.index)
    rth = tr[(m >= 570) & (m < 960)]
    # half-day rule (known at 15:30): volume 14:00-15:25 < 10 % of volume 09:30-10:55 of the same day
    v_am = rth[(hm(rth.index) >= 570) & (hm(rth.index) < 660)].groupby('cycle')['volume'].sum()
    v_pm = rth[(hm(rth.index) >= 840) & (hm(rth.index) < 930)].groupby('cycle')['volume'].sum()
    d = pd.DataFrame({'v_am': v_am}).join(v_pm.rename('v_pm')).fillna({'v_pm': 0.0})
    d['half_day'] = d['v_pm'] < 0.10 * d['v_am']
    if half_cycles is not None:                                       # half days are defined on TQQQ and applied to every symbol
        d['half_day'] = d.index.isin(half_cycles)
    # session close: last TRADES bar close before 16:00 (before 13:00 on half days)
    last_full = rth.groupby('cycle')['close'].last()
    last_half = rth[hm(rth.index) < 780].groupby('cycle')['close'].last()
    d['sess_close'] = np.where(d['half_day'], last_half.reindex(d.index), last_full.reindex(d.index))
    d['prev_close'] = d['sess_close'].shift(1)
    d['prev_cycle'] = pd.Series(d.index, index=d.index).shift(1)
    d = d.join(at(tr, 925, ['close', 'volume'], 't1525_'))            # 15:25 bar (ends 15:30): signal price
    d['sig'] = d['t1525_close'] / d['prev_close'] - 1
    d['low_pre'] = rth[hm(rth.index) < 930].groupby('cycle')['low'].min()
    d['ssr_today'] = d['low_pre'] <= 0.9 * d['prev_close']
    d['day_low'] = rth.groupby('cycle')['low'].min()
    ssr_prev = (d['day_low'] <= 0.9 * d['prev_close']).shift(1).fillna(False).astype(bool)
    d['ssr'] = d['ssr_today'] | ssr_prev                              # report item only
    d = d.drop(columns=['day_low'])
    cols = ['bid', 'ask', 'mid', 'half']
    d = d.join(at(ba, 930, cols, 'e_')).join(at(ba, 955, cols, 'x_')).join(at(ba, 960, cols, 'x16_'))
    d = d.join(at(tr, 955, ['close'], 't1555_'))
    d['sym'] = sym
    return d.reset_index()


if __name__ == '__main__':
    t = build('TQQQ'); HALF = set(t.loc[t['half_day'], 'cycle'])
    parts = [t] + [build(s, HALF) for s in SYMS[1:]]
    legs = pd.concat(parts, ignore_index=True)
    # underlying sign (report item: agreement of the ETF's own signal sign with its underlying's)
    for etf, u in UNDER.items():
        tr = load_bars(u, 'TRADES'); tr = tr[tr.index < WALL]         # time wall: first step after reading
        m = hm(tr.index); rth = tr[(m >= 570) & (m < 960)]
        c = rth.groupby('cycle')['close'].last()
        p = tr[m == 925].set_index('cycle')['close']
        us = (p / c.shift(1).reindex(p.index) - 1).rename('u_sig')
        legs.loc[legs['sym'] == etf, 'u_sig'] = legs.loc[legs['sym'] == etf, 'cycle'].map(us).values
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'), index=False)
    print('rows', len(legs), 'cycles', legs['cycle'].nunique(), legs['cycle'].min(), legs['cycle'].max())

    if '--prelook' in sys.argv:
        print('\n=== PRELOOK: signal / calendar / cost statistics only (no window returns) ===')
        for s in SYMS:
            x = legs[legs['sym'] == s]
            print(f'\n-- {s}: cycles {len(x)}, half days {int(x["half_day"].sum())}:', [str(c.date()) for c in x[x['half_day']]['cycle']])
            e = x[~x['half_day'] & x['prev_close'].notna()]
            print('eligible', len(e), 'sig missing', int(e['sig'].isna().sum()), 'sig==0', int((e['sig'] == 0).sum()),
                  'P(sig>0) %.3f' % (e['sig'] > 0).mean(), '|sig| quantiles (%%): %s' % (e['sig'].abs().quantile([.1, .25, .5, .75, .9]) * 100).round(2).tolist())
            print('P(sig>0) by year:', e.groupby(e['cycle'].dt.year)['sig'].apply(lambda v: round((v > 0).mean(), 3)).to_dict())
            for p, nm in (('e_', '15:30 bar'), ('x_', '15:55 bar'), ('x16_', '16:00 bar')):
                h = e[p + 'half'] / e[p + 'mid'] * 1e4
                bad = e[p + 'mid'].isna() | (e[p + 'bid'] <= 0) | (h > 200)
                print(f'  {nm}: missing {int(e[p + "mid"].isna().sum())}, unfillable {int(bad.sum())}, half-spread bp median %.2f mean %.2f p90 %.2f' % (h.median(), h.mean(), h.quantile(.9)))
            px = e['e_mid']
            print('  entry mid price level: min %.2f median %.2f max %.2f; by year median:' % (px.min(), px.median(), px.max()), e.groupby(e['cycle'].dt.year)['e_mid'].median().round(2).to_dict())
            print('  commission bp per side (0.005/share, min $1, $10k): mean %.2f' % (np.maximum(1.0, 0.005 * 10000 / px) / 10000 * 1e4).mean())
            print('  SSR-flag days (report item):', int(e['ssr'].sum()), '; among sig<0:', int((e['ssr'] & (e['sig'] < 0)).sum()))
            if 'u_sig' in e and e['u_sig'].notna().any():
                both = e.dropna(subset=['sig', 'u_sig'])
                print('  sign agreement with underlying: %.3f (n %d)' % ((np.sign(both['sig']) == np.sign(both['u_sig'])).mean(), len(both)))
        a = legs[legs['sym'] == 'TQQQ'].set_index('cycle'); b = legs[legs['sym'] == 'SOXL'].set_index('cycle')
        j = pd.concat([a['sig'].rename('sig_t'), b['sig'].rename('sig_s')], axis=1).dropna()
        print('\nTQQQ / SOXL signal sign agreement: %.3f (n %d)' % ((np.sign(j['sig_t']) == np.sign(j['sig_s'])).mean(), len(j)))
        # TRADES close vs BID_ASK mid at the same 15:55 bar (adjustment consistency), ratio outliers > 2 %
        for s in SYMS:
            x = legs[legs['sym'] == s]
            r = (x['t1555_close'] / x['x_mid'] - 1).abs()
            print(s, 'TRADES 15:55 close vs BID_ASK 15:55 mid: |ratio-1| > 2 %% on %d days; max %.4f' % (int((r > 0.02).sum()), r.max()))
            g = (x['sess_close'] / x['prev_close'] - 1).abs()
            print(s, 'close-to-close |r| > 35 %:', [(str(c.date()), round(v, 3)) for c, v in zip(x['cycle'][g > 0.35], g[g > 0.35])])
