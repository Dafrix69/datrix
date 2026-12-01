"""V-0061 validator's own implementation for P-0061 (04:00 up-jump -> long 04:05 -> 09:30, TQQQ + SOXL).
Written from the data dictionary (levetf_validator_brief.md + PROTOCOL L-etf). Imports nothing from the proposer.

Data: ~/Data/tws_etf/<SYM>/{SMART,OVERNIGHT}_BID_ASK/*.parquet, 5-min bars, ts = UTC bar START.
BID_ASK: open = time-weighted bid, close = time-weighted ask.
SMART kept only 04:00-20:00 ET; OVERNIGHT kept only 20:00-03:50 ET.
"""
import os, glob
import numpy as np, pandas as pd

ROOT = os.path.expanduser('~/Data/tws_etf')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)          # entry < WALL -> train
TEST_END = pd.Timestamp('2026-11-06 20:00', tz=NY)      # test through 2026-11-06
SYMS = ['TQQQ', 'SOXL']
BP = 1e4
GAP_DAYS = pd.to_datetime(['2023-08-01', '2024-05-01', '2024-07-01', '2024-10-01', '2025-07-01', '2025-10-01',
                           '2025-12-01', '2026-07-01'])
TIMES = {'a': '03:45', 'b': '04:00', 'e': '04:05', 'x': '09:30', 'x2': '15:55',
         's1': '04:30', 's2': '07:00', 's3': '08:30'}


def read_series(sym, venue, include_gap, upto):
    """Read one venue's BID_ASK bars. `upto` (tz-aware) is applied as the very first step after reading."""
    fs = sorted(glob.glob(os.path.join(ROOT, sym, f'{venue}_BID_ASK', '*.parquet')))
    if not include_gap:
        fs = [f for f in fs if not os.path.basename(f).startswith('gap_')]
    d = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    d = d[d['ts'] < upto.tz_convert('UTC')]                         # TIME WALL first
    # duplicates: count conflicting rows before dedupe
    dup = d[d.duplicated('ts', keep=False)]
    conflict = 0
    if len(dup):
        conflict = int((dup.groupby('ts')[['open', 'close']].nunique() > 1).any(axis=1).sum())
    n_dup = int(d.duplicated('ts').sum())
    d = d.drop_duplicates('ts').copy()
    d['ts'] = d['ts'].dt.tz_convert(NY)
    mins = d['ts'].dt.hour * 60 + d['ts'].dt.minute
    insm = (mins >= 240) & (mins < 1200)
    inon = (mins >= 1200) | (mins < 230)                             # 20:00 .. 03:50 (last bar starts 03:45)
    keep = insm if venue == 'SMART' else inon
    dropped = int((~keep).sum())
    d = d[keep].set_index('ts').sort_index()
    out = pd.DataFrame({'bid': d['open'], 'ask': d['close']})
    out['mid'] = (out['bid'] + out['ask']) / 2
    out['half'] = (out['ask'] - out['bid']) / 2
    return out, dict(files=len(fs), gapfiles=sum(os.path.basename(f).startswith('gap_') for f in fs),
                     dup=n_dup, conflict=conflict, dropped_out_of_window=dropped)


def bar_at(series, days, hhmm):
    h, m = map(int, hhmm.split(':'))
    idx = pd.DatetimeIndex([pd.Timestamp(dd.year, dd.month, dd.day, h, m).tz_localize(NY) for dd in days])
    return series.reindex(idx).set_axis(days)


def good(q):
    return (q['bid'] > 0) & (q['half'] >= 0) & (q['half'] / q['mid'] <= 0.02)


def q80_past(vals, win=60, minp=40):
    """For each position i, linear-interp 80th pct of |J| over the previous <=60 values (strictly before i)."""
    out = np.full(len(vals), np.nan)
    for i in range(len(vals)):
        past = vals[max(0, i - win):i]
        if len(past) >= minp:
            out[i] = np.percentile(past, 80)          # numpy default = linear
    return out


