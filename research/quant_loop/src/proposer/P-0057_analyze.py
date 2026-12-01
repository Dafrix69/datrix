"""P-0057: gap-down + pre-market volume -> buy the 09:30 bar, sell the 10:00 bar (C1) or the 15:55 bar (C2).
Independent re-implementation of the P-0048 symmetric cell (spec proposals/P-0057.md sections 2-4); shares no code with P-0048_*.py.
Data only through levetf_common.load_bars (train only, wall inside the loader); the wall is re-applied right after each read.
Output: prints + P-0057_tables/{train.txt (via tee), days_C1.csv, legs.csv}
"""
import os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from levetf_common import load_bars  # noqa: E402

OUT = os.path.join(HERE, 'P-0057_tables'); os.makedirs(OUT, exist_ok=True)
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
HALFDAYS = set(pd.to_datetime(['2023-07-03', '2023-11-24', '2024-07-03', '2024-11-29', '2024-12-24', '2025-07-03']))
NG, NV, MULT, BRK = 60, 20, 1.5, 0.35
SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 57
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)


def read(sym, what):
    d = load_bars(sym, what)
    return d[d.index < WALL]                                    # time wall: first step after reading


def hhmm(df, h, m):
    x = df[(df.index.hour == h) & (df.index.minute == m)]
    x = x.copy(); x.index = x.index.tz_localize(None).normalize()
    return x


def prev_median(x, n, keep):
    """median of the last n kept values strictly before each position; nan until n are available"""
    out = np.full(len(x), np.nan); hist = []
    for i, (v, k) in enumerate(zip(x, keep)):
        if len(hist) >= n:
            out[i] = np.median(hist[-n:])
        if k:
            hist.append(v)
    return out


# ---------- eligible days: TQQQ has both the 09:30 and 15:55 RTH bars, not a half day ----------
tq = read('TQQQ', 'TRADES'); tq = tq[tq['sess'] == 'RTH']
ELIG = hhmm(tq, 9, 30).index.intersection(hhmm(tq, 15, 55).index)
ELIG = ELIG[~ELIG.isin(HALFDAYS)]

rows = []
for sym in MEMBERS:
    tr = read(sym, 'TRADES'); ba = read(sym, 'BID_ASK')
    rth = tr[tr['sess'] == 'RTH']; pre = tr[tr['sess'] == 'PRE']
    rday = rth.index.tz_localize(None).normalize()
    close = rth['close'].groupby(rday).last()
    c1255 = hhmm(rth, 12, 55)['close']
    for h in HALFDAYS:
        if h in close.index and h in c1255.index:
            close.loc[h] = c1255.loc[h]
    days = close.index
    V = pre['volume'].groupby(pre.index.tz_localize(None).normalize()).sum().reindex(days)
    p925 = hhmm(pre, 9, 25)['close'].reindex(days)
    g = p925 / close.shift(1) - 1
    valid = g.notna() & (g.abs() <= BRK)
    G = prev_median(g.abs().values, NG, valid.values)
    B = prev_median(V.values, NV, (V > 0).values)
    f = pd.DataFrame({'D': days, 'sym': sym, 'g': g.values, 'G': G, 'V': V.values, 'B20': B, 'valid': valid.values})
    f['A'] = f['V'] / f['B20']
    f['warm'] = f['G'].notna() & f['B20'].notna() & f['A'].notna()
    for tag, (h, m) in {'E': (9, 30), 'X10': (10, 0), 'X16': (15, 55)}.items():
        q = hhmm(ba, h, m).reindex(days)
        f[tag + '_bid'] = q['bid'].values; f[tag + '_mid'] = q['mid'].values; f[tag + '_half'] = q['half'].values
    f['entry_ts'] = [pd.Timestamp(d.strftime('%Y-%m-%d') + ' 09:30', tz=NY) for d in days]
    rows.append(f)
