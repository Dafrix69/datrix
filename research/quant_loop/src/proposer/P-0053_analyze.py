"""P-0053 analyze: training evidence (spec proposals/P-0053.md sections 2-7).
Input: P-0053_tables/days.parquet built by P-0053_build.py via levetf_common.load_bars (train only).
Cells: C1 F-0835 (follow, 08:35 -> 10:30), C2 R-0835 (fade), C3 F-0930 (follow, 09:30 -> 10:30), C4 FL-0835 (long only on up shocks).
"""
import os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'P-0053_tables')
NY = 'America/New_York'
WALL = pd.Timestamp('2025-11-03 20:00', tz=NY)
P = int(open(os.path.join(OUT, 'p_selected.txt')).read())
M = 4; SPLIT = pd.Timestamp('2024-09-01'); NB = 10000; SEED = 53
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 80)

d = pd.read_parquet(os.path.join(OUT, 'days.parquet'))
d['entry_ts'] = pd.to_datetime(d['entry_ts'], utc=True).dt.tz_convert(NY)
d = d[d['entry_ts'] < WALL].copy()                               # time wall: first step after reading
d = d[d[f'Qr_0830_{P}'].notna() & d['r_0830'].notna()].copy()    # warm days with an 08:30 signal
iso = d.index.isocalendar()
d['wk'] = (iso['year'].astype(int) * 100 + iso['week'].astype(int)).values
d['shock'] = (d['r_0830'].abs() >= d[f'Qr_0830_{P}']) & (d['v_0830'] >= d[f'Qv_0830_{P}'])
d['magonly'] = d['r_0830'].abs() >= d[f'Qr_0830_{P}']
d['s'] = np.sign(d['r_0830'])
for name in ('0700', '0800', '0900'):
    ok = d['r_' + name].notna() & d[f'Qv_{name}_{P}'].notna() & (d['v_' + name] >= d[f'Qv_{name}_{P}'])
    d['plm_' + name] = ok & (d['r_' + name].abs() >= d[f'Qr_0830_{P}'])
    d['plr_' + name] = ok & (d['r_' + name].abs() >= d[f'Qr_{name}_{P}'])
    if name == '0900':
        d['plm_' + name] &= ~d['shock']; d['plr_' + name] &= ~d['shock']
    d['s_' + name] = np.sign(d['r_' + name])
ENTRY_AFTER = {'0700': '0705', '0800': '0805', '0900': '0905'}

WEEKS = np.array(sorted(d['wk'].unique())); W = len(WEEKS); WPOS = {w: i for i, w in enumerate(WEEKS)}
_rng = np.random.default_rng(SEED)
IDX = np.empty((NB, W), dtype=np.int64); IDX[:, 0] = _rng.integers(0, W, NB)
_new = _rng.random((NB, W)) < 0.25; _jump = _rng.integers(0, W, (NB, W))
for j in range(1, W):
    IDX[:, j] = np.where(_new[:, j], _jump[:, j], (IDX[:, j - 1] + 1) % W)
WKI = d['wk'].map(WPOS).values


def wsum(values, widx):
    out = np.zeros(W); np.add.at(out, widx, values); return out


def ok(sym, p):
    m, h, b = d[f'{sym}_{p}_mid'], d[f'{sym}_{p}_half'], d[f'{sym}_{p}_bid']
    return m.notna() & h.notna() & (b > 0) & (h >= 0) & (h / m <= 0.02)


def comm(px, mode):
    if mode == 'min1':
        return 1.0 / 10000.0 + 0 * px
    return np.maximum(1.0, 0.005 * 10000.0 / px) / 10000.0


def ret(sym, E, X, side, k, mode='share'):
    """return of every day for a long (+1) / short (-1) trade sym E -> X; NaN = not fillable"""
    good = ok(sym, E) & ok(sym, X)
    if X == '1555':
        good &= ~d['half_day']
    em, eh, xm, xh = d[f'{sym}_{E}_mid'], d[f'{sym}_{E}_half'], d[f'{sym}_{X}_mid'], d[f'{sym}_{X}_half']
    if side > 0:
        bi = em + k * eh; so = xm - k * xh; r = so / bi - 1
    else:
        so = em - k * eh; bi = xm + k * xh; r = 1 - bi / so
    c = comm(bi, mode) + comm(so, mode) if k > 0 else 0.0
    return (r - c).where(good)