def build(sym, include_gap, upto):
    sm, ism = read_series(sym, 'SMART', include_gap, upto)
    on, ion = read_series(sym, 'OVERNIGHT', include_gap, upto)
    # candidate days: weekdays from first to last SMART day (so missing-bar days are visible & counted)
    sd = sm.index.tz_localize(None).normalize()
    days = pd.bdate_range(sd.min(), sd.max())
    q = {}
    q['a'] = bar_at(on, days, TIMES['a'])                 # 03:45 bar ONLY from OVERNIGHT
    for k in ('b', 'e', 'x', 'x2', 's1', 's2', 's3'):
        q[k] = bar_at(sm, days, TIMES[k])                 # 04:00 onward ONLY from SMART
    d = pd.DataFrame(index=days)
    d['sym'] = sym
    d['has_a'] = q['a']['mid'].notna(); d['has_b'] = q['b']['mid'].notna(); d['has_x'] = q['x']['mid'].notna()
    d['J'] = q['b']['mid'] / q['a']['mid'] - 1
    d['hsum'] = q['a']['half'] / q['a']['mid'] + q['b']['half'] / q['b']['mid']
    d['sigok'] = good(q['a']) & good(q['b'])
    d['badJ'] = d['sigok'] & (d['J'].abs() > 0.15)
    d['elig'] = d['sigok'] & ~d['badJ']
    e = d.loc[d['elig'], 'J'].abs()
    d['q80'] = pd.Series(q80_past(e.values), index=e.index).reindex(d.index)
    d['thr'] = np.maximum(d['q80'], d['hsum'])
    d['hasthr'] = d['elig'] & d['q80'].notna()
    d['up'] = d['hasthr'] & (d['J'] >= d['thr'])
    d['dn'] = d['hasthr'] & (-d['J'] >= d['thr'])
    E, X, X2 = q['e'], q['x'], q['x2']
    d['fill'] = good(E) & good(X)
    d['fill2'] = good(E) & good(X2)
    for k in (0.0, 0.5, 1.0):
        pin = E['mid'] + k * E['half']
        for tag, XX, okc in (('', X, 'fill'), ('L', X2, 'fill2')):
            pout = XX['mid'] - k * XX['half']
            gross = pout / pin - 1
            cm = 0.0 if k == 0 else (np.maximum(1, 50 / pin) + np.maximum(1, 50 / pout)) / BP
            c1 = 0.0 if k == 0 else 2 / BP
            d[f'{tag}r{k}'] = (gross - cm).where(d[okc])
            d[f'{tag}r{k}c1'] = (gross - c1).where(d[okc])
    d['ehalf_bp'] = E['half'] / E['mid'] * BP; d['xhalf_bp'] = X['half'] / X['mid'] * BP
    for u, v in (('e', 's1'), ('s1', 's2'), ('s2', 's3'), ('s3', 'x')):
        d[f'seg_{u}_{v}'] = (q[v]['mid'] / q[u]['mid'] - 1).where(good(q[u]) & good(q[v]))
    d.index.name = 'day'
    return d.reset_index(), dict(SMART=ism, OVERNIGHT=ion)


# ---------------- statistics ----------------
def boot_maker(days, B=10000, seed=61, pgeo=0.25):
    iso = pd.DatetimeIndex(days).isocalendar()
    wk = pd.Series((iso['year'].astype(int) * 100 + iso['week'].astype(int)).values, index=pd.DatetimeIndex(days))
    weeks = np.array(sorted(wk.unique())); nw = len(weeks)
    rng = np.random.default_rng(seed)
    idx = np.empty((B, nw), dtype=np.int64)
    idx[:, 0] = rng.integers(0, nw, B)
    for j in range(1, nw):
        jump = rng.random(B) < pgeo
        idx[:, j] = np.where(jump, rng.integers(0, nw, B), (idx[:, j - 1] + 1) % nw)
    pos = {w: i for i, w in enumerate(weeks)}

    def boot(cy):
        cy = cy.dropna()
        w = np.array([pos[x] for x in wk.reindex(cy.index).values])
        s = np.bincount(w, weights=cy.values, minlength=nw); c = np.bincount(w, minlength=nw)
        return s[idx].sum(1) / np.maximum(c[idx].sum(1), 1)
    return boot


def cycles(L, col):
    return L.groupby('day')[col].mean().dropna()


def drop_best(cy, n):
    return cy.sort_values().iloc[:-n].mean() * BP if len(cy) > n else np.nan


def max_dd(cy):
    eq = (cy.sort_index() * BP).cumsum()
    return float((eq - eq.cummax()).min()) if len(eq) else np.nan


