"""P-0053 build: per trading day D (signal carrier TQQQ, PRE TRADES bars)
  slot T in {07:00, 08:00, 08:30, 09:00}:  r_T = close(T bar) / close(T-5min bar) - 1 ;  v_T = volume(T bar)
  Qr_T(p), Qv_T(p) = p-th percentile of the previous 60 valid days' |r_T| / v_T (D excluded), p in {70, 80, 90}
  shock(08:30) = |r| >= Qr and v >= Qv.   p selected = trigger share closest to 15 % (ties -> higher).
  BID_ASK quotes of TQQQ / SOXL / SOXS at 07:05, 08:05, 08:35, 09:05, 09:30, 10:30, 15:55.
Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step after reading); train() repeats it.
Prints SIGNAL distributions / trigger rates only (nothing after the signal bar's close).  Output: P-0053_tables/days.parquet
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0053_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
LOOK = 60; GRID = [70, 80, 90]; TARGET = 0.15
SLOTS = {'0700': (7, 0), '0800': (8, 0), '0830': (8, 30), '0900': (9, 0)}
POINTS = {'0705': '07:05', '0805': '08:05', '0835': '08:35', '0905': '09:05', '0930': '09:30', '1030': '10:30', '1555': '15:55'}
HALF = pd.DatetimeIndex(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03'])
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def at(df, col, hh, mm):
    t = df.index
    x = df[(t.hour == hh) & (t.minute == mm)][col]
    x.index = x.index.tz_localize(None).normalize()
    return x


def roll_q(values, look, q):
    """q-th percentile of the previous `look` valid values strictly before each row"""
    out = []; vals = []
    for x in values:
        out.append(np.percentile(vals[-look:], q) if len(vals) >= look else np.nan)
        if not np.isnan(x):
            vals.append(x)
    return np.array(out)


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    rth = tq[tq['sess'] == 'RTH']
    days = at(rth, 'open', 9, 30).index
    d = pd.DataFrame(index=days); d['D'] = days
    d['half_day'] = d.index.isin(HALF)
    for name, (hh, mm) in SLOTS.items():
        pm = mm - 5; ph = hh
        if pm < 0:
            pm += 60; ph -= 1
        c = at(tq, 'close', hh, mm).reindex(days); cp = at(tq, 'close', ph, pm).reindex(days)
        v = at(tq, 'volume', hh, mm).reindex(days)
        d['r_' + name] = c / cp - 1
        d['v_' + name] = v.where(d['r_' + name].notna())
        for p in GRID:
            d[f'Qr_{name}_{p}'] = roll_q(d['r_' + name].abs().values, LOOK, p)
            d[f'Qv_{name}_{p}'] = roll_q(d['v_' + name].values, LOOK, p)
    # Rule 201 carry-over flag (count only)
    rday = pd.DatetimeIndex(rth.index.tz_localize(None).normalize())
    low = rth.groupby(rday)['low'].min(); last = rth.groupby(rday)['close'].last()
    d['ssr'] = (low.shift(1) <= 0.9 * last.shift(2)).reindex(days).fillna(False).values
    for sym in ('TQQQ', 'SOXL', 'SOXS'):
        ba = train(load_bars(sym, 'BID_ASK'))
        for p, hhmm in POINTS.items():
            ts = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + hhmm, tz=NY) for x in days])
            q = ba.reindex(ts)
            d[f'{sym}_{p}_mid'] = q['mid'].values; d[f'{sym}_{p}_half'] = q['half'].values; d[f'{sym}_{p}_bid'] = q['bid'].values
    d['entry_ts'] = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d ') + '07:05', tz=NY) for x in days])
    d = d[d['entry_ts'] < WALL]

    # ---- signal-only printout ----
    print('TQQQ trading days', len(d), d.index.min().date(), d.index.max().date())
    for name in SLOTS:
        print(f"slot {name}: valid r {int(d['r_' + name].notna().sum())}  missing {int(d['r_' + name].isna().sum())}  |r| median {d['r_' + name].abs().median()*1e4:.1f} bp  p90 {d['r_' + name].abs().quantile(.9)*1e4:.1f}  p99 {d['r_' + name].abs().quantile(.99)*1e4:.1f}  vol median {d['v_' + name].median():.0f}")
    w = d[d['Qr_0830_70'].notna() & d['r_0830'].notna()]
    print('\nwarm days with an 08:30 signal:', len(w), w.index.min().date(), w.index.max().date())
    share = {}
    for p in GRID:
        a = w['r_0830'].abs() >= w[f'Qr_0830_{p}']; b = w['v_0830'] >= w[f'Qv_0830_{p}']
        sh = a & b; share[p] = sh.mean()
        up = sh & (w['r_0830'] > 0); dn = sh & (w['r_0830'] < 0)
        print(f"p {p}: |r| cond {a.mean():.3f}  vol cond {b.mean():.3f}  JOINT {sh.mean():.3f} (n {int(sh.sum())}; up {int(up.sum())} dn {int(dn.sum())})"
              f"  by year {sh.groupby(w.index.year).sum().to_dict()}  halves {int(sh[w.index < '2024-09-01'].sum())}/{int(sh[w.index >= '2024-09-01'].sum())}"
              f"  by weekday {sh.groupby(w.index.dayofweek).sum().to_dict()}  median |r| of shocks {w.loc[sh, 'r_0830'].abs().median()*1e4:.0f} bp  ssr {int(w.loc[sh, 'ssr'].sum())}")
    best = min(GRID, key=lambda p: (abs(share[p] - TARGET), -p))
    print('SELECTED p (closest to 15 %, ties -> higher):', best)
    sh = (w['r_0830'].abs() >= w[f'Qr_0830_{best}']) & (w['v_0830'] >= w[f'Qv_0830_{best}'])
    print('\nplacebo counts at selected p (signal only):')
    for name in ('0700', '0800', '0900'):
        ok = w['r_' + name].notna() & w[f'Qv_{name}_{best}'].notna()
        volc = w['v_' + name] >= w[f'Qv_{name}_{best}']
        mag = ok & volc & (w['r_' + name].abs() >= w[f'Qr_0830_{best}'])
        rk = ok & volc & (w['r_' + name].abs() >= w[f'Qr_{name}_{best}'])
        if name == '0900':
            mag &= ~sh; rk &= ~sh
        print(f"  slot {name}: PL-mag {int(mag.sum())}  PL-rank {int(rk.sum())}")
    print('\nlargest 25 shocks by |r| (for eyeballing against known release days; rule unchanged):')
    t = w[sh].assign(absr=lambda x: x['r_0830'].abs()).nlargest(25, 'absr')
    print((t[['r_0830']] * 1e4).round(0).assign(v=t['v_0830'], wd=t.index.dayofweek).to_string())
    print('\nquote availability on warm days (missing bars): ', {c: int(w[c].isna().sum()) for c in w.columns if c.endswith('_mid')})
    open(os.path.join(OUT, 'p_selected.txt'), 'w').write(str(best))
    d.to_parquet(os.path.join(OUT, 'days.parquet'))


if __name__ == '__main__':
    main()
