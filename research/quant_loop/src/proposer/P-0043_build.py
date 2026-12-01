"""P-0043 build: off-hours deviation panel and trades (spec proposals/P-0043.md sections 2-3).
Data only through levetf_common.load_bars (train only; time wall = first step after reading, re-asserted below).
Outputs P-0043_tables/panel.parquet (one row per ETF BID_ASK bar inside a window, with deviation d) and trades.parquet.
"""
import sys, os
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL
OUT = os.path.join(HERE, 'P-0043_tables')
PAIRS = [('TQQQ', 'QQQ'), ('SOXL', 'SOXX'), ('TSLL', 'TSLA'), ('NVDL', 'NVDA'), ('CONL', 'COIN'), ('BITX', 'IBIT'), ('MSTU', 'MSTR')]
HALF_DAYS = pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
NMIN = 10; FLOOR = 0.0050; FLOOR_HI = 0.0100; HORIZ = (1, 3, 6, 12, 36)
T = pd.Timestamp


def lev(sym, A):
    """leverage for the return after the close of anchor day A; NaN = excluded (switch window)"""
    if sym in ('TQQQ', 'SOXL'): return 3.0
    if sym in ('BITX', 'MSTU'): return 2.0
    if sym == 'TSLL':
        return 1.5 if A < T('2024-03-28') else (2.0 if A >= T('2024-04-02') else np.nan)
    if sym in ('NVDL', 'CONL'):
        return 1.5 if A < T('2024-01-16') else (2.0 if A >= T('2024-01-29') else np.nan)
    raise KeyError(sym)


def next_slot(win, s):
    if win == 'ONPRE' and s == 94: return 96          # 03:50 -> 04:00 (no 03:55 bar by construction)
    return s + 1


