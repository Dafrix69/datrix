"""P-0045 build (spec proposals/P-0045.md sections 2-3). NO RETURNS are computed or printed here.
Step 1: reopening cycles R (TQQQ trading days >= 3 calendar days after the previous one).
Step 2: quote availability / half-spread at the two candidate entry points (Sun 20:00 signal + 20:05 entry,
        Mon 04:00 signal + 04:05 entry) -> pick T by the rule frozen in the spec.
Step 3: BITX gap g = mid(T bar) / mid(last eligible POST bar of previous trading day) - 1, threshold = median |g|
        rounded to 0.25 %.
Reads ONLY through levetf_common.load_bars (time wall inside the loader); train() repeats the wall.
Output: P-0045_tables/legs.parquet, choice.json, train_signal.txt (stdout)
"""
import os, sys, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars, WALL  # noqa: E402

OUT = os.path.join(HERE, 'P-0045_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
MAIN = ['BITX', 'CONL', 'MSTU']; ALL = MAIN + ['BITU']
BREAK = 0.35


def train(d):
    return d[d.index < WALL]                                   # time wall: first step after reading


def okq(q):
    return q['mid'].notna() & (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)


def main():
    tq = train(load_bars('TQQQ', 'TRADES'))
    t = tq.index
    days = pd.DatetimeIndex(sorted(set(tq[(t.hour == 9) & (t.minute == 30)].index.tz_localize(None).normalize())))
    prev = pd.Series(days[:-1], index=days[1:])
    R = [d for d in days[1:] if (d - prev[d]).days >= 3]
    print('TQQQ trading days', len(days), days.min().date(), days.max().date(), ' reopening cycles', len(R),
          ' long weekends (gap > 3 days or not Monday):', sum(1 for d in R if (d - prev[d]).days > 3 or d.dayofweek != 0))

    def ts(d, hhmm, back=0):
        return pd.Timestamp((d - pd.Timedelta(days=back)).strftime('%Y-%m-%d ') + hhmm, tz=NY)

    rows = []
    for sym in ALL:
        ba = train(load_bars(sym, 'BID_ASK'))
        ba = ba[okq(ba) | True]
        good = okq(ba)
        first = ba.index.min()
        post = ba[(ba['sess'] == 'POST') & good]
        pday = pd.DatetimeIndex(post.index.tz_localize(None).normalize())
        last_post = post.groupby(pday).tail(1)
        last_post_by_day = {k.tz_localize(None).normalize(): (k, v) for k, v in zip(last_post.index, last_post['mid'])}
        for d in R:
            p = prev[d]
            if ts(p, '16:00') < first:
                continue                                       # member not listed / no data before this weekend
            row = dict(sym=sym, R=d, prev=p, long_wk=bool((d - p).days > 3 or d.dayofweek != 0))
            lp = last_post_by_day.get(p)
            row['fri_ts'] = lp[0] if lp else pd.NaT; row['fri_mid'] = lp[1] if lp else np.nan
            pts = {'s20': ts(d, '20:00', 1), 'e20': ts(d, '20:05', 1), 's04': ts(d, '04:00'), 'e04': ts(d, '04:05'),
                   'x930': ts(d, '09:30'), 'x1555': ts(d, '15:55')}
            for name, tt in pts.items():
                if tt in ba.index:
                    q = ba.loc[tt]
                    row[name + '_mid'] = q['mid']; row[name + '_half'] = q['half']; row[name + '_bid'] = q['bid']
                    row[name + '_ok'] = bool(good.loc[tt])
                else:
                    row[name + '_mid'] = np.nan; row[name + '_half'] = np.nan; row[name + '_bid'] = np.nan; row[name + '_ok'] = False
            row['winter'] = bool(pts['s20'].utcoffset() == pd.Timedelta(hours=-5))
            rows.append(row)
    L = pd.DataFrame(rows)

    # ---- step 2: availability / spread at the two candidates (quotes only) ----
    print('\n== availability and half-spread (bp); S = BITX signal bar eligible, A = entry bar eligible, H = mean half-spread of eligible entry bars ==')
    stat = {}
    for c in ('20', '04'):
        b = L[L['sym'] == 'BITX']
        S = b[f's{c}_ok'].mean()
        A = np.mean([L[L['sym'] == s][f'e{c}_ok'].mean() for s in MAIN])
        Hm = {s: (L[(L['sym'] == s) & L[f'e{c}_ok']].pipe(lambda g: (g[f'e{c}_half'] / g[f'e{c}_mid'] * 1e4))) for s in ALL}
        H = np.mean([Hm[s].mean() for s in MAIN])
        stat[c] = dict(S=S, A=A, H=H)
        print(f"T={c}:00  S {S:.3f}  A(main mean) {A:.3f}  H(main mean) {H:.1f} bp")
        for s in ALL:
            g = L[L['sym'] == s]
            print(f"   {s:5s} cycles {len(g):3d}  signal bar ok {g[f's{c}_ok'].mean():.3f} (missing {int(g[f's{c}_mid'].isna().sum())})  entry bar ok {g[f'e{c}_ok'].mean():.3f} (missing {int(g[f'e{c}_mid'].isna().sum())})"
                  f"  entry half-spread median {Hm[s].median():.1f} mean {Hm[s].mean():.1f} p90 {Hm[s].quantile(.9):.1f}")
        for wname, wv in (('winter', True), ('summer', False)):
            g = L[(L['sym'] == 'BITX') & (L['winter'] == wv)]
            a = np.mean([L[(L['sym'] == s) & (L['winter'] == wv)][f'e{c}_ok'].mean() for s in MAIN])
            h = np.mean([(lambda z: (z[f'e{c}_half'] / z[f'e{c}_mid'] * 1e4).mean())(L[(L['sym'] == s) & (L['winter'] == wv) & L[f'e{c}_ok']]) for s in MAIN])
            print(f"   {wname}: BITX cycles {len(g)}  S {g[f's{c}_ok'].mean():.3f}  A {a:.3f}  H {h:.1f}")
    pick20 = (stat['20']['S'] >= 0.85) and (stat['20']['A'] >= 0.85) and (stat['20']['H'] <= 1.5 * stat['04']['H'])
    T = '20' if pick20 else '04'
    feasible = pick20 or (stat['04']['S'] >= 0.85 and stat['04']['A'] >= 0.85)
    print(f"\nRULE: pick 20:00 iff S20>=0.85 and A20>=0.85 and H20<=1.5*H04 -> pick20={pick20}  chosen T={T}:00  feasible={feasible}")
    for s in ALL:
        g = L[L['sym'] == s]; h = g['x930_half'] / g['x930_mid'] * 1e4
        print(f"   exit 09:30 {s:5s} ok {g['x930_ok'].mean():.3f}  half-spread median {h[g['x930_ok']].median():.1f} mean {h[g['x930_ok']].mean():.1f};  15:55 ok {g['x1555_ok'].mean():.3f}")

    # ---- step 3: gap and threshold for the chosen T (signal distribution only) ----
    L['own_g'] = L[f's{T}_mid'].where(L[f's{T}_ok']) / L['fri_mid'] - 1
    b = L[L['sym'] == 'BITX'].set_index('R')
    L['g'] = L['R'].map(b['own_g'])
    L['brk'] = L['g'].abs() > BREAK
    L['valid'] = L['g'].notna() & ~L['brk']
    bb = L[(L['sym'] == 'BITX')]
    print(f"\nBITX cycles {len(bb)}  no Friday POST quote {int(bb['fri_mid'].isna().sum())}  Friday ref not the 19:55 bar {int((bb['fri_ts'].dropna().map(lambda x: (x.hour, x.minute)) != (19, 55)).sum())}"
          f"  signal bar ineligible {int((~bb[f's{T}_ok']).sum())}  breaks {int(bb['brk'].sum())}  valid {int(bb['valid'].sum())}")
    if bb['brk'].any():
        print('   breaks:', [(str(a.date()), round(x, 3)) for a, x in zip(bb.loc[bb['brk'], 'R'], bb.loc[bb['brk'], 'g'])])
    ag = bb.loc[bb['valid'], 'g'].abs()
    thr = round(float(ag.median()) / 0.0025) * 0.0025
    q75 = float(ag.quantile(.75))
    print(f"|g| quantiles (pct): p10 {ag.quantile(.1)*100:.2f} p25 {ag.quantile(.25)*100:.2f} median {ag.median()*100:.2f} p75 {q75*100:.2f} p90 {ag.quantile(.9)*100:.2f} max {ag.max()*100:.2f}"
          f"   -> thr {thr*100:.2f} %")
    v = bb[bb['valid']]
    trig = v[v['g'].abs() >= thr]
    print(f"valid weekends {len(v)}  triggered {len(trig)} ({len(trig)/len(v):.3f})  up {int((trig['g'] > 0).sum())} down {int((trig['g'] < 0).sum())}"
          f"  by year {trig.groupby(trig['R'].dt.year).size().to_dict()}  before/after 2024-09-01 {int((trig['R'] < '2024-09-01').sum())}/{int((trig['R'] >= '2024-09-01').sum())}"
          f"  long weekends among valid {int(v['long_wk'].sum())}")
    own_thr = {}
    for s in ALL:
        g = L[(L['sym'] == s) & L['own_g'].notna() & (L['own_g'].abs() <= BREAK)]
        own_thr[s] = round(float(g['own_g'].abs().median()) / 0.0025) * 0.0025
        print(f"   own gap {s:5s} n {len(g):3d} median |g| {g['own_g'].abs().median()*100:.2f} %  own thr {own_thr[s]*100:.2f} %")
    L['entry_ts'] = [ts(d, '20:05', 1) if T == '20' else ts(d, '04:05') for d in L['R']]
    for p in ('mid', 'half', 'bid', 'ok'):
        L['E_' + p] = L[f'e{T}_{p}']
        L['X_' + p] = L[f'x930_{p}']; L['X2_' + p] = L[f'x1555_{p}']
    keep = ['sym', 'R', 'prev', 'long_wk', 'winter', 'entry_ts', 'g', 'own_g', 'brk', 'valid', 'fri_mid'] + \
           [a + '_' + p for a in ('E', 'X', 'X2') for p in ('mid', 'half', 'bid', 'ok')]
    L = L[L['entry_ts'] < WALL]
    L[keep].to_parquet(os.path.join(OUT, 'legs.parquet'))
    json.dump(dict(T=T, feasible=bool(feasible), thr=thr, q75=q75, own_thr=own_thr, stat=stat), open(os.path.join(OUT, 'choice.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
