"""P-0048 build: per member x trading day D
  g  = 09:25 PRE TRADES close / previous RTH last close - 1          (gap, known 09:30:00)
  G  = median of the previous 60 valid |g| (D excluded)
  V  = sum of PRE TRADES volume 04:00-09:25;  B20 / B60 = median of the previous 20 / 60 days' V (>0, D excluded);  A = V / B
  SSR flag (Rule 201 carry-over): D-1 RTH low <= 0.9 x close(D-2)
  BID_ASK quotes at 09:30, 10:00, 15:55 bars (also SOXS).
Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step after reading); train() repeats it.
Prints SIGNAL distributions / trigger rates only (no returns).  Output: P-0048_tables/legs.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0048_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
LOOK = 60; VLOOK = 20; BREAK = 0.35; GRID = [1.5, 2.0, 3.0]
HALF = pd.DatetimeIndex(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
POINTS = (('E', '09:30'), ('X10', '10:00'), ('X16', '15:55'))


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def roll_prev(values, look, fn, positive_only=False):
    """fn over the previous `look` valid values strictly before each row"""
    out = []; vals = []
    for x in values:
        out.append(fn(vals[-look:]) if len(vals) >= look else np.nan)
        if not np.isnan(x) and (x > 0 or not positive_only):
            vals.append(x)
    return out


def quotes(ba, days, d):
    for p, hhmm in POINTS:
        ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + hhmm, tz=NY) for x in days])
        q = ba.reindex(ts)
        d[p + '_mid'] = q['mid'].values; d[p + '_half'] = q['half'].values; d[p + '_bid'] = q['bid'].values
        if p == 'E':
            d['entry_ts'] = ts
    return d


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    rq = tq[tq['sess'] == 'RTH']
    o930 = at(rq, 'open', 9, 30); c1555 = at(rq, 'close', 15, 55)
    elig = o930.index.intersection(c1555.index).difference(HALF)
    print('TQQQ trading days', len(o930), ' full sessions', len(elig))
    legs = []
    for sym in MEMBERS:
        tr = train(load_bars(sym, 'TRADES')); ba = train(load_bars(sym, 'BID_ASK'))
        rth = tr[tr['sess'] == 'RTH']
        day = pd.DatetimeIndex(rth.index.tz_localize(None).normalize())
        last_close = rth.groupby(day)['close'].last()
        low = rth.groupby(day)['low'].min()
        c1255 = at(rth, 'close', 12, 55)
        for h in HALF:
            if h in last_close.index and h in c1255.index:
                last_close.loc[h] = c1255.loc[h]
        pre = tr[tr['sess'] == 'PRE']
        pday = pd.DatetimeIndex(pre.index.tz_localize(None).normalize())
        V = pre.groupby(pday)['volume'].sum()
        nbar = pre.groupby(pday)['volume'].size()
        d = pd.DataFrame({'cprev': last_close.shift(1), 'p925': at(pre, 'close', 9, 25), 'V': V, 'npre': nbar}).reindex(last_close.index)
        d['g'] = d['p925'] / d['cprev'] - 1
        d['brk'] = d['g'].abs() > BREAK
        d['valid'] = d['g'].notna() & ~d['brk']
        d['G'] = roll_prev(d['g'].abs().where(d['valid']).values, LOOK, np.median)
        d['B20'] = roll_prev(d['V'].values, VLOOK, np.median, positive_only=True)
        d['B60'] = roll_prev(d['V'].values, 60, np.median, positive_only=True)
        d['A'] = d['V'] / d['B20']; d['A60'] = d['V'] / d['B60']
        d['warm'] = d['G'].notna() & d['B20'].notna() & d['A'].notna()
        d['up'] = d['valid'] & d['warm'] & (d['g'] >= d['G']); d['dn'] = d['valid'] & d['warm'] & (d['g'] <= -d['G'])
        d['ssr'] = (low.shift(1) <= 0.9 * last_close.shift(2)).reindex(d.index).fillna(False)
        d['sym'] = sym; d['D'] = d.index; d['elig'] = d.index.isin(elig)
        d = quotes(ba, d.index, d)
        legs.append(d.reset_index(drop=True))
    legs = pd.concat(legs, ignore_index=True)
    legs = legs[legs['entry_ts'] < WALL]
    # SOXS quotes on the same days (cell C4)
    sx = train(load_bars('SOXS', 'BID_ASK'))
    days = pd.DatetimeIndex(sorted(legs['D'].unique()))
    s = quotes(sx, days, pd.DataFrame({'D': days}))
    s = s[s['entry_ts'] < WALL]
    s.to_parquet(os.path.join(OUT, 'soxs.parquet'))

    # ---- signal-only printout (no returns) ----
    w = legs[legs['elig'] & legs['warm'] & legs['valid']]
    print('warm eligible valid member-days', len(w), 'days', w['D'].nunique(), w['D'].min().date(), w['D'].max().date())
    print('\nA = V / median(prev 20 V): quantiles per member and pooled')
    qs = [.05, .25, .5, .75, .8, .9, .95, .99]
    print(pd.concat([w.groupby('sym')['A'].quantile(qs).unstack(), w['A'].quantile(qs).to_frame('POOLED').T]).round(2).to_string())
    print('pre-market bars per day (median/min):', w.groupby('sym')['npre'].agg(['median', 'min']).to_dict())
    print('\npooled share of member-days with A >= m (all) | among up-gap | among down-gap:')
    for m in GRID:
        print(f"  m {m}: all {(w['A'] >= m).mean():.3f}   up {(w.loc[w['up'], 'A'] >= m).mean():.3f}   dn {(w.loc[w['dn'], 'A'] >= m).mean():.3f}")
    print(f"up share {w['up'].mean():.3f}  dn share {w['dn'].mean():.3f}   spearman(A, |g|) {w['A'].corr(w['g'].abs(), method='spearman'):.2f}")
    best = min(GRID, key=lambda m: (abs((w['A'] >= m).mean() - 0.20), -m))
    print('SELECTED m (closest to 20 %, ties -> larger):', best)
    for m in GRID:
        hu = w[w['up'] & (w['A'] >= m)]; gu0 = w[w['up'] & (w['A'] < m)]; ld = w[w['dn'] & (w['A'] >= m)]
        c = hu.groupby('D').size()
        print(f"\nm {m}: HU member-days {len(hu)} ({len(hu)/len(w):.3f})  HU cycles {len(c)} ({len(c)/w['D'].nunique():.3f})  members/day {c.value_counts().sort_index().to_dict()}"
              f"  by year {c.groupby(c.index.year).size().to_dict()}  halves {int((c.index < '2024-09-01').sum())}/{int((c.index >= '2024-09-01').sum())}")
        print(f"   by member HU {hu.groupby('sym').size().reindex(MEMBERS).to_dict()}  GU0 member-days {len(gu0)} cycles {gu0['D'].nunique()}  LD member-days {len(ld)} cycles {ld['D'].nunique()}"
              f"   median g: HU {hu['g'].median()*100:.2f}% GU0 {gu0['g'].median()*100:.2f}%   SSR among HU {int(hu['ssr'].sum())}")
    print('\ntop 12 A (check for split artefacts):')
    print(w.nlargest(12, 'A')[['D', 'sym', 'A', 'g', 'V', 'B20']].to_string(index=False))
    legs.attrs = {}
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    open(os.path.join(OUT, 'm_selected.txt'), 'w').write(str(best))


if __name__ == '__main__':
    main()