def run(legs, k, mode='share'):
    """legs: list of (mask, side_series (+1/-1 per day), sym, E, X). One return per cycle = mean of the cycle's fired legs.
    Benchmark: each fired leg replaced by the unconditional mean of the same (sym, E, X, side) over all warm days."""
    num = np.zeros(len(d)); cnt = np.zeros(len(d)); unf = 0
    parts = []
    for mask, side, sym, E, X in legs:
        for sg in (+1, -1):
            u = ret(sym, E, X, sg, k, mode)
            m = (mask & (side == sg)).values
            unf += int((m & u.isna().values).sum())
            f = m & u.notna().values
            num[f] += u.values[f]; cnt[f] += 1
            parts.append((f, u))
    fired = cnt > 0
    r = pd.Series(num[fired] / cnt[fired], index=d.index[fired])
    A = wsum(r.values, WKI[fired]); N = wsum(np.ones(fired.sum()), WKI[fired])
    Nb = N[IDX].sum(1); Nb = np.where(Nb > 0, Nb, np.nan)
    bm = A[IDX].sum(1) / Nb
    bench = 0.0; bench_b = np.zeros(NB)
    for f, u in parts:
        if not f.any():
            continue
        wgt = np.zeros(len(d)); wgt[f] = 1.0 / cnt[f]
        uu = u.notna().values
        U = wsum(u.values[uu], WKI[uu]); C = wsum(np.ones(uu.sum()), WKI[uu]); Wt = wsum(wgt[f], WKI[f])
        bench += wgt.sum() / fired.sum() * u.mean()
        Cb = C[IDX].sum(1)
        bench_b += Wt[IDX].sum(1) / Nb * (U[IDX].sum(1) / np.where(Cb > 0, Cb, np.nan))
    db = bm - bench_b; a = 100 * 0.05 / M / 2; mean = r.mean()
    return dict(n=len(r), unfill=unf, mean=mean * 1e4, lo=np.nanpercentile(bm, 2.5) * 1e4, hi=np.nanpercentile(bm, 97.5) * 1e4,
                loB=np.nanpercentile(bm, a) * 1e4, hiB=np.nanpercentile(bm, 100 - a) * 1e4, p1=np.nanmean(bm <= 0), se=np.nanstd(bm) * 1e4,
                win=(r > 0).mean() * 100, sd=r.std() * 1e4, uncond=bench * 1e4, delta=(mean - bench) * 1e4,
                d_lo=np.nanpercentile(db, 2.5) * 1e4, d_hi=np.nanpercentile(db, 97.5) * 1e4, d_p1=np.nanmean(db <= 0), d_se=np.nanstd(db) * 1e4,
                h1=r[r.index < SPLIT].mean() * 1e4, n_h1=int((r.index < SPLIT).sum()), h2=r[r.index >= SPLIT].mean() * 1e4, n_h2=int((r.index >= SPLIT).sum()),
                drop5=r.sort_values().iloc[:-5].mean() * 1e4 if len(r) > 5 else np.nan,
                **{f'y{y}': r[r.index.year == y].mean() * 1e4 for y in (2023, 2024, 2025)}, _db=db, _bm=bm, r=r)


def line(tag, c):
    return (f"{tag:34s} n {c['n']:3d} mean {c['mean']:7.1f} [{c['lo']:6.1f}, {c['hi']:6.1f}] p1 {c['p1']:.3f} se {c['se']:5.1f} uncond {c['uncond']:6.1f} "
            f"delta {c['delta']:7.1f} [{c['d_lo']:6.1f}, {c['d_hi']:6.1f}] p1 {c['d_p1']:.3f} dse {c['d_se']:5.1f} drop5 {c['drop5']:6.1f}")


sh, s = d['shock'], d['s']
up = sh & (s > 0); dn = sh & (s < 0); ONE = pd.Series(1.0, index=d.index)


def follow(sym, E, X, mask=None):
    return [(sh if mask is None else mask, s, sym, E, X)]


def fade(sym, E, X, mask=None):
    return [(sh if mask is None else mask, -s, sym, E, X)]


def placebo(kind, E_fixed=None, X='1030'):
    return [(d[f'{kind}_{n}'], d['s_' + n], 'TQQQ', E_fixed or ENTRY_AFTER[n], X) for n in ('0700', '0800', '0900')]


