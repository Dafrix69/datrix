"""P-0046 analyze: training evidence (spec proposals/P-0046.md sections 2-7 and 7b).
Input: P-0046_tables/legs.parquet built by P-0046_build.py via levetf_common.load_bars (train only).
Cells: BF / BR = BITX follow / fade the BITX overnight move, entry 07:00 bar; XF / XR = CONL+MSTU follow / fade, entry 04:00 bar;
exit 15:55 bar. Entry bars were fixed by the spread rule (entry_choice.txt) before any return was computed.
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0046_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
GROUPS = {'B': (['BITX'], '0700'), 'X': (['CONL', 'MSTU'], '0400')}
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 46
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 80)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs['entry_ts_min'] = pd.to_datetime(legs['entry_ts_min'], utc=True).dt.tz_convert(NY)
legs = legs[legs['entry_ts_min'] < WALL].copy()                  # time wall: first step after reading
legs = legs[legs['warm'] & legs['listed']].copy()                # warmed-up eligible member-days
iso = legs['D'].dt.isocalendar()
legs['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values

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


def ok(d, p):
    m, h, b = d[p + '_mid'], d[p + '_half'], d[p + '_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px, mode):
    if mode == 'min':
        return 1.0 / 10000.0 + 0 * px
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(d, e, side, k, x='q1555', cm='std'):
    good = ok(d, e) & ok(d, x)
    if side > 0:
        bi = d[e + '_mid'] + k * d[e + '_half']; so = d[x + '_mid'] - k * d[x + '_half']
        r = so / bi - 1
    else:
        so = d[e + '_mid'] - k * d[e + '_half']; bi = d[x + '_mid'] + k * d[x + '_half']
        r = 1 - bi / so
    c = comm(bi, cm) + comm(so, cm) if k > 0 else 0.0
    return (r - c).where(good)


def dirs(d, mode, suf=''):
    """position side per member-day: +1 long, -1 short, 0 none"""
    u = d['U' + suf].values; n = d['Dn' + suf].values
    z = np.zeros(len(d))
    if mode == 'F':   z = np.where(u, 1, np.where(n, -1, 0))
    elif mode == 'R': z = np.where(u, -1, np.where(n, 1, 0))
    elif mode == 'UL': z = np.where(u, 1, 0)       # follow, long only
    elif mode == 'DL': z = np.where(n, 1, 0)       # fade, long only
    elif mode == 'US': z = np.where(u, -1, 0)
    elif mode == 'DS': z = np.where(n, -1, 0)
    return z


def cell(grp, mode, k, suf='', e=None, x='q1555', cm='std', sub=None, syms=None):
    mem, e0 = GROUPS[grp]; e = 'q' + (e or e0)
    d = legs[legs['sym'].isin(syms or mem)].copy()
    if sub is not None:
        d = d[sub(d)].copy()
    d['rL'] = ret(d, e, 1, k, x, cm); d['rS'] = ret(d, e, -1, k, x, cm)
    d['dir'] = dirs(d, mode, suf)
    d['rc'] = np.where(d['dir'] > 0, d['rL'], np.where(d['dir'] < 0, d['rS'], np.nan))
    t = d[(d['dir'] != 0) & d['rc'].notna()].copy()
    t['w'] = 1.0 / t.groupby('D')['rc'].transform('count')
    bas = t.groupby('D').agg(r=('rc', 'mean'), wk=('wk', 'first'), n=('rc', 'count'))
    A = wsum(bas['r'].values, bas['wk'].values); N = wsum(np.ones(len(bas)), bas['wk'].values)
    Nb = N[IDX].sum(1); bm = A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)
    mean = bas['r'].mean()
    bench = 0.0; bench_b = np.zeros(NB)
    for (sym, sd), g in t.groupby(['sym', 'dir']):
        u = d[d['sym'] == sym]; ur = u['rL'] if sd > 0 else u['rS']; okk = ur.notna()
        U = wsum(ur[okk].values, u.loc[okk, 'wk'].values); C = wsum(np.ones(int(okk.sum())), u.loc[okk, 'wk'].values)
        Wt = wsum(g['w'].values, g['wk'].values)
        bench += g['w'].sum() / len(bas) * ur[okk].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan) * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b
    a = 100 * 0.05 / M / 2
    return dict(n=len(bas), n_mem=len(t), n_unfill=int(((d['dir'] != 0) & d['rc'].isna()).sum()),
                mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(bas['r'] > 0).mean() * 100, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                bas=bas, bysym=t.groupby('sym')['rc'].mean() * 1e4, bysym_n=t.groupby('sym')['rc'].count(), sd=bas['r'].std() * 1e4)


def line(tag, c):
    return (f"{tag:26s} n {c['n']:3d} mean {c['mean']:7.1f} [{c['lo']:7.1f}, {c['hi']:7.1f}] se {c['se']:5.1f} p1 {c['p1']:.3f}"
            f"  uncond {c['uncond']:6.1f}  delta {c['delta']:7.1f} [{c['d_lo']:7.1f}, {c['d_hi']:7.1f}] dse {c['d_se']:5.1f}")


print('=== P-0046 training evidence ===')
print('warm eligible member-days', len(legs), 'cycles', legs['D'].nunique(), legs['D'].min().date(), legs['D'].max().date())

print('\n-- unconditional long, entry bar -> 15:55, per member (bp) --')
for grp, (mem, e0) in GROUPS.items():
    for s in mem:
        g = legs[legs['sym'] == s]; e = 'q' + e0
        r0 = ret(g, e, 1, 0)
        print(f"{s:5s} entry {e0} n {int(r0.notna().sum()):4d} unfillable {int(r0.isna().sum()):3d}  k0 {r0.mean()*1e4:7.1f}  k0.5 {ret(g, e, 1, .5).mean()*1e4:7.1f}  k1 {ret(g, e, 1, 1).mean()*1e4:7.1f}"
              f"  short k0.5 {ret(g, e, -1, .5).mean()*1e4:7.1f}  sd {r0.std()*1e4:6.0f}  | 09:30 entry k0 {ret(g, 'q0930', 1, 0).mean()*1e4:6.1f}")

CELLS = [('BF', 'B', 'F'), ('BR', 'B', 'R'), ('XF', 'X', 'F'), ('XR', 'X', 'R')]
res = []
for name, grp, mode in CELLS:
    c05 = cell(grp, mode, 0.5); c0 = cell(grp, mode, 0.0); c1 = cell(grp, mode, 1.0)
    cm5 = cell(grp, mode, 0.5, cm='min'); cm1 = cell(grp, mode, 1.0, cm='min')
    b = c05['bas']['r']; h1 = b[b.index < SPLIT]; h2 = b[b.index >= SPLIT]
    row = dict(cell=name, n=c05['n'], n_mem=c05['n_mem'], unfill=c05['n_unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_se=c0['se'], k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], se=c05['se'], win=c05['win'],
               k1=c1['mean'], k1_lo=c1['lo'], k1_hi=c1['hi'],
               uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               h1=h1.mean() * 1e4, n_h1=len(h1), h2=h2.mean() * 1e4, n_h2=len(h2),
               drop5=b.sort_values().iloc[:-5].mean() * 1e4, sd_cycle=c05['sd'],
               k05_mincomm=cm5['mean'], k05_mincomm_lo=cm5['lo'], k05_mincomm_hi=cm5['hi'], k1_mincomm=cm1['mean'])
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = b[b.index.year == y].mean() * 1e4; row[f'n{y}'] = int((b.index.year == y).sum())
    for s_ in GROUPS[grp][0]:
        row['m_' + s_] = c05['bysym'].get(s_, np.nan); row['mn_' + s_] = c05['bysym_n'].get(s_, 0)
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0,
             G4=(h1.mean() > 0) and (h2.mean() > 0), G5=row['drop5'] > 0)
    row.update(G); row['GATE'] = all(G.values()); res.append(row)
R = pd.DataFrame(res)
print('\n-- main 4 cells: mean per triggered cycle, bp --')
print(R[['cell', 'n', 'n_mem', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k0_se', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd_cycle']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse']].round(2).to_string(index=False))
print('\n-- gates --')
print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'drop5', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(1).to_string(index=False))
print('\n-- by year / by member (k0.5, bp) --')
print(R[['cell', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025'] + [c for c in R.columns if c.startswith('m_') or c.startswith('mn_')]].round(1).to_string(index=False))
print('\n-- commission sensitivity: $1 minimum per order only (1 bp / side) --')
print(R[['cell', 'k05', 'lo95', 'hi95', 'k05_mincomm', 'k05_mincomm_lo', 'k05_mincomm_hi', 'k1', 'k1_mincomm']].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())

print('\n-- report: long-only and short-only halves (k0 gross + delta; k0.5) --')
for grp in ('B', 'X'):
    for mode, tag in (('UL', 'U night long (follow)'), ('DL', 'Dn night long (fade)'), ('US', 'U night short (fade)'), ('DS', 'Dn night short (follow)')):
        print(line(f'{grp} {tag} k0', cell(grp, mode, 0.0))); print(line(f'{grp} {tag} k0.5', cell(grp, mode, 0.5)))

print('\n-- report: dose (follow, k0 gross + delta; k0.5 mean) --')
for grp in ('B', 'X'):
    for suf in ('50', '', '90'):
        c = cell(grp, 'F', 0.0, suf=suf); c5 = cell(grp, 'F', 0.5, suf=suf)
        print(line(f'{grp}F thr{suf or "80"} k0', c), f" | k0.5 {c5['mean']:7.1f} [{c5['lo']:.1f}, {c5['hi']:.1f}]")

print('\n-- report: where (follow, gross mid-to-mid k0): entry -> 09:30, 09:30 -> 15:55; and 09:30 entry k0.5 --')
for grp in ('B', 'X'):
    print(line(f'{grp}F entry->09:30 k0', cell(grp, 'F', 0.0, x='q0930')))
    print(line(f'{grp}F 09:30->15:55 k0', cell(grp, 'F', 0.0, e='0930')))
    print(line(f'{grp}F 09:30 entry k0.5', cell(grp, 'F', 0.5, e='0930')))

print('\n-- report: ex-Monday cycles (k0.5) --')
for name, grp, mode in CELLS:
    print(line(f'{name} ex-Mon k0.5', cell(grp, mode, 0.5, sub=lambda d: d['D'].dt.day_of_week != 0)))

print('\n-- report: transmission (prediction i) --')
bx = legs[legs['sym'] == 'BITX'].set_index('D')
for e in ('q0400', 'q0700'):
    bx['rb_' + e] = (bx['q1555_mid'] / bx[e + '_mid'] - 1).where(ok(bx, e) & ok(bx, 'q1555'))
for s in ('CONL', 'MSTU'):
    g = legs[legs['sym'] == s].set_index('D').copy()
    g['rm'] = (g['q1555_mid'] / g['q0400_mid'] - 1).where(ok(g, 'q0400') & ok(g, 'q1555'))
    g['rb'] = bx['rb_q0400'].reindex(g.index)
    z = g.dropna(subset=['rm', 'rb'])
    beta, alpha = np.polyfit(z['rb'], z['rm'], 1)
    z = z.assign(e=z['rm'] - alpha - beta * z['rb'], dir=dirs(z, 'F'))
    t = z[z['dir'] != 0]
    v = (t['dir'] * t['e']); vb = (t['dir'] * t['rb']); vm = (t['dir'] * t['rm'])
    print(f"{s}: beta to BITX (04:00->15:55, all warm days n {len(z)}) {beta:.2f}, corr {z['rm'].corr(z['rb']):.2f}; trigger n {len(t)}: signed {s} gross {vm.mean()*1e4:6.1f}, signed BITX same window {vb.mean()*1e4:6.1f},"
          f" signed residual {v.mean()*1e4:6.1f} (se {v.std()/np.sqrt(len(v))*1e4:.1f}, iid)")
cB = cell('B', 'F', 0.0, e='0400'); cX = cell('X', 'F', 0.0)
print(f"same-window (04:00 entry) gross follow: BITX {cB['mean']:.1f} [{cB['lo']:.1f}, {cB['hi']:.1f}]  vs  CONL+MSTU {cX['mean']:.1f} [{cX['lo']:.1f}, {cX['hi']:.1f}]")
