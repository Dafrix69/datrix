"""P-0038 analyze: training evidence (spec proposals/P-0038.md sections 2-7).
Input: P-0038_tables/legs.parquet built by P-0038_build.py via levetf_common.load_bars (train only).
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0038_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
MEMBERS = ['TQQQ', 'SOXL']; REPORT = ['TSLL', 'NVDL', 'BITX', 'CONL']
EXITS = ['X1', 'X2']
M = 2; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 38
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts'] = pd.to_datetime(legs['entry_ts'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts'] < WALL].copy()                      # time wall: first step after reading
legs = legs[legs['next_is_td']].copy()                           # eligible member-cycles
iso = legs['D'].dt.isocalendar()
legs['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
legs['sigA'] = legs['A']; legs['sigAC'] = legs['A'] & legs['Cc']


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px):
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(d, a, b, k):
    """net long return buy at point a, sell at point b, at k; NaN where either leg is unfillable"""
    good = ok(d, a) & ok(d, b)
    bi = d[a + '_mid'] + k * d[a + '_half']; so = d[b + '_mid'] - k * d[b + '_half']
    c = comm(bi) + comm(so) if k > 0 else 0.0
    return (so / bi - 1 - c).where(good)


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


def cell(d, ex, k, trigcol='trig', syms=MEMBERS, start='E'):
    d = d[d['sym'].isin(syms)].copy()
    d['rc'] = ret(d, start, ex, k)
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
    return dict(n=len(bas), n_mem=len(t), mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), sd=np.nanstd(bm) * 1e4,
                win=(bas['r'] > 0).mean() * 100, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0),
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count())


mem = legs[legs['sym'].isin(MEMBERS)]
print('=== P-0038 training evidence ===')
print('eligible member-cycles', len(mem), 'eligible signal days', mem['D'].nunique(), 'member triggers', int(mem['trig'].sum()),
      'triggered days', mem[mem['trig']]['D'].nunique(), 'trigger rate %.3f' % (mem[mem['trig']]['D'].nunique() / mem['D'].nunique()))

print('\n-- fillability and half-spread (bp): triggered member-cycles vs all eligible --')
rows = []
for sy in (MEMBERS, ['TQQQ'], ['SOXL']):
    gg = mem[mem['sym'].isin(sy)]
    for name, g in (('triggered', gg[gg['trig']]), ('all eligible', gg)):
        for p in ['E', 'X1', 'X2']:
            o = ok(g, p); hs = g[p + '_half'] / g[p + '_mid'] * 1e4; miss = g[p + '_mid'].isna()
            rows.append(dict(syms='+'.join(sy), set=name, point=p, n=len(g), fillable=int(o.sum()), missing=int(miss.sum()),
                             wide_or_bad=int((~o & ~miss).sum()), half_med=hs[o].median(), half_mean=hs[o].mean(), half_p90=hs[o].quantile(.9)))
print(pd.DataFrame(rows).round(1).to_string(index=False))

res = []; store = {}
for ex in EXITS:
    c05 = cell(legs, ex, 0.5); c0 = cell(legs, ex, 0.0); c1 = cell(legs, ex, 1.0)
    b = c05['bas']['r']
    h1 = b[b.index < SPLIT]; h2 = b[b.index >= SPLIT]
    row = dict(exit=ex, n=c05['n'], n_mem=c05['n_mem'], k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'],
               k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], win=c05['win'],
               k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'],
               uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
               drop5=b.sort_values().iloc[:-5].mean() * 1e4, sd_cycle=b.std() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = b[b.index.year == y].mean() * 1e4; row[f'n{y}'] = int((b.index.year == y).sum())
    for s_ in MEMBERS:
        row[s_] = c05['bysym'].get(s_, np.nan); row[s_ + '_n'] = c05['bysym_n'].get(s_, 0)
        cs = cell(legs, ex, 0.5, syms=[s_]); row[s_ + '_delta'] = cs['delta']
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0,
             G4=(h1.mean() > 0) and (h2.mean() > 0), G5=bool((c05['bysym'].reindex(MEMBERS) > 0).all()))
    row.update(G); row['GATE'] = all(G.values()); res.append(row); store[ex] = c05
R = pd.DataFrame(res)
print('\n-- main 2 cells (long): basket mean per triggered cycle, bp --')
print(R[['exit', 'n', 'n_mem', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd_cycle']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['exit', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi']].round(2).to_string(index=False))
print('\n-- gates --')
print(R[['exit', 'h1', 'n_h1', 'h2', 'n_h2', 'TQQQ', 'SOXL', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(1).to_string(index=False))
print('\n-- by year / drop best 5 / by member (k0.5, bp; member delta = own cond - own uncond) --')
print(R[['exit', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025', 'drop5', 'TQQQ', 'TQQQ_n', 'TQQQ_delta', 'SOXL', 'SOXL_n', 'SOXL_delta']].round(1).to_string(index=False))
print('members per triggered cycle (X2):', store['X2']['bas']['n'].value_counts().sort_index().to_dict())
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['exit'].tolist())

# ---------- report: dose (A only / A&C / A&B&C), k0 gross ----------
print('\n-- report: dose, k0 gross, cond - uncond (bp) --')
for col, name in (('sigA', 'A down day'), ('sigAC', 'A & close in bottom 20%'), ('trig', 'A & B & C (main)')):
    for ex in EXITS:
        c = cell(legs, ex, 0.0, trigcol=col)
        print(f"{name:26s} {ex} n {c['n']:3d} k0 {c['mean']:7.1f} uncond {c['uncond']:6.1f} delta {c['delta']:7.1f} [{c['d_lo']:.1f}, {c['d_hi']:.1f}]")

# ---------- report: segment 04:00 -> 09:30 on triggered nights (mid to mid) ----------
print('\n-- report: segment X1 -> X2 (04:00 -> 09:30), k0 --')
c = cell(legs, 'X2', 0.0, start='X1')
print({x: round(float(c[x]), 1) for x in ('n', 'mean', 'lo', 'hi', 'uncond', 'delta', 'd_lo', 'd_hi')})

# ---------- report: the other four members, same rule ----------
print('\n-- report: TSLL NVDL BITX CONL basket, same rule --')
for ex in EXITS:
    for k in (0.0, 0.5, 1.0):
        c = cell(legs, ex, k, syms=REPORT)
        print(ex, 'k', k, {x: round(float(c[x]), 1) for x in ('n', 'mean', 'lo', 'hi', 'uncond', 'delta', 'd_lo', 'd_hi')},
              c['bysym'].round(1).to_dict() if k == 0.5 else '')