CELLS = {
    'C1 F-0835': dict(legs=follow('TQQQ', '0835', '1030'), soxl=follow('SOXL', '0835', '1030'), sides=(follow('TQQQ', '0835', '1030', up), follow('TQQQ', '0835', '1030', dn)), pl=None, sgn=+1),
    'C2 R-0835': dict(legs=fade('TQQQ', '0835', '1030'), soxl=fade('SOXL', '0835', '1030'), sides=(fade('TQQQ', '0835', '1030', up), fade('TQQQ', '0835', '1030', dn)), pl=None, sgn=-1),
    'C3 F-0930': dict(legs=follow('TQQQ', '0930', '1030'), soxl=follow('SOXL', '0930', '1030'), sides=(follow('TQQQ', '0930', '1030', up), follow('TQQQ', '0930', '1030', dn)), pl='0930', sgn=+1),
    'C4 FL-0835': dict(legs=follow('TQQQ', '0835', '1030', up), soxl=follow('SOXL', '0835', '1030', up), sides=None, pl=None, sgn=+1),
}

print(f'=== P-0053 training evidence ===   p = {P}')
print('warm days', len(d), d.index.min().date(), d.index.max().date(), ' shock days', int(sh.sum()), 'up', int(up.sum()), 'dn', int(dn.sum()), ' weeks', W)

print('\n-- fillability and half-spread (bp), TQQQ / SOXL / SOXS: shock days vs all warm days --')
rows = []
for sym in ('TQQQ', 'SOXL', 'SOXS'):
    for p in ('0835', '0930', '1030', '1555'):
        o = ok(sym, p); hs = d[f'{sym}_{p}_half'] / d[f'{sym}_{p}_mid'] * 1e4
        rows.append(dict(sym=sym, point=p, n_shock=int(sh.sum()), fillable_shock=int((o & sh).sum()), half_mean_shock=hs[o & sh].mean(), half_med_shock=hs[o & sh].median(), half_p90_shock=hs[o & sh].quantile(.9),
                         fillable_all=int(o.sum()), half_mean_all=hs[o].mean(), half_med_all=hs[o].median()))
print(pd.DataFrame(rows).round(2).to_string(index=False))

print('\n-- R9 unconditional windows (all warm days, bp): long k0 / long k0.5 / short k0.5, sd --')
for sym, E, X in (('TQQQ', '0835', '1030'), ('TQQQ', '0930', '1030'), ('TQQQ', '0835', '0930'), ('TQQQ', '0835', '1555'), ('TQQQ', '0930', '1555'), ('SOXL', '0835', '1030'), ('SOXL', '0930', '1030'), ('SOXS', '0835', '1030')):
    print(f"{sym} {E}->{X}: n {int(ret(sym, E, X, 1, 0).notna().sum())} long k0 {ret(sym, E, X, 1, 0).mean()*1e4:6.1f} long k0.5 {ret(sym, E, X, 1, .5).mean()*1e4:6.1f} short k0.5 {ret(sym, E, X, -1, .5).mean()*1e4:6.1f} sd {ret(sym, E, X, 1, 0).std()*1e4:5.0f}")

# specificity
c1g = run(CELLS['C1 F-0835']['legs'], 0.0); c3g = run(CELLS['C3 F-0930']['legs'], 0.0)
SPEC = {}
for tag, base, legs in (('PL-mag (entry T+5)', c1g, placebo('plm')), ('PL-rank (entry T+5)', c1g, placebo('plr')), ('PL-rank (entry 09:30) vs C3', c3g, placebo('plr', '0930')), ('PL-mag (entry 09:30) vs C3', c3g, placebo('plm', '0930'))):
    pl = run(legs, 0.0); v = base['_db'] - pl['_db']
    SPEC[tag] = dict(S=base['delta'] - pl['delta'], lo=np.nanpercentile(v, 2.5) * 1e4, hi=np.nanpercentile(v, 97.5) * 1e4, p1=np.nanmean(v <= 0), se=np.nanstd(v) * 1e4, pl=pl, base=base['delta'])
S_0835 = SPEC['PL-rank (entry T+5)']['S']; S_0930 = SPEC['PL-rank (entry 09:30) vs C3']['S']

