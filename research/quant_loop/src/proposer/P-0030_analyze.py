"""P-0030 analyze: training-period evidence for K1 (spec proposals/P-0030.md sections 2-7).
Input is P-0030_tables/legs.parquet built by P-0030_build.py from levetf_common.load_bars (train only).
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0030_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
REPORT = ['KORU', 'MSTU', 'SOXS']
EXITS = ['X1', 'X2', 'X3', 'X4']
M = 8
ON_END = pd.Timestamp('2024-08-05 20:00', tz=NY); OFF_START = pd.Timestamp('2024-08-16 00:00', tz=NY)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
EXCLUDE_FLAGGED = '--exclude-flagged' in sys.argv                # literal reading of the self-check rule (sensitivity)
if EXCLUDE_FLAGGED:
    f = pd.read_csv(os.path.join(OUT, 'selfcheck.csv'), parse_dates=['day'])
    td = pd.to_datetime(pd.read_csv(os.path.join(OUT, 'tdays.csv')).iloc[:, 0]).tolist()
    for _, r in f.iterrows():
        i = td.index(r['day']); bad = set(td[max(0, i - 1): i + 2])
        legs = legs[~((legs['sym'] == r['sym']) & legs['cycle'].isin(bad))]


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px):
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def rets(d, ent, ex, k, fee=None):
    """long and short net returns for entry point ent, exit point ex, at k; NaN where either leg is unfillable"""
    good = ok(d, ent) & ok(d, ex)
    bi = d[ent + '_mid'] + k * d[ent + '_half']; so = d[ex + '_mid'] - k * d[ex + '_half']
    si = d[ent + '_mid'] - k * d[ent + '_half']; bo = d[ex + '_mid'] + k * d[ex + '_half']
    if fee is None:
        cL = comm(bi) + comm(so); cS = comm(si) + comm(bo)
    else:
        cL = cS = 2 * fee
    if k == 0 and fee is None:
        cL = cS = 0.0                                             # k0 = gross mid-to-mid, no commission
    rL = (so / bi - 1 - cL).where(good); rS = (1 - bo / si - cS).where(good)
    return rL, rS


def boot(daily, n=10000, seed=30, p=0.25):
    """stationary block bootstrap over ISO weeks (circular, mean block 4 weeks); statistic = sum / count"""
    daily = daily.dropna()
    iso = daily.index.isocalendar()
    wk = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
    g = pd.DataFrame({'w': wk, 'r': daily.values}).groupby('w')['r'].agg(['sum', 'count']).sort_index()
    s, c = g['sum'].values, g['count'].values; W = len(g)
    rng = np.random.default_rng(seed)
    idx = np.empty((n, W), dtype=np.int64); idx[:, 0] = rng.integers(0, W, n)
    new = rng.random((n, W)) < p; jump = rng.integers(0, W, (n, W))
    for j in range(1, W):
        idx[:, j] = np.where(new[:, j], jump[:, j], (idx[:, j - 1] + 1) % W)
    return s[idx].sum(1) / c[idx].sum(1)


def summ(daily, tag=''):
    daily = daily.dropna()
    b = boot(daily)
    lo, hi = np.percentile(b, [2.5, 97.5]); a = 100 * 0.05 / M / 2; blo, bhi = np.percentile(b, [a, 100 - a])
    return dict(n=len(daily), mean=daily.mean() * 1e4, lo95=lo * 1e4, hi95=hi * 1e4, loB=blo * 1e4, hiB=bhi * 1e4,
                p1=(b <= 0).mean(), sd_boot=b.std() * 1e4, win=(daily > 0).mean() * 100)


def basket(d, ent, ex, k, side, syms=MEMBERS, fee=None):
    d = d[d['sym'].isin(syms)]
    rL, rS = rets(d, ent, ex, k, fee)
    r = rL if side == 'L' else rS
    return r.groupby(d['cycle']).mean(), r.groupby(d['cycle']).count(), r.groupby(d['sym']).mean() * 1e4


cyc = legs.drop_duplicates('cycle').set_index('cycle').sort_index()
seg_on = cyc.index[cyc['entry_ts'] < ON_END]; seg_off = cyc.index[cyc['entry_ts'] >= OFF_START]
summer = cyc.index[cyc['summer']]; winter = cyc.index[~cyc['summer']]
print('=== P-0030 training evidence', '(flagged gap days EXCLUDED, sensitivity)' if EXCLUDE_FLAGGED else '(main)', '===')
print('cycles', len(cyc), 'on', len(seg_on), 'off', len(seg_off), 'summer', len(summer), 'winter', len(winter))

# ---------- fillability / spreads ----------
mem = legs[legs['sym'].isin(MEMBERS)]
print('\n-- fillable counts and half-spread (bp) at each point, members --')
rows = []
for p in ['entry', 'bench', 'X1', 'X2', 'X3', 'X4']:
    g = ok(mem, p); hs = (mem[p + '_half'] / mem[p + '_mid'] * 1e4)
    miss = mem[p + '_mid'].isna()
    rows.append(dict(point=p, member_cycles=len(mem), fillable=int(g.sum()), missing=int(miss.sum()),
                     wide_or_bad=int((~g & ~miss).sum()), half_med=hs[g].median(), half_p90=hs[g].quantile(.9), half_mean=hs[g].mean()))
print(pd.DataFrame(rows).round(1).to_string(index=False))
e = mem.assign(ok=ok(mem, 'entry'))
print('entry fillable by season:', e.groupby('summer')['ok'].agg(['sum', 'count']).to_dict('index'))
print('entry half-spread bp by sym/season (median):')
print((e[e['ok']].assign(h=lambda x: x['entry_half'] / x['entry_mid'] * 1e4).groupby(['sym', 'summer'])['h'].median().unstack().round(1)).to_string())
wd = cyc.assign(wd=cyc['entry_ts'].dt.dayofweek, has=mem.assign(ok=ok(mem, 'entry')).groupby('cycle')['ok'].any())
print('cycles with no fillable member at entry, by entry weekday (0=Mon..6=Sun) and season:')
print(wd[~wd['has']].groupby(['summer', 'wd']).size().to_string())

# ---------- main table: 8 cells ----------
res = []; daily_store = {}
for ex in EXITS:
    for side in 'LS':
        d05, cnt, bysym = basket(legs, 'entry', ex, 0.5, side)
        d0, _, _ = basket(legs, 'entry', ex, 0.0, side); d1, _, _ = basket(legs, 'entry', ex, 1.0, side)
        dk, _, _ = basket(legs, 'entry', ex, 0.5, side, fee=0.0025)
        s = summ(d05); s0 = summ(d0); s1 = summ(d1)
        # timing benchmark: same members where both entries are fillable
        m_ = legs[legs['sym'].isin(MEMBERS)]
        a = rets(m_, 'entry', ex, 0.5)[0 if side == 'L' else 1]; b = rets(m_, 'bench', ex, 0.5)[0 if side == 'L' else 1]
        dl = (a - b).groupby(m_['cycle']).mean(); sd = summ(dl)
        dd = d05.dropna()
        on = dd.reindex(seg_on).dropna(); off = dd.reindex(seg_off).dropna()
        drop5 = dd.sort_values().iloc[:-5].mean() * 1e4
        borrow = dd.copy();
        if side == 'S':
            borrow.loc[borrow.index.isin(winter)] -= 0.10 / 365
        row = dict(exit=ex, side=side, n=s['n'], k0=s0['mean'], k05=s['mean'], lo95=s['lo95'], hi95=s['hi95'], loB=s['loB'], hiB=s['hiB'],
                   p1=s['p1'], t=s['mean'] / s['sd_boot'], k1=s1['mean'], k1_lo=s1['lo95'], k1_hi=s1['hi95'], win=s['win'],
                   on=on.mean() * 1e4, off=off.mean() * 1e4, n_on=len(on), n_off=len(off),
                   pos_members=int((bysym > 0).sum()), delta=sd['mean'], d_lo=sd['lo95'], d_hi=sd['hi95'], n_delta=sd['n'],
                   drop5=drop5, korea_fee=dk.mean() * 1e4, borrow10=borrow.mean() * 1e4,
                   summer=dd.reindex(summer).mean() * 1e4, winter=dd.reindex(winter).mean() * 1e4)
        for y in (2023, 2024, 2025):
            row[f'y{y}'] = dd[dd.index.year == y].mean() * 1e4
        for sname, v in bysym.items():
            row[sname] = v
        G = dict(G1=(s['mean'] > 0) and (s['lo95'] > 0), G2=s1['mean'] > 0, G3=(on.mean() > 0) and (on.mean() >= off.mean()),
                 G4=int((bysym > 0).sum()) >= 4, G5=sd['mean'] > 0)
        row.update(G); row['GATE'] = all(G.values())
        res.append(row); daily_store[(ex, side)] = dd
        if ex == 'X1' and side == 'L':
            print('\nmembers per cycle (X1 long, k0.5):', cnt[cnt > 0].value_counts().sort_index().to_dict(), 'cycles with 0:', int((cnt == 0).sum()))
R = pd.DataFrame(res)
print('\n-- main: basket mean per cycle, bp (k0 gross mid-to-mid no commission; k0.5 primary; k1) --')
print(R[['exit', 'side', 'n', 'k0', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 't', 'k1', 'k1_lo', 'k1_hi', 'win']].round(2).to_string(index=False))
print('\n-- gate inputs --')
print(R[['exit', 'side', 'on', 'off', 'n_on', 'n_off', 'pos_members', 'delta', 'd_lo', 'd_hi', 'n_delta', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(2).to_string(index=False))
print('\n-- report: by year / season / sensitivity (k0.5, bp) --')
print(R[['exit', 'side', 'y2023', 'y2024', 'y2025', 'summer', 'winter', 'drop5', 'korea_fee', 'borrow10']].round(1).to_string(index=False))
print('\n-- by member (k0.5, bp) --')
print(R[['exit', 'side'] + MEMBERS].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main_excl.csv' if EXCLUDE_FLAGGED else 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']][['exit', 'side']].values.tolist())

# ---------- on - off difference with interval (gross k0, long) ----------
print('\n-- on minus off, long k0 gross (bp), simple two-sample bootstrap of weekly blocks --')
for ex in EXITS:
    d0 = basket(legs, 'entry', ex, 0.0, 'L')[0].dropna()
    bon = boot(d0.reindex(seg_on).dropna(), seed=31); boff = boot(d0.reindex(seg_off).dropna(), seed=32)
    df = (bon - boff) * 1e4
    print(ex, 'on %.1f off %.1f diff %.1f [%.1f, %.1f]' % (d0.reindex(seg_on).mean() * 1e4, d0.reindex(seg_off).mean() * 1e4,
                                                             (d0.reindex(seg_on).mean() - d0.reindex(seg_off).mean()) * 1e4, *np.percentile(df, [2.5, 97.5])))

# ---------- X4 with the 15:55 bar; report-only symbols ----------
print('\n-- X4 using the 15:55 bar instead of 16:00 (k0.5, bp) --')
for side in 'LS':
    print(side, summ(basket(legs, 'entry', 'X4b', 0.5, side)[0]))
print('\n-- report-only symbols (k0 / k0.5 long / k0.5 short, bp) --')
for sname in REPORT:
    for ex in EXITS:
        g = basket(legs, 'entry', ex, 0.0, 'L', [sname])[0].dropna(); l = basket(legs, 'entry', ex, 0.5, 'L', [sname])[0].dropna()
        s_ = basket(legs, 'entry', ex, 0.5, 'S', [sname])[0].dropna()
        bl = boot(l)
        print(sname, ex, 'n', len(l), 'k0 %.1f  L %.1f [%.1f, %.1f]  S %.1f' % (g.mean() * 1e4, l.mean() * 1e4, *(np.percentile(bl, [2.5, 97.5]) * 1e4), s_.mean() * 1e4))

# ---------- mechanism: ETF mid return - L x underlying ----------
print('\n-- mechanism: ETF mid-to-mid return minus L x underlying same-window TRADES return (bp) --')
lev = legs['sym'].map({'TQQQ': 3.0, 'SOXL': 3.0, 'BITX': 2.0})
est = (legs['lev_est'] * 2).round() / 2
tsll = np.where(legs['cycle'] < pd.Timestamp('2024-04-02'), 1.5, 2.0)
legs['L'] = np.where(legs['sym'] == 'TSLL', tsll, np.where(legs['sym'].isin(['NVDL', 'CONL']), est, lev))
for sname in ['TSLL', 'NVDL', 'CONL']:
    x = legs[legs['sym'] == sname].sort_values('cycle')
    e_ = ((x['lev_est'] * 2).round() / 2)
    ch = x.loc[e_.ne(e_.shift()) & e_.notna(), ['cycle']].assign(L=e_)
    print(sname, 'estimated L (20-day trailing slope, rounded 0.5) change points:', [(str(c.date()), l) for c, l in zip(ch['cycle'], ch['L'])][:14],
          '| raw slope median before/after 2024-04-02: %.2f / %.2f' % (x[x['cycle'] < '2024-04-02']['lev_est'].median(), x[x['cycle'] >= '2024-04-02']['lev_est'].median()))
mrows = []
for ex in EXITS:
    m_ = legs[legs['sym'].isin(MEMBERS)].copy()
    good = ok(m_, 'entry') & ok(m_, ex) & m_['u_entry'].notna() & m_['u_' + ex].notna() & m_['L'].notna()
    etf = m_[ex + '_mid'] / m_['entry_mid'] - 1; u = m_['u_' + ex] / m_['u_entry'] - 1
    dev = (etf - m_['L'] * u).where(good)
    row = dict(exit=ex)
    for sname in MEMBERS:
        row[sname] = dev[m_['sym'] == sname].mean() * 1e4
    db = dev.groupby(m_['cycle']).mean().dropna(); s = summ(db)
    row.update(basket=s['mean'], lo=s['lo95'], hi=s['hi95'], n=s['n'], on=db.reindex(seg_on).mean() * 1e4, off=db.reindex(seg_off).mean() * 1e4,
               med=db.median() * 1e4, und_L_ret=(m_['L'] * u).where(good).groupby(m_['cycle']).mean().mean() * 1e4)
    mrows.append(row)
print(pd.DataFrame(mrows).round(1).to_string(index=False))
