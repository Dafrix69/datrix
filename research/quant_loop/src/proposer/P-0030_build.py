"""P-0030 build: per symbol x cycle quotes at entry (09:00 KST = 00:00 UTC), bench entry (16:00 ET same evening)
and the four exits. Reads ONLY through levetf_common.load_bars (time wall inside the loader, first step after reading:
bars with start < 2025-11-03 20:00 ET). Also runs the split / adjustment self-check and the leverage estimate.
Output: P-0030_tables/legs.parquet, selfcheck.csv, lev.csv
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0030_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
REPORT = ['KORU', 'MSTU', 'SOXS']
UND = {'TQQQ': 'QQQ', 'SOXL': 'SOXX', 'TSLL': 'TSLA', 'NVDL': 'NVDA', 'CONL': 'COIN', 'BITX': 'IBIT'}


def train(d):
    """explicit time wall (the loader already applies it; repeated here so the reviewer sees the line)"""
    return d[d.index < WALL]


def cycles():
    tq = train(load_bars('TQQQ', 'TRADES'))
    t = tq.index
    rth_open = tq[(t.hour == 9) & (t.minute == 30) & (tq['sess'] == 'RTH')]
    tdays = pd.DatetimeIndex(sorted(set(rth_open.index.tz_localize(None).normalize())))
    # half days: no 15:55 RTH bar
    last = tq[tq['sess'] == 'RTH'].groupby(tq[tq['sess'] == 'RTH'].index.tz_localize(None).normalize()).apply(lambda x: x.index.max())
    half = {d for d, ts in last.items() if (ts.hour, ts.minute) != (15, 55)}
    rows = []
    for d1 in tdays:
        D = d1 - pd.Timedelta(days=1)
        e_utc = pd.Timestamp(d1, tz='UTC')            # 00:00 UTC of D+1 = 09:00 KST = 19:00 EST / 20:00 EDT of D
        e = e_utc.tz_convert(NY)
        assert e.tz_localize(None).normalize() == D, (d1, e)
        if not e < WALL:
            continue
        rows.append(dict(cycle=d1, entry=e, summer=(e.hour == 20),
                         bench=pd.Timestamp(D.strftime('%Y-%m-%d') + ' 16:00', tz=NY),
                         X1=(e_utc + pd.Timedelta(hours=6, minutes=30)).tz_convert(NY),
                         X2=pd.Timestamp(d1.strftime('%Y-%m-%d') + ' 08:00', tz=NY),
                         X3=pd.Timestamp(d1.strftime('%Y-%m-%d') + ' 09:30', tz=NY),
                         X4=pd.Timestamp(d1.strftime('%Y-%m-%d') + ' 16:00', tz=NY),
                         X4b=pd.Timestamp(d1.strftime('%Y-%m-%d') + ' 15:55', tz=NY),
                         half_day=d1 in half))
    return pd.DataFrame(rows), tdays


def selfcheck(sym, ba, tr):
    """flag days where TRADES and BID_ASK disagree in level, or an unadjusted jump shows between sessions"""
    b = ba[ba['sess'] == 'RTH']; t = tr[tr['sess'] == 'RTH']
    j = b[['mid']].join(t[['close']], how='inner').dropna()
    j = j[j['mid'] > 0]
    day = j.index.tz_localize(None).normalize()
    ratio = (j['close'] / j['mid']).groupby(day).median()
    flags = [dict(sym=sym, day=d, kind='trades_vs_mid', val=v) for d, v in ratio.items() if abs(v - 1) > 0.02]
    bt = b.index
    op = b[(bt.hour == 9) & (bt.minute == 30)]['mid']; cl = b[(bt.hour == 15) & (bt.minute == 55)]['mid']
    op.index = op.index.tz_localize(None).normalize(); cl.index = cl.index.tz_localize(None).normalize()
    gap = op / cl.reindex(op.index).shift(1) - 1   # crude: previous row's close (half days leave NaN for that pair)
    cl_prev = cl.reindex(op.index).ffill().shift(1)
    gap = op / cl_prev - 1
    flags += [dict(sym=sym, day=d, kind='gap_gt_35pct', val=v) for d, v in gap.items() if abs(v) > 0.35]
    return flags


def lev_est(sym, tr, und):
    def day_ret(x):
        r = x[x['sess'] == 'RTH']
        g = r.groupby(r.index.tz_localize(None).normalize())
        return g['close'].last() / g['open'].first() - 1
    a = day_ret(tr); u = day_ret(und)
    j = pd.concat([a, u], axis=1, keys=['e', 'u']).dropna()
    cov = (j['e'] * j['u']).rolling(20).mean() - j['e'].rolling(20).mean() * j['u'].rolling(20).mean()
    var = (j['u'] ** 2).rolling(20).mean() - j['u'].rolling(20).mean() ** 2
    slope = (cov / var).shift(1)                    # past 20 days only
    return slope


def main():
    cyc, tdays = cycles()
    print('cycles (D+1 trading day, entry < wall):', len(cyc), cyc['cycle'].min().date(), cyc['cycle'].max().date(),
          'summer', int(cyc['summer'].sum()), 'half days', int(cyc['half_day'].sum()))
    legs, flags, levs = [], [], []
    points = ['entry', 'bench', 'X1', 'X2', 'X3', 'X4', 'X4b']
    for sym in MEMBERS + REPORT:
        ba = train(load_bars(sym, 'BID_ASK')); tr = train(load_bars(sym, 'TRADES'))
        flags += selfcheck(sym, ba, tr)
        d = cyc[['cycle', 'summer', 'half_day']].copy(); d['sym'] = sym
        for p in points:
            q = ba.reindex(cyc[p].values if False else pd.DatetimeIndex(cyc[p]))
            d[p + '_mid'] = q['mid'].values; d[p + '_half'] = q['half'].values; d[p + '_bid'] = q['bid'].values
        d['entry_ts'] = cyc['entry'].values
        # underlying, same windows (TRADES close of the bar starting at the point; else latest within previous 30 min)
        u_sym = UND.get(sym)
        if u_sym:
            und = train(load_bars(u_sym, 'TRADES'))
            uc = und[['close']].rename(columns={'close': 'u'}).reset_index()
            for p in points:
                k = pd.DataFrame({'ts': pd.DatetimeIndex(cyc[p])}).reset_index()
                m = pd.merge_asof(k.sort_values('ts'), uc.sort_values('ts'), on='ts', tolerance=pd.Timedelta(minutes=30))
                d['u_' + p] = m.sort_values('index')['u'].values
            s = lev_est(sym, tr, und)
            d['lev_est'] = s.reindex(d['cycle'].values).values
            levs.append(pd.DataFrame({'sym': sym, 'day': s.index, 'slope': s.values}))
        legs.append(d)
        print(sym, 'entry bar present', int(d['entry_mid'].notna().sum()), 'of', len(d))
    legs = pd.concat(legs, ignore_index=True)
    legs.to_parquet(os.path.join(OUT, 'legs.parquet'))
    f = pd.DataFrame(flags, columns=['sym', 'day', 'kind', 'val']); f.to_csv(os.path.join(OUT, 'selfcheck.csv'), index=False)
    pd.concat(levs).to_csv(os.path.join(OUT, 'lev.csv'), index=False)
    print('selfcheck flags:', len(f)); print(f.to_string() if len(f) else '(none)')
    pd.Series(tdays).to_csv(os.path.join(OUT, 'tdays.csv'), index=False)


if __name__ == '__main__':
    main()