res = []
for name, c in CELLS.items():
    c0 = run(c['legs'], 0.0); c05 = run(c['legs'], 0.5); c1 = run(c['legs'], 1.0); c05m = run(c['legs'], 0.5, 'min1'); c1m = run(c['legs'], 1.0, 'min1')
    sx = run(c['soxl'], 0.0)
    if c['sides']:
        su = run(c['sides'][0], 0.0); sd_ = run(c['sides'][1], 0.0); du, dd = su['delta'], sd_['delta']; g6 = (du > 0) and (dd > 0)
    else:
        du = dd = np.nan; g6 = True
    S = (S_0930 if c['pl'] == '0930' else S_0835) * c['sgn']
    G = dict(G1=(c05['mean'] > 0) and (c05['lo'] > 0), G2=c05['delta'] > 0, G3=c1['mean'] > 0, G4=(c05['h1'] > 0) and (c05['h2'] > 0), G5=sx['delta'] > 0, G6=g6, G7=S > 0)
    row = dict(cell=name, n=c05['n'], unfill=c05['unfill'], k0=c0['mean'], k0_lo=c0['lo'], k0_hi=c0['hi'], k05=c05['mean'], lo95=c05['lo'], hi95=c05['hi'], loB=c05['loB'], hiB=c05['hiB'],
               p1=c05['p1'], se=c05['se'], k1=c1['mean'], win=c05['win'], sd=c05['sd'],
               uncond=c05['uncond'], delta=c05['delta'], d_lo=c05['d_lo'], d_hi=c05['d_hi'], d_p1=c05['d_p1'],
               k0_uncond=c0['uncond'], k0_delta=c0['delta'], k0_dlo=c0['d_lo'], k0_dhi=c0['d_hi'], k0_dse=c0['d_se'], k0_dp1=c0['d_p1'],
               h1=c05['h1'], n_h1=c05['n_h1'], h2=c05['h2'], n_h2=c05['n_h2'], y2023=c05['y2023'], y2024=c05['y2024'], y2025=c05['y2025'], drop5=c05['drop5'],
               k05_min1=c05m['mean'], lo_min1=c05m['lo'], hi_min1=c05m['hi'], k1_min1=c1m['mean'], G1m=(c05m['mean'] > 0) and (c05m['lo'] > 0), G3m=c1m['mean'] > 0,
               soxl_k0_delta=sx['delta'], up_k0_delta=du, dn_k0_delta=dd, S_dir=S, **G, GATE=all(G.values()))
    res.append(row)
R = pd.DataFrame(res)
print('\n-- main 4 cells: mean per shock cycle, bp --')
print(R[['cell', 'n', 'unfill', 'k0', 'k0_lo', 'k0_hi', 'k05', 'lo95', 'hi95', 'loB', 'hiB', 'p1', 'se', 'k1', 'win', 'sd']].round(2).to_string(index=False))
print('\n-- conditional minus unconditional (k0.5; and k0 gross) --')
print(R[['cell', 'uncond', 'delta', 'd_lo', 'd_hi', 'd_p1', 'k0_uncond', 'k0_delta', 'k0_dlo', 'k0_dhi', 'k0_dse', 'k0_dp1']].round(2).to_string(index=False))
print('\n-- halves / years / drop best 5 (k0.5) --')
print(R[['cell', 'h1', 'n_h1', 'h2', 'n_h2', 'y2023', 'y2024', 'y2025', 'drop5']].round(1).to_string(index=False))
print('\n-- gates --')
print(R[['cell', 'soxl_k0_delta', 'up_k0_delta', 'dn_k0_delta', 'S_dir', 'G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7', 'GATE']].round(1).to_string(index=False))
print('\n-- commission sensitivity: $1 per order (1 bp/side) --')
print(R[['cell', 'k05', 'k05_min1', 'lo_min1', 'hi_min1', 'k1', 'k1_min1', 'G1m', 'G3m']].round(1).to_string(index=False))
R.to_csv(os.path.join(OUT, 'main.csv'), index=False)
print('\nGATE passed cells:', R[R['GATE']]['cell'].tolist())
ab = R.iloc[0]
print(f"abandon line (C1 gross delta CI contains 0 and |delta| < 1 se): delta {ab['k0_delta']:.1f} se {ab['k0_dse']:.1f} CI [{ab['k0_dlo']:.1f}, {ab['k0_dhi']:.1f}] -> "
      f"{'TRIGGERED' if (ab['k0_dlo'] <= 0 <= ab['k0_dhi']) and abs(ab['k0_delta']) < ab['k0_dse'] else 'not triggered'}")