panel_parts = []; trades = []; excl = []
for etf, und in PAIRS:
    ba = load_bars(etf, 'BID_ASK'); ba = ba[ba.index < WALL]         # time wall: first step after reading
    et = load_bars(etf, 'TRADES'); et = et[et.index < WALL]
    ut = load_bars(und, 'TRADES'); ut = ut[ut.index < WALL]
    hm = lambda x: x.index.hour * 60 + x.index.minute
    day = lambda x: x.index.tz_localize(None).normalize()
    e0 = et[hm(et) == 955]['close']; e0.index = day(e0.to_frame())
    u0 = ut[hm(ut) == 955]['close']; u0.index = day(u0.to_frame())
    open_days = pd.DatetimeIndex(sorted(set(day(ba[hm(ba) == 570]))))          # days with a 09:30 ETF BID_ASK bar
    tdays = pd.DatetimeIndex(sorted(set(e0.index) & set(open_days)))           # trading days
    prev = pd.Series(tdays[:-1], index=tdays[1:])
    f = ba[['bid', 'ask', 'mid', 'half']].join(ut[['wap', 'count']], how='left')
    m = hm(f); cal = day(f); cyc = (f.index + pd.Timedelta(hours=4)).tz_localize(None).normalize()
    f['win'] = None; f['key'] = pd.NaT; f['slot'] = -1
    post = (m >= 960) & (m < 1200)
    f.loc[post, 'win'] = 'POST'; f.loc[post, 'key'] = cal[post]; f.loc[post, 'slot'] = (m[post] - 960) // 5
    onpre = (m >= 1200) | (m <= 570)
    f.loc[onpre, 'win'] = 'ONPRE'; f.loc[onpre, 'key'] = cyc[onpre]
    f.loc[onpre, 'slot'] = np.where(m[onpre] >= 1200, (m[onpre] - 1200) // 5, (m[onpre] + 240) // 5)
    rth = (m >= 600) & (m < 960)
    f.loc[rth, 'win'] = 'RTHDIAG'; f.loc[rth, 'key'] = cal[rth]; f.loc[rth, 'slot'] = (m[rth] - 570) // 5
    f = f[f['win'].notna()].copy()
    f['key'] = pd.to_datetime(f['key'])
    # anchor day: POST -> key itself; ONPRE / RTHDIAG -> previous trading day of key (key must be a trading day)
    f['A'] = pd.NaT
    ip = f['win'] == 'POST'
    f.loc[ip, 'A'] = f.loc[ip, 'key'].where(f.loc[ip, 'key'].isin(tdays))
    f.loc[~ip, 'A'] = f.loc[~ip, 'key'].map(prev)
    f['A'] = pd.to_datetime(f['A'])
    f = f[f['A'].notna() & ~f['A'].isin(HALF_DAYS)].copy()
    f['L'] = f['A'].map(lambda a: lev(etf, a))
    f['E0'] = f['A'].map(e0); f['U0'] = f['A'].map(u0)
    n0 = f.groupby(['win', 'key']).ngroups
    f = f[f['L'].notna() & f['E0'].notna() & f['U0'].notna()].copy()
    excl.append((etf, n0, f.groupby(['win', 'key']).ngroups))
    f['okfill'] = f['mid'].notna() & (f['bid'] > 0) & (f['half'] >= 0) & (f['half'] / f['mid'] <= 0.02)
    f['s'] = 2 * f['half'] / f['mid']
    ru = f['wap'] / f['U0'] - 1; re = f['mid'] / f['E0'] - 1
    brk = (ru.abs() > 0.35) | (re.abs() > 0.70)
    f['valid'] = f['okfill'] & (f['count'] >= NMIN) & (f['wap'] > 0) & ~brk
    f['d'] = (f['mid'] / (f['E0'] * (1 + f['L'] * ru)) - 1).where(f['valid'])
    f['sym'] = etf; f['brk'] = brk
    f = f.reset_index().rename(columns={'index': 'ts'})
    panel_parts.append(f[['sym', 'win', 'key', 'A', 'slot', 'ts', 'L', 'mid', 'half', 'bid', 's', 'wap', 'count', 'okfill', 'valid', 'd', 'brk']])

    for (win, key), g in f[f['win'] != 'RTHDIAG'].groupby(['win', 'key'], sort=True):
        if win == 'ONPRE' and key not in open_days: continue
        fx = 47 if win == 'POST' else 162                    # forced exit slot: 19:55 / 09:30
        siglo, sighi = (1, 40) if win == 'POST' else (0, 155)  # 16:05..19:20 / 20:00..08:55
        g = g.set_index('slot')
        if win == 'ONPRE' and fx not in g.index: continue
        d = g['d']; s = g['s']
        for floor, tag in ((FLOOR, ''), (FLOOR_HI, '100')):
            th = np.maximum(floor, 2 * s)
            sig = g[(g.index >= siglo) & (g.index <= sighi) & g['valid']]
            for side, name in ((+1, 'L'), (-1, 'S')):
                hit = sig[(-side * sig['d']) >= th.loc[sig.index]]
                if hit.empty: continue
                t = hit.index[0]; th_e = float(th.loc[t]); e = next_slot(win, t)
                row = dict(sym=etf, win=win, key=key, A=g['A'].iloc[0], L=g['L'].iloc[0], side=side, cell=('P' if win == 'POST' else 'O') + name + tag,
                           sig_slot=t, sig_ts=g.at[t, 'ts'], d_sig=float(d.loc[t]), s_sig=float(s.loc[t]), theta=th_e, entry_slot=e, fx_slot=fx)
                has_e = e in g.index
                row.update(E_ts=g.at[e, 'ts'] if has_e else pd.NaT, E_mid=g.at[e, 'mid'] if has_e else np.nan, E_half=g.at[e, 'half'] if has_e else np.nan,
                           E_ok=bool(g.at[e, 'okfill']) if has_e else False, d_entry=float(d.loc[e]) if has_e else np.nan,
                           E_wap=g.at[e, 'wap'] if (has_e and g.at[e, 'valid']) else np.nan)
                # reversion exit: first valid bar u >= e with side*d_u >= -theta/4  -> exit at next slot, capped at fx
                x = fx; rev = False; u_rev = np.nan
                after = g[(g.index >= e) & (g.index < fx) & g['valid']]
                okr = after[(side * after['d']) >= -th_e / 4]
                if not okr.empty:
                    u_rev = okr.index[0]; x = min(next_slot(win, u_rev), fx); rev = True
                has_x = x in g.index
                row.update(exit_slot=x, rev=rev, X_ts=g.at[x, 'ts'] if has_x else pd.NaT, X_mid=g.at[x, 'mid'] if has_x else np.nan,
                           X_half=g.at[x, 'half'] if has_x else np.nan, X_ok=bool(g.at[x, 'okfill']) if has_x else False,
                           d_exit=float(d.loc[x]) if has_x else np.nan, X_wap=g.at[x, 'wap'] if (has_x and g.at[x, 'valid']) else np.nan)
                hasf = fx in g.index
                row.update(F_mid=g.at[fx, 'mid'] if hasf else np.nan, F_half=g.at[fx, 'half'] if hasf else np.nan, F_ok=bool(g.at[fx, 'okfill']) if hasf else False)
                for h in HORIZ:                               # mechanism B: h bars after the entry bar (slot arithmetic)
                    q = e + h
                    okq = has_e and (q in g.index) and (q <= fx) and bool(g.at[q, 'valid']) and bool(g.at[e, 'valid'])
                    row[f'h{h}_dd'] = float(d.loc[q] - d.loc[e]) if okq else np.nan
                    row[f'h{h}_rE'] = float(g.at[q, 'mid'] / g.at[e, 'mid'] - 1) if okq else np.nan
                    row[f'h{h}_LrU'] = float(row['L'] * (g.at[q, 'wap'] / g.at[e, 'wap'] - 1)) if okq else np.nan
                trades.append(row)

panel = pd.concat(panel_parts, ignore_index=True)
assert panel['ts'].max() < WALL
panel.to_parquet(os.path.join(OUT, 'panel.parquet'))
tr = pd.DataFrame(trades)
tr.to_parquet(os.path.join(OUT, 'trades.parquet'))
print('window-groups before / after anchor+L exclusions:', excl)
print('panel rows', len(panel), 'trades', len(tr))
print(tr.groupby(['cell', 'sym']).size().unstack(fill_value=0).to_string())
