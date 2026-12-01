"""P-0058 review, part 2 (checks only):
 (a) T1-T8 on the test year under the gap convention (gap day + next session invalid), 50 000 bootstrap draws x 3 seeds
 (b) intermediate scenarios for 2026-07-02
 (c) spot check: 5 largest + 5 random test trigger days recomputed from raw bars vs the validator's saved legs
 (d) 12:00-bar volume on trigger days (capacity)
Usage: python -I P-0058_criteria_spotcheck.py [--with-gap-files]
"""
import os, sys, glob
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'P-0058_stress.py')).read().split("print('gap files included:'")[0]
exec(src)                                                     # loaders, table(), ba_ret(), Boot, basket() from part 1

TEST0, MID = pd.Timestamp('2025-11-04'), pd.Timestamp('2026-05-06')


def ssr_flags(sym, full):
    tr = load(sym, 'TRADES')
    last = tr.groupby('day')['close'].last(); prev = last.shift(1)
    low_am = tr[tr['hm'] < '12:00'].groupby('day')['low'].min(); low_day = tr.groupby('day')['low'].min()
    hit = low_day <= 0.9 * prev
    f = (low_am <= 0.9 * prev.reindex(low_am.index)) | hit.shift(1).reindex(low_am.index).fillna(False).astype(bool)
    return f.reindex(full).fillna(False).astype(bool)


def build(gapinv, drop=()):
    G = {}
    for s in SYMS:
        g, missing, bad = table(s, gapinv)
        for (sym, day) in drop:
            if sym == s:
                g.loc[pd.Timestamp(day), 'trig'] = False
        for k in (0.0, 0.5, 1.0):
            g['r_k%s' % k], g['L_k%s' % k] = ba_ret(g, '12:00', '14:00', k)
        g['ssr'] = ssr_flags(s, g.index)
        G[s] = g[g.index >= TEST0]
    return G


def bk(G, col, mask):
    return pd.concat([G[s][col].where(mask(G[s])).rename(s) for s in SYMS], axis=1).mean(axis=1)


def criteria(G, label, seeds=(5801, 5802, 5803), nb=50000):
    global NB, SEED
    trig = lambda g: g['trig']
    A5, A1, A0 = bk(G, 'r_k0.5', trig), bk(G, 'r_k1.0', trig), bk(G, 'r_k0.0', trig)
    U = bk(G, 'L_k0.0', lambda g: g['ok']); dbar = bk(G, 'd', trig)
    up = bk(G, 'L_k0.0', lambda g: g['trig'] & (g['d'] > 0)); dn = bk(G, 'L_k0.0', lambda g: g['trig'] & (g['d'] < 0))
    T8 = bk(G, 'r_k0.5', lambda g: g['trig'] & ~((g['d'] < 0) & g['ssr']))
    v = A5.dropna().sort_values()
    print('\n=== %s ===' % label)
    print('n %d | k0 %+.2f | k0.5 %+.2f | k1 %+.2f (T3) | halves %+.1f / %+.1f (T5) | drop best 5 %+.1f (T6), 10 %+.1f | TQQQ %+.1f SOXL %+.1f (T7) | T8 %+.1f (n %d)' % (
        len(v), A0.mean() * 1e4, A5.mean() * 1e4, A1.mean() * 1e4, A5[A5.index < MID].mean() * 1e4, A5[A5.index >= MID].mean() * 1e4,
        v.iloc[:-5].mean() * 1e4, v.iloc[:-10].mean() * 1e4, G['TQQQ']['r_k0.5'].where(G['TQQQ']['trig']).mean() * 1e4,
        G['SOXL']['r_k0.5'].where(G['SOXL']['trig']).mean() * 1e4, T8.mean() * 1e4, T8.notna().sum()))
    print('X_long %+.1f | X_short %+.1f (T4) | U %+.2f' % ((up.mean() - U.mean()) * 1e4, (U.mean() - dn.mean()) * 1e4, U.mean() * 1e4))
    ps = []
    for sd in seeds:
        NB, SEED = nb, sd
        globals()['NB'], globals()['SEED'] = nb, sd
        B = Boot(U.dropna().index)
        b = B.bm(A5); bd = b * 0 + B.bm(A0) - B.bm(dbar) * B.bm(U)
        p = float(np.nanmean(b <= 0)); ps.append(p)
        print('  seed %d: k0.5 95%% [%+.1f, %+.1f] Bonf97.5 [%+.1f, %+.1f] p1 %.4f | D_A %+.1f [%+.1f, %+.1f] p1 %.4f' % (
            sd, *(np.nanpercentile(b, [2.5, 97.5, 1.25, 98.75]) * 1e4), p, (A0.mean() - dbar.mean() * U.mean()) * 1e4,
            *(np.nanpercentile(bd, [2.5, 97.5]) * 1e4), float(np.nanmean(bd <= 0))))
    p = float(np.mean(ps)); bf = 1 / (-np.e * p * np.log(p)) if p < 1 / np.e else 1.0
    od = 0.05 / 0.95 * bf
    print('  mean p %.4f -> BF bound %.1f -> posterior <= %.0f%% (prior 5%%) | Holm x4 %.3f, x3 %.3f' % (p, bf, 100 * od / (1 + od), 4 * p, 3 * p))
    return A5