L = pd.concat(rows, ignore_index=True)
L = L[L['entry_ts'] < WALL]                                      # time wall again on the entry time
L = L[L['D'].isin(ELIG) & L['warm'] & L['valid']].copy()         # unconditional universe
L['dn'] = L['g'] <= -L['G']
L['LD'] = L['dn'] & (L['A'] >= MULT); L['LD0'] = L['dn'] & (L['A'] < MULT)
iso = L['D'].dt.isocalendar(); L['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def fillable(d, p):
    return d[p + '_mid'].notna() & d[p + '_half'].notna() & (d[p + '_bid'] > 0) & (d[p + '_half'] >= 0) & (d[p + '_half'] / d[p + '_mid'] <= 0.02)


def long_ret(d, k, X, comm='share'):
    buy = d['E_mid'] + k * d['E_half']; sell = d[X + '_mid'] - k * d[X + '_half']
    r = sell / buy - 1
    if k > 0:
        if comm == 'share':
            r = r - (np.maximum(1.0, 50.0 / buy) + np.maximum(1.0, 50.0 / sell)) / 1e4   # 0.005 $/share on $10k, min $1
        else:
            r = r - 2.0 / 1e4                                                           # $1 per order
    return r.where(fillable(d, 'E') & fillable(d, X))


# ---------- stationary block bootstrap over ISO weeks (mean block 4 weeks) ----------
WEEKS = np.array(sorted(L['wk'].unique())); NW = len(WEEKS); WI = {w: i for i, w in enumerate(WEEKS)}
rng = np.random.default_rng(SEED)
IDX = np.empty((NB, NW), dtype=np.int64); IDX[:, 0] = rng.integers(0, NW, NB)
jump = rng.random((NB, NW)) < 0.25; dest = rng.integers(0, NW, (NB, NW))
for j in range(1, NW):
    IDX[:, j] = np.where(jump[:, j], dest[:, j], (IDX[:, j - 1] + 1) % NW)


def by_week(v, wk):
    o = np.zeros(NW); np.add.at(o, [WI[w] for w in wk], v); return o


def cell(trig, k, X, comm='share', data=None):
    d = (L if data is None else data).copy(); d['r'] = long_ret(d, k, X, comm)
    t = d[d[trig] & d['r'].notna()].copy()
    t['w'] = 1.0 / t.groupby('D')['r'].transform('size')
    day = t.groupby('D').agg(r=('r', 'mean'), wk=('wk', 'first'), k=('r', 'size'))
    n = len(day); mean = day['r'].mean()
    S = by_week(day['r'].values, day['wk'].values); N = by_week(np.ones(n), day['wk'].values)
    Nb = N[IDX].sum(1); Nb = np.where(Nb > 0, Nb, np.nan); bm = S[IDX].sum(1) / Nb
    bench = 0.0; bb = np.zeros(NB)
    for s, gs in t.groupby('sym'):
        u = d[(d['sym'] == s) & d['r'].notna()]
        U = by_week(u['r'].values, u['wk'].values); C = by_week(np.ones(len(u)), u['wk'].values)
        Wt = by_week(gs['w'].values, gs['wk'].values)
        bench += gs['w'].sum() / n * u['r'].mean()
        Cb = C[IDX].sum(1); bb += Wt[IDX].sum(1) / Nb * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bb; r = day['r']; srt = r.sort_values()
    return dict(n=n, n_mem=len(t), unfill=int((d[trig] & d['r'].isna()).sum()), mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, 1.25) * 1e4, hiB=np.nanpercentile(bm, 98.75) * 1e4, p=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4, sd=r.std() * 1e4, win=(r > 0).mean() * 100,
                unc=bench * 1e4, delta=(mean - bench) * 1e4, dlo=np.nanpercentile(db, 2.5) * 1e4, dhi=np.nanpercentile(db, 97.5) * 1e4, dp=np.nanmean(db <= 0),
                h1=r[r.index < SPLIT].mean() * 1e4, n1=int((r.index < SPLIT).sum()), h2=r[r.index >= SPLIT].mean() * 1e4, n2=int((r.index >= SPLIT).sum()),
                yr={y: (round(r[r.index.year == y].mean() * 1e4, 1), int((r.index.year == y).sum())) for y in (2023, 2024, 2025)},
                drop5=srt.iloc[:-5].mean() * 1e4, drop10=srt.iloc[:-10].mean() * 1e4, med=r.median() * 1e4,
                mem=(t.groupby('sym')['r'].mean() * 1e4).reindex(MEMBERS).round(1).to_dict(), mem_n=t.groupby('sym')['r'].size().reindex(MEMBERS).to_dict(),
                day=day, _db=db, _bm=bm)


