"""P-0041 analyze: training evidence (spec proposals/P-0041.md sections 2-7).
Input: P-0041_tables/legs.parquet built by P-0041_build.py via levetf_common.load_bars (train only).
Cells: UL (up gap, long) US (up gap, short) DL (down gap, long) DS (down gap, short); entry 09:30 bar, exit 15:55 bar.
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0041_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL', 'TSLL', 'NVDL', 'BITX', 'CONL']
INDEX = ['TQQQ', 'SOXL']; SINGLE = ['TSLL', 'NVDL', 'BITX', 'CONL']
CELLS = [('UL', 'U', +1), ('US', 'U', -1), ('DL', 'Dn', +1), ('DS', 'Dn', -1)]
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 41
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 80)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
legs = legs[legs['elig'] & legs['warm']].copy()                  # warmed-up full-session member-days
iso = legs['D'].dt.isocalendar()
legs['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px):
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(d, side, k):
    """net return entry 09:30 bar -> exit 15:55 bar; side +1 long, -1 short; NaN where either leg is unfillable"""
    good = ok(d, 'E') & ok(d, 'X')
    if side > 0:
        bi = d['E_mid'] + k * d['E_half']; so = d['X_mid'] - k * d['X_half']
        r = so / bi - 1
    else:
        so = d['E_mid'] - k * d['E_half']; bi = d['X_mid'] + k * d['X_half']
        r = 1 - bi / so
    c = comm(bi) + comm(so) if k > 0 else 0.0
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


def cell(d, trigcol, side, k, syms=MEMBERS):
    d = d[d['sym'].isin(syms)].copy()
    d['rc'] = ret(d, side, k)
    t = d[d[trigcol] & d['rc'].notna()].copy()
    t['w'] = 1.0 / t.groupby('D')['rc'].transform('count')
    bas = t.groupby('D').agg(r=('rc', 'mean'), wk=('wk', 'first'), n=('rc', 'count'))
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = N[IDX].sum(1); bm = A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)
    mean = bas['r'].mean()
    bench = 0.0; bench_b = np.zeros(NB)
    for sym, g in t.groupby('sym'):
        u = d[d['sym'] == sym]; ur = u['rc']; okk = ur.notna()
        U = wsum(ur[okk].values, u.loc[okk, 'wk'].values); C = wsum(np.ones(int(okk.sum())), u.loc[okk, 'wk'].values)
        Wt = wsum(g['w'].values, g['wk'].values)
        bench += g['w'].sum() / len(bas) * ur[okk].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan) * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b
    a = 100 * 0.05 / M / 2
    return dict(n=len(bas), n_mem=len(t), n_unfill=int((d[trigcol] & d['rc'].isna()).sum()),
                mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(bas['r'] > 0).mean() * 100, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count())


print('=== P-0041 training evidence ===')
print('warm eligible member-days', len(legs), 'days', legs['D'].nunique(), legs['D'].min().date(), legs['D'].max().date())

print('\n-- fillability and half-spread (bp): triggered member-days vs all --')
rows = []
for name, g in (('U trig', legs[legs['U']]), ('Dn trig', legs[legs['Dn']]), ('all', legs)):
    for p in ['E', 'X']:
        o = ok(g, p); hs = g[p + '_half'] / g[p + '_mid'] * 1e4; miss = g[p + '_mid'].isna()
        rows.append(dict(set=name, point=p, n=len(g), fillable=int(o.sum()), missing=int(miss.sum()), wide_or_bad=int((~o & ~miss).sum()),
                         half_med=hs[o].median(), half_mean=hs[o].mean(), half_p90=hs[o].quantile(.9)))
print(pd.DataFrame(rows).round(1).to_string(index=False))
hs = legs.assign(hE=legs['E_half'] / legs['E_mid'] * 1e4, hX=legs['X_half'] / legs['X_mid'] * 1e4)
print('entry / exit half-spread mean by member, all vs triggered (bp):')
print(pd.concat([hs.groupby('sym')[['hE', 'hX']].mean().add_suffix('_all'),
                 hs[hs['U'] | hs['Dn']].groupby('sym')[['hE', 'hX']].mean().add_suffix('_trig')], axis=1).reindex(MEMBERS).round(1).to_string())

print('\n-- report: unconditional long 09:30 -> 15:55 per member (bp) --')
for s in MEMBERS:
    g = legs[legs['sym'] == s]
    print(f"{s:5s} n {int(ret(g, 1, 0).notna().sum()):4d} k0 {ret(g, 1, 0).mean()*1e4:7.1f}  k0.5 {ret(g, 1, .5).mean()*1e4:7.1f}  k1 {ret(g, 1, 1).mean()*1e4:7.1f}"
          f"  short k0.5 {ret(g, -1, .5).mean()*1e4:7.1f}  sd {ret(g, 1, 0).std()*1e4:6.0f}")

res = []
for name, col, side in CELLS:
    c05 = cell(legs, col, side, 0.5); c0 = cell(legs, col, side, 0.0); c1 = cell(legs, col, side, 1.0)
    b = c05['bas']['r']
    h1 = b[b.index < SPLIT]; h2 = b[b.index >= SPLIT]
    row = dict(cell=name, n=c05['n'], n_mem=c05['n_mem'], unfill=c05['n_unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], se=c05['se'], win=c05['win'],
               k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'],
               uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
               drop5=b.sort_values().iloc[:-5].mean() * 1e4, sd_cycle=b.std() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = b[b.index.year == y].mean() * 1e4; row[f'n{y}'] = int((b.index.year == y).sum())
    npos = 0
    for s_ in MEMBERS:
        row[s_] = c05['bysym'].get(s_, np.nan); row[s_ + '_n'] = c05['bysym_n'].get(s_, 0)
        npos += int(row[s_] > 0)
    row['n_pos'] = npos
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0,
             G4=(h1.mean() > 0) and (h2.mean() > 0), G5=npos >= 4)
    row.update(G); row['GATE'] = all(G.values()); res.append(row)
R = pd.DataFrame(res)
print('\n-- main 4 cells: basket mean per triggered cycle, bp --')
print(R[['cell', 'n', 'n_mem', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd_cycle']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse']].round(2).to_string(index=False))
print('\n-- gates --')
print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'n_pos', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(1).to_string(index=False))
print('\n-- by year / drop best 5 / by member (k0.5, bp) --')
print(R[['cell', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025', 'drop5'] + [x for s_ in MEMBERS for x in (s_, s_ + '_n')]].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())

print('\n-- report: dose, 90th percentile threshold (k0 gross and delta; k0.5) --')
for name, col, side in CELLS:
    c = cell(legs, col + '90', side, 0.0); c5 = cell(legs, col + '90', side, 0.5)
    print(f"{name}90 n {c['n']:3d} k0 {c['mean']:7.1f} [{c['lo']:.1f}, {c['hi']:.1f}] uncond {c['uncond']:6.1f} delta {c['delta']:7.1f} [{c['d_lo']:.1f}, {c['d_hi']:.1f}]  k0.5 {c5['mean']:7.1f} [{c5['lo']:.1f}, {c5['hi']:.1f}]")

print('\n-- report: groups (index = TQQQ SOXL; single = TSLL NVDL BITX CONL), k0 gross and delta; k0.5 --')
for gname, syms in (('index', INDEX), ('single', SINGLE)):
    for name, col, side in CELLS:
        c = cell(legs, col, side, 0.0, syms=syms); c5 = cell(legs, col, side, 0.5, syms=syms)
        print(f"{gname:6s} {name} n {c['n']:3d} k0 {c['mean']:7.1f} [{c['lo']:.1f}, {c['hi']:.1f}] uncond {c['uncond']:6.1f} delta {c['delta']:7.1f} [{c['d_lo']:.1f}, {c['d_hi']:.1f}]  k0.5 {c5['mean']:7.1f} [{c5['lo']:.1f}, {c5['hi']:.1f}]")