A_orig = criteria(build(False), 'validator handling (orig)')
A_gap = criteria(build(True), 'gap day + next session invalid (brief main convention)')
criteria(build(False, drop=[('SOXL', '2026-07-02')]), 'orig, but SOXL leg of 2026-07-02 removed (true-close m ~ -12.4% < q 13.1%), TQQQ leg kept')
criteria(build(False, drop=[('SOXL', '2026-07-02'), ('TQQQ', '2026-07-02')]), 'orig, 2026-07-02 removed entirely (window unchanged)')

# ---------- (c) spot check against validator's saved legs ----------
print('\n=== spot check vs src/validator/V-0058_tables/test_legs_k05.csv ===')
vl = pd.read_csv(os.path.join(HERE, '..', 'validator', 'V-0058_tables', 'test_legs_k05.csv'), parse_dates=['day'])
vd = pd.read_csv(os.path.join(HERE, '..', 'validator', 'V-0058_tables', 'test_daily.csv'), parse_dates=['day']).set_index('day')['A_k05'].dropna()
best5 = list(vd.sort_values().index[-5:][::-1])
rest = vd.index.difference(best5)
rnd5 = list(pd.DatetimeIndex(np.random.default_rng(58).choice(rest, 5, replace=False)).sort_values())
RAW = {}
for s in SYMS:
    for w in ('TRADES', 'BID_ASK'):
        fs = [f for f in sorted(glob.glob(os.path.join(ROOT, s, 'SMART_' + w, '*.parquet'))) if not os.path.basename(f).startswith('gap_')]
        d = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True).drop_duplicates('ts')
        d['et'] = pd.to_datetime(d['ts'], utc=True).dt.tz_convert(TZ).dt.tz_localize(None)
        RAW[s, w] = d.set_index('et').sort_index()
maxdiff = 0.0
for day in best5 + rnd5:
    tag = 'BEST' if day in best5 else 'RAND'
    rows = vl[(vl['day'] == day) & vl['trig']]
    mine = []
    for r in rows.itertuples():
        t, b = RAW[r.sym, 'TRADES'], RAW[r.sym, 'BID_ASK']
        c1155 = t.loc[day + pd.Timedelta('11:55:00'), 'close']
        prevday = t[(t.index < day) & (t.index.strftime('%H:%M') == '15:55')].index[-1]
        m = c1155 / t.loc[prevday, 'close'] - 1
        e, x = b.loc[day + pd.Timedelta('12:00:00')], b.loc[day + pd.Timedelta('14:00:00')]
        me, he, mx, hx = (e['open'] + e['close']) / 2, (e['close'] - e['open']) / 2, (x['open'] + x['close']) / 2, (x['close'] - x['open']) / 2
        if m > 0:
            buy, sell = me + .5 * he, mx - .5 * hx; ret = sell / buy - 1 - 2 * max(1.0, 0.005 * 1e4 / buy) / 1e4
        else:
            sell, buy = me - .5 * he, mx + .5 * hx; ret = 1 - buy / sell - 2 * max(1.0, 0.005 * 1e4 / sell) / 1e4
        mine.append(ret); maxdiff = max(maxdiff, abs(ret - r.rA), abs(m - r.m))
        print('  %s %s %s prev15:55=%s(%.2f) c11:55=%.2f m %+.2f%% (val %+.2f%%) q %.2f%% | bid/ask 12:00 %.3f/%.3f 14:00 %.3f/%.3f | ret %+.1f bp (val %+.1f)' % (
            tag, day.date(), r.sym, prevday.date(), t.loc[prevday, 'close'], c1155, m * 100, r.m * 100, r.q * 100, e['open'], e['close'], x['open'], x['close'], ret * 1e4, r.rA * 1e4))
    print('  -> %s basket %+.1f bp | validator daily %+.1f bp' % (day.date(), np.mean(mine) * 1e4, vd[day] * 1e4))
print('max abs difference vs validator (return or m): %.2e' % maxdiff)

# ---------- (d) capacity ----------
print('\n=== 12:00 bar TRADES volume on test trigger days (shares, as stored) and $ ===')
G = build(False)
for s in SYMS:
    t = RAW[s, 'TRADES']; days = G[s].index[G[s]['trig']]
    vol = pd.Series([t.loc[d + pd.Timedelta('12:00:00'), 'volume'] for d in days]); wap = pd.Series([t.loc[d + pd.Timedelta('12:00:00'), 'wap'] for d in days])
    print('%s: median volume %.0f (p10 %.0f) | median $ %.1f M (p10 %.1f M)' % (s, vol.median(), vol.quantile(.1), (vol * wap).median() / 1e6, (vol * wap).quantile(.1) / 1e6))
