"""P-0045 analyze: training evidence (spec proposals/P-0045.md sections 3-7).
Input: P-0045_tables/legs.parquet + choice.json built by P-0045_build.py via levetf_common.load_bars (train only).
Cells: CONT (side = sign g) and REV (side = -sign g); entry = bar after the first reopening bar, exit = 09:30 bar of R.
"""
import os, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0045_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MAIN = ['BITX', 'CONL', 'MSTU']
M = 2; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 45
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 80)

CH = json.load(open(os.path.join(OUT, 'choice.json')))
THR = CH['thr']; Q75 = CH['q75']
legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
iso = legs['R'].dt.isocalendar()
legs['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
print(f"=== P-0045 training evidence ===  T={CH['T']}:00  thr {THR*100:.2f} %  rows {len(legs)}")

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


def comm(px, flat):
    if flat:
        return 1.0 / 10000.0
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(d, side, k, X='X', flat=False):
    """net return entry bar -> exit bar; side array of +1 / -1; NaN where either leg is unfillable"""
    good = d['E_ok'] & d[X + '_ok']
    lb = d['E_mid'] + k * d['E_half']; ls = d[X + '_mid'] - k * d[X + '_half']
    ss = d['E_mid'] - k * d['E_half']; sb = d[X + '_mid'] + k * d[X + '_half']
    rl = ls / lb - 1 - ((comm(lb, flat) + comm(ls, flat)) if k > 0 else 0.0)
    rs = 1 - sb / ss - ((comm(sb, flat) + comm(ss, flat)) if k > 0 else 0.0)
    side = np.asarray(side)
    return pd.Series(np.where(side > 0, rl, rs), index=d.index).where(good)


def cell(d, mode, k, syms=MAIN, thr=THR, X='X', flat=False, gcol='g', only=None, thr_by_sym=None):
    """mode +1 = CONT, -1 = REV. only = +1 keep long trades only, -1 short only. Universe = valid signal rows."""
    d = d[d['sym'].isin(syms)].copy()
    if gcol == 'own_g':
        d = d[d['own_g'].notna() & (d['own_g'].abs() <= 0.35)].copy()
    else:
        d = d[d['valid']].copy()
    g = d[gcol]
    d['side'] = np.where(g > 0, 1, -1) * mode
    th = d['sym'].map(thr_by_sym) if thr_by_sym else thr
    d['trig'] = g.abs() >= th
    if only:
        d['trig'] &= d['side'] == only
    d['rc'] = ret(d, d['side'], k, X, flat)
    d['rl'] = ret(d, np.ones(len(d)), k, X, flat); d['rs'] = ret(d, -np.ones(len(d)), k, X, flat)
    t = d[d['trig'] & d['rc'].notna()].copy()
    if t.empty:
        return None
    t['w'] = 1.0 / t.groupby('R')['rc'].transform('count')
    bas = t.groupby('R').agg(r=('rc', 'mean'), wk=('wk', 'first'), n=('rc', 'count'))
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = N[IDX].sum(1); Nb = np.where(Nb > 0, Nb, np.nan); bm = A[IDX].sum(1) / Nb
    mean = bas['r'].mean()
    bench = 0.0; bench_b = np.zeros(NB)
    for (sym, sd), gg in t.groupby(['sym', 'side']):
        u = d[d['sym'] == sym]; ur = u['rl'] if sd > 0 else u['rs']; okk = ur.notna()
        U = wsum(ur[okk].values, u.loc[okk, 'wk'].values); C = wsum(np.ones(int(okk.sum())), u.loc[okk, 'wk'].values)
        Wt = wsum(gg['w'].values, gg['wk'].values)
        bench += gg['w'].sum() / len(bas) * ur[okk].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / Nb * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b
    a = 100 * 0.05 / M / 2
    return dict(n=len(bas), n_mem=len(t), n_unfill=int((d['trig'] & d['rc'].isna()).sum()), n_long=int((t['side'] > 0).sum()),
                mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(bas['r'] > 0).mean() * 100, sd=bas['r'].std() * 1e4, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count())


def line(tag, c0, c5, c1=None):
    if c0 is None:
        print(f"{tag}: no trades"); return
    s = (f"{tag:28s} n {c5['n']:3d} (mem {c5['n_mem']}, long {c5['n_long']}, unfill {c5['n_unfill']})  k0 {c0['mean']:7.1f} [{c0['lo']:.1f}, {c0['hi']:.1f}]"
         f"  k0 delta {c0['delta']:7.1f} [{c0['d_lo']:.1f}, {c0['d_hi']:.1f}] se {c0['d_se']:.1f}"
         f"  k0.5 {c5['mean']:7.1f} [{c5['lo']:.1f}, {c5['hi']:.1f}] delta {c5['delta']:7.1f} [{c5['d_lo']:.1f}, {c5['d_hi']:.1f}]")
    if c1:
        s += f"  k1 {c1['mean']:7.1f}"
    print(s)


v = legs[legs['valid'] & legs['sym'].isin(MAIN)]
tr = v[v['g'].abs() >= THR]
print('\n-- fillability and half-spread (bp), main members: triggered vs all valid --')
for name, g in (('trig', tr), ('all valid', v)):
    for p in ('E', 'X'):
        hs = (g[p + '_half'] / g[p + '_mid'] * 1e4)[g[p + '_ok']]
        print(f"{name:10s} {p} n {len(g):3d} fillable {int(g[p + '_ok'].sum()):3d}  half median {hs.median():.1f} mean {hs.mean():.1f} p90 {hs.quantile(.9):.1f}")
print(tr.assign(hE=tr['E_half'] / tr['E_mid'] * 1e4, hX=tr['X_half'] / tr['X_mid'] * 1e4)[tr['E_ok']].groupby('sym')[['hE', 'hX']].mean().round(1).to_string())

print('\n-- report: unconditional long, entry bar -> 09:30 / 15:55, all valid weekends per member (bp) --')
for s in MAIN + ['BITU']:
    g = legs[(legs['sym'] == s) & legs['valid']]; one = np.ones(len(g))
    r0 = ret(g, one, 0)
    print(f"{s:5s} n {int(r0.notna().sum()):3d}  k0 {r0.mean()*1e4:7.1f} (se {r0.std()/np.sqrt(r0.notna().sum())*1e4:.0f})  k0.5 {ret(g, one, .5).mean()*1e4:7.1f}  k1 {ret(g, one, 1).mean()*1e4:7.1f}"
          f"  short k0.5 {ret(g, -one, .5).mean()*1e4:7.1f}  sd {r0.std()*1e4:5.0f}   to 15:55 k0 {ret(g, one, 0, 'X2').mean()*1e4:7.1f}")

res = []
for name, mode in (('CONT', 1), ('REV', -1)):
    c05 = cell(legs, mode, 0.5); c0 = cell(legs, mode, 0.0); c1 = cell(legs, mode, 1.0); cf = cell(legs, mode, 0.5, flat=True); cf1 = cell(legs, mode, 1.0, flat=True)
    b = c05['bas']['r']; h1 = b[b.index < SPLIT]; h2 = b[b.index >= SPLIT]
    row = dict(cell=name, n=c05['n'], n_mem=c05['n_mem'], n_long=c05['n_long'], unfill=c05['n_unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], se=c05['se'], win=c05['win'], sd=c05['sd'],
               k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'], uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               flat_k05=cf['mean'], flat_lo=cf['lo'], flat_hi=cf['hi'], flat_k1=cf1['mean'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2), drop5=b.sort_values().iloc[:-5].mean() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = b[b.index.year == y].mean() * 1e4; row[f'n{y}'] = int((b.index.year == y).sum())
    npos = 0
    for s_ in MAIN:
        row[s_] = c05['bysym'].get(s_, np.nan); row[s_ + '_n'] = c05['bysym_n'].get(s_, 0); npos += int(row[s_] > 0)
    row['n_pos'] = npos
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0, G4=(h1.mean() > 0) and (h2.mean() > 0), G5=npos >= 2)
    row.update(G); row['GATE'] = all(G.values()); res.append(row)
Rr = pd.DataFrame(res)
print('\n-- main 2 cells: basket mean per triggered weekend, bp --')
print(Rr[['cell', 'n', 'n_mem', 'n_long', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(Rr[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse']].round(2).to_string(index=False))
print('\n-- commission sensitivity: flat 1 USD per order (1 bp / side) --')
print(Rr[['cell', 'flat_k05', 'flat_lo', 'flat_hi', 'flat_k1']].round(2).to_string(index=False))
print('\n-- gates --')
print(Rr[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'n_pos', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(1).to_string(index=False))
print('\n-- by year / drop best 5 / by member (k0.5, bp) --')
print(Rr[['cell', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025', 'drop5'] + [x for s_ in MAIN for x in (s_, s_ + '_n')]].round(1).to_string(index=False))
Rr.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', Rr[Rr['GATE']]['cell'].tolist())

print('\n-- reports (CONT shown; REV gross = -CONT gross) --')
for name, mode in (('CONT', 1), ('REV', -1)):
    line(f'{name} exit 15:55', cell(legs, mode, 0, X='X2'), cell(legs, mode, .5, X='X2'), cell(legs, mode, 1, X='X2'))
line('CONT-L (up gap, long)', cell(legs, 1, 0, only=1), cell(legs, 1, .5, only=1), cell(legs, 1, 1, only=1))
line('REV-L (down gap, long)', cell(legs, -1, 0, only=1), cell(legs, -1, .5, only=1), cell(legs, -1, 1, only=1))
line('CONT-S (down gap, short)', cell(legs, 1, 0, only=-1), cell(legs, 1, .5, only=-1))
line('REV-S (up gap, short)', cell(legs, -1, 0, only=-1), cell(legs, -1, .5, only=-1))
for name, mode in (('CONT', 1), ('REV', -1)):
    line(f'{name} no threshold', cell(legs, mode, 0, thr=0.0), cell(legs, mode, .5, thr=0.0))
    line(f'{name} top quartile', cell(legs, mode, 0, thr=Q75), cell(legs, mode, .5, thr=Q75))
    line(f'{name} BITX only', cell(legs, mode, 0, syms=['BITX']), cell(legs, mode, .5, syms=['BITX']))
    line(f'{name} CONL+MSTU', cell(legs, mode, 0, syms=['CONL', 'MSTU']), cell(legs, mode, .5, syms=['CONL', 'MSTU']))
    line(f'{name} own-gap signal', cell(legs, mode, 0, gcol='own_g', thr_by_sym=CH['own_thr']), cell(legs, mode, .5, gcol='own_g', thr_by_sym=CH['own_thr']))
line('CONT basket + BITU', cell(legs, 1, 0, syms=MAIN + ['BITU']), cell(legs, 1, .5, syms=MAIN + ['BITU']))
line('CONT excl long weekends', cell(legs[~legs['long_wk']], 1, 0), cell(legs[~legs['long_wk']], 1, .5))
