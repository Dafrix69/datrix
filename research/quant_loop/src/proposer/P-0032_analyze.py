"""P-0032 analyze: training evidence for the 3 pre-registered cells (proposals/P-0032.md sections 3-7).
Input: P-0032_tables/legs.parquet from P-0032_build.py (levetf_common.load_bars, train only).
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0032_tables')
WALL_CYCLE = pd.Timestamp('2025-11-03')          # entry 15:30 ET on cycle day; wall = 2025-11-03 20:00 ET
MED = {'TQQQ': 0.0192, 'SOXL': 0.0357}           # training medians of |sig| (signal distribution, fixed before returns)
M = 3
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)

legs = pd.read_parquet(os.path.join(OUT, 'legs.parquet'))
legs = legs[legs['cycle'] <= WALL_CYCLE].copy()                  # time wall: first step after reading (15:30 entry < 20:00 wall)
legs = legs[~legs['half_day'] & legs['prev_close'].notna()].copy()


def ok(d, p):
    m, h, b = d[p + 'mid'], d[p + 'half'], d[p + 'bid']
    return m.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px, sym, soxs_fee):
    c = np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0
    return np.where(sym == 'SOXS', soxs_fee, c)


def add_rets(d, k, xp='x_', soxs_fee=0.0005):
    good = ok(d, 'e_') & ok(d, xp)
    bi = d['e_mid'] + k * d['e_half']; so = d[xp + 'mid'] - k * d[xp + 'half']
    si = d['e_mid'] - k * d['e_half']; bo = d[xp + 'mid'] + k * d[xp + 'half']
    if k == 0:
        cL = cS = 0.0
    else:
        cL = comm(bi, d['sym'], soxs_fee) + comm(so, d['sym'], soxs_fee); cS = comm(si, d['sym'], soxs_fee) + comm(bo, d['sym'], soxs_fee)
    return (so / bi - 1 - cL).where(good), (1 - bo / si - cS).where(good)


def wk(idx):
    iso = pd.DatetimeIndex(idx).isocalendar()
    return (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values


ALLW = np.unique(wk(legs['cycle'].unique()))


def boot_idx(W, n=10000, seed=32, p=0.25):
    rng = np.random.default_rng(seed)
    idx = np.empty((n, W), dtype=np.int64); idx[:, 0] = rng.integers(0, W, n)
    new = rng.random((n, W)) < p; jump = rng.integers(0, W, (n, W))
    for j in range(1, W):
        idx[:, j] = np.where(new[:, j], jump[:, j], (idx[:, j - 1] + 1) % W)
    return idx


def wsum(s, weeks=None):
    """weekly (sum, count) arrays of a per-cycle series on a week grid"""
    s = s.dropna(); weeks = ALLW if weeks is None else weeks
    g = pd.DataFrame({'w': wk(s.index), 'r': s.values}).groupby('w')['r'].agg(['sum', 'count']).reindex(weeks).fillna(0.0)
    return g['sum'].values, g['count'].values


def bmean(s, idx):
    a, c = wsum(s)
    return a[idx].sum(1) / np.maximum(c[idx].sum(1), 1)


def summ(s, idx):
    s = s.dropna()
    if len(s) < 20:
        return dict(n=len(s), mean=s.mean() * 1e4 if len(s) else np.nan, lo=np.nan, hi=np.nan, loB=np.nan, hiB=np.nan, p1=np.nan, sd=np.nan)
    b = bmean(s, idx); a = 100 * 0.05 / M / 2
    return dict(n=len(s), mean=s.mean() * 1e4, lo=np.percentile(b, 2.5) * 1e4, hi=np.percentile(b, 97.5) * 1e4,
                loB=np.percentile(b, a) * 1e4, hiB=np.percentile(b, 100 - a) * 1e4, p1=(b <= 0).mean(), sd=b.std() * 1e4)


def cell_series(d, cell, k, xp='x_', soxs_fee=0.0005, ssr_skip=False, mask=None):
    """returns per-cycle c (rule), uL, uS (unconditional baskets), P_L inputs (per-cycle n_long, n_trades), member-level frame"""
    d = d.copy()
    d['rL'], d['rS'] = add_rets(d, k, xp, soxs_fee)
    if cell in ('C1', 'C2'):
        x = d[d['sym'].isin(['TQQQ', 'SOXL'])].copy()
        x['dir'] = np.sign(x['sig']).fillna(0)
        if cell == 'C2':
            x.loc[x['dir'] < 0, 'dir'] = 0
        if ssr_skip:
            x.loc[(x['dir'] < 0) & x['ssr'], 'dir'] = 0
    else:
        sx = d[d['sym'] == 'SOXL'].set_index('cycle')
        x = d[d['sym'] == 'SOXS'].copy()
        x['sig_ref'] = x['cycle'].map(sx['sig'])
        x['dir'] = np.where(x['sig_ref'] < 0, 1.0, 0.0)
        x['sig'] = x['sig_ref']
    if mask is not None:
        x.loc[~mask(x), 'dir'] = 0
    x['c'] = np.where(x['dir'] > 0, x['rL'], np.where(x['dir'] < 0, x['rS'], np.nan))
    g = x.groupby('cycle')
    c = g['c'].mean(); uL = g['rL'].mean(); uS = g['rS'].mean()
    nl = x[x['c'].notna() & (x['dir'] > 0)].groupby('cycle').size().reindex(c.index).fillna(0)
    nt = x[x['c'].notna()].groupby('cycle').size().reindex(c.index).fillna(0)
    return c, uL, uS, nl, nt, x


def D_stat(c, uL, uS, nl, nt, idx, lit=False):
    """timing difference: mean(c) - [P_L mean(uL) + (1-P_L) mean(uS)]; lit: mean(c) - mean(uL). point + bootstrap"""
    def parts(sel):
        out = []
        for s in (c, uL, uS):
            a, n = wsum(s)
            out.append((a, n))
        a_l, _ = wsum(nl.where(nl.notna())); a_t, _ = wsum(nt)
        return out, a_l, a_t
    (pc, pl, ps), a_l, a_t = parts(None)

    def val(ix):
        f = (lambda a: a.sum()) if ix is None else (lambda a: a[ix].sum(1))
        mc = f(pc[0]) / f(pc[1]); ml = f(pl[0]) / f(pl[1]); ms = f(ps[0]) / f(ps[1])
        PL = 1.0 if lit else f(a_l) / f(a_t)
        return mc - (PL * ml + (1 - PL) * ms)
    pt = val(None); b = val(idx)
    return pt * 1e4, np.percentile(b, 2.5) * 1e4, np.percentile(b, 97.5) * 1e4, (b <= 0).mean()


idx = boot_idx(len(ALLW))
cyc = np.sort(legs['cycle'].unique()); n_el = len(cyc); half_cut = cyc[n_el // 2]
print('=== P-0032 training evidence ===')
print('eligible cycles', n_el, cyc[0], '->', cyc[-1], '| half split at', half_cut, '| weeks', len(ALLW))

rows = []; store = {}
for cell in ('C1', 'C2', 'C3'):
    c5, uL5, uS5, nl, nt, x5 = cell_series(legs, cell, 0.5)
    c0, uL0, uS0, nl0, nt0, x0 = cell_series(legs, cell, 0.0)
    c1 = cell_series(legs, cell, 1.0)[0]
    s5 = summ(c5, idx); s0 = summ(c0, idx); s1 = summ(c1, idx)
    D5 = D_stat(c5, uL5, uS5, nl, nt, idx); D0 = D_stat(c0, uL0, uS0, nl0, nt0, idx)
    Dl = D_stat(c5, uL5, uS5, nl, nt, idx, lit=True)
    cc = c5.dropna(); h1 = cc[cc.index < half_cut].mean() * 1e4; h2 = cc[cc.index >= half_cut].mean() * 1e4
    bym = (x5.groupby('sym')['c'].mean() * 1e4).round(2).to_dict()
    bym0 = (x0.groupby('sym')['c'].mean() * 1e4).round(2).to_dict()
    unf = int((x5['dir'] != 0).sum() - x5['c'].notna().sum())
    row = dict(cell=cell, n=s5['n'], trig=s5['n'] / n_el, k0=s0['mean'], k0_lo=s0['lo'], k0_hi=s0['hi'], k05=s5['mean'], lo=s5['lo'], hi=s5['hi'],
               loB=s5['loB'], hiB=s5['hiB'], p1=s5['p1'], k1=s1['mean'], k1_lo=s1['lo'], k1_hi=s1['hi'], win=(cc > 0).mean() * 100,
               D05=D5[0], D_lo=D5[1], D_hi=D5[2], D_p=D5[3], D0=D0[0], D0_lo=D0[1], D0_hi=D0[2], Dlit=Dl[0], Dlit_lo=Dl[1], Dlit_hi=Dl[2],
               H1=h1, H2=h2, uL05=uL5.mean() * 1e4, uL0=uL0.mean() * 1e4, unfillable=unf, sd_cycle=cc.std() * 1e4,
               drop5=cc.sort_values().iloc[:-5].mean() * 1e4)
    for y in (2023, 2024, 2025):
        row[f'y{y}'] = cc[cc.index.year == y].mean() * 1e4
    G = dict(G1=(s5['mean'] > 0) and (s5['lo'] > 0), G2=(D5[0] > 0) and (Dl[0] > 0 if cell == 'C1' else True), G3=s1['mean'] > 0,
             G4=(h1 > 0) and (h2 > 0), G5=all(v > 0 for v in bym.values()) if cell != 'C3' else True)
    row.update(G); row['GATE'] = all(G.values()); row['members_k05'] = bym; row['members_k0'] = bym0
    rows.append(row); store[cell] = (c5, x5, x0)
R = pd.DataFrame(rows)
print('\n-- main (bp per cycle; k0 gross mid-mid no commission; k0.5 primary) --')
print(R[['cell', 'n', 'trig', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo', 'hi', 'loB', 'hiB', 'p1', 'k1', 'k1_lo', 'k1_hi', 'win', 'sd_cycle']].round(2).to_string(index=False))
print('\n-- timing difference D (bp): k0.5 [95 %], one-sided p; k0; protocol-literal (vs long every day, k0.5); unconditional long --')
print(R[['cell', 'D05', 'D_lo', 'D_hi', 'D_p', 'D0', 'D0_lo', 'D0_hi', 'Dlit', 'Dlit_lo', 'Dlit_hi', 'uL0', 'uL05']].round(2).to_string(index=False))
print('\n-- halves / years / drop best 5 / gates --')
print(R[['cell', 'H1', 'H2', 'y2023', 'y2024', 'y2025', 'drop5', 'unfillable', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE']].round(2).to_string(index=False))
for r in rows:
    print(r['cell'], 'members k0.5:', r['members_k05'], '| k0:', r['members_k0'])
R.drop(columns=['members_k05', 'members_k0']).to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())

# ---------- report items ----------
print('\n== report items (not criteria) ==')
print('-- long leg / short leg of C1 separately (member-trade mean, bp) --')
for k in (0.0, 0.5):
    x = cell_series(legs, 'C1', k)[5]
    for s in ('TQQQ', 'SOXL'):
        y = x[x['sym'] == s]
        print(f'k{k} {s}: long n {int((y["dir"] > 0).sum())} mean {y.loc[y["dir"] > 0, "c"].mean() * 1e4:.2f} | short n {int((y["dir"] < 0).sum())} mean {y.loc[y["dir"] < 0, "c"].mean() * 1e4:.2f}'
              f' | uncond long {y["rL"].mean() * 1e4:.2f}')
print('-- pre-registered dose split: |sig| >= own training median vs below --')
for cell in ('C1', 'C2', 'C3'):
    for nm, f in (('big', lambda x: x['sig'].abs() >= x['sym'].map(MED).fillna(MED['SOXL'])), ('small', lambda x: x['sig'].abs() < x['sym'].map(MED).fillna(MED['SOXL']))):
        out = []
        for k in (0.0, 0.5):
            c, uL, uS, nl, nt, x = cell_series(legs, cell, k, mask=f)
            s = summ(c, idx); D = D_stat(c, uL, uS, nl, nt, idx)
            out.append('k%s n %d mean %.2f [%.2f, %.2f] D %.2f [%.2f, %.2f]' % (k, s['n'], s['mean'], s['lo'], s['hi'], D[0], D[1], D[2]))
        print(cell, nm, ' | '.join(out))
print('-- exit at the 16:00 bar instead of 15:55 (k0 / k0.5 / k1) --')
for cell in ('C1', 'C2', 'C3'):
    v = [summ(cell_series(legs, cell, k, xp='x16_')[0], idx) for k in (0.0, 0.5, 1.0)]
    print(cell, 'n %d k0 %.2f k0.5 %.2f [%.2f, %.2f] k1 %.2f' % (v[1]['n'], v[0]['mean'], v[1]['mean'], v[1]['lo'], v[1]['hi'], v[2]['mean']))
print('-- C1 with Rule-201-flagged shorts skipped --')
for k in (0.0, 0.5, 1.0):
    c, uL, uS, nl, nt, x = cell_series(legs, 'C1', k, ssr_skip=True); s = summ(c, idx)
    print('k%s n %d mean %.2f [%.2f, %.2f]' % (k, s['n'], s['mean'], s['lo'], s['hi']))
x = cell_series(legs, 'C1', 0.5)[5]
print('   flagged shorts: n %d, mean k0.5 %.2f bp; unflagged shorts mean %.2f' % (int(((x['dir'] < 0) & x['ssr']).sum()), x.loc[(x['dir'] < 0) & x['ssr'], 'c'].mean() * 1e4, x.loc[(x['dir'] < 0) & ~x['ssr'], 'c'].mean() * 1e4))
print('-- C3 with SOXS commission 10 bp per side --')
for k in (0.5, 1.0):
    s = summ(cell_series(legs, 'C3', k, soxs_fee=0.0010)[0], idx); print('k%s mean %.2f [%.2f, %.2f]' % (k, s['mean'], s['lo'], s['hi']))
print('-- realised round-trip cost (k0 minus k0.5, k0 minus k1; bp) --')
print(R.assign(cost05=R['k0'] - R['k05'], cost1=R['k0'] - R['k1'])[['cell', 'cost05', 'cost1']].round(2).to_string(index=False))