print('\n-- R7 08:30 specificity S = delta0(shock follow) - delta0(placebo follow), k0 --')
for tag, v in SPEC.items():
    print(f"{tag:30s} S {v['S']:7.1f} [{v['lo']:.1f}, {v['hi']:.1f}] p1 {v['p1']:.3f} se {v['se']:.1f}   base delta {v['base']:.1f}   placebo: n {v['pl']['n']} mean {v['pl']['mean']:.1f} delta {v['pl']['delta']:.1f} [{v['pl']['d_lo']:.1f}, {v['pl']['d_hi']:.1f}]")

print('\n-- R1 up / down shocks separately (follow direction; k0 and k0.5) --')
for tag, legs in (('C1 up: long 0835->1030', follow('TQQQ', '0835', '1030', up)), ('C1 dn: short 0835->1030', follow('TQQQ', '0835', '1030', dn)),
                  ('C3 up: long 0930->1030', follow('TQQQ', '0930', '1030', up)), ('C3 dn: short 0930->1030', follow('TQQQ', '0930', '1030', dn))):
    print(line(tag + ' k0', run(legs, 0.0))); print(line(tag + ' k0.5', run(legs, 0.5)))
print('\n-- R2 segment 08:35 -> 09:30 follow --')
print(line('seg 0835->0930 k0', run(follow('TQQQ', '0835', '0930'), 0.0))); print(line('seg 0835->0930 k0.5', run(follow('TQQQ', '0835', '0930'), 0.5)))
for tag, m in (('  up', up), ('  dn', dn)):
    print(line('seg 0835->0930 k0' + tag, run(follow('TQQQ', '0835', '0930', m), 0.0)))
print('\n-- R3 fade at 09:30 -> 10:30 (report only, NOT eligible for test from this proposal) --')
print(line('fade 0930->1030 k0', run(fade('TQQQ', '0930', '1030'), 0.0))); print(line('fade 0930->1030 k0.5', run(fade('TQQQ', '0930', '1030'), 0.5)))
print('\n-- R4 exit 15:55 (follow; half days excluded) --')
for E in ('0835', '0930'):
    print(line(f'follow {E}->1555 k0', run(follow('TQQQ', E, '1555'), 0.0))); print(line(f'follow {E}->1555 k0.5', run(follow('TQQQ', E, '1555'), 0.5)))
print('\n-- R5 SOXL as carrier (follow) --')
for E in ('0835', '0930'):
    print(line(f'SOXL follow {E}->1030 k0', run(follow('SOXL', E, '1030'), 0.0))); print(line(f'SOXL follow {E}->1030 k0.5', run(follow('SOXL', E, '1030'), 0.5)))
print('\n-- R6 long-only expressions --')
soxs_dn = [(dn, ONE, 'SOXS', '0835', '1030')]
combo = [(up, ONE, 'TQQQ', '0835', '1030'), (dn, ONE, 'SOXS', '0835', '1030')]
print(line('dn shock: long SOXS k0', run(soxs_dn, 0.0))); print(line('dn shock: long SOXS k0.5', run(soxs_dn, 0.5)))
print(line('up TQQQ + dn SOXS k0', run(combo, 0.0))); print(line('up TQQQ + dn SOXS k0.5', run(combo, 0.5)))
print('\n-- R8 magnitude-only trigger (no volume condition), C1 --')
mo = [(d['magonly'], s, 'TQQQ', '0835', '1030')]
print(line('mag-only follow 0835->1030 k0', run(mo, 0.0))); print(line('mag-only follow 0835->1030 k0.5', run(mo, 0.5)))
print('\nSSR-flagged shock days:', int((sh & d['ssr']).sum()))
print('\nbest / worst 6 C1 days (k0.5, bp):')
r = run(CELLS['C1 F-0835']['legs'], 0.5)['r'] * 1e4
print(pd.concat([r.nlargest(6), r.nsmallest(6)]).round(0).to_frame('r').assign(shock=lambda x: (d.loc[x.index, 'r_0830'] * 1e4).round(0)).to_string())
