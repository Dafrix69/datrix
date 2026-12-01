"""P-0055 stage A: build signals + quotes, and choose the entry bar from SPREADS ONLY (no return is computed or printed here).
Spec: proposals/P-0055.md sections 2-3. Reads only through levetf_common.load_bars (train only); wall repeated explicitly.
Output: P-0055_tables/legs.parquet, selfcheck.csv, spread.csv
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0055_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
CARRIERS = ['TQQQ', 'SOXL']
BASKET = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
HALF = {pd.Timestamp(x) for x in ['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03']}
WIN, MINP = 60, 40
BARS = {'e00': (16, 0), 'e05': (16, 5), 'e15': (16, 15), 'm30': (16, 30), 'x': (19, 55)}


def load(sym, what):
    d = load_bars(sym, what)
    d = d[d.index < WALL]          # TIME WALL (train only): first step after reading
    return d


def at(d, days, h, m, col):
    idx = pd.DatetimeIndex([pd.Timestamp(x.strftime('%Y-%m-%d') + f' {h:02d}:{m:02d}', tz=NY) for x in days])
    return pd.Series(d[col].reindex(idx).values, index=days)


def build():
    tq = load('TQQQ', 'TRADES')
    o = tq[(tq.index.hour == 9) & (tq.index.minute == 30)]
    days = pd.DatetimeIndex(sorted(set(o.index.tz_localize(None).normalize())))
    is_half = np.array([d in HALF for d in days])
    rows, flags = [], []
    for sym in BASKET + ['SOXS']:
        tr, ba = load(sym, 'TRADES'), load(sym, 'BID_ASK')
        c50, c55, c1255, o930 = at(tr, days, 15, 50, 'close'), at(tr, days, 15, 55, 'close'), at(tr, days, 12, 55, 'close'), at(tr, days, 9, 30, 'open')
        lastc = pd.Series(np.where(is_half, c1255.values, c55.values), index=days)   # last RTH trade close of each day
        prev = lastc.shift(1)                                                        # previous trading day's close (known before t)
        df = pd.DataFrame({'sym': sym, 'day': days, 'half_day': is_half, 'c55': c55.values, 'prev': prev.values,
                           'rcc': (c55 / prev - 1).values, 'roc': (c55 / o930 - 1).values, 'r5': (c55 / c50 - 1).values})
        for tag, (h, m) in BARS.items():
            for col in ('mid', 'half', 'bid'):
                df[f'{tag}_{col}'] = at(ba, days, h, m, col).values
        for sg, lim in (('rcc', 0.40), ('roc', 0.40), ('r5', 0.10)):
            bad = df[sg].abs() > lim
            for _, x in df[bad].iterrows():
                flags.append(dict(sym=sym, day=x['day'], sig=sg, r=x[sg]))
            el = (~df['half_day']) & df[sg].notna() & (~bad)
            df[f'elig_{sg}'] = el
            e = df[el]
            for q in (80, 90):
                thr = e[sg].abs().shift(1).rolling(WIN, min_periods=MINP).quantile(q / 100)   # strictly prior cycles only
                df[f'thr_{sg}_{q}'] = thr.reindex(df.index)
        rows.append(df)
    legs = pd.concat(rows, ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    pd.DataFrame(flags, columns=['sym', 'day', 'sig', 'r']).to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    return legs


def main():
    legs = build()
    pd.set_option('display.width', 250, 'display.max_columns', 100, 'display.float_format', lambda v: f'{v:.2f}')
    fl = pd.read_csv(os.path.join(OUT, 'selfcheck.csv'))
    print('selfcheck flags', len(fl)); print(fl.to_string() if len(fl) else '')
    L = legs[legs['sym'].isin(BASKET) & legs['elig_rcc'] & legs['thr_rcc_80'].notna()].copy()
    L['trig'] = L['rcc'].abs() >= L['thr_rcc_80']
    L['up'] = L['rcc'] > 0
    C = L[L['sym'].isin(CARRIERS)]
    print('eligible cycles', C['day'].nunique(), C['day'].min().date(), C['day'].max().date())
    print('member-day trigger rate by sym:', L.groupby('sym')['trig'].mean().round(3).to_dict())
    print('carriers: trig member-days', int(C['trig'].sum()), 'up', int((C['trig'] & C['up']).sum()), 'down', int((C['trig'] & ~C['up']).sum()),
          '| trig cycles', C[C['trig']]['day'].nunique(), 'up-cycles', C[C['trig'] & C['up']]['day'].nunique(), 'down-cycles', C[C['trig'] & ~C['up']]['day'].nunique())
    print('thr median bp by sym', (L.groupby('sym')['thr_rcc_80'].median() * 1e4).round(0).to_dict())
    rows = []
    for scope, g0 in (('carriers', C), ('TQQQ', C[C['sym'] == 'TQQQ']), ('SOXL', C[C['sym'] == 'SOXL']), ('basket6', L)):
        for samp, g in (('trig', g0[g0['trig']]), ('all', g0)):
            for tag in BARS:
                rel = g[f'{tag}_half'] / g[f'{tag}_mid'] * 1e4
                ok = (g[f'{tag}_bid'] > 0) & (g[f'{tag}_half'] >= 0) & (rel <= 200)
                rows.append(dict(scope=scope, sample=samp, bar=tag, n=len(g), unfillable=int((~ok).sum()),
                                 half_mean_bp=rel[ok].mean(), half_med_bp=rel[ok].median(), half_p90_bp=rel[ok].quantile(0.9)))
    S = pd.DataFrame(rows); S.to_csv(os.path.join(OUT, 'spread.csv'), index=False)
    print(S.to_string())
    t = S[(S['scope'] == 'carriers') & (S['sample'] == 'trig') & S['bar'].isin(['e00', 'e05', 'e15'])].set_index('bar')['half_mean_bp']
    pick = [b for b in ('e00', 'e05', 'e15') if t[b] <= 1.2 * t.min()][0]
    print('\nENTRY BAR RULE: earliest with mean half-spread <= 1.2 x min ->', pick, t.round(2).to_dict())


if __name__ == '__main__':
    main()
