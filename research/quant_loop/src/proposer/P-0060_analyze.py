"""P-0060 analyze: training evidence (spec proposals/P-0060.md sections 3-7, 7b).
Input: P-0060_tables/days.parquet built by P-0060_build.py via levetf_common.load_bars (train only).
Cells: AF / AR = follow / fade the Korea-session move s_a, KORU 09:30 bar -> 15:55 bar;
       BF = follow the US day move s_b (QQQ prev close -> 15:30), KORU 15:30 bar -> 15:55 bar.
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0060_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
M = 3; NB = 10000; SEED = 60
SPLIT = {'a': pd.Timestamp('2024-10-24'), 'b': pd.Timestamp('2024-07-12')}
ENTRY = {'a': 'q0930', 'b': 'q1530'}
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 80)

D = pd.read_parquet(os.path.join(OUT, 'days.parquet'))
D = D[D['entry_ts_a'] < WALL].copy()                             # time wall: first step after reading
iso = D.index.isocalendar()
D['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values

WEEKS = np.array(sorted(D['wk'].unique())); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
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


def dirs(d, mode, fl):
    u = d['U_' + fl].values; n = d['Dn_' + fl].values
    if mode == 'F':  return np.where(u, 1, np.where(n, -1, 0))
    if mode == 'R':  return np.where(u, -1, np.where(n, 1, 0))
    if mode == 'UL': return np.where(u, 1, 0)
    if mode == 'DL': return np.where(n, 1, 0)
    if mode == 'US': return np.where(u, -1, 0)
    if mode == 'DS': return np.where(n, -1, 0)


def cell(hyp, mode, k, fl=None, inn=None, cm='std', sub=None):
    """hyp 'a'|'b'; fl = flag suffix (default hyp, i.e. U_a / Dn_a); inn = benchmark-day column (default in_<hyp>)"""
    fl = fl or hyp; inn = inn or ('in_' + hyp); e = ENTRY[hyp]
    d = D[D[inn]].copy()
    if sub is not None:
        d = d[sub(d)].copy()
    d['rL'] = ret(d, e, 1, k, cm=cm); d['rS'] = ret(d, e, -1, k, cm=cm)
    d['dir'] = dirs(d, mode, fl)
    d['rc'] = np.where(d['dir'] > 0, d['rL'], np.where(d['dir'] < 0, d['rS'], np.nan))
    t = d[(d['dir'] != 0) & d['rc'].notna()]
    n = len(t)
    A = wsum(t['rc'].values, t['wk'].values); N = wsum(np.ones(n), t['wk'].values)
    Nb = N[IDX].sum(1); bm = A[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan)
    mean = t['rc'].mean()
    bench = 0.0; bench_b = np.zeros(NB)
    for sd, col in ((1, 'rL'), (-1, 'rS')):
        g = t[t['dir'] == sd]
        if not len(g):
            continue
        okk = d[col].notna()
        U = wsum(d.loc[okk, col].values, d.loc[okk, 'wk'].values); C = wsum(np.ones(int(okk.sum())), d.loc[okk, 'wk'].values)
        Wt = wsum(np.ones(len(g)), g['wk'].values)
        bench += len(g) / n * d.loc[okk, col].mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / np.where(Nb > 0, Nb, np.nan) * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b
    a = 100 * 0.05 / M / 2
    return dict(n=n, n_unfill=int(((d['dir'] != 0) & d['rc'].isna()).sum()), n_long=int((t['dir'] > 0).sum()),
                mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(t['rc'] > 0).mean() * 100, med=t['rc'].median() * 1e4, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                r=t['rc'], sd=t['rc'].std() * 1e4)


def line(tag, c):
    return (f"{tag:34s} n {c['n']:3d} mean {c['mean']:7.1f} [{c['lo']:7.1f}, {c['hi']:7.1f}] se {c['se']:5.1f} p1 {c['p1']:.3f}"
            f"  uncond {c['uncond']:6.1f}  delta {c['delta']:7.1f} [{c['d_lo']:7.1f}, {c['d_hi']:7.1f}] dse {c['d_se']:5.1f}")


print('=== P-0060 training evidence ===')
for h in ('a', 'b'):
    d = D[D['in_' + h]]; e = ENTRY[h]
    r0 = ret(d, e, 1, 0)
    print(f"({h}) benchmark days {len(d)} {d.index.min().date()}..{d.index.max().date()}  unconditional long {e[1:]}->1555: n {int(r0.notna().sum())} "
          f"k0 {r0.mean()*1e4:6.1f}  k0.5 {ret(d, e, 1, .5).mean()*1e4:6.1f}  k1 {ret(d, e, 1, 1).mean()*1e4:6.1f}  short k0.5 {ret(d, e, -1, .5).mean()*1e4:6.1f}"
          f"  | min-comm: long k0.5 {ret(d, e, 1, .5, cm='min').mean()*1e4:6.1f} short k0.5 {ret(d, e, -1, .5, cm='min').mean()*1e4:6.1f}  sd {r0.std()*1e4:5.0f}")

CELLS = [('AF', 'a', 'F'), ('AR', 'a', 'R'), ('BF', 'b', 'F')]
res = []
for name, h, mode in CELLS:
    c0 = cell(h, mode, 0.0); c05 = cell(h, mode, 0.5); c1 = cell(h, mode, 1.0)
    m5 = cell(h, mode, 0.5, cm='min'); m1 = cell(h, mode, 1.0, cm='min')
    row = dict(cell=name, n=c05['n'], n_long=c05['n_long'], unfill=c05['n_unfill'],
               k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k0_se=c0['se'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'], k0_dp1=c0['d_p1'],
               k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'], p1=c05['p1'], se=c05['se'], win=c05['win'], med=c05['med'], sd=c05['sd'],
               k1=c1['mean'], uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'])
    for tag, c, cc1 in (('', c05, c1), ('m_', m5, m1)):
        b = c['r']; h1 = b[b.index < SPLIT[h]]; h2 = b[b.index >= SPLIT[h]]
        row[tag + 'h1'] = h1.mean() * 1e4; row[tag + 'h2'] = h2.mean() * 1e4; row[tag + 'n_h1'] = len(h1); row[tag + 'n_h2'] = len(h2)
        row[tag + 'drop5'] = b.sort_values().iloc[:-5].mean() * 1e4
        G = dict(G1=(c['mean'] > 0) and (c['lo'] > 0), G2=c['delta'] > 0, G3=cc1['mean'] > 0, G4=(h1.mean() > 0) and (h2.mean() > 0), G5=row[tag + 'drop5'] > 0)
        for g_, v in G.items():
            row[tag + g_] = v
        row[tag + 'GATE'] = all(G.values())
        for y in (2023, 2024, 2025):
            row[f'{tag}y{y}'] = b[b.index.year == y].mean() * 1e4; row[f'{tag}n{y}'] = int((b.index.year == y).sum())
    row.update(m_k05=m5['mean'], m_lo=m5['lo'], m_hi=m5['hi'], m_p1=m5['p1'], m_k1=m1['mean'], m_delta=m5['delta'], m_dlo=m5['d_lo'], m_dhi=m5['d_hi'])
    res.append(row)
R = pd.DataFrame(res)
print('\n-- main 3 cells (protocol commission: per share on adjusted bar price), bp per triggered cycle --')
print(R[['cell', 'n', 'n_long', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k0_se', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'win', 'med', 'sd']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional: k0.5 (protocol comm), and k0 gross --')
print(R[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse', 'k0_dp1']].round(2).to_string(index=False))
print('\n-- gates, protocol commission --')
print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'drop5', 'G1', 'G2', 'G3', 'G4', 'G5', 'GATE', 'y2023', 'n2023', 'y2024', 'n2024', 'y2025', 'n2025']].round(1).to_string(index=False))
print('\n-- commission sensitivity: $1 minimum per order (1 bp / side) --')
print(R[['cell', 'm_k05', 'm_lo', 'm_hi', 'm_p1', 'm_k1', 'm_delta', 'm_dlo', 'm_dhi', 'm_h1', 'm_h2', 'm_drop5', 'm_G1', 'm_G2', 'm_G3', 'm_G4', 'm_G5', 'm_GATE', 'm_y2023', 'm_y2024', 'm_y2025']].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed (protocol):', R[R['GATE']]['cell'].tolist(), ' (min-comm):', R[R['m_GATE']]['cell'].tolist())
aF = R[R['cell'] == 'AF'].iloc[0]; bF = R[R['cell'] == 'BF'].iloc[0]
print(f"abandon lines: (a) AF gross delta {aF['k0_delta']:.1f} vs 1 se {aF['k0_dse']:.1f} -> within 1 se: {abs(aF['k0_delta']) <= aF['k0_dse']};  (b) BF gross delta {bF['k0_delta']:.1f} <= 0: {bF['k0_delta'] <= 0}")

print('\n-- report: long-only / short-only halves (k0 gross; k0.5 min-comm) --')
for h, modes in (('a', (('UL', 'U long (follow)'), ('DL', 'Dn long (fade)'), ('US', 'U short (fade)'), ('DS', 'Dn short (follow)'))),
                 ('b', (('UL', 'U long (follow)'), ('DS', 'Dn short (follow)')))):
    for mode, tag in modes:
        print(line(f'({h}) {tag} k0', cell(h, mode, 0.0))); print(line(f'({h}) {tag} k0.5 min', cell(h, mode, 0.5, cm='min')))

print('\n-- report: dose (follow, k0 gross) --')
for h in ('a', 'b'):
    for q in ('_50', '', '_90'):
        print(line(f'({h}) F thr{q or "_80"} k0', cell(h, 'F', 0.0, fl=h + q)))

print('\n-- report: (a) alternative source (the one not chosen), ex-Korea-holiday (memory list), gap original algorithm; (b) user 1.5 %, gap original --')
print(line('(a) F alt source k0', cell('a', 'F', 0.0, fl='alt', inn='in_alt')))
print(line('(a) F ex-KR-holiday k0', cell('a', 'F', 0.0, fl='a_exkr', inn='in_a_exkr')))
print(line('(a) F gap-orig k0', cell('a', 'F', 0.0, fl='a_orig', inn='in_a_orig')))
print(line('(b) F gap-orig k0', cell('b', 'F', 0.0, fl='b_orig', inn='in_b_orig')))
print(line('(b) F user 1.5% k0', cell('b', 'F', 0.0, fl='b_user'))); print(line('(b) F user 1.5% k0.5 min', cell('b', 'F', 0.5, fl='b_user', cm='min')))
print(line('(b) F user 1.5% k0.5 std', cell('b', 'F', 0.5, fl='b_user')))


def ols(y, X, names):
    z = pd.concat([y, X], axis=1).dropna(); Y = z.iloc[:, 0].values; A = np.column_stack([np.ones(len(z)), z.iloc[:, 1:].values])
    b, *_ = np.linalg.lstsq(A, Y, rcond=None); e = Y - A @ b
    V = np.linalg.inv(A.T @ A); meat = A.T @ (A * (e ** 2)[:, None]); se = np.sqrt(np.diag(V @ meat @ V))
    return f"n {len(z)} " + '  '.join(f"{nm} {bb:+.3f} (t {bb/ss:+.2f})" for nm, bb, ss in zip(['const'] + names, b, se))


print('\n-- report: regressions (White se; all warm eligible days) --')
da = D[D['in_a']].copy()
da['r'] = ret(da, 'q0930', 1, 0)
da['gap'] = da['ewy_pre_last'] / da['ewy_prev_close'] - 1; da['post'] = da['gap'] - da['s_a']
print('(a) KORU 09:30->15:55 mid return on s_a (prev close -> Korea close, EWY scale) and post leg (Korea close -> last EWY pre-market trade):')
print('   ', ols(da['r'], da[['s_a', 'post']], ['s_a', 'post']))
print('   ', ols(da['r'], da[['s_a']], ['s_a']))
db_ = D[D['in_b']].copy()
db_['r'] = ret(db_, 'q1530', 1, 0); db_['ewy_day'] = db_['ewy1525_close'] / db_['ewy_prev_close'] - 1
print('(b) KORU 15:30->15:55 mid return on s_b (QQQ) and EWY own prev close -> 15:30 move:')
print('   ', ols(db_['r'], db_[['s_b', 'ewy_day']], ['s_b', 'ewy_day']))
print('   ', ols(db_['r'], db_[['s_b']], ['s_b']))
print(f"    corr(s_b, ewy_day) {db_['s_b'].corr(db_['ewy_day']):.2f}")

print('\n-- report: KORU minus 3 x EWY, same window, signed by follow direction (k0; EWY by bar wap) --')
for h, e, w0 in (('a', 'q0930', 'ewy0930_wap'), ('b', 'q1530', 'ewy1530_wap')):
    d = D[D['in_' + h]].copy()
    d['rk'] = ret(d, e, 1, 0); d['re'] = d['ewy1555_wap'] / d[w0] - 1; d['dev'] = d['rk'] - 3 * d['re']
    d['dir'] = dirs(d, 'F', h); t = d[(d['dir'] != 0)].dropna(subset=['dev'])
    v = t['dir'] * t['dev']; ve = t['dir'] * t['re'] * 3; vk = t['dir'] * t['rk']
    print(f"({h}) trig n {len(t)}: signed KORU {vk.mean()*1e4:6.1f}, signed 3xEWY {ve.mean()*1e4:6.1f}, signed deviation {v.mean()*1e4:6.1f} (se {v.std()/np.sqrt(len(v))*1e4:.1f}, iid);"
          f" all days: mean dev {d['dev'].mean()*1e4:5.1f}, sd {d['dev'].std()*1e4:5.0f}, n {int(d['dev'].notna().sum())}, slope KORU on EWY {np.polyfit(d.dropna(subset=['rk','re'])['re'], d.dropna(subset=['rk','re'])['rk'], 1)[0]:.2f}")
