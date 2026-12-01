"""P-0048 analyze: training evidence (spec proposals/P-0048.md sections 2-7).
Input: P-0048_tables/legs.parquet + soxs.parquet built by P-0048_build.py via levetf_common.load_bars (train only).
Cells: C1 S-10 (short HU 09:30 -> 10:00), C2 S-1555, C3 AV-10 (long rest - long HU), C4 SOXS-10 (long SOXS when SOXL in HU).
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0048_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
INDEX = ['TQQQ', 'SOXL']; SINGLE = ['TSLL', 'NVDL', 'BITX', 'CONL']
MSEL = float(open(os.path.join(OUT, 'm_selected.txt')).read()); MDOSE = 2.0
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 48
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 80)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
soxs = pd.read_parquet(os.path.join(OUT, 'soxs.parquet'))
soxs['entry_ts'] = pd.to_datetime(soxs['entry_ts'], utc=True).dt.tz_convert(NY)
soxs = soxs[soxs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
legs = legs[legs['elig'] & legs['warm'] & legs['valid']].copy()


def wk(D):
    iso = D.dt.isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


legs['wk'] = wk(legs['D'])
legs['HU'] = legs['up'] & (legs['A'] >= MSEL); legs['GU0'] = legs['up'] & (legs['A'] < MSEL); legs['LD'] = legs['dn'] & (legs['A'] >= MSEL)
legs['HU_dose'] = legs['up'] & (legs['A'] >= MDOSE); legs['HU60'] = legs['up'] & (legs['A60'] >= MSEL)
legs['ALL'] = True
soxs = soxs[soxs['D'].isin(legs.loc[legs['sym'] == 'SOXL', 'D'])].copy()
soxs['wk'] = wk(soxs['D']); soxs['sym'] = 'SOXS'
soxs = soxs.merge(legs.loc[legs['sym'] == 'SOXL', ['D', 'HU', 'GU0']], on='D', how='left')


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px, mode):
    if mode == 'min1':
        return 1.0 / 10000.0 + 0 * px
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(d, side, k, X, mode='share'):
    good = ok(d, 'E') & ok(d, X)
    if side > 0:
        bi = d['E_mid'] + k * d['E_half']; so = d[X + '_mid'] - k * d[X + '_half']; r = so / bi - 1
    else:
        so = d['E_mid'] - k * d['E_half']; bi = d[X + '_mid'] + k * d[X + '_half']; r = 1 - bi / so
    c = comm(bi, mode) + comm(so, mode) if k > 0 else 0.0
    return (r - c).where(good)


WEEKS = np.array(sorted(legs['wk'].unique())); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
_rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = _rng.integers(0, W, NB)
_new = _rng.random((NB, W)) < 0.25; _jump = _rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)


def wsum(values, weeks):
    out = np.zeros(W)
    np.add.at(out, [WPOS[w] for w in weeks], values)
    return out


def summarize(bas, wrows, uni):
    """bas: per-day frame (r, wk); wrows: frame (sym, wk, w) signed weights summing per day to the day's composition;
    uni: frame (sym, wk, rc) universe of the benchmark return. Returns stats + bootstrap vectors."""
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = N[IDX].sum(1); Nb = np.where(Nb > 0, Nb, np.nan)
    bm = A[IDX].sum(1) / Nb
    mean = bas['r'].mean(); bench = 0.0; bench_b = np.zeros(NB)
    for sym, g in wrows.groupby('sym'):
        u = uni[(uni['sym'] == sym) & uni['rc'].notna()]
        U = wsum(u['rc'].values, u['wk'].values); C = wsum(np.ones(len(u)), u['wk'].values)
        Wt = wsum(g['w'].values, g['wk'].values)
        bench += g['w'].sum() / len(bas) * u['rc'].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / Nb * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b; a = 100 * 0.05 / M / 2
    b = bas['r']
    return dict(n=len(bas), mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(b > 0).mean() * 100, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                h1=b[b.index < SPLIT].mean() * 1e4, n_h1=int((b.index < SPLIT).sum()), h2=b[b.index >= SPLIT].mean() * 1e4, n_h2=int((b.index >= SPLIT).sum()),
                drop5=b.sort_values().iloc[:-5].mean() * 1e4 if len(b) > 5 else np.nan, sd=b.std() * 1e4,
                **{f'y{y}': b[b.index.year == y].mean() * 1e4 for y in (2023, 2024, 2025)}, _db=db, _bm=bm, bas=bas)


def basket(d, trig, side, k, X, mode='share', syms=MEMBERS):
    """equal-weight basket of triggered members (short or long)"""
    d = d[d['sym'].isin(syms)].copy(); d['rc'] = ret(d, side, k, X, mode)
    t = d[d[trig] & d['rc'].notna()].copy()
    t['w'] = 1.0 / t.groupby('D')['rc'].transform('count')
    bas = t.groupby('D').agg(r=('rc', 'mean'), wk=('wk', 'first'))
    s = summarize(bas, t[['sym', 'wk', 'w']], d[['sym', 'wk', 'rc']])
    s['n_mem'] = len(t); s['unfill'] = int((d[trig] & d['rc'].isna()).sum())
    s['bysym'] = t.groupby('sym')['rc'].mean() * 1e4; s['bysym_n'] = t.groupby('sym')['rc'].count()
    return s


def avoid(d, trig, k, X, mode='share'):
    """C3: mean long return of the non-triggered members minus mean long return of the triggered members, per trigger day"""
    d = d.copy(); d['rc'] = ret(d, +1, k, X, mode); d = d[d['rc'].notna()]
    rows = []; wr = []; per = {s: [] for s in MEMBERS}
    for D, g in d.groupby('D'):
        t = g[g[trig]]; r = g[~g[trig]]
        if len(t) == 0 or len(r) == 0:
            continue
        rows.append((D, r['rc'].mean() - t['rc'].mean(), g['wk'].iloc[0]))
        for s_ in r['sym']:
            wr.append((s_, g['wk'].iloc[0], 1.0 / len(r)))
        for s_, x in zip(t['sym'], t['rc']):
            wr.append((s_, g['wk'].iloc[0], -1.0 / len(t))); per[s_].append(r['rc'].mean() - x)
    bas = pd.DataFrame(rows, columns=['D', 'r', 'wk']).set_index('D')
    s = summarize(bas, pd.DataFrame(wr, columns=['sym', 'wk', 'w']), d[['sym', 'wk', 'rc']])
    s['bysym'] = pd.Series({k_: np.mean(v) * 1e4 if v else np.nan for k_, v in per.items()}); s['bysym_n'] = pd.Series({k_: len(v) for k_, v in per.items()})
    s['n_mem'] = int(sum(len(v) for v in per.values())); s['unfill'] = 0
    return s


def soxs_cell(k, X, mode='share'):
    d = soxs.copy(); d['rc'] = ret(d, +1, k, X, mode); d['HU'] = d['HU'].fillna(False).astype(bool)
    t = d[d['HU'] & d['rc'].notna()].copy(); t['w'] = 1.0
    bas = t.set_index('D')[['rc', 'wk']].rename(columns={'rc': 'r'})
    s = summarize(bas, t[['sym', 'wk', 'w']], d[['sym', 'wk', 'rc']])
    s['n_mem'] = len(t); s['unfill'] = int((d['HU'] & d['rc'].isna()).sum()); s['bysym'] = pd.Series(dtype=float); s['bysym_n'] = pd.Series(dtype=float)
    return s


def increment(X, syms=MEMBERS, trig='HU'):
    a = basket(legs, trig, -1, 0.0, X, syms=syms); b = basket(legs, 'GU0', -1, 0.0, X, syms=syms)
    v = a['_db'] - b['_db']
    return dict(I=a['delta'] - b['delta'], lo=np.nanpercentile(v, 2.5) * 1e4, hi=np.nanpercentile(v, 97.5) * 1e4, p1=np.nanmean(v <= 0), se=np.nanstd(v) * 1e4,
                hu=a['delta'], gu0=b['delta'], n_hu=a['n'], n_gu0=b['n'])


def line(tag, c):
    return (f"{tag:26s} n {c['n']:3d} mean {c['mean']:7.1f} [{c['lo']:6.1f}, {c['hi']:6.1f}] p1 {c['p1']:.3f} se {c['se']:5.1f} uncond {c['uncond']:6.1f} "
            f"delta {c['delta']:7.1f} [{c['d_lo']:6.1f}, {c['d_hi']:6.1f}] p1 {c['d_p1']:.3f}")


print('=== P-0048 training evidence ===   m =', MSEL)
print('warm eligible valid member-days', len(legs), 'days', legs['D'].nunique(), legs['D'].min().date(), legs['D'].max().date())

print('\n-- fillability and half-spread (bp) --')
rows = []
for name, g in (('HU', legs[legs['HU']]), ('GU0', legs[legs['GU0']]), ('LD', legs[legs['LD']]), ('all', legs), ('SOXS all', soxs)):
    for p in ['E', 'X10', 'X16']:
        o = ok(g, p); hs = g[p + '_half'] / g[p + '_mid'] * 1e4; miss = g[p + '_mid'].isna()
        rows.append(dict(set=name, point=p, n=len(g), fillable=int(o.sum()), missing=int(miss.sum()), wide_or_bad=int((~o & ~miss).sum()),
                         half_med=hs[o].median(), half_mean=hs[o].mean(), half_p90=hs[o].quantile(.9)))
print(pd.DataFrame(rows).round(1).to_string(index=False))
hs = legs.assign(hE=legs['E_half'] / legs['E_mid'] * 1e4, hX=legs['X10_half'] / legs['X10_mid'] * 1e4)
print('entry / 10:00 half-spread mean by member, all vs HU (bp):')
print(pd.concat([hs.groupby('sym')[['hE', 'hX']].mean().add_suffix('_all'), hs[hs['HU']].groupby('sym')[['hE', 'hX']].mean().add_suffix('_HU')], axis=1).reindex(MEMBERS).round(1).to_string())

print('\n-- R7 report: unconditional per member (bp), long k0 / short k0.5 --')
for X in ('X10', 'X16'):
    for s in MEMBERS:
        g = legs[legs['sym'] == s]
        print(f"{X} {s:5s} n {int(ret(g, 1, 0, X).notna().sum()):4d} long k0 {ret(g, 1, 0, X).mean()*1e4:6.1f}  long k0.5 {ret(g, 1, .5, X).mean()*1e4:6.1f}  short k0.5 {ret(g, -1, .5, X).mean()*1e4:6.1f}  short k1 {ret(g, -1, 1, X).mean()*1e4:6.1f}  sd {ret(g, 1, 0, X).std()*1e4:5.0f}")
    print(f"{X} SOXS  long k0 {ret(soxs, 1, 0, X).mean()*1e4:6.1f}  long k0.5 {ret(soxs, 1, .5, X).mean()*1e4:6.1f}")

INC = {X: increment(X) for X in ('X10', 'X16')}
INC_SOXL = increment('X10', syms=['SOXL'])
CELLS = [('C1 S-10', lambda k, mode='share': basket(legs, 'HU', -1, k, 'X10', mode), INC['X10']['I'], True),
         ('C2 S-1555', lambda k, mode='share': basket(legs, 'HU', -1, k, 'X16', mode), INC['X16']['I'], True),
         ('C3 AV-10', lambda k, mode='share': avoid(legs, 'HU', k, 'X10', mode), INC['X10']['I'], True),
         ('C4 SOXS-10', lambda k, mode='share': soxs_cell(k, 'X10', mode), INC_SOXL['I'], False)]
res = []
for name, fn, inc, g5 in CELLS:
    c0 = fn(0.0); c05 = fn(0.5); c1 = fn(1.0); c05m = fn(0.5, 'min1'); c1m = fn(1.0, 'min1')
    npos = int((c05['bysym'].reindex(MEMBERS) > 0).sum()) if g5 else np.nan
    row = dict(cell=name, n=c05['n'], n_mem=c05['n_mem'], unfill=c05['unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'], k0_dp1=c0['d_p1'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], se=c05['se'], win=c05['win'], sd=c05['sd'],
               k1=c1['mean'], uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               h1=c05['h1'], n_h1=c05['n_h1'], h2=c05['h2'], n_h2=c05['n_h2'], y2023=c05['y2023'], y2024=c05['y2024'], y2025=c05['y2025'], drop5=c05['drop5'],
               k05_min1=c05m['mean'], lo_min1=c05m['lo'], hi_min1=c05m['hi'], k1_min1=c1m['mean'], n_pos=npos, I=inc)
    for s_ in MEMBERS:
        row[s_] = c05['bysym'].get(s_, np.nan); row[s_ + '_n'] = c05['bysym_n'].get(s_, 0)
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0, G4=(c05['h1'] > 0) and (c05['h2'] > 0),
             G5=(npos >= 4) if g5 else True, G6=inc > 0)
    Gm = dict(G1m=(c05m['mean'] > 0) and (c05m['lo'] > 0), G3m=c1m['mean'] > 0)
    row.update(G); row.update(Gm); row['GATE'] = all(G.values()); res.append(row)
R = pd.DataFrame(res)
print('\n-- main 4 cells: mean per triggered cycle, bp --')
print(R[['cell', 'n', 'n_mem', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'win', 'sd']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse', 'k0_dp1']].round(2).to_string(index=False))
print('\n-- attention increment I = [HU - uncond] - [GU0 - uncond], short, k0 gross --')
for X, v in INC.items():
    print(f"{X}: I {v['I']:6.1f} [{v['lo']:.1f}, {v['hi']:.1f}] p1 {v['p1']:.3f} se {v['se']:.1f}   HU delta {v['hu']:.1f} (n {v['n_hu']})  GU0 delta {v['gu0']:.1f} (n {v['n_gu0']})")
print(f"SOXL only X10: I {INC_SOXL['I']:.1f} [{INC_SOXL['lo']:.1f}, {INC_SOXL['hi']:.1f}]  HU {INC_SOXL['hu']:.1f} (n {INC_SOXL['n_hu']}) GU0 {INC_SOXL['gu0']:.1f} (n {INC_SOXL['n_gu0']})")
print('\n-- gates --')
print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'n_pos', 'I', 'G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'GATE']].round(1).to_string(index=False))
print('\n-- commission sensitivity: $1 per order (1 bp/side) --')
print(R[['cell', 'k05', 'k05_min1', 'lo_min1', 'hi_min1', 'k1', 'k1_min1', 'G1m', 'G3m']].round(1).to_string(index=False))
print('\n-- by year / drop best 5 / by member (k0.5, bp) --')
print(R[['cell', 'y2023', 'y2024', 'y2025', 'drop5'] + [x for s_ in MEMBERS for x in (s_, s_ + '_n')]].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())

print('\n-- R1 60-day baseline (C1) --')
print(line('HU60 short 10:00 k0', basket(legs, 'HU60', -1, 0.0, 'X10'))); print(line('HU60 short 10:00 k0.5', basket(legs, 'HU60', -1, 0.5, 'X10')))
print('\n-- R2 symmetric: LD (gap down + volume) LONG --')
for X in ('X10', 'X16'):
    print(line(f'LD long {X} k0', basket(legs, 'LD', +1, 0.0, X))); print(line(f'LD long {X} k0.5', basket(legs, 'LD', +1, 0.5, X)))
print('\n-- R3 GU0 (gap up, no volume) SHORT --')
for X in ('X10', 'X16'):
    print(line(f'GU0 short {X} k0', basket(legs, 'GU0', -1, 0.0, X))); print(line(f'GU0 short {X} k0.5', basket(legs, 'GU0', -1, 0.5, X)))
print('\n-- R4 dose: m = 2.0 (C1) --')
print(line('HU m2 short 10:00 k0', basket(legs, 'HU_dose', -1, 0.0, 'X10'))); print(line('HU m2 short 10:00 k0.5', basket(legs, 'HU_dose', -1, 0.5, 'X10')))
print('\n-- R5 groups (C1) --')
for gname, syms in (('index', INDEX), ('single', SINGLE)):
    print(line(f'{gname} short 10:00 k0', basket(legs, 'HU', -1, 0.0, 'X10', syms=syms))); print(line(f'{gname} short 10:00 k0.5', basket(legs, 'HU', -1, 0.5, 'X10', syms=syms)))
print('\n-- R6 excluding SSR-flagged member-days (C1) --')
ns = legs[~legs['ssr']]
print('SSR member-days among HU:', int(legs.loc[legs['HU'], 'ssr'].sum()), 'of', int(legs['HU'].sum()))
print(line('noSSR short 10:00 k0', basket(ns, 'HU', -1, 0.0, 'X10'))); print(line('noSSR short 10:00 k0.5', basket(ns, 'HU', -1, 0.5, 'X10')))