def show(tag, c):
    print(f"{tag:30s} n {c['n']:3d} (member-days {c['n_mem']}, unfillable {c['unfill']})  mean {c['mean']:6.1f} [{c['lo']:6.1f}, {c['hi']:6.1f}]  Bonf-2 [{c['loB']:6.1f}, {c['hiB']:6.1f}]  p {c['p']:.4f}  se {c['se']:.1f}"
          f"  | uncond {c['unc']:5.1f}  delta {c['delta']:6.1f} [{c['dlo']:6.1f}, {c['dhi']:6.1f}] p {c['dp']:.4f}")


def detail(c):
    print(f"      halves {c['h1']:.1f} (n {c['n1']}) / {c['h2']:.1f} (n {c['n2']})   years {c['yr']}   drop best 5 {c['drop5']:.1f}  drop best 10 {c['drop10']:.1f}   median {c['med']:.1f}  win {c['win']:.1f}%  sd {c['sd']:.0f}")
    print(f"      by member {c['mem']}  n {c['mem_n']}  positive {sum(v > 0 for v in c['mem'].values())}/6")


print('=== P-0057 training reproduction (train only, entry < 2025-11-03 20:00 ET) ===')
print('universe member-days', len(L), ' days', L['D'].nunique(), L['D'].min().date(), '->', L['D'].max().date())
print('LD member-days', int(L['LD'].sum()), 'cycles', L.loc[L['LD'], 'D'].nunique(), f"({L.loc[L['LD'], 'D'].nunique() / L['D'].nunique():.3f} of days)",
      ' LD0 member-days', int(L['LD0'].sum()), 'cycles', L.loc[L['LD0'], 'D'].nunique())
c = L[L['LD']].groupby('D').size()
print('LD members per day', c.value_counts().sort_index().to_dict(), ' by year', c.groupby(c.index.year).size().to_dict(), ' by member', L[L['LD']].groupby('sym').size().reindex(MEMBERS).to_dict())
hs = L[L['LD']]
print('LD half-spread mean bp: 09:30 %.1f  10:00 %.1f  15:55 %.1f' % tuple((hs[p + '_half'] / hs[p + '_mid']).mean() * 1e4 for p in ('E', 'X10', 'X16')))
print('LD gap median %.2f%%  A median %.2f' % (hs['g'].median() * 100, hs['A'].median()))

RES = {}
for name, X in (('C1 L-10', 'X10'), ('C2 L-1555', 'X16')):
    print(f'\n--- {name} ---')
    for k in (0.0, 0.5, 1.0):
        RES[(name, k)] = cell('LD', k, X); show(f'{name} k{k}', RES[(name, k)]); detail(RES[(name, k)])
    m = cell('LD', 0.5, X, 'min1'); show(f'{name} k0.5 $1/order', m); print(f"      drop best 5 {m['drop5']:.1f}  halves {m['h1']:.1f}/{m['h2']:.1f}")
    m1 = cell('LD', 1.0, X, 'min1'); show(f'{name} k1 $1/order', m1)
    a = RES[(name, 0.0)]; b = cell('LD0', 0.0, X); show(f'LD0 long {X} k0', b)
    v = (a['_db'] - b['_db']) * 1e4
    print(f"   volume increment (LD - LD0, gross delta): {a['delta'] - b['delta']:.1f} [{np.nanpercentile(v, 2.5):.1f}, {np.nanpercentile(v, 97.5):.1f}]  P(<=0) {np.nanmean(v <= 0):.4f}  se {np.nanstd(v):.1f}")