def bf_post(p, prior=0.05):
    bf = 1.0 if p >= 1 / np.e or p <= 0 else 1 / (-np.e * p * np.log(p))
    if p <= 0:
        return np.inf, 1.0
    o = prior / (1 - prior) * bf
    return bf, o / (1 + o)


def summarize(L, seed, B=10000, P=print, full=True, split_day='2026-05-06'):
    """L = member-day universe (hasthr rows). Returns dict of key numbers; prints lines via P."""
    days = pd.DatetimeIndex(sorted(L['day'].unique()))
    boot = boot_maker(days, B=B, seed=seed)
    T = L[L['up']]
    r = dict(cycles=len(days), trig_cycles=T['day'].nunique(), trig_md=len(T), md=len(L),
             tq=int((T.sym == 'TQQQ').sum()), sx=int((T.sym == 'SOXL').sum()), unfill=int(T['r0.5'].isna().sum()))
    P(f'  universe cycles {len(days)} ({days.min().date()}..{days.max().date()}), member-days {len(L)}; '
      f'trigger cycles {r["trig_cycles"]} ({r["trig_cycles"]/len(days):.3f}), member-days {len(T)} ({len(T)/len(L):.3f}) '
      f'TQQQ {r["tq"]} SOXL {r["sx"]}; unfillable trigger member-days {r["unfill"]}')
    for col, lab in (('r0.0', 'k0'), ('r0.5', 'k0.5'), ('r1.0', 'k1'), ('r0.5c1', 'k0.5$1'), ('r1.0c1', 'k1$1')):
        cy = cycles(T, col); b = boot(cy)
        U = cycles(L, col); bu = boot(U); N = cycles(L[~L['up']], col); bn = boot(N)
        lo, hi = np.percentile(b, [2.5, 97.5]) * BP
        d1 = (cy.mean() - U.mean()) * BP; d1lo, d1hi = np.percentile(b - bu, [2.5, 97.5]) * BP
        d3 = (cy.mean() - N.mean()) * BP; d3lo, d3hi = np.percentile(b - bn, [2.5, 97.5]) * BP
        r[lab] = dict(n=len(cy), mean=cy.mean() * BP, lo=lo, hi=hi, p=float((b <= 0).mean()), se=b.std() * BP,
                      U=U.mean() * BP, d1=d1, d1lo=d1lo, d1hi=d1hi, d1p=float(((b - bu) <= 0).mean()),
                      N=N.mean() * BP, nN=len(N), d3=d3, d3lo=d3lo, d3hi=d3hi, d3p=float(((b - bn) <= 0).mean()),
                      median=cy.median() * BP, win=float((cy > 0).mean()), sd=cy.std() * BP,
                      drop=[drop_best(cy, n) for n in (1, 3, 5, 10)], mdd=max_dd(cy), cy=cy)
        x = r[lab]
        P(f'  {lab:7s} n {x["n"]} mean {x["mean"]:+.2f} [{lo:+.1f},{hi:+.1f}] p1 {x["p"]:.4f} se {x["se"]:.1f} | '
          f'U {x["U"]:+.2f} D1 {d1:+.2f} [{d1lo:+.1f},{d1hi:+.1f}] p {x["d1p"]:.4f} | N {x["N"]:+.2f} (n {x["nN"]}) '
          f'D3 {d3:+.2f} [{d3lo:+.1f},{d3hi:+.1f}] p {x["d3p"]:.4f} | med {x["median"]:+.1f} win {x["win"]:.3f} '
          f'drop1/3/5/10 ' + '/'.join(f'{v:+.1f}' for v in x['drop']) + f' | maxDD {x["mdd"]:.0f}')
    cy = r['k0.5']['cy']
    sd = pd.Timestamp(split_day)
    r['h1'] = cy[cy.index < sd].mean() * BP; r['h2'] = cy[cy.index >= sd].mean() * BP
    r['nh1'] = int((cy.index < sd).sum()); r['nh2'] = int((cy.index >= sd).sum())
    P(f'  halves split {split_day}: {r["h1"]:+.2f} (n {r["nh1"]}) / {r["h2"]:+.2f} (n {r["nh2"]})')
    P('  by year k0.5: ' + ' '.join(f'{y} {g.mean()*BP:+.1f} (n {len(g)})' for y, g in cy.groupby(cy.index.year)))
    P('  by quarter k0.5: ' + ' '.join(f'{y} {g.mean()*BP:+.1f} (n {len(g)})' for y, g in cy.groupby(cy.index.to_period("Q"))))
    for s in SYMS:
        g = T[T.sym == s]['r0.5'].dropna()
        r[s] = dict(n=len(g), mean=g.mean() * BP, median=g.median() * BP, win=float((g > 0).mean()) if len(g) else np.nan,
                    k0=T[T.sym == s]['r0.0'].mean() * BP, k1=T[T.sym == s]['r1.0'].mean() * BP)
        P(f'  {s}: n {len(g)} k0 {r[s]["k0"]:+.2f} k0.5 {r[s]["mean"]:+.2f} k1 {r[s]["k1"]:+.2f} med {r[s]["median"]:+.1f} win {r[s]["win"]:.3f} '
          f'| entry/exit half bp {T[T.sym==s].ehalf_bp.mean():.2f}/{T[T.sym==s].xhalf_bp.mean():.2f}')
    if not full:
        return r
    tot = cy.sum() * BP
    P(f'  sum {tot:.0f} bp; best5 {cy.nlargest(5).sum()*BP:.0f}; best10 {cy.nlargest(10).sum()*BP:.0f}; rest after best10 {tot-cy.nlargest(10).sum()*BP:.0f}')
    tab = pd.DataFrame({'k05_bp': (cy * BP).round(1)})
    tab['who'] = T.groupby('day')['sym'].apply(' '.join)
    tab['J_bp'] = T.groupby('day')['J'].apply(lambda v: ' '.join(f'{x*BP:.0f}' for x in v))
    tab['legs_bp'] = T.groupby('day')['r0.5'].apply(lambda v: ' '.join(f'{x*BP:+.0f}' for x in v))
    r['tab'] = tab
    P('  --- best 10 ---\n' + tab.sort_values('k05_bp', ascending=False).head(10).to_string())
    P('  --- worst 5 ---\n' + tab.sort_values('k05_bp').head(5).to_string())
    for col, lab in (('Lr0.0', 'k0'), ('Lr0.5', 'k0.5'), ('Lr1.0', 'k1')):
        c2 = cycles(T, col); b = boot(c2); U = cycles(L, col); bu = boot(U)
        lo, hi = np.percentile(b, [2.5, 97.5]) * BP; d1lo, d1hi = np.percentile(b - bu, [2.5, 97.5]) * BP
        P(f'  [L1555 report] {lab}: n {len(c2)} mean {c2.mean()*BP:+.2f} [{lo:+.1f},{hi:+.1f}] D1 {(c2.mean()-U.mean())*BP:+.2f} [{d1lo:+.1f},{d1hi:+.1f}] drop5 {drop_best(c2,5):+.1f}')
    segs = [c for c in L.columns if c.startswith('seg_')]
    P('  [segments, trigger member-days, mid gross bp] ' + ' | '.join(
        f'{c[4:]} {T[c].mean()*BP:+.2f} (TQQQ {T[T.sym=="TQQQ"][c].mean()*BP:+.1f} SOXL {T[T.sym=="SOXL"][c].mean()*BP:+.1f})' for c in segs))
    P('  [segments, all threshold member-days] ' + ' | '.join(f'{c[4:]} {L[c].mean()*BP:+.2f}' for c in segs))
    bu = boot(cycles(L, 'r0.5')); U = cycles(L, 'r0.5')
    D = cycles(L[L['dn']], 'r0.5'); bd = boot(D); lo, hi = np.percentile(bd - bu, [2.5, 97.5]) * BP
    P(f'  [down-jump, long same window] n {len(D)} k0.5 {D.mean()*BP:+.2f} D1 {(D.mean()-U.mean())*BP:+.2f} [{lo:+.1f},{hi:+.1f}]')
    S = cycles(L[(L['J'] > 0) & ~L['up']], 'r0.5'); bs = boot(S); b = boot(cy); lo, hi = np.percentile(b - bs, [2.5, 97.5]) * BP
    P(f'  [dose] up-trigger minus (J>0 not triggered, n {len(S)} mean {S.mean()*BP:+.2f}): {(cy.mean()-S.mean())*BP:+.2f} [{lo:+.1f},{hi:+.1f}]')
    return r