d0 = RES[('C1 L-10', 0.0)]['day']['r'] * 1e4; d5 = RES[('C1 L-10', 0.5)]['day']
tab = pd.DataFrame({'k0_bp': d0.round(0), 'k05_bp': (d5['r'] * 1e4).round(0), 'members': d5['k']})
tab['who'] = L[L['LD']].groupby('D')['sym'].apply(lambda s: ' '.join(s))
tab['gap_pct'] = (L[L['LD']].groupby('D')['g'].mean() * 100).round(2)
print('\n--- C1 largest 10 trigger days (sorted by k0.5) ---'); print(tab.sort_values('k05_bp', ascending=False).head(10).to_string())
print('--- C1 worst 5 trigger days ---'); print(tab.sort_values('k05_bp').head(5).to_string())
tot = (d5['r'] * 1e4).sum()
print(f"sum of all C1 k0.5 day returns {tot:.0f} bp; best 5 contribute {(d5['r'] * 1e4).nlargest(5).sum():.0f}; best 10 {(d5['r'] * 1e4).nlargest(10).sum():.0f}")
tab.to_csv(os.path.join(OUT, 'days_C1.csv'))
L.drop(columns=['entry_ts']).to_csv(os.path.join(OUT, 'legs.csv'), index=False)

# ---------- R6: rolling one-year windows inside train (power description only; overlapping, not evidence) ----------
print('\n--- R6 rolling 252-eligible-day windows, step 21 (C1 point criteria) ---')
days = np.array(sorted(L['D'].unique())); out = []
L05 = L.copy(); L05['r05'] = long_ret(L, 0.5, 'X10'); L05['r1'] = long_ret(L, 1.0, 'X10'); L05['r0'] = long_ret(L, 0.0, 'X10')
for s in range(0, len(days) - 252 + 1, 21):
    w = L05[(L05['D'] >= days[s]) & (L05['D'] <= days[s + 251])]; mid = days[s + 126]
    t = w[w['LD'] & w['r05'].notna()]; dr = t.groupby('D')['r05'].mean(); d1 = t.groupby('D')['r1'].mean()
    um = w.groupby('sym')['r0'].mean()

    def gd(tr):
        x = w[w[tr] & w['r0'].notna()]
        return x.groupby('D')['r0'].mean().mean() - (x.assign(wt=1.0 / x.groupby('D')['r0'].transform('size')).groupby('sym')['wt'].sum() / x['D'].nunique() * um).sum()
    mem = t.groupby('sym')['r05'].mean()
    out.append(dict(start=pd.Timestamp(days[s]).date(), n=len(dr), mean=dr.mean() * 1e4, se_iid=dr.std() / np.sqrt(len(dr)) * 1e4, k1=d1.mean() * 1e4, drop5=dr.sort_values().iloc[:-5].mean() * 1e4,
                    h1=dr[dr.index < mid].mean() * 1e4, h2=dr[dr.index >= mid].mean() * 1e4, npos=int((mem > 0).sum()), incr=(gd('LD') - gd('LD0')) * 1e4))
R = pd.DataFrame(out); print(R.round(1).to_string(index=False))
R['t_iid'] = R['mean'] / R['se_iid']
print('windows', len(R), '| share with: mean>0 %.2f, k1>0 %.2f, drop5>0 %.2f, both halves>0 %.2f, >=4 members %.2f, increment>0 %.2f, mean/se_iid>1.96 %.2f, all point criteria %.2f' % (
    (R['mean'] > 0).mean(), (R['k1'] > 0).mean(), (R['drop5'] > 0).mean(), ((R['h1'] > 0) & (R['h2'] > 0)).mean(), (R['npos'] >= 4).mean(), (R['incr'] > 0).mean(), (R['t_iid'] > 1.96).mean(),
    ((R['mean'] > 0) & (R['k1'] > 0) & (R['drop5'] > 0) & (R['h1'] > 0) & (R['h2'] > 0) & (R['npos'] >= 4) & (R['incr'] > 0)).mean()))
print('n per window: min %d median %d max %d;  se_iid median %.1f' % (R['n'].min(), R['n'].median(), R['n'].max(), R['se_iid'].median()))
